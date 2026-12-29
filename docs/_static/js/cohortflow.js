import { loadStyleConfig } from "./config.js";

const SCALE = 100;

// --- Utilities ---

/**
 * Robustly resolves any CSS color string (hex, named, rgb) to a Hex string
 * using the browser's native canvas engine.
 */
function colorToHex(color) {
  const ctx = document.createElement("canvas").getContext("2d");
  ctx.fillStyle = "#ffffff"; // Default fallback
  ctx.fillStyle = color;
  return ctx.fillStyle;
}

function hexToRgb(hex) {
  const clean = colorToHex(hex).replace(/^#/, "");
  const bigint = parseInt(clean, 16);
  return [(bigint >> 16) & 255, (bigint >> 8) & 255, bigint & 255];
}

function rgbToHex([r, g, b]) {
  return "#" + [r, g, b].map(x => Math.round(x).toString(16).padStart(2, "0")).join("");
}

export function resolveColor(value, fallback) {
  if (!value) return colorToHex(fallback);
  return colorToHex(value);
}

export function gradientPalette(start, end, n) {
  const startHex = resolveColor(start, "#ffffff");
  const endHex = resolveColor(end, "#ffffff");

  if (n <= 1) return [startHex];

  const s = hexToRgb(startHex);
  const e = hexToRgb(endHex);

  return Array.from({ length: n }, (_, i) => {
    const t = i / (n - 1);
    return rgbToHex([
      s[0] + (e[0] - s[0]) * t,
      s[1] + (e[1] - s[1]) * t,
      s[2] + (e[2] - s[2]) * t
    ]);
  });
}

// Text length in code points, as Python's len() counts it (a UTF-16
// .length counts an emoji as two).
const textLength = (s) => Array.from(s).length;

// Word separators for wrapLines: ASCII whitespace only, so a non-breaking
// space keeps two words together (the same set as wrap_lines in
// src/pycohortflow/cfd_util.py; \s would also match U+00A0).
const WRAP_WHITESPACE = /[ \t\n\r\f\v]+/;

/**
 * Greedy word wrap, identical to wrap_lines in cfd_util.py: words joined
 * with single spaces, never split (not even at hyphens); a word longer
 * than width gets a line of its own.
 */
export function wrapLines(text, width) {
  if (!text) return [];
  const lines = [];
  let current = "";
  for (const word of text.split(WRAP_WHITESPACE)) {
    if (!word) continue;
    if (!current) current = word;
    else if (textLength(current) + 1 + textLength(word) <= width) current += " " + word;
    else { lines.push(current); current = word; }
  }
  if (current) lines.push(current);
  return lines;
}

/**
 * Heading, description and exclusion label of node i, by the rules of
 * _node_labels (src/pycohortflow/cfd.py): null counts as missing, a
 * missing or blank heading becomes "Step <i + 1>", a missing exclusion
 * label "Excluded"; a given exclusion label is used as is ("" shows only
 * the count). All three are trimmed.
 */
export function nodeLabels(i, d) {
  return {
    heading: (d.heading || "").trim() || `Step ${i+1}`,
    description: (d.description || "").trim(),
    exclusionDescription: d.exclusion_description == null ? "Excluded" : d.exclusion_description.trim(),
  };
}

// --- Structured exclusion reasons ---
// Mirrors _check_exclusion_reasons (src/pycohortflow/cfd.py) and
// _counted_lines / _exclusion_lines (src/pycohortflow/cfd_util.py): same
// rules, same messages, same lines.

// Bullet and hanging indent of a reason line (the strings Python uses).
// When drawing, the indent is replaced by the measured width of the
// bullet, so wrapped lines align exactly in any font.
const REASON_BULLET = "• ";
const REASON_INDENT = "   ";

/**
 * Validates node i's optional `exclusion_reasons` and returns them as
 * [{label, n}] (labels trimmed); [] when absent, null or empty. Throws an
 * Error when the list is malformed or the counts do not add up to the
 * exclusion (nPrev - N); no unspecified remainder is allowed.
 */
export function checkExclusionReasons(i, node, nPrev) {
  const reasons = node.exclusion_reasons;
  if (reasons === undefined || reasons === null) return [];
  if (!Array.isArray(reasons)) {
    throw new Error(`Node ${i}: 'exclusion_reasons' must be a list of entries with 'label' and 'n'.`);
  }
  if (!reasons.length) return [];
  if (i === 0) {
    throw new Error("Node 0 is the first step and has no exclusion, so it cannot have 'exclusion_reasons'.");
  }

  const pairs = reasons.map((reason, j) => {
    const where = `Node ${i}, exclusion reason ${j}`;
    if (reason === null || typeof reason !== "object" || Array.isArray(reason)) {
      throw new Error(`${where}: expected an entry with 'label' and 'n'.`);
    }
    if (typeof reason.label !== "string" || !reason.label.trim()) {
      throw new Error(`${where}: 'label' must be a non-empty string.`);
    }
    if (typeof reason.n !== "number" || !(reason.n >= 0)) {
      throw new Error(`${where}: 'n' must be a non-negative number.`);
    }
    return { label: reason.label.trim(), n: reason.n };
  });

  const total = pairs.reduce((sum, r) => sum + r.n, 0);
  const nCurr = node.N;
  const nExcluded = nPrev - nCurr;
  if (total < nExcluded) {
    const missing = nExcluded - total;
    throw new Error(
      `Node ${i}: the exclusion reasons add up to ${total}, but ${nExcluded} ` +
      `participants were excluded (N went from ${nPrev} to ${nCurr}). ` +
      `Every excluded participant needs a reason: for the ${missing} without one, ` +
      `add a reason such as {"label": "Reason not recorded", "n": ${missing}}.`
    );
  }
  if (total > nExcluded) {
    throw new Error(
      `Node ${i}: the exclusion reasons add up to ${total}, but only ${nExcluded} ` +
      `participants were excluded (N went from ${nPrev} to ${nCurr}). ` +
      "Count each excluded participant under exactly one reason."
    );
  }
  return pairs;
}

/** Wraps text and appends "(n = <n>)" without splitting the count. */
export function countedLines(text, n, width) {
  const count = `(n = ${n})`;
  const lines = wrapLines(text, width);
  const last = lines.length - 1;
  if (last >= 0 && textLength(lines[last]) + 1 + count.length <= width) lines[last] += " " + count;
  else lines.push(count);
  return lines;
}

/**
 * Text lines of an exclusion box or side text. Without reasons: the
 * description, then the total on a line of its own. With reasons: the
 * description with the total as heading, then one bullet per reason.
 */
export function exclusionLines(description, nExcluded, reasons, width) {
  if (!reasons.length) return [...wrapLines(description, width), `(n = ${nExcluded})`];
  const lines = countedLines(description, nExcluded, width);
  for (const { label, n } of reasons) {
    const wrapped = countedLines(label, n, width - REASON_BULLET.length);
    lines.push(REASON_BULLET + wrapped[0], ...wrapped.slice(1).map(l => REASON_INDENT + l));
  }
  return lines;
}

let measureCtx = null;
function italicTextWidth(str, sizePx) {
  measureCtx = measureCtx || document.createElement("canvas").getContext("2d");
  measureCtx.font = `italic ${sizePx}px Arial, sans-serif`;
  return measureCtx.measureText(str).width;
}

// --- SVG Drawing ---
function svgEl(tag, attrs = {}) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

function drawArrow(parent, x1, y1, x2, y2, width, headSize) {
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.sqrt(dx * dx + dy * dy);
  if (len < 0.1) return;

  const ux = dx / len, uy = dy / len;
  const baseX = x2 - ux * headSize, baseY = y2 - uy * headSize;
  const perpX = -uy * headSize * 0.4, perpY = ux * headSize * 0.4;

  const g = svgEl("g", { stroke: "#000", fill: "#000" });
  g.appendChild(svgEl("line", { x1, y1, x2: baseX, y2: baseY, "stroke-width": width }));
  g.appendChild(svgEl("polygon", {
    points: `${x2},${y2} ${baseX + perpX},${baseY + perpY} ${baseX - perpX},${baseY - perpY}`,
    stroke: "none"
  }));
  parent.appendChild(g);
}

// --- Render ---
export async function plotCfd(data, options = {}) {
  const cfg = await loadStyleConfig(options);
  return renderInternal(data, cfg, options);
}

function renderInternal(data, cfg, { figureTitle, transparent, mainPalette, exclusionPalette }) {
  const { layout, box_geometry: geom, text: txt, lines, colors } = cfg;
  const exclusionMode = (cfg.exclusion && cfg.exclusion.mode) || "box";
  const headingWeightDefault = txt.heading_fontweight || "bold";
  const S = SCALE;

  const mColors = mainPalette || gradientPalette(colors.main_start, colors.main_end, data.length);
  const eColors = exclusionPalette || gradientPalette(colors.exclusion_start, colors.exclusion_end, data.length);

  // 1. Process Nodes
  const nodes = data.map((d, i) => {
    const nPrev = i > 0 ? data[i-1].N : d.N;
    const exclN = nPrev - d.N;
    const reasons = checkExclusionReasons(i, d, nPrev);
    const { heading, description, exclusionDescription } = nodeLabels(i, d);
    const tLines = wrapLines(heading, layout.main_title_width);
    const bLines = [`(n = ${d.N})`, ...(description ? ["", ...wrapLines(description, layout.main_text_width)] : [])];
    const eLines = exclusionLines(exclusionDescription, exclN, reasons, layout.exclusion_text_width);

    const mainH = Math.max(geom.min_main_height,
      geom.padding + (tLines.length * geom.title_line_height) + geom.title_body_gap + (bLines.length * geom.body_line_height));
    const exclH = Math.max(geom.min_exclusion_height, geom.padding + (eLines.length * geom.body_line_height));

    return {
      ...d, exclN, tLines, bLines, eLines, mainH, exclH, hasReasons: reasons.length > 0,
      color: resolveColor(d.color, mColors[i]),
      exclColor: resolveColor(d.exclusion_color, eColors[i]),
      headingWeight: d.heading_fontweight || headingWeightDefault
    };
  });

  // 2. Layout — the gap between two boxes leaves room for the
  // exclusion box height in both modes, as plot_cfd does, so text mode
  // (minimal style) has the same vertical spacing in both runtimes.
  const gaps = nodes.slice(1).map((n) => {
    if (n.exclN <= 0) return layout.base_gap;
    return Math.max(layout.base_gap, n.exclH + 2 * geom.clearance);
  });

  const yCenters = [layout.top_margin + nodes[0].mainH / 2];
  for (let i = 1; i < nodes.length; i++) {
    yCenters.push(yCenters[i-1] + nodes[i-1].mainH/2 + gaps[i-1] + nodes[i].mainH/2);
  }

  // Convert title_pad (Matplotlib points) to abstract layout units (≈ inches)
  const titleH = figureTitle ? (cfg.figure.title_pad ?? 20) / 72 : 0;
  const totalH = yCenters[nodes.length-1] + nodes[nodes.length-1].mainH/2 + layout.bottom_margin + titleH;

  // Calculate Widths
  const centerX = 0;
  const exclX = centerX + layout.main_box_width/2 + layout.side_gap + layout.exclusion_box_width/2;
  const leftX = centerX - layout.main_box_width/2 - layout.x_padding;
  // In text mode the canvas is narrower — there is no exclusion box on
  // the right, only italic side text starting at centerX + clearance.
  const rightX = exclusionMode === "text"
    ? centerX + geom.clearance + layout.exclusion_box_width + layout.x_padding
    : exclX + layout.exclusion_box_width/2 + layout.x_padding;

  const wPx = (rightX - leftX) * S;
  const hPx = totalH * S;

  const tx = (v) => (v - leftX) * S;
  const ty = (v) => (v + titleH) * S;

  // 3. Draw
  const svg = svgEl("svg", { width: wPx, height: hPx, viewBox: `0 0 ${wPx} ${hPx}`, xmlns: "http://www.w3.org/2000/svg" });
  if (!transparent) svg.appendChild(svgEl("rect", { width: wPx, height: hPx, fill: "#fff" }));

  if (figureTitle) {
    // In text mode anchor the title above the main column (centerX in
    // data coords) instead of the canvas midpoint, which sits to the
    // right because of the italic side text region.
    const titleX = exclusionMode === "text" ? tx(centerX) : wPx / 2;
    const t = svgEl("text", { x: titleX, y: 30, "text-anchor": "middle", "font-weight": "bold", "font-size": 24, "font-family": "sans-serif" });
    t.textContent = figureTitle;
    svg.appendChild(t);
  }

  nodes.forEach((n, i) => {
    const yc = yCenters[i];

    // Main Box
    const boxG = svgEl("g");
    boxG.appendChild(svgEl("rect", {
      x: tx(centerX - layout.main_box_width/2), y: ty(yc - n.mainH/2),
      width: layout.main_box_width * S, height: n.mainH * S,
      rx: geom.corner_radius * S, ry: geom.corner_radius * S,
      fill: n.color, stroke: "#000", "stroke-width": lines.box_linewidth
    }));
    svg.appendChild(boxG);

    // Text Helper
    const text = (lines, x, startY, sz, weight="normal", style="normal") => {
      const g = svgEl("g", { "font-family": "Arial, sans-serif", "text-anchor": "middle", fill: "#000" });
      lines.forEach((l, idx) => {
        const t = svgEl("text", {
          x: tx(x), y: ty(startY) + idx * sz * 1.2,
          "font-size": sz, "font-weight": weight, "font-style": style, "dominant-baseline": "hanging"
        });
        t.textContent = l;
        g.appendChild(t);
      });
      svg.appendChild(g);
    };

    const tSz = txt.fontsize_title * 1.33;
    const bSz = txt.fontsize_main * 1.33;

    const textTop = yc - n.mainH/2 + geom.text_top_padding;
    text(n.tLines, centerX, textTop, tSz, n.headingWeight);
    text(n.bLines, centerX, textTop + (n.tLines.length * tSz * 1.2 / S) + geom.title_body_gap, bSz);

    // Arrows & Exclusions
    if (i > 0) {
      const prevY = yCenters[i-1] + nodes[i-1].mainH/2;
      const currY = yc - n.mainH/2;
      drawArrow(svg, tx(centerX), ty(prevY), tx(centerX), ty(currY), lines.connector_linewidth, lines.arrow_mutation_scale/2);

      if (n.exclN > 0) {
        const midY = (prevY + currY) / 2;
        const eSz = txt.fontsize_exclusion * 1.33;
        const eTextH = n.eLines.length * eSz * 1.2 / S;

        // Left-aligned italic exclusion lines starting at xPx (pixels). A
        // reason's wrapped lines (REASON_INDENT prefix) are shifted by the
        // measured width of the bullet instead of by spaces.
        const bulletW = n.hasReasons ? italicTextWidth(REASON_BULLET, eSz) : 0;
        const leftAlignedText = (xPx) => {
          const g = svgEl("g", { "font-family": "Arial, sans-serif", "text-anchor": "start", fill: "#000" });
          n.eLines.forEach((l, idx) => {
            const indented = n.hasReasons && l.startsWith(REASON_INDENT);
            const t = svgEl("text", {
              x: indented ? xPx + bulletW : xPx,
              y: ty(midY - eTextH/2) + idx * eSz * 1.2,
              "font-size": eSz, "font-weight": "normal", "font-style": "italic",
              "dominant-baseline": "hanging"
            });
            t.textContent = indented ? l.slice(REASON_INDENT.length) : l;
            g.appendChild(t);
          });
          svg.appendChild(g);
        };

        if (exclusionMode === "text") {
          // Plain italic side text, no box / no junction / no horizontal arrow.
          // Anchored just to the right of the vertical arrow (ha=left, which
          // runs along centerX).
          leftAlignedText(tx(centerX + geom.clearance));
        } else {
          const eLeft = exclX - layout.exclusion_box_width/2;

          // Excl Box
          svg.appendChild(svgEl("rect", {
            x: tx(eLeft), y: ty(midY - n.exclH/2),
            width: layout.exclusion_box_width * S, height: n.exclH * S,
            rx: geom.corner_radius * S, ry: geom.corner_radius * S,
            fill: n.exclColor, stroke: "#000", "stroke-width": lines.box_linewidth
          }));

          // Junction & Arrow
          svg.appendChild(svgEl("circle", { cx: tx(centerX), cy: ty(midY), r: 4, fill: "#000" }));
          drawArrow(svg, tx(centerX), ty(midY), tx(eLeft), ty(midY), lines.connector_linewidth, lines.arrow_mutation_scale/2);

          // Excl Text. A reason list reads as a list only when its lines
          // share a left edge: centre the block in the box but left-align
          // its lines (Matplotlib's multialignment="left").
          if (n.hasReasons) {
            const blockW = Math.max(...n.eLines.map(l => l.startsWith(REASON_INDENT)
              ? bulletW + italicTextWidth(l.slice(REASON_INDENT.length), eSz)
              : italicTextWidth(l, eSz)));
            leftAlignedText(tx(exclX) - blockW / 2);
          } else {
            text(n.eLines, exclX, midY - eTextH/2, eSz, "normal", "italic");
          }
        }
      }
    }
  });

  return svg;
}