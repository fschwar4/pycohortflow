"""List candidate texts for the data set by a fixed rule. The rule is explained in ``design.md``.

    python3 scripts/select_texts.py cohort 40     # look at the first 40 papers of the drawn order

1. Pool: every hit of a fixed Europe PMC query (CC BY, open access, date window), minus the papers
   that were already used for tuning, or could have been.
2. Order: ascending SHA-256 of "<salt>:<PMC ID>". The salt was drawn once at random and is stored
   with the test set. Nobody picks a paper, and nobody without the salt can work out which papers
   were drawn.
3. Filter: at least one paragraph passes ``qualifies``.

The papers that pass are then read in this order; reasons for rejection are recorded in
``data/test/selection.json``.
"""

import argparse
import re
import secrets
import sys
import urllib.parse

import flowset as fs

WINDOW = ("2026-11-15", "2026-12-29")
_COMMON = (
    ' AND LICENSE:"CC BY" AND OPEN_ACCESS:Y AND HAS_FT:Y AND FIRST_PDATE:[{} TO {}]'
    ' NOT TITLE:"review" NOT TITLE:"protocol" NOT TITLE:"meta-analysis"'
).format(*WINDOW)
QUERY = {
    "cohort": '(TITLE:"retrospective" OR TITLE:"cohort")'
    ' AND (METHODS:"were excluded" OR RESULTS:"were excluded")' + _COMMON,
    "trial": '(TITLE:"randomized" OR TITLE:"randomised")'
    ' AND ("assessed for eligibility" OR "screened for eligibility")'
    ' AND "lost to follow-up"' + _COMMON,
}
# Read by those who tune the harness, or lying ready for them.
USED = """
PMC13843696 PMC13860557 PMC13824137 PMC13845740 PMC13763803 PMC13898188 PMC13845564 PMC13789222
PMC13788940 PMC13769161 PMC13805786 PMC13801785
PMC13711533 PMC13747256 PMC13755287 PMC13764374 PMC13778155 PMC13809367 PMC13817142 PMC13819434
PMC13825001 PMC13848547 PMC13852844 PMC13857762 PMC13870137 PMC13873935 PMC13894237 PMC13895480
""".split()

LEFT = re.compile(r"exclu|not eligible|ineligible", re.I)
PEOPLE = re.compile(
    r"patient|participant|women|children|individual|subject|admission|case|adult|infant", re.I
)
ALLOCATED = re.compile(r"randomi[sz]|allocat", re.I)


def pool(kind, max_pages=10):
    """Return all hits of the query, page by page."""
    path = fs.LOCAL / f"pool_{kind}.json"
    if path.exists():
        return fs.read_json(path)
    hits, cursor = [], "*"
    for _ in range(max_pages):
        query = {
            "query": QUERY[kind],
            "format": "json",
            "resultType": "core",
            "pageSize": 200,
            "cursorMark": cursor,
        }
        url = f"{fs.EUROPEPMC}search?{urllib.parse.urlencode(query)}"
        page = fs.json.loads(fs.http_get(url, timeout=40))
        for x in page["resultList"]["result"]:
            if x.get("pmcid"):
                hits.append(
                    {
                        "pmcid": x["pmcid"],
                        "date": x.get("firstPublicationDate"),
                        "licence": x.get("license"),
                        "title": x.get("title"),
                    }
                )
        if not page["resultList"]["result"] or page.get("nextCursorMark") in (None, cursor):
            break
        cursor = page["nextCursorMark"]
    fs.write_json(path, hits)
    return hits


def salt(new=False):
    """Return the salt. A new one is drawn only on request, because it changes the whole order."""
    path = fs.DATA / "test" / "salt.json"
    if not path.exists():
        if not new:
            sys.exit("data/test/salt.json is missing. Restore it, or draw anew with --new-salt.")
        fs.write_json(path, {"salt": secrets.token_hex(16)})
    return fs.read_json(path)["salt"]


def qualifies(kind, text):
    """Tell whether a paragraph passes the automatic filter."""
    return bool(
        60 <= len(text.split()) <= 330
        and len(fs.NUMBER.findall(text)) >= 5
        and LEFT.search(text)
        and PEOPLE.search(text)
        and (kind != "trial" or ALLOCATED.search(text))
    )


def main():
    """Print the candidates among the first papers of the drawn order."""
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=sorted(QUERY))
    parser.add_argument("papers", type=int)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--new-salt", action="store_true")
    args = parser.parse_args()

    key = salt(args.new_salt)
    papers = [x for x in pool(args.kind) if x["pmcid"] not in USED]
    papers.sort(key=lambda x: fs.sha256(f"{key}:{x['pmcid']}"))
    papers = papers[: args.papers]
    missing = fs.ensure([x["pmcid"] for x in papers])
    print(f"pool {len(pool(args.kind))}, looked at {len(papers)}, not loaded {missing}")
    for rank, x in enumerate(papers):
        if rank < args.start or x["pmcid"] in missing:
            continue
        found = [
            p for p in fs.paragraphs(fs.load_xml(x["pmcid"])) if qualifies(args.kind, p["text"])
        ]
        if found:
            print(f"\n## rank {rank} {x['pmcid']} {x['date']} {x['licence']} | {x['title']}")
        for p in found:
            print(f"[p{p['index']} | {p['section'][:90]}] {p['text']}")


if __name__ == "__main__":
    main()
