"""Check every annotation for format, evidence and arithmetic.

    python3 scripts/validate.py              # all sets that are present (run fetch_texts.py first)
    python3 scripts/validate.py dev          # one set
    python3 scripts/validate.py --freeze     # also write manifest.json with the hash of every case

The exit code is 1 if anything is wrong. The last column names the flags of a case, because every
flag switches off a sum. A wrong reading of the text or a wrong kind of box is not found here. The
rules are explained in ``design.md`` ("Annotation guide").
"""

import argparse
import json
import re
import sys
from collections import Counter

import flowset as fs

ALL_SETS = ["dev", "test", "dev/numbers", "test/numbers"]
TYPES = {"cohort", "trial", "synthetic"}
CASE_KEYS = {"format", "id", "set", "type", "status", "unit", "source", "boxes"}
CASE_OPTIONAL = {"traits", "findings", "notes", "notation", "other_numbers", "review"}
MAX_EVIDENCE = 80
BOX_KEYS = {"id", "parent", "kind", "label", "value", "in_text", "core"}
BOX_OPTIONAL = {"evidence", "unit", "alt", "flag", "note", "misread"}
PARENT_KIND = {"step": {"step"}, "exclusion": {"step"}, "reason": {"exclusion", "reason"}}
# aside: counted beside the main line, not part of the balance of its parent.
# overlap: reasons may be counted more than once. partial: the text names only some of the reasons.
# unit_change: the unit differs from the parent, so the two cannot be subtracted.
FLAGS = {
    "aside": {"step", "exclusion"},
    "overlap": {"exclusion"},
    "partial": {"exclusion"},
    "unit_change": {"step"},
}
ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen"
    " sixteen seventeen eighteen nineteen"
).split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_DASH = "[\\s\u2010-\u2015\u2212-]+"
_SMALL = (
    f"(?:(?:{'|'.join(TENS)})(?:{_DASH}(?:{'|'.join(ONES[1:10])})\\b)?"
    f"|(?:{'|'.join(sorted(ONES, key=len, reverse=True))}))\\b"
)
_HUNDRED = rf"(?:(?:{_SMALL}\s+)?hundred\b(?:\s+(?:and\s+)?{_SMALL})?|{_SMALL})"
_THOUSAND = rf"(?:(?:{_HUNDRED}\s+)?thousand\b(?:\s+(?:and\s+)?{_HUNDRED})?|{_HUNDRED})"
WORDS = re.compile(
    rf"\b(?:(?:{_HUNDRED}\s+)?million\b(?:\s+(?:and\s+)?{_THOUSAND})?|{_THOUSAND})", re.I
)
GROUPED = re.compile(r"(?<![\d.,])\d{1,3}(?:(?:[.,'\u2019]\s?|\s)\d{3})+(?![\d%]|[.,]\d)")


def words_value(text):
    """Return the value of a whole number written in English words, or None."""
    total = current = 0
    for word in re.split(_DASH, text.lower()):
        if word in ONES:
            current += ONES.index(word)
        elif word in TENS:
            current += 10 * (TENS.index(word) + 2)
        elif word == "hundred":
            current = max(current, 1) * 100
        elif word in ("thousand", "million"):
            total, current = total + max(current, 1) * {"thousand": 1000, "million": 10**6}[word], 0
        elif word != "and":
            return None
    return total + current


def check_notation(case, texts):
    """Read every number of the notation set back from its passage, without using the generator."""
    taken = []

    def passages(item):
        for p, start, end in item["evidence"]:
            if any(p == q and start < b and a < end for q, a, b in taken):
                case.error(f"two numbers share the passage {texts[p][start:end]!r}")
            taken.append((p, start, end))
            yield texts[p][start:end]

    for b in case.boxes:
        for part in passages(b):
            digits = re.fullmatch(r"\d[\d\s.,'\u2019]*", part)
            got = int(re.sub(r"\D", "", part)) if digits else words_value(part.strip())
            if got != b["value"]:
                case.error(f"{b['id']}: {part!r} reads as {got}, not {b['value']}")
        if b["value"] in b.get("misread", []):
            case.error(f"{b['id']}: the right count is listed as a wrong reading")
    for item in case.data.get("other_numbers", []):
        for part in passages(item):
            try:
                if isinstance(item["value"], float):
                    got = float(re.sub(r"[,\u00b7]", ".", part))
                else:
                    got = int(re.sub(r"\D", "", part))
            except ValueError:
                got = None
            if got != item["value"]:
                case.error(f"other number {part!r} reads as {got}, not {item['value']}")


def readings(quote):
    """Return every count a passage can contain: joined and separate groups, digits and words."""
    found = set()
    for m in GROUPED.finditer(quote):
        groups = re.findall(r"\d+", m.group())
        ends = range(1, len(groups) + 1)
        found |= {int("".join(groups[i:j])) for j in ends for i in range(j)}
    found |= {int(re.sub(r"\D", "", x)) for x in fs.NUMBER.findall(quote)}
    found |= {words_value(m.group()) for m in WORDS.finditer(quote)}
    if re.search(r"\b(no|none|nobody)\b", quote, re.I):
        found.add(0)
    return found


def contains(quote, n):
    """Tell whether a passage contains the count *n* in digits or in words."""
    return n in readings(quote)


class Case:
    """One annotated case with its boxes by id."""

    def __init__(self, data):
        """Index the boxes."""
        self.data = data
        self.boxes = data["boxes"]
        self.by_id = {b["id"]: b for b in self.boxes}
        self.errors = []

    def error(self, text):
        """Note a problem."""
        self.errors.append(text)

    def children(self, box, kind, aside=False):
        """Return the boxes of one kind below a box, without those beside the main line."""
        return [
            b
            for b in self.boxes
            if b["parent"] == box["id"]
            and b["kind"] == kind
            and (aside or b.get("flag") != "aside")
        ]


def check_format(case):
    """Check keys, types, ids, parents and the use of ``in_text``."""
    d = case.data
    keys = set(d)
    if keys - CASE_KEYS - CASE_OPTIONAL or CASE_KEYS - keys:
        case.error(f"case keys: {sorted(keys ^ CASE_KEYS)}")
        return
    for f in d.get("findings", []):
        if set(f) != {"rule", "box", "stated", "computed", "origin"}:
            case.error(f"finding with the keys {sorted(f)}")
    if d["type"] not in TYPES:
        case.error(f"unknown type {d['type']!r}")
    if d["status"] not in ("draft", "reviewed") or (d["status"] == "reviewed") != ("review" in d):
        case.error("a case is a draft, or reviewed with the key 'review'")
    elif "review" in d and d["review"].get("boxes_sha256") != boxes_hash(d):
        case.error("the boxes are not those that were reviewed")
    if len(case.by_id) != len(case.boxes):
        case.error("box ids are not unique")
    seen = set()
    for b in case.boxes:
        name = b.get("id")
        extra = set(b) - BOX_KEYS - BOX_OPTIONAL
        if extra or BOX_KEYS - set(b):
            case.error(f"{name}: keys {sorted(extra)} / missing {sorted(BOX_KEYS - set(b))}")
            continue
        parent = case.by_id.get(b["parent"])
        if b["kind"] not in PARENT_KIND:
            case.error(f"{name}: unknown kind")
        elif b["parent"] is None:
            if b["kind"] != "step":
                case.error(f"{name}: only a step can be without a parent")
        elif parent is None or parent["kind"] not in PARENT_KIND[b["kind"]]:
            case.error(f"{name}: a {b['kind']} cannot hang on {b['parent']}")
        elif b["parent"] not in seen:
            case.error(f"{name}: the parent must come first")
        seen.add(name)
        number = type(b["value"]) is int and b["value"] >= 0
        if (b["in_text"] == "absent") != (b["value"] is None):
            case.error(f"{name}: 'absent' and a null value belong together")
        if b["in_text"] != "absent" and not number:
            case.error(f"{name}: value is not a count")
        if b["in_text"] not in ("stated", "derivable", "absent"):
            case.error(f"{name}: in_text {b['in_text']!r}")
        if (b["in_text"] == "stated") != bool(b.get("evidence")):
            case.error(f"{name}: 'stated' and evidence belong together")
        for e in b.get("evidence", []):
            if len(e) != 3 or any(type(x) is not int for x in e) or e[2] - e[1] > MAX_EVIDENCE:
                case.error(f"{name}: evidence must be [paragraph, start, end], at most 80 long")
        if b.get("flag") == "unit_change" and parent:
            if unit_of(case, b) == unit_of(case, parent):
                case.error(f"{name}: 'unit_change', but the unit is the same as before")
        if "flag" in b and b["kind"] not in FLAGS.get(b["flag"], ()):
            case.error(f"{name}: flag {b['flag']!r} does not fit a {b['kind']}")
        if type(b["core"]) is not bool or not b["label"].strip() or len(b["label"]) > 100:
            case.error(f"{name}: core or label")


def unit_of(case, box):
    """Return the unit in which a box is counted."""
    return box.get("unit", case.data["unit"])


def boxes_hash(data):
    """Return the hash of the boxes alone; notes may be improved after a review, boxes may not."""
    return fs.sha256(json.dumps(data["boxes"], sort_keys=True, ensure_ascii=False))


def strings(value):
    """Yield every string inside a JSON value."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list):
        for x in value.values() if isinstance(value, dict) else value:
            yield from strings(x)


def check_evidence(case, texts):
    """Check that every stated count is in its passage and that no article text is stored."""
    for b in case.boxes:
        quotes = []
        for p, start, end in b.get("evidence", []):
            if 0 <= p < len(texts) and 0 <= start < end <= len(texts[p]):
                quotes.append(texts[p][start:end])
            else:
                case.error(f"{b['id']}: evidence outside the text")
        if not quotes or "notation" in case.data:
            continue
        wanted = [b["value"], *b.get("alt", {}).values()]
        for n in wanted:  # every count is in a passage, and every passage has a count
            if not any(contains(q, n) for q in quotes):
                case.error(f"{b['id']}: {n} is not in {quotes}")
        for q in quotes:
            if not any(contains(q, n) for n in wanted):
                case.error(f"{b['id']}: no count of this box in {q!r}")
    if case.data["type"] == "synthetic":
        return
    words = re.findall(r"\w+", " ".join(texts).lower())
    runs = {" ".join(words[i : i + 8]) for i in range(len(words) - 7)}
    own = {k: v for k, v in case.data.items() if k != "source"}
    for text in strings(own):
        w = re.findall(r"\w+", text.lower())
        if any(" ".join(w[i : i + 8]) in runs for i in range(len(w) - 7)):
            case.error(f"eight or more words copied from the text: {text!r}")


def value(box, unit):
    """Return the count of a box in the main unit (None) or in a second unit."""
    if unit is None:
        return box["value"]
    return box.get("alt", {}).get(unit)


def arithmetic(case, unit=None):
    """Return every violated sum as ``(rule, box id, stated, computed)``."""
    out = []
    for b in case.boxes:
        v = value(b, unit)
        if v is None:
            continue
        reasons = [value(r, unit) for r in case.children(b, "reason")]
        if b["kind"] in ("exclusion", "reason") and reasons and None not in reasons:
            total, flag = sum(reasons), b.get("flag")
            if flag in ("overlap", "partial") and total == v:
                out.append((f"needless_{flag}", b["id"], v, total))
            bad = {"overlap": total < v, "partial": total > v}.get(flag, total != v)
            if bad:
                out.append(("reason_sum", b["id"], v, total))
        if b["kind"] != "step":
            continue
        steps = case.children(b, "step")
        left = [value(x, unit) for x in case.children(b, "exclusion")]
        if left and not steps and None not in left and v and sum(left) == v:
            out.append(("nobody_left", b["id"], v, sum(left)))
        if any(s.get("flag") == "unit_change" for s in steps):
            continue
        after = [value(s, unit) for s in steps]
        if steps and None not in left + after:
            if v != sum(left) + sum(after):
                out.append(("balance", b["id"], v, sum(left) + sum(after)))
        elif sum(x for x in left + after if x is not None) > v:
            known = sum(x for x in left + after if x is not None)
            out.append(("balance", b["id"], v, known))
        for x in case.boxes:
            aside = x["parent"] == b["id"] and x.get("flag") == "aside"
            if aside and value(x, unit) is not None and value(x, unit) > v:
                out.append(("rises", x["id"], value(x, unit), v))
    return out


def derive(case):
    """Return all counts that follow from the stated ones by adding and subtracting."""
    known = {b["id"]: b["value"] for b in case.boxes if b["in_text"] == "stated"}

    def solve(whole, parts):
        """Fill the single unknown in ``whole = sum(parts)``."""
        unknown = [i for i in [whole, *parts] if i not in known]
        if len(unknown) != 1:
            return False
        if unknown[0] == whole:
            known[whole] = sum(known[p] for p in parts)
        else:
            known[unknown[0]] = known[whole] - sum(known[p] for p in parts if p in known)
        return True

    changed = True
    while changed:
        changed = False
        for b in case.boxes:
            reasons = [r["id"] for r in case.children(b, "reason")]
            if reasons and b.get("flag") not in ("overlap", "partial"):
                changed |= solve(b["id"], reasons)
            steps = case.children(b, "step")
            if steps and not any(s.get("flag") == "unit_change" for s in steps):
                left = [x["id"] for x in case.children(b, "exclusion")]
                changed |= solve(b["id"], [*left, *(s["id"] for s in steps)])
    return known


def check_counts(case):
    """Check sums, listed contradictions and the difference between derivable and absent."""
    found = Counter(arithmetic(case))
    listed = Counter(
        (f["rule"], f["box"], f["stated"], f["computed"]) for f in case.data.get("findings", [])
    )
    for item in found - listed:
        case.error(f"sum does not work and is not listed as a finding: {item}")
    for item in listed - found:
        case.error(f"listed finding does not occur: {item}")
    units = {u for b in case.boxes for u in b.get("alt", {})}
    for unit in units:
        for item in arithmetic(case, unit):
            case.error(f"sum does not work for {unit}: {item}")
    known = derive(case)
    for b in case.boxes:
        got = known.get(b["id"])
        if b["in_text"] == "derivable" and got != b["value"]:
            case.error(f"{b['id']}: marked as derivable ({b['value']}), but derived {got}")
        if b["in_text"] == "absent" and got is not None:
            case.error(f"{b['id']}: marked as absent, but {got} can be derived")


def case_hash(data):
    """Return the hash of a case, independent of the layout of the file."""
    return fs.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def main():
    """Validate the sets and print a table."""
    parser = argparse.ArgumentParser()
    parser.add_argument("sets", nargs="*")
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()

    names = [n.strip("/") for n in args.sets]
    absent = [n for n in names or ALL_SETS if not fs.case_files(n)]
    if names and absent:
        sys.exit(f"no cases in: {', '.join(absent)}")
    if absent:
        print(f"NOT PRESENT, not checked: {', '.join(absent)}")
    failed, totals, frozen = 0, Counter(), {}
    print("case  type       boxes core stated derivable absent findings  result  flags")
    for name in names or ALL_SETS:
        hashes, seen, brief = {}, [], "/" in name
        for path in fs.case_files(name):
            case = Case(fs.read_json(path))
            check_format(case)
            if not case.errors:
                texts, problem = fs.case_texts(case.data)
                if problem:
                    case.error(problem)
                else:
                    check_evidence(case, texts)
                    if "notation" in case.data:
                        check_notation(case, texts)
                        if texts in seen:
                            case.error("the text is the same as in another case")
                        seen.append(texts)
                check_counts(case)
            d = case.data
            if d.get("id") != path.stem or d.get("set") != name:
                case.error("id or set does not match the file name")
            hashes[path.stem] = {"type": d.get("type"), "sha256": case_hash(d)}
            n = Counter(b.get("in_text") for b in case.boxes)
            core = sum(bool(b.get("core")) for b in case.boxes)
            row = [len(case.boxes), core, n["stated"], n["derivable"], n["absent"]]
            totals.update(dict(zip(("boxes", "core", "stated", "derivable", "absent"), row)))
            flags = Counter(b["flag"] for b in case.boxes if "flag" in b)
            failed += bool(case.errors)
            if brief and not case.errors:
                continue
            print(
                f"{path.stem:<5} {d.get('type')!s:<10} {row[0]:>5} {row[1]:>4} {row[2]:>6}"
                f" {row[3]:>9} {row[4]:>6} {len(d.get('findings', [])):>8}"
                f"  {'ERROR' if case.errors else 'ok':<6}"
                f"  {', '.join(f'{v} {k}' for k, v in sorted(flags.items()))}"
            )
            for text in case.errors:
                print(f"      - {text}")
        if brief and hashes:
            print(f"{name}: {len(hashes)} cases checked")
        frozen[name] = hashes
    if args.freeze and not failed:
        for name, hashes in frozen.items():
            body = "\n".join(f"{k} {v['sha256']}" for k, v in sorted(hashes.items()))
            manifest = {"set_sha256": fs.sha256(body), "cases": hashes}
            if hashes:
                fs.write_json(fs.DATA / name / "manifest.json", manifest)
    print("total", dict(totals))
    print(f"FAILED, {failed} cases with errors" if failed else "all cases ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
