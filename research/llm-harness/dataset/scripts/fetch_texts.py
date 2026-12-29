"""Fetch the texts of all cases again and check them against the stored hashes.

    python3 scripts/fetch_texts.py            # all sets that are present
    python3 scripts/fetch_texts.py dev        # one set

Papers go to ``data/local/xml/``, the text of each case to ``data/local/texts/<case>.txt``. Both are
untracked. If a paragraph moved inside the paper, it is found by its hash. The exit code is 1 if a
text is missing or changed.
"""

import argparse
import sys

import flowset as fs


def main():
    """Fetch, check and write the texts."""
    parser = argparse.ArgumentParser()
    parser.add_argument("sets", nargs="*", default=["dev", "test", "dev/numbers", "test/numbers"])
    parser.add_argument("--seconds", type=int, default=50, help="time limit for the downloads")
    args = parser.parse_args()

    cases = [fs.read_json(p) for p in fs.case_files(*args.sets)]
    papers = [c["source"]["pmcid"] for c in cases if "pmcid" in c["source"]]
    missing = fs.ensure(papers, seconds=args.seconds)
    if missing:
        print("not loaded (run the script again):", " ".join(missing))
    bad = 0
    for case in cases:
        texts, problem = fs.case_texts(case)
        bad += bool(problem)
        # The notation sets get folders of their own, because the harness runs whole folders.
        name = "texts" if "/" not in case["set"] else f"texts_{case['set'].replace('/', '_')}"
        folder = fs.LOCAL / name
        folder.mkdir(parents=True, exist_ok=True)
        if problem or "notation" not in case:
            print(f"{case['id']}  {problem or 'text matches'}")
        if not problem:
            (folder / f"{case['id']}.txt").write_text("\n\n".join(texts) + "\n", encoding="utf-8")
    print(f"{len(cases) - bad} of {len(cases)} texts match")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
