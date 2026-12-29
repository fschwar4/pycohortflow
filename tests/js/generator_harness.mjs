/**
 * Headless harness for the Interactive Generator (docs/_static/js/).
 *
 * Used by tests/test_js_parity.py and tests/test_bundle.py.  Reads a JSON object from stdin,
 *
 *     {"cssColors": {"name": "#rrggbb", ...}, "requests": [...]}
 *
 * runs every request through the generator's own ES modules and prints a
 * JSON list with one result per request.  Request kinds:
 *
 *     {"op": "render", "data": [...], "options": {...}}  -> plotCfd()
 *     {"op": "loadStyle", "options": {...}}              -> loadStyleConfig()
 *     {"op": "parseToml", "text": "..."}                 -> parseTOML()
 *     {"op": "gradientPalette", "start", "end", "n"}     -> gradientPalette()
 *     {"op": "wrapLines", "text", "width"}               -> wrapLines()
 *     {"op": "readBundle", "text", "styles"}             -> readBundle(),
 *                                      or {"error": message} if it throws
 *
 * Needs Node.js 18 or newer and no npm packages.
 *
 * The generator is browser code.  It builds SVG with
 * document.createElementNS, normalises colours through a <canvas> 2D
 * context and fetches the style TOML files.  This file supplies the
 * smallest stand-ins for those three browser APIs:
 *
 *   - an element that records tag, attributes, children and text;
 *   - a canvas whose fillStyle accepts hex colours and CSS named colours
 *     (the table comes from the caller) and, like a browser, keeps the
 *     previous value for anything that is not a CSS colour.  CSS functional
 *     notations (rgb(), hsl(), ...) are valid in a browser but not
 *     emulated here: they raise an error instead of passing silently;
 *   - fetch(), which reads the requested path from disk.
 */

import { copyFileSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const STATIC_DIR = path.resolve(HERE, "..", "..", "docs", "_static");
const JS_DIR = path.join(STATIC_DIR, "js");

// The generator's files are ES modules named *.js with no package.json
// beside them.  Copy them, unchanged, next to one that declares
// "type": "module", so every Node.js version loads them as ES modules.
const MODULE_DIR = mkdtempSync(path.join(os.tmpdir(), "pycohortflow-generator-"));
for (const name of readdirSync(JS_DIR)) {
  if (name.endsWith(".js")) copyFileSync(path.join(JS_DIR, name), path.join(MODULE_DIR, name));
}
writeFileSync(path.join(MODULE_DIR, "package.json"), '{"type": "module"}\n');
process.on("exit", () => rmSync(MODULE_DIR, { recursive: true, force: true }));

const input = JSON.parse(readFileSync(0, "utf8"));
const CSS_COLORS = Object.fromEntries(
  Object.entries(input.cssColors || {}).map(([k, v]) => [k.toLowerCase(), v.toLowerCase()])
);

// --- Console: collect warnings and errors so the caller can assert on them.
const consoleLog = [];
console.warn = (...args) => consoleLog.push(["warn", args.map(String).join(" ")]);
console.error = (...args) => consoleLog.push(["error", args.map(String).join(" ")]);

// --- Minimal DOM -----------------------------------------------------------
class FakeElement {
  constructor(tag) {
    this.tag = tag;
    this.attrs = {};
    this.children = [];
    this.textContent = "";
  }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; }
  appendChild(child) { this.children.push(child); return child; }
  toJSON() {
    return { tag: this.tag, attrs: this.attrs, text: this.textContent, children: this.children };
  }
}

function hexToCanvasValue(hex) {
  let h = hex.slice(1).toLowerCase();
  if (h.length === 3 || h.length === 4) h = [...h].map(c => c + c).join("");
  const rgb = "#" + h.slice(0, 6);
  if (h.length === 6 || h.slice(6) === "ff") return rgb;
  const [r, g, b, a] = [0, 2, 4, 6].map(i => parseInt(h.slice(i, i + 2), 16));
  return `rgba(${r}, ${g}, ${b}, ${Math.round((a / 255) * 1000) / 1000})`;
}

/** Return the browser's canvas serialisation of `value`, or null if invalid. */
function canvasColor(value) {
  const v = String(value).trim();
  if (/^#([0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$/i.test(v)) return hexToCanvasValue(v);
  if (v.toLowerCase() in CSS_COLORS) return CSS_COLORS[v.toLowerCase()];
  if (v.toLowerCase() === "transparent") return "rgba(0, 0, 0, 0)";
  if (v.includes("(")) {
    throw new Error(`harness: CSS colour function not emulated: ${v}`);
  }
  return null;  // not a CSS colour: a browser ignores the assignment
}

class FakeContext2D {
  constructor() { this._fill = "#000000"; }
  get fillStyle() { return this._fill; }
  set fillStyle(value) {
    const parsed = canvasColor(value);
    if (parsed !== null) this._fill = parsed;
  }
}

globalThis.document = {
  createElementNS: (_ns, tag) => new FakeElement(tag),
  createElement: (tag) => {
    const el = new FakeElement(tag);
    if (tag === "canvas") el.getContext = () => new FakeContext2D();
    return el;
  },
};

// --- fetch(): read style files from disk --------------------------------
globalThis.fetch = async (url) => {
  const file = path.isAbsolute(url) ? url : path.join(STATIC_DIR, url);
  try {
    const text = readFileSync(file, "utf8");
    return { ok: true, status: 200, text: async () => text };
  } catch {
    return { ok: false, status: 404, text: async () => "" };
  }
};

// --- Run requests -------------------------------------------------------
const load = (name) => import(pathToFileURL(path.join(MODULE_DIR, name)).href);
const cohortflow = await load("cohortflow.js");
const config = await load("config.js");
const toml = await load("toml-parser.js");
const bundle = await load("bundle.js");

const results = [];
for (const req of input.requests) {
  consoleLog.length = 0;
  let value;
  switch (req.op) {
    case "render": {
      // Same call as docs/generator.rst, with basePath pointing at the
      // repository's docs/_static/ folder.
      const options = { basePath: STATIC_DIR, ...req.options };
      value = await cohortflow.plotCfd(req.data, options);
      break;
    }
    case "loadStyle":
      value = await config.loadStyleConfig({ basePath: STATIC_DIR, ...req.options });
      break;
    case "parseToml":
      value = toml.parseTOML(req.text);
      break;
    case "gradientPalette":
      value = cohortflow.gradientPalette(req.start, req.end, req.n);
      break;
    case "wrapLines":
      value = cohortflow.wrapLines(req.text, req.width);
      break;
    case "readBundle":
      try { value = bundle.readBundle(req.text, req.styles); }
      catch (e) { value = { error: e.message }; }
      break;
    default:
      throw new Error(`harness: unknown op ${req.op}`);
  }
  results.push({ value, console: [...consoleLog] });
}

process.stdout.write(JSON.stringify(results));
