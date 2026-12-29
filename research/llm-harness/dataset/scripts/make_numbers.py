"""Build the number-notation set: the same invented texts with their numbers written in many ways.

    python3 scripts/make_numbers.py dev/numbers           # reads templates.json, writes the cases
    python3 scripts/make_numbers.py dev/numbers --check   # only compares them with templates.json

A template is a text with placeholders. Every notation in ``STYLES`` gives one case, so two cases of
a template differ only in how the numbers are written. Any difference in the result is therefore
caused by the notation. The traps in the same file are the opposite: neighbouring numbers that must
not be joined.

Placeholders: ``{b1}`` count of a box, ``{n:21}`` other whole number, ``{d:1.5}`` decimal number;
in traps ``{b1=380}`` and ``{d=1.204:1.204}`` (as written : value).
"""

import argparse
import re
import sys

import flowset as fs

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen"
    " sixteen seventeen eighteen nineteen"
).split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()

# name: (separators of the thousands, decimal sign, where it is found)
STYLES = {
    "plain": ("", ".", "no separator"),
    "comma": (",", ".", "English"),
    "point": (".", ",", "German, Spanish, Dutch and others"),
    "space": (" ", ".", "SI, many journals"),
    "space_comma": (" ", ",", "French, ISO"),
    "no_break_space": ("\u00a0", ".", "typeset text"),
    "narrow_space": ("\u202f", ",", "French, typeset"),
    "thin_space": ("\u2009", ".", "typeset text"),
    "apostrophe": ("'", ".", "Swiss"),
    "curly_apostrophe": ("\u2019", ".", "Swiss, typeset"),
    "middle_dot": ("\u2009", "\u00b7", "The Lancet"),
    "comma_both": (",", ",", "mixed up: comma for both"),
    "point_both": (".", ".", "mixed up: point for both"),
    "comma_gap": (", ", ".", "space after the comma, by copying or autocorrection"),
    "point_gap": (". ", ",", "space after the point, by copying or autocorrection"),
    "line_break": ("\n", ".", "copied from a PDF, broken at the end of the line"),
    "large_only": (",", ".", "separator only from 10,000 on"),
    "indian": (",", ".", "Indian grouping, 12,34,567"),
    "inconsistent": (None, ".", "several notations in one text"),
    "words": (None, ".", "counts written in words"),
}
TOKEN = re.compile(r"\{(b\d+|n:\d+|d:[\d.]+|b\d+=[^}]+|d=[^:}]+:[\d.]+)\}")


def words(n):
    """Return a whole number below one billion in British English."""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10 - 2] + (f"-{ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        rest = f" and {words(n % 100)}" if n % 100 else ""
        return f"{ONES[n // 100]} hundred{rest}"
    size, name = (1_000_000, "million") if n >= 1_000_000 else (1000, "thousand")
    head, rest = divmod(n, size)
    if not rest:
        return f"{words(head)} {name}"
    return f"{words(head)} {name}{' and' if rest < 100 else ''} {words(rest)}"


def write_count(n, style, position):
    """Return the count *n* in a notation; *position* is its place in the text."""
    if style == "words":
        return words(n)
    if style == "large_only" and n < 10_000:
        return str(n)
    if style == "inconsistent":
        style = ("comma", "space", "point", "plain")[position % 4]
    digits = str(n)
    if style == "indian" and len(digits) > 3:
        head, groups = digits[:-3], [digits[-3:]]
        while head:
            head, groups = head[:-2], [head[-2:], *groups]
        return ",".join(groups)
    groups = f"{n:,}".split(",")
    if style == "line_break":  # only the first gap is at the end of a line
        return "\n".join([groups[0], " ".join(groups[1:])]) if len(groups) > 1 else digits
    return STYLES[style][0].join(groups)


def misread(written, n):
    """Return the wrong counts that come from cutting off or partly joining the groups."""
    groups = re.findall(r"\d+", written)
    if len(groups) < 2:
        return []
    wrong = {
        int("".join(groups[i:j])) for i in range(len(groups)) for j in range(i + 1, len(groups) + 1)
    }
    return sorted(wrong - {n, 0})


def fill(template, style):
    """Replace the placeholders; return the paragraphs, the boxes and the other numbers."""
    value = {row[0]: row[4] for row in template["boxes"]}
    wrong = template.get("wrong", {})
    evidence, wrongs, others, texts, position = {}, {}, [], [], 0
    for p, paragraph in enumerate(template["text"]):
        out, last = "", 0
        for m in TOKEN.finditer(paragraph):
            out += paragraph[last : m.start()]
            last, key = m.end(), m.group(1)
            if key[0] == "b":
                box, _, fixed = key.partition("=")
                part = fixed or write_count(value[box], style, position)
                position += value[box] >= 1000  # smaller numbers have no separator
                evidence[box] = [p, len(out), len(out) + len(part)]
                wrongs[box] = sorted({*misread(part, value[box]), *wrong.get(box, [])})
            else:
                if key[1] == "=":
                    part, number = key[2:].rsplit(":", 1)
                elif key[0] == "n":
                    number = key[2:]
                    part = write_count(
                        int(number), "plain" if style == "words" else style, position
                    )
                    position += int(number) >= 1000
                else:
                    number = key[2:]
                    part = number.replace(".", STYLES[style][1])
                others.append(
                    {
                        "value": float(number) if "." in number else int(number),
                        "evidence": [[p, len(out), len(out) + len(part)]],
                    }
                )
            out += part
        texts.append(out + paragraph[last:])
    boxes = []
    for id_, parent, kind, label, number in template["boxes"]:
        box = {"id": id_, "parent": parent, "kind": kind, "label": label, "value": number}
        box |= {"in_text": "stated", "core": True, "evidence": [evidence[id_]]}
        if wrongs[id_]:
            box["misread"] = wrongs[id_]
        boxes.append(box)
    return texts, boxes, others


def main():
    """Write all cases of one folder."""
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", help="dev/numbers or test/numbers, below data/")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    folder = args.folder.strip("/")
    data = fs.read_json(fs.DATA / folder / "templates.json")
    plan = [
        (t, style, None) for t in data["templates"] for style in STYLES if style not in t["skip"]
    ]
    plan += [(t, None, t["trap"]) for t in data["traps"]]
    if not args.check:
        for old in fs.case_files(folder):
            old.unlink()
    differ = len(fs.case_files(folder)) - len(plan) if args.check else 0
    for i, (template, style, trap) in enumerate(plan, start=1):
        texts, boxes, others = fill(template, style)
        case = {
            "format": "pilot 1",
            "id": f"{data['letter']}{i:02d}",
            "set": folder,
            "type": "synthetic",
            "status": "draft",
            "unit": template["unit"],
            "source": {"invented": True, "text": texts},
            "notation": {"template": template["id"], "style": style, "trap": trap},
            "boxes": boxes,
            "other_numbers": others,
        }
        path = fs.DATA / folder / f"{case['id']}.json"
        if not args.check:
            fs.write_case(path, case)
        elif not path.exists() or fs.read_json(path) != case:
            print(f"{case['id']} differs from its template")
            differ += 1
    print(f"{folder}: {len(plan)} cases" + (", as in the templates" * (args.check and not differ)))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
