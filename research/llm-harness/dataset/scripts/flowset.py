"""Shared helpers: load papers, cut them into paragraphs, normalise and hash the text.

Standard library only. All data lie in ``data/`` at the top of the repository, which Git ignores.
Article text is kept in ``data/local/`` and never in the case files.
"""

import hashlib
import json
import re
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATA = Path(__file__).resolve().parents[4] / "data"
LOCAL = DATA / "local"
XML_DIR = LOCAL / "xml"
EUROPEPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
NCBI = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&rettype=xml&id="
AGENT = "flow-dataset-script/0.1 (research; automated client)"
NORM_VERSION = 2  # 2: list items are separated, marks of footnotes left out

# Elements whose text is not part of the running text of a paragraph.
SKIP = {
    "table-wrap",
    "table-wrap-group",
    "fig",
    "fig-group",
    "disp-formula",
    "disp-formula-group",
    "supplementary-material",
    "media",
    "graphic",
    "tex-math",
}
BLOCK = {"p", "list", "list-item", "def-item", "disp-quote", "break", "title"}
REFERENCES = {"bibr", "fn", "table-fn"}


def http_get(url, timeout=25):
    """Return the body of ``url`` as bytes."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def complete(data):
    """Tell whether the XML is whole; an interrupted download leaves a cut-off file."""
    try:
        ET.fromstring(data)
    except ET.ParseError:
        return False
    return True


def fetch_ncbi(pmcids):
    """Load several papers with one request to NCBI and store them; return the IDs received."""
    data = http_get(NCBI + ",".join(p[3:] for p in pmcids), timeout=40)
    got = []
    for article in ET.fromstring(data).iter("article"):
        ids = {re.sub(r"\D", "", n.text or "") for n in article.iter("article-id")}
        match = [p for p in pmcids if p[3:] in ids]
        if match and article.find(".//body") is not None:
            XML_DIR.mkdir(parents=True, exist_ok=True)
            (XML_DIR / f"{match[0]}.xml").write_bytes(ET.tostring(article, encoding="utf-8"))
            got.append(match[0])
    return got


def fetch_europepmc(pmcid):
    """Load one paper from Europe PMC and store it; return its ID, or None if that failed."""
    try:
        data = http_get(f"{EUROPEPMC}{pmcid}/fullTextXML")
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if not complete(data):
        return None
    XML_DIR.mkdir(parents=True, exist_ok=True)
    (XML_DIR / f"{pmcid}.xml").write_bytes(data)
    return pmcid


def ensure(pmcids, seconds=60, batch=10):
    """Load the papers not yet in ``data/local/xml``; return the IDs that are still missing.

    NCBI first, in batches (one request at a time); what it does not return comes from Europe PMC
    with at most three requests at a time. Both sources give the same paragraphs.
    """
    end = time.monotonic() + seconds
    for pmcid in pmcids:
        if not re.fullmatch(r"PMC\d+", pmcid):
            raise ValueError(f"not a PMC ID: {pmcid!r}")

    def open_ids():
        paths = {p: XML_DIR / f"{p}.xml" for p in dict.fromkeys(pmcids)}
        return [p for p, f in paths.items() if not (f.exists() and complete(f.read_bytes()))]

    todo = open_ids()
    for start in range(0, len(todo), batch):
        if time.monotonic() > end:
            return open_ids()
        try:
            fetch_ncbi(todo[start : start + batch])
        except (urllib.error.URLError, TimeoutError, OSError, ET.ParseError):
            pass
        time.sleep(0.5)
    todo = open_ids()
    if todo and time.monotonic() < end:
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda p: fetch_europepmc(p) if time.monotonic() < end else None, todo))
    return open_ids()


def load_xml(pmcid):
    """Return the stored full-text XML of a paper."""
    return (XML_DIR / f"{pmcid}.xml").read_bytes()


def _text(element):
    """Return the running text of an element, without tables, figures and reference marks."""
    parts = [element.text or ""]
    for child in element:
        tag = child.tag if isinstance(child.tag, str) else ""
        reference = tag == "xref" and child.get("ref-type") in REFERENCES
        if tag and tag not in SKIP and not reference:
            gap = " " if tag in BLOCK else ""  # list items must not run into each other
            parts += [gap, _text(child), gap]
        parts.append(child.tail or "")
    return "".join(parts)


def normalise(text):
    """Return the text in Unicode NFC with every run of white space as one plain space."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def sha256(text):
    """Return the SHA-256 hash of a text (UTF-8) as a hex string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def paragraphs(xml_bytes):
    """Return the paragraphs of the body as dicts with ``index``, ``section`` and ``text``.

    The index counts every ``<p>`` of ``<body>`` in document order, except those inside tables,
    figures and the like, those inside another ``<p>`` (they belong to the outer one) and those
    without text (they only hold a figure or a table; Europe PMC and NCBI differ there).
    """
    body = ET.fromstring(xml_bytes).find(".//body")
    out = []

    def walk(element, titles):
        for child in element:
            tag = child.tag if isinstance(child.tag, str) else ""
            if not tag or tag in SKIP:
                continue
            if tag == "p":
                text = normalise(_text(child))
                if text:
                    section = " > ".join(titles)
                    out.append({"index": len(out), "section": section, "text": text})
            elif tag == "sec":
                title = child.find("title")
                name = normalise(_text(title)) if title is not None else ""
                walk(child, [*titles, name] if name else titles)
            else:
                walk(child, titles)

    if body is not None:
        walk(body, [])
    return out


def article_meta(xml_bytes):
    """Return title, first author, journal and DOI for the source line."""
    front = ET.fromstring(xml_bytes).find(".//front")
    meta = {"title": "", "first_author": "", "journal": "", "doi": ""}
    if front is None:
        return meta
    title = front.find(".//article-title")
    surname = front.find(".//contrib[@contrib-type='author']//surname")
    journal = front.find(".//journal-title")
    meta["title"] = normalise(_text(title)) if title is not None else ""
    meta["first_author"] = normalise(_text(surname)) if surname is not None else ""
    meta["journal"] = normalise(_text(journal)) if journal is not None else ""
    for node in front.iter("article-id"):
        if node.get("pub-id-type") == "doi":
            meta["doi"] = (node.text or "").strip()
    return meta


def read_json(path):
    """Read a JSON file."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    """Write a JSON file with a stable layout."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def case_texts(case):
    """Return ``(paragraphs, problem)`` of a case; *problem* is None if every hash matches."""
    if "text" in case["source"]:
        return list(case["source"]["text"]), None
    source = case["source"]
    if source.get("norm") != NORM_VERSION:
        return [], f"hash made with normalisation {source.get('norm')}, now {NORM_VERSION}"
    path = XML_DIR / f"{source['pmcid']}.xml"
    if not path.exists():
        return [], f"{source['pmcid']} is not in data/local/xml, run scripts/fetch_texts.py"
    found = paragraphs(path.read_bytes())
    by_hash = {sha256(p["text"]): p for p in found}
    texts = []
    for want in source["paragraphs"]:
        hit = by_hash.get(want["sha256"])
        if hit is None:
            return [], f"{source['pmcid']} paragraph {want['index']}: the text has changed"
        if hit["section"] != want["section"] or len(hit["text"].split()) != want["words"]:
            return [], f"{source['pmcid']} paragraph {want['index']}: section or word count differs"
        texts.append(hit["text"])
    return texts, None


def write_case(path, case):
    """Write a case with one box per line, so that changes are easy to review."""
    lines = []
    for key, item in case.items():
        if key == "boxes":
            rows = ",\n".join("  " + json.dumps(b, ensure_ascii=False) for b in item)
            lines.append(f' "boxes": [\n{rows}\n ]')
        else:
            lines.append(f" {json.dumps(key)}: {json.dumps(item, ensure_ascii=False)}")
    Path(path).write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")


def case_files(*sets):
    """Return the case files of the given sets (default: all) in order."""
    if not DATA.is_dir():
        raise SystemExit(f"{DATA} is missing. The data are not in the repository, see design.md.")
    return [
        p for s in (sets or ("dev", "test")) for p in sorted((DATA / s).glob("[a-z][0-9]*.json"))
    ]


# Counts: whole numbers, with comma or space as thousands separator; no decimals or percentages.
NUMBER = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:[, ]\d{3})+|\d+)(?![\d%]|[.,]\d| ?%)")
