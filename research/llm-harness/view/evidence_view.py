# ruff: noqa: E501 (page template)
"""Evidence view: show every count of an extracted participant flow next to its passage in the text.

    python3 evidence_view.py TEXT.txt OUT/attempts.json              # writes OUT/evidence.html
    python3 evidence_view.py TEXT.txt record.json -o page.html --diagram flow.svg
    python3 evidence_view.py TEXT.txt OUT/attempts.json --flow hospitals

A text can contain several flows, for example one of patients and one of hospitals. The page has
buttons to show one of them; ``--flow`` sets which one is shown first. To draw a single flow, pass
``only(record, "hospitals")`` to the checker and the library instead of the whole record.

If a text names only some of the reasons for an exclusion, the count of the "other reasons" is not
certain: a person may have had several reasons. They are shown without a count, and a warning above
the diagram says why. ``--other-reasons remainder`` shows what is left of the total instead; the
warning stays.

The second file is ``attempts.json`` of the harness (the last attempt counts) or a bare extraction
record. A figure ``flow.svg`` or ``flow.png`` in the same folder is shown as well. The result is one
HTML file that works offline, loads nothing and sends nothing. It contains the source text.

Standard library only. The page helps a person to check; it does not replace the checker.
"""

import argparse
import base64
import hashlib
import html
import json
import re
import sys
from pathlib import Path

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen"
    " sixteen seventeen eighteen nineteen"
).split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
DASH = "[\\s\u2010-\u2015\u2212-]+"
SMALL = (
    f"(?:(?:{'|'.join(TENS)})(?:{DASH}(?:{'|'.join(ONES[1:10])})\\b)?"
    f"|(?:{'|'.join(sorted(ONES, key=len, reverse=True))}))\\b"
)
# "and" joins only after hundred, thousand or million: "nine and seven" stays two numbers.
HUNDRED = rf"(?:(?:{SMALL}\s+)?hundred\b(?:\s+(?:and\s+)?{SMALL})?|{SMALL})"
THOUSAND = rf"(?:(?:{HUNDRED}\s+)?thousand\b(?:\s+(?:and\s+)?{HUNDRED})?|{HUNDRED})"
WORDS = re.compile(
    rf"\b(?:(?:{HUNDRED}\s+)?million\b(?:\s+(?:and\s+)?{THOUSAND})?|{THOUSAND})", re.I
)
LONGEST = 18  # digits; a longer string is no count
START = r"(?<!\d)(?<!\d[.,\u00b7'\u2019])"  # not in the middle of another number
JOINED = re.compile(
    START + r"(?:"
    r"\d{1,3}(?P<mark>[.,'\u2019]\s?)\d{3}(?:(?P=mark)\d{3})*"  # 4,380  4.380  4'380  4, 380  4. 380
    r"|\d{1,2}(?:,\d{2})+,\d{3}"  # 12,34,567
    r"|\d{1,3}(?:\s\d{3})+"  # 4 380, also with a line break
    r")(?!\d)(?P<rest>[.,\u00b7]\d+(?!\d))?"
)
SINGLE = re.compile(START + r"\d+(?P<rest>[.,\u00b7]\d+(?!\d))?")
OTHER = re.compile(
    r"\b(?:others?|unspecified|unknown|not (?:reported|recorded|stated|specified|given))\b", re.I
)
OTHER_REASONS = ("open", "remainder")  # the first one is the default
ODD = re.compile(r"\d\.\d|\d[.,]\s|\n")  # notations worth a second look

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'sha256-__HASH__'">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>__ALARM____TITLE__</title>
<style>
:root{color-scheme:light}
body{font:15px/1.55 system-ui,sans-serif;margin:0;color:#1c2430;background:#f4f5f7}
header{background:#fff;border-bottom:1px solid #cfd4dc;padding:.8rem 1.2rem}
h1{font-size:1.2rem;margin:0 0 .2rem} h2{font-size:1rem;margin:0 0 .5rem} p{margin:.3rem 0}
main{padding:1rem 1.2rem;max-width:1500px;margin:auto;display:grid;gap:1rem}
.box{background:#fff;border:1px solid #cfd4dc;border-radius:6px;padding:.8rem 1rem}
.box.bad{border-left:6px solid #b3541e} .box.good{border-left:6px solid #2e7d4f} .box ul{margin:.3rem 0;padding-left:1.2rem}
.cols{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1rem;align-items:start}
#text{position:sticky;top:.6rem;max-height:calc(100vh - 3rem);overflow:auto} #text div{white-space:pre-wrap}
@media(max-width:950px){.cols{grid-template-columns:1fr} #text{position:static;max-height:none}}
.q{background:#fff3cd} .n{background:#ffd666;border-radius:2px;font-weight:600} .q,.n{cursor:pointer}
.alarm{background:#a51d1d;color:#fff;border-radius:6px;padding:1rem 1.2rem;font-size:1.05rem} .alarm h2{font-size:1.35rem;margin:0 0 .4rem}
.alarm.amber{background:#8a4b00} .alarm ul{margin:.4rem 0;padding-left:1.3rem} .alarm li{font-weight:600} .warnbox{border-left:6px solid #c77700;background:#fff8ec}
.n.clash{background:#a51d1d;color:#fff} tr.clash,tr.clash:hover{background:#fbe3e3} tr.clash td.c,tr.clash .alert{color:#a51d1d;font-weight:700} .alert{display:block}
tr.flow td{background:#e8edf5;font-weight:600;cursor:default} #pick button{font:inherit;margin-right:.4rem;padding:.2rem .7rem;border:1px solid #8a94a3;border-radius:5px;background:#fff;cursor:pointer}
#pick button[aria-pressed=true]{background:#1f4e8c;color:#fff;border-color:#1f4e8c} .dim{opacity:.35}
.on{background:#ffb84d} .n.clash.on{background:#a51d1d;outline:3px solid #ffb84d} sup{font-size:.7em;color:#6b4e00;margin-left:.1em;font-weight:600}
u{text-decoration:underline dotted #b3541e 2px;text-underline-offset:3px}
table{border-collapse:collapse;width:100%} td,th{padding:.3rem .45rem;text-align:left;border-bottom:1px solid #e5e8ec;vertical-align:top}
th{color:#56606e;font-weight:600;font-size:.9rem} td.c{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
tr.step td.l{font-weight:600} tr.exclusion td.l{font-style:italic} tr.sel{background:#fff3cd} tr.done{color:#56606e;background:#eef7f1}
tbody tr{cursor:pointer} tbody tr:focus{outline:2px solid #1f4e8c;outline-offset:-2px} tbody tr:hover{background:#f3f7ff}
.d1{padding-left:1.6rem} .d2{padding-left:2.8rem} .d3{padding-left:4rem} .d4{padding-left:5.2rem} .d5{padding-left:6.4rem}
.s{font-size:.88rem;color:#56606e} .s.warn{color:#8f3c0c;font-weight:600} .small{font-size:.88rem;color:#56606e}
#figure img{max-width:100%;height:auto}
@media print{body{background:#fff} .cols{display:block} #text{position:static;max-height:none;margin-bottom:1rem}}
</style></head><body>
<header><h1>__TITLE__</h1><p class="small">Every count next to its passage. Click a row to see where the count comes from, then tick it off.</p></header>
<main>__STATUS__
<div class="cols"><section class="box" id="text" aria-label="Source text"><h2>Source text</h2><div>__TEXT__</div>
<p class="small"><span class="n">Dark yellow</span>: the count, with the number of its box. <span class="q">Light yellow</span>: the passage it was read from. __RED__<u>Dotted</u>: numbers that no box uses. Check that none of them belongs to the flow.</p></section>
<section class="box"><h2>Participant flow <span class="small">__UNIT__</span></h2>__PICK__
<p class="small" id="progress" aria-live="polite"></p>
<table><thead><tr><th>#</th><th>Box</th><th>Count</th><th>Source</th><th>Checked</th></tr></thead><tbody>__ROWS__</tbody></table>
<p class="small">Bold: people in the study at this point. Italic: people who left. Bullets: reasons.</p></section></div>
__FIGURE__
<p class="small">This page contains the source text. It works offline and sends nothing. Ticks are not saved.</p></main>
<script>__SCRIPT__</script></body></html>
"""

SCRIPT = """
const rows=[...document.querySelectorAll('tbody tr[data-b]')], marks=[...document.querySelectorAll('#text [data-b]')];
const of=b=>marks.filter(m=>m.dataset.b.split(' ').includes(b));
function select(b,scroll){
  rows.forEach(r=>r.classList.toggle('sel',r.dataset.b===b));
  marks.forEach(m=>m.classList.remove('on'));
  const hit=of(b); hit.forEach(m=>m.classList.add('on'));
  const to=scroll==='text'?hit[0]:rows.find(r=>r.dataset.b===b);
  if(to)to.scrollIntoView({block:'nearest'});
}
function progress(){
  const seen=rows.filter(r=>!r.hidden), n=seen.filter(r=>r.querySelector('input').checked).length;
  document.getElementById('progress').textContent=n+' of '+seen.length+' boxes checked';
  rows.forEach(r=>r.classList.toggle('done',r.querySelector('input').checked));
}
rows.forEach(r=>{
  r.onclick=e=>{if(e.target.tagName!=='INPUT')select(r.dataset.b,'text')};
  r.onkeydown=e=>{if(e.key==='Enter'&&e.target===r)select(r.dataset.b,'text')};
  r.querySelector('input').onchange=progress;
});
marks.forEach(m=>{m.onclick=()=>select((m.dataset.n||m.dataset.b).split(' ')[0],'row')});
const picks=[...document.querySelectorAll('#pick button')];
function pick(f){
  document.querySelectorAll('tbody tr[data-f]').forEach(r=>{r.hidden=f!=='0'&&r.dataset.f!==f});
  const shown=new Set(rows.filter(r=>!r.hidden).map(r=>r.dataset.b));
  marks.forEach(m=>m.classList.toggle('dim',!m.dataset.b.split(' ').some(b=>shown.has(b))));
  picks.forEach(b=>b.setAttribute('aria-pressed',b.dataset.f===f)); progress();
}
picks.forEach(b=>{b.onclick=()=>pick(b.dataset.f)});
const first=picks.find(b=>b.getAttribute('aria-pressed')==='true');
if(first)pick(first.dataset.f);else progress();
"""


def word_value(phrase):
    """Return the value of a whole number written in English words."""
    total = current = 0
    for word in re.split(DASH, phrase.lower()):
        if word in ONES:
            current += ONES.index(word)
        elif word in TENS:
            current += 10 * (TENS.index(word) + 2)
        elif word == "hundred":
            current = max(current, 1) * 100
        elif word in ("thousand", "million"):
            size = 1000 if word == "thousand" else 1_000_000
            total, current = total + max(current, 1) * size, 0
    return total + current


def numbers(text):
    """Return every number as ``(start, end, counts, form)``.

    *counts* holds all whole numbers the characters can stand for, because the notation alone does
    not decide it: "4. 380" is 4380, or the end of a sentence and then 380. It is empty for
    percentages, for numbers that can only be decimal and for very long strings of digits.
    *form* is True for digits, None for number words and False for "no", "none" and "nobody".
    """
    found, position = [], 0
    while True:
        s = SINGLE.search(text, position)
        if not s:
            break
        m = JOINED.match(text, s.start())
        if m and text[m.start()] != "0":
            body = text[m.start() : m.end() - len(m["rest"] or "")]
            digits = re.findall(r"\d+", body)
            counts = set()
            if len(digits) < 7:
                spaced = re.search(r"\s", body)
                if spaced or not m["rest"]:  # not 1,234.5
                    counts = {int("".join(digits))}
                if spaced:  # the parts may be separate numbers
                    ends = range(1, len(digits) + 1)
                    counts |= {int("".join(digits[i:j])) for j in ends for i in range(j)}
            found.append((m.start(), m.end(), counts, True))
            position = m.end()
            continue
        whole = not s["rest"] and len(s.group()) <= LONGEST
        found.append((s.start(), s.end(), {int(s.group())} if whole else set(), True))
        position = s.end()
    percent = re.compile(r"\s?%")
    found = [(a, b, set() if percent.match(text, b) else c, f) for a, b, c, f in found]
    for m in WORDS.finditer(text):
        found.append((m.start(), m.end(), {word_value(m.group())}, None))
    for m in re.finditer(r"\b(?:no|none|nobody)\b", text, re.I):  # "no patient was lost"
        found.append((m.start(), m.end(), {0}, False))
    return sorted(found, key=lambda x: x[:2])


def simplified(text):
    """Return the text as the checker compares it, and the original position of every character."""
    table = {**dict.fromkeys(range(0x2010, 0x2016), "-"), 0x2212: "-"}
    table |= {0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"'}
    out, where = [], []
    for i, char in enumerate(text):
        char = " " if char.isspace() else table.get(ord(char), char).lower()
        if char == " " and out and out[-1] == " ":
            continue
        for part in char:  # a few letters become two in lower case
            out.append(part)
            where.append(i)
    return "".join(out), where


def places(text, quote):
    """Return every place of a quote in the text as ``(start, end)``."""
    source, where = simplified(text)
    wanted = simplified(quote or "")[0].strip()
    found, at = [], source.find(wanted) if wanted else -1
    while at >= 0:
        found.append((where[at], where[at + len(wanted) - 1] + 1))
        at = source.find(wanted, at + 1)
    return found


def clean(record, report):
    """Return record and report in the expected types, and the number of boxes left out.

    Both come from a language model or from a file, so every field may have the wrong type.
    """
    record = record if isinstance(record, dict) else {}
    boxes, dropped = {}, 0
    for b in record["boxes"] if isinstance(record.get("boxes"), list) else []:
        id_ = b.get("id") if isinstance(b, dict) else None
        if not isinstance(id_, str | int) or isinstance(id_, bool) or str(id_) in boxes:
            dropped += 1
            continue
        parent, value = b.get("parent"), b.get("value")
        whole = isinstance(value, int) and not isinstance(value, bool) and abs(value) < 10**LONGEST
        boxes[str(id_)] = {
            "id": str(id_),
            "parent": str(parent) if isinstance(parent, str | int) else None,
            "kind": b["kind"] if b.get("kind") in ["exclusion", "reason"] else "step",
            "label": str(b.get("label") or id_)[:500],
            "value": value if whole or value is None else "not a number",
            "quote": b["quote"] if isinstance(b.get("quote"), str) else "",
            "unit": b["unit"][:100] if isinstance(b.get("unit"), str) else "",
        }
    notes = record["notes"] if isinstance(record.get("notes"), list) else []
    record = {"boxes": boxes, "notes": notes, "unit": str(record.get("unit") or "not named")[:100]}
    if not isinstance(report, dict):
        return record, None, dropped
    names = ("format", "quotes", "sums", "unexplained")
    lists = {k: report[k] if isinstance(report.get(k), list) else [] for k in names}
    derived = report["derived"] if isinstance(report.get("derived"), dict) else {}
    lists["derived"] = {
        str(k): (v[0], str(v[1])[:200])
        for k, v in derived.items()
        if isinstance(v, list | tuple) and len(v) == 2 and isinstance(v[0], int)
    }
    return record, lists, dropped


def in_order(boxes):
    """Return the boxes in drawing order as ``(depth, box)``, also if parents are wrong.

    Every box gets the key ``flow``: 1 for the first starting box and all below it, and so on.
    """
    order = {"reason": 0, "exclusion": 1, "step": 2}
    below = {}
    for b in boxes.values():
        below.setdefault(b["parent"] if b["parent"] in boxes else None, []).append(b)
    out, seen, flow = [], set(), 0
    # The second part catches boxes that hang in a circle and are never reached from the top.
    for start in [*below.get(None, []), *boxes.values()]:
        stack, flow = [(start, 0)], flow + (start["id"] not in seen)
        while stack:
            box, depth = stack.pop()
            if box["id"] in seen:
                continue
            seen.add(box["id"])
            box["flow"] = flow
            out.append((depth, box))
            after = sorted(below.get(box["id"], []), key=lambda b: order[b["kind"]])
            arms = sum(b["kind"] == "step" for b in after) > 1
            stack += [(b, depth + (b["kind"] != "step" or arms)) for b in reversed(after)]
    return out


def flows(record):
    """Return the flows of a record as ``(number, label, unit)``; the unit is "" if it is unclear.

    A unit at the starting box counts for its flow. Without one, the unit of the record is meant,
    but only if it cannot be mistaken: there is a single flow, or another flow names its own.
    """
    record, _, _ = clean(record, None)
    starts = {}
    for _, b in in_order(record["boxes"]):
        starts.setdefault(b["flow"], b)
    clear = len(starts) == 1 or any(b["unit"] for b in starts.values())
    rest = record["unit"] if clear else ""
    return [(n, b["label"], b["unit"] or rest) for n, b in starts.items()]


def choose(record, choice):
    """Return the number of the one flow that *choice* means: its number, unit or label."""
    known, wanted = flows(record), str(choice).strip().casefold()
    for test in (
        lambda n, label, unit: wanted == str(n),
        lambda n, label, unit: wanted == unit.casefold(),
        lambda n, label, unit: wanted and wanted in f"{unit} {label}".casefold(),
    ):
        hits = [n for n, label, unit in known if test(n, label, unit)]
        if len(hits) == 1:
            return hits[0]
    names = "; ".join(f"{n}: {label}" + (f" ({unit})" if unit else "") for n, label, unit in known)
    raise ValueError(f"{choice!r} does not name exactly one flow. Flows: {names or 'none'}")


def only(record, choice):
    """Return a record with a single flow, ready for the checker and the library."""
    number = choose(record, choice)
    cleaned, _, _ = clean(record, None)
    keep = {b["id"] for _, b in in_order(cleaned["boxes"]) if b["flow"] == number}
    unit = next(unit for n, _, unit in flows(record) if n == number)
    boxes = [b for b in record["boxes"] if isinstance(b, dict) and str(b.get("id")) in keep]
    return {**record, "unit": unit or "not named", "boxes": boxes}


def locate(text, box, found):
    """Return the state of a box, the places of its quote and the places of its count."""
    value = box["value"]
    if value is None:
        return "none", [], []
    if not isinstance(value, int):
        return "no_count", [], []
    quotes = places(text, box["quote"])
    if not quotes:
        return "not_found", [], []
    counts = [n for n in found if value in n[2] and any(a <= n[0] and n[1] <= b for a, b in quotes)]
    if counts:
        return ("several" if len(quotes) > 1 else "ok"), quotes, counts
    for a, b in quotes:  # the quote may begin or end inside a number of the text
        for s, e, values, form in numbers(text[a:b]):
            if value in values:
                around = [n for n in found if n[0] < a + e and a + s < n[1]]
                state = "part" if any(value in n[2] for n in around) else "cut"
                return state, quotes, [(a + s, a + e, values, form)]
    return "no_number", quotes, []


def source_cell(box, state, counts, text, derived, found):
    """Return the text of the column "Source" and whether it is a warning."""
    if state == "none":
        if box["id"] in derived:
            return f"calculated, not in the text: {derived[box['id']][1]}", False
        return "not given in the text", True
    fixed = {
        "no_count": "the count is not a whole number",
        "not_found": f"passage not found in the text: “{box['quote'][:300]}”",
        "no_number": "the passage does not contain this number",
        "several": "the passage occurs more than once; check which one is meant",
    }
    if state in fixed:
        return fixed[state], True
    a, b, _, digits = counts[0]
    whole = next(((x, y) for x, y, _, _ in found if x < b and a < y), (a, b))
    written = " ".join(text[whole[0] : whole[1]].split())
    if state == "cut":
        return f"the passage cuts a longer number: the text says “{written}”", True
    if digits and box["value"] != int(re.sub(r"\D", "", written)):
        return f"only a part of “{written}”; check whether these are two numbers", True
    if digits and ODD.search(text[whole[0] : whole[1]]):
        return f"in the text, written “{written}”", False
    return "in the text", False


def renumber(message, boxes):
    """Replace the id at the start of a checker message by the number on this page."""
    message = str(message)
    for n, (_, b) in enumerate(boxes, start=1):
        if message.startswith((f"Box {b['id']} (", f"Box {b['id']}:")):
            return f"Box {n}{message[4 + len(b['id']) :]}", n
    return message, None


def other_reasons(boxes, derived, mode=OTHER_REASONS[0]):
    """Settle the count of "other reasons" that the text does not give; return warnings by box id.

    What is left of the total is their count only if nobody had more than one reason. With the mode
    ``open`` it is taken out of *derived*, with ``remainder`` it is put in. Reasons with a name of
    their own are left as they are.
    """
    if mode not in OTHER_REASONS:
        raise ValueError(f"other reasons: {mode!r} is not one of {', '.join(OTHER_REASONS)}")
    by_id = {b["id"]: b for _, b in boxes}
    warnings = {}

    def count(b):
        return b["value"] if b["value"] is not None else derived.get(b["id"], (None,))[0]

    for _, b in boxes:
        above = by_id.get(b["parent"])
        if b["kind"] != "reason" or b["value"] is not None or not above:
            continue
        beside = [x for _, x in boxes if x["parent"] == above["id"] and x["kind"] == "reason"]
        known = [count(x) for x in beside if x is not b]
        total = count(above)
        if not OTHER.search(b["label"]) or not known:
            continue
        if not all(isinstance(n, int) for n in (*known, total)):
            continue
        rest, name = total - sum(known), f"“{b['label']}”"
        derived.pop(b["id"], None)
        text = f"{above['label']} ({total:,}): the text gives a count for only some of the reasons"
        text += f" (together {sum(known):,}). "
        if rest < 0:
            text += f"That is more than the total, so the reasons overlap. {name} has no count."
        elif mode == "remainder":
            derived[b["id"]] = (rest, " - ".join(map(str, [total, *known])))
            text += f"{name} shows what is left, {rest:,}. That is right only if the reasons do not"
            text += " overlap, and the text does not say so."
        else:
            text += f"It cannot be ruled out that these reasons overlap, so {name} is shown without"
            text += (
                f" a count. If each of the {total:,} had exactly one reason, it would be {rest:,}."
            )
        warnings[b["id"]] = text
    return warnings


def faults(report, boxes):
    """Return the messages about the format; some name a place in the list instead of an id."""
    out = []
    for message in (report or {}).get("format", []):
        place = re.match(r"Box (\d+)(: needs the keys .*)", str(message), re.S)
        out.append(
            f"Entry {int(place[1]) + 1} of the list{place[2]}"
            if place
            else renumber(message, boxes)[0]
        )
    return out


def contradictions(report, boxes):
    """Return the messages about wrong sums and the numbers of all boxes involved."""
    messages, involved = [], set()
    for message in (report or {}).get("sums", []):
        message, n = renumber(message, boxes)
        messages.append(message)
        if n:
            id_ = boxes[n - 1][1]["id"]
            reasons = re.search(r": its reasons add up to \d+\.$", message)
            kinds = ("reason",) if reasons else ("step", "exclusion")
            involved.add(n)
            for m, (_, b) in enumerate(boxes, start=1):
                if b["parent"] == id_ and b["kind"] in kinds:
                    involved.add(m)
    return messages, involved


def unconfirmed(report, boxes, located, text):
    """Return the messages about passages, with what this page can add, and the boxes named."""
    out, named = [], set()
    for message in (report or {}).get("quotes", []):
        message, n = renumber(message, boxes)
        named.add(n)
        if n and located[n][0] in ("ok", "several") and "does not contain" in message:
            a, b = located[n][2][0][:2]
            written = " ".join(text[a:b].split())
            message += f" This page finds it there, written “{written}”. Please decide."
        out.append(message)
    return out, named


def marked(text, located, found, clash=()):
    """Return the text as HTML with quotes, counts and unused numbers marked."""
    e = html.escape
    quotes = [(a, b, n) for n, (_, q, _) in located.items() for a, b in q]
    counts = [(c[0], c[1], n) for n, (_, _, cs) in located.items() for c in cs]
    unused = [  # a lone "one" is rarely a count, and "no" never is one here
        (a, b)
        for a, b, values, form in found
        if values and form is not False and text[a:b].lower() != "one"
        if not any(a < y and x < b for x, y, _ in counts)
    ]
    cuts = {0, len(text)} | {i for x in (*quotes, *counts, *unused) for i in x[:2]}
    cuts, out = sorted(cuts), []
    for a, b in zip(cuts, cuts[1:]):
        part = e(text[a:b])
        q = sorted({n for x, y, n in quotes if x <= a and b <= y})
        c = sorted({n for x, y, n in counts if x <= a and b <= y})
        if any(x <= a and b <= y for x, y in unused):
            part = f"<u>{part}</u>"
        if q or c:
            both = " ".join(map(str, sorted({*q, *c})))
            look = ("n clash" if set(c) & set(clash) else "n") if c else "q"
            own = f' data-n="{" ".join(map(str, c))}"' if c else ""
            part = f'<span class="{look}" data-b="{both}"{own}>{part}</span>'
        ends = sorted({n for x, y, n in counts if y == b})
        out.append(part + (f"<sup>{','.join(map(str, ends))}</sup>" if ends else ""))
    return "".join(out)


def status_block(report, notes, look, clashes, problems, broken, dropped, empty, others=()):
    """Return the messages at the top of the page, the most serious first."""

    def section(style, title, text="", items=()):
        alarm = ' role="alert"' if style.startswith("alarm") else ""
        rows = "".join(f"<li>{html.escape(str(i))}</li>" for i in items)
        rows = f"<ul>{rows}</ul>" if rows else ""
        text = f"<p>{text}</p>" if text else ""
        return f'<section class="{style}"{alarm}><h2>{title}</h2>{rows}{text}</section>'

    out = []
    if clashes:
        many = f"{len(clashes)} contradictions" if len(clashes) > 1 else "Contradiction"
        text = (
            "Either the text contradicts itself or a count was read wrongly. Compare the counts marked in red"
            " with the text. Nothing was corrected automatically. Do not use this flow before the"
            " contradiction is settled."
        )
        out.append(section("alarm", f"⚠ {many}: the numbers do not add up", text, clashes))
    if broken or dropped or empty:
        text = "Contradictions would not be noticed here. Repeat the extraction."
        if dropped:
            text = f"Boxes that could not be read and are missing below: {dropped}. {text}"
        title = "⚠ The result is faulty: passages and sums were NOT checked"
        out.append(
            section("alarm", title, text, broken or (["No boxes were read."] if empty else []))
        )
    if notes:
        title = "⚠ The model reports a contradiction or an ambiguity in the text"
        text = "The automatic checks cannot judge this. Read the passages before you use the flow."
        out.append(section("alarm amber", title, text, notes))
    if others:
        title = "⚠ Not all reasons for an exclusion are known"
        out.append(section("box warnbox", title, "", others))
    if problems:
        title = f"Counts that could not be confirmed in the text ({len(problems)})"
        out.append(section("box bad", title, "", problems))
    if look:
        out.append(section("box bad", "Please look at these boxes", "", look))
    if report and report["unexplained"]:
        title = "⚠ Drops that the text does not explain"
        out.append(section("box warnbox", title, "", report["unexplained"]))
    if not report:
        text = "There is no check report, so contradictions between the counts would not be noticed here."
        out.append(section("box warnbox", "⚠ The sums have not been checked", text))
    elif not out:
        text = (
            "The counts are in the text and the sums agree. The checks cannot tell whether a count is in the"
            " right box. That is what this page is for."
        )
        out.append(section("box good", "All automatic checks passed", text))
    return "".join(out)


def build(
    text,
    record,
    report=None,
    title="Evidence for the participant flow",
    figure=None,
    flow=None,
    others=OTHER_REASONS[0],
):
    """Return the page. *figure* is ``(media type, bytes)``; all input is treated as plain text.

    *flow* names the flow that is shown first. Warnings always cover all flows. *others* sets how
    "other reasons" without a count are shown, see :func:`other_reasons`.
    """
    e = html.escape
    known, first = flows(record), choose(record, flow) if flow else 0
    record, report, dropped = clean(record, report)
    boxes = in_order(record["boxes"])
    found = numbers(text)
    located = {n: locate(text, b, found) for n, (_, b) in enumerate(boxes, start=1)}
    derived = dict((report or {}).get("derived", {}))
    unsure = other_reasons(boxes, derived, others)
    clashes, involved = contradictions(report, boxes)
    problems, named = unconfirmed(report, boxes, located, text)
    rows, look, shown = [], [], 0
    for n, (depth, b) in enumerate(boxes, start=1):
        state, _, counts = located[n]
        source, warn = source_cell(b, state, counts, text, derived, found)
        value = derived.get(b["id"], [None])[0] if b["value"] is None else b["value"]
        count = "?" if value is None else f"{value:,}" if isinstance(value, int) else value
        kind, label = b["kind"], b["label"]
        if b["id"] in unsure:
            source = f"{source}; the reasons may overlap"
        elif warn and n not in named:
            look.append(f"{n}. {label}: {source}")
        if len(known) > 1 and (not rows or b["flow"] != shown):
            number, start, unit = known[b["flow"] - 1]
            counted = f" (counted: {e(unit)})" if unit else ""
            rows.append(
                f'<tr class="flow" data-f="{number}"><td colspan="5">Flow {number}: {e(start)}{counted}</td></tr>'
            )
        shown = b["flow"]
        alert = '<span class="alert">⚠ does not add up</span>' if n in involved else ""
        rows.append(
            f'<tr class="{kind}{" clash" if n in involved else ""}" data-b="{n}" data-f="{b["flow"]}" tabindex="0"><td>{n}</td>'
            f'<td class="l d{min(depth, 5)}">{"• " if kind == "reason" else ""}{e(label)}</td><td class="c">{e(count)}</td>'
            f'<td class="s{" warn" if warn else ""}">{alert}{e(source)}</td>'
            f'<td><input type="checkbox" aria-label="Box {n} checked"></td></tr>'
        )
    picture = ""
    if figure:
        data = base64.b64encode(figure[1]).decode()
        picture = f'<section class="box" id="figure"><h2>Diagram</h2><img alt="Cohort flow diagram" src="data:{figure[0]};base64,{data}"></section>'
    pick = ""
    if len(known) > 1:
        buttons = [(0, "All flows"), *((n, unit or label) for n, label, unit in known)]
        if len({name for _, name in buttons}) < len(buttons):  # same unit: use the labels
            buttons = [(0, "All flows"), *((n, label) for n, label, _ in known)]
        pick = "".join(
            f'<button type="button" data-f="{n}" aria-pressed="{str(n == first).lower()}">{e(name[:60])}</button>'
            for n, name in buttons
        )
        pick = f'<p id="pick" role="group" aria-label="Flow to show">Show: {pick}</p>'
    red = '<span class="n clash">Red</span>: counts that contradict each other. '
    nothing = '<tr data-b="0"><td colspan="4">No boxes were read.</td><td><input type="checkbox" hidden></td></tr>'
    warning = "⚠ Contradiction – " if clashes else "⚠ " if record["notes"] or not boxes else ""
    parts = {
        "HASH": base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode(),
        "TITLE": e(title),
        "ALARM": warning,
        "STATUS": status_block(
            report,
            record["notes"],
            look,
            clashes,
            problems,
            faults(report, boxes),
            dropped,
            not boxes,
            list(unsure.values()),
        ),
        "TEXT": marked(text, located, found, involved),
        "UNIT": f"(counted: {e(record['unit'])})" if len(known) < 2 else "",
        "PICK": pick,
        "RED": red if clashes else "",
        "ROWS": "".join(rows) or nothing,
        "FIGURE": picture,
        "SCRIPT": SCRIPT,
    }
    # One pass, so that placeholders inside the source text are left alone.
    return re.sub("__(" + "|".join(parts) + ")__", lambda m: parts[m[1]], PAGE)


def main():
    """Read the files and write the page."""
    parser = argparse.ArgumentParser(
        description="Show every count next to its passage in the text."
    )
    parser.add_argument("text", type=Path)
    parser.add_argument("result", type=Path, help="attempts.json of the harness, or a bare record")
    parser.add_argument("-o", "--out", type=Path, help="default: evidence.html next to the result")
    parser.add_argument(
        "--diagram", type=Path, help="SVG or PNG; default: flow.svg or flow.png next to the result"
    )
    parser.add_argument("--title", default="Evidence for the participant flow")
    parser.add_argument("--flow", help="flow to show first: its number, unit or label")
    parser.add_argument(
        "--other-reasons",
        choices=OTHER_REASONS,
        default=OTHER_REASONS[0],
        help="other reasons without a count in the text: leave them open (default), or show what is"
        " left of the total, which is right only if nobody had more than one reason",
    )
    args = parser.parse_args()

    data = json.loads(args.result.read_text(encoding="utf-8"))
    report = None
    if isinstance(data, list):
        if not data:
            sys.exit("The file contains no attempt.")
        data = data[-1]
    if isinstance(data, dict) and "record" in data:
        data, report = data["record"], data.get("report")
    nearby = [args.result.parent / name for name in ("flow.svg", "flow.png")]
    diagram = args.diagram or next((p for p in nearby if p.exists()), None)
    figure = None
    if diagram:
        kinds = {".svg": "image/svg+xml", ".png": "image/png"}
        if diagram.suffix.lower() not in kinds:
            sys.exit("The diagram must be an SVG or PNG file.")
        figure = (kinds[diagram.suffix.lower()], diagram.read_bytes())
    out = args.out or args.result.parent / "evidence.html"
    text = args.text.read_bytes().decode("utf-8")
    try:
        page = build(text, data, report, args.title, figure, args.flow, args.other_reasons)
    except ValueError as error:
        sys.exit(str(error))
    out.write_text(page, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
