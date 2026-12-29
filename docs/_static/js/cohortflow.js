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

/** Rounds halves to the even neighbour, like Python's round(). */
function roundHalfEven(x) {
  const r = Math.round(x);
  return x % 1 === 0.5 && r % 2 !== 0 ? r - 1 : r;
}

function rgbToHex([r, g, b]) {
  return "#" + [r, g, b].map(x => roundHalfEven(x).toString(16).padStart(2, "0")).join("");
}

// Matplotlib colour names that are not CSS colours: the one-letter names
// and the "tab:" palette, which is also Matplotlib's default colour cycle
// ("C0", "C1", ...). "xkcd:" names are not included; export() in Python
// writes every colour as hex.
const MATPLOTLIB_BASE = {
  b: "#0000ff", g: "#008000", r: "#ff0000", c: "#00bfbf",
  m: "#bf00bf", y: "#bfbf00", k: "#000000", w: "#ffffff",
};
const MATPLOTLIB_TAB = {
  "tab:blue": "#1f77b4", "tab:orange": "#ff7f0e", "tab:green": "#2ca02c",
  "tab:red": "#d62728", "tab:purple": "#9467bd", "tab:brown": "#8c564b",
  "tab:pink": "#e377c2", "tab:gray": "#7f7f7f", "tab:olive": "#bcbd22",
  "tab:cyan": "#17becf",
};

function matplotlibColor(value) {
  const cycle = /^C(\d+)$/.exec(value);
  if (cycle) return Object.values(MATPLOTLIB_TAB)[Number(cycle[1]) % 10];
  const name = String(value).toLowerCase().replace("tab:grey", "tab:gray");
  return MATPLOTLIB_BASE[value] || MATPLOTLIB_TAB[name] || value;
}

export function resolveColor(value, fallback) {
  return colorToHex(matplotlibColor(value || fallback));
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

/** Rounds to nine decimals, which removes binary floating-point noise. */
const round9 = (x) => Number(x.toFixed(9));

/** nPrev - nCurr without floating-point noise (_excluded in cfd.py). */
export function excluded(nPrev, nCurr) {
  return round9(nPrev - nCurr);
}

/**
 * Validates node i's optional `exclusion_reasons` and returns them as
 * [{label, n}] (labels trimmed); [] when absent, null or empty. Throws an
 * Error when the list is malformed or the counts do not add up to the
 * exclusion (nPrev - N); no unspecified remainder is allowed. Decimal
 * counts may differ by floating-point noise.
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

  const total = round9(pairs.reduce((sum, r) => sum + r.n, 0));
  const nCurr = node.N;
  const nExcluded = excluded(nPrev, nCurr);
  // Below 0.5, so that whole numbers which differ are never taken as equal.
  const tolerance = Math.min(1e-9 * Math.max(1, nPrev), 0.5);
  if (total < nExcluded - tolerance) {
    const missing = excluded(nExcluded, total);
    throw new Error(
      `Node ${i}: the exclusion reasons add up to ${total}, but ${nExcluded} ` +
      `participants were excluded (N went from ${nPrev} to ${nCurr}). ` +
      `Every excluded participant needs a reason: for the ${missing} without one, ` +
      `add a reason such as {"label": "Reason not recorded", "n": ${missing}}.`
    );
  }
  if (total > nExcluded + tolerance) {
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

// Matplotlib's named font sizes in points, for its default font.size of 10.
const NAMED_FONT_SIZES = {
  "xx-small": 5.79, "x-small": 6.94, "small": 8.33, "medium": 10,
  "large": 12, "x-large": 14.4, "xx-large": 17.28, "larger": 12, "smaller": 8.33,
};

/**
 * Font size in CSS pixels for a size from the TOML style: a number of
 * points or one of Matplotlib's names ("large"). Anything else gives the
 * fallback, so that no NaN reaches the layout.
 */
export function fontPx(size, fallback) {
  const points = NAMED_FONT_SIZES[size] ?? Number(size);
  return (points > 0 && Number.isFinite(points) ? points : fallback) * 1.33;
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
    const exclN = excluded(nPrev, d.N);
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

  // Title band above the diagram: title_pad (Matplotlib points) in layout
  // units (≈ inches), plus the extra height of a title larger than 16 pt,
  // so that a large title is neither cut off nor drawn over the first box.
  const titlePx = fontPx(cfg.figure.title_fontsize, 16);
  const titleH = figureTitle
    ? (cfg.figure.title_pad ?? 20) / 72 + Math.max(0, titlePx - 16 * 1.33) / S
    : 0;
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
    const t = svgEl("text", {
      x: titleX, y: titlePx + 6, "text-anchor": "middle",
      "font-weight": cfg.figure.title_fontweight ?? "bold", "font-size": titlePx,
      "font-family": "sans-serif"
    });
    t.textContent = figureTitle;
    svg.appendChild(t);
  }

  // Box outlines lie pad_factor outside the layout rectangle on every
  // side (Matplotlib's FancyBboxPatch pad); arrows end at the outline.
  const pad = geom.pad_factor;
  const boxRect = (left, top, w, h, fill) => svgEl("rect", {
    x: tx(left - pad), y: ty(top - pad),
    width: (w + 2 * pad) * S, height: (h + 2 * pad) * S,
    rx: geom.corner_radius * S, ry: geom.corner_radius * S,
    fill, stroke: "#000", "stroke-width": lines.box_linewidth
  });

  nodes.forEach((n, i) => {
    const yc = yCenters[i];

    // Main Box
    const boxG = svgEl("g");
    boxG.appendChild(boxRect(centerX - layout.main_box_width/2, yc - n.mainH/2,
      layout.main_box_width, n.mainH, n.color));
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

    const tSz = fontPx(txt.fontsize_title, 12);
    const bSz = fontPx(txt.fontsize_main, 10);

    const textTop = yc - n.mainH/2 + geom.text_top_padding;
    text(n.tLines, centerX, textTop, tSz, n.headingWeight);
    text(n.bLines, centerX, textTop + (n.tLines.length * tSz * 1.2 / S) + geom.title_body_gap, bSz);

    // Arrows & Exclusions
    if (i > 0) {
      const prevY = yCenters[i-1] + nodes[i-1].mainH/2;
      const currY = yc - n.mainH/2;
      drawArrow(svg, tx(centerX), ty(prevY + pad), tx(centerX), ty(currY - pad), lines.connector_linewidth, lines.arrow_mutation_scale/2);

      if (n.exclN > 0) {
        const midY = (prevY + currY) / 2;
        const eSz = fontPx(txt.fontsize_exclusion, 9);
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
          // Plain italic side text, no box / no horizontal arrow.
          // Anchored just to the right of the vertical arrow (ha=left, which
          // runs along centerX).
          leftAlignedText(tx(centerX + geom.clearance));
        } else {
          const eLeft = exclX - layout.exclusion_box_width/2;

          // Excl Box
          svg.appendChild(boxRect(eLeft, midY - n.exclH/2,
            layout.exclusion_box_width, n.exclH, n.exclColor));

          // Arrow
          drawArrow(svg, tx(centerX), ty(midY), tx(eLeft - pad), ty(midY), lines.connector_linewidth, lines.arrow_mutation_scale/2);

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