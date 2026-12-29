/**
 * Reader for the bundle files of the Python package: `<name>.bundle.json`,
 * written by export() and plot_and_export() (src/pycohortflow/export.py).
 *
 * A bundle carries everything the Interactive Generator needs in one file:
 *
 *   {
 *     "format": "pycohortflow-bundle",
 *     "format_version": 1,
 *     "_meta": {"figure_title": "My Study", "transparent": false, ...},
 *     "data": [...],
 *     "style": {"base": "colorful", "toml": "[figure]\n..."}
 *   }
 *
 * `data` is passed on unread: the generator's own parser and validation
 * see it as if the user had pasted a .cohort.json file.
 */
const FORMAT = "pycohortflow-bundle";
const FORMAT_VERSION = 1;

/**
 * Turn the text of a bundle file into the values of the generator's inputs.
 *
 * @param {string} text - contents of the file.
 * @param {string[]} styles - names of the built-in styles the page offers.
 * @returns {{data: string, style: string, title: string,
 *            transparent: boolean, toml: string}}
 * @throws {Error} with a message for the user if this is not a usable bundle.
 */
export function readBundle(text, styles) {
  let bundle;
  try { bundle = JSON.parse(text); }
  catch (e) { throw new Error("the file is not valid JSON (" + e.message + ")."); }

  if (bundle?.format !== FORMAT) {
    throw new Error(
      "the file is not a pycohortflow bundle. Choose a .bundle.json file " +
      "written by export() or plot_and_export()."
    );
  }
  if (bundle.format_version !== FORMAT_VERSION) {
    throw new Error(
      `the bundle has format version ${JSON.stringify(bundle.format_version)}, ` +
      `but this page reads version ${FORMAT_VERSION}.`
    );
  }
  if (!("data" in bundle)) throw new Error('the bundle has no "data".');

  const { base, toml } = bundle.style ?? {};
  if (!styles.includes(base)) {
    throw new Error(
      `the bundle has no known built-in style in "style.base" (${styles.join(", ")}).`
    );
  }
  if (typeof toml !== "string") {
    throw new Error('the bundle has no TOML text in "style.toml".');
  }

  const meta = bundle._meta;
  return {
    data: JSON.stringify({ _meta: meta, data: bundle.data }, null, 2),
    style: base,
    title: String(meta?.figure_title ?? ""),
    transparent: meta?.transparent === true,
    toml,
  };
}
