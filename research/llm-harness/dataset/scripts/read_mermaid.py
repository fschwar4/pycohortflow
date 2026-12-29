"""Read a participant flow from a Mermaid flowchart into the box list of the data set.

    python3 scripts/read_mermaid.py ANSWER.md        # prints the boxes for a check by a person

Models draw the same flow in many ways: exclusions as side boxes, as diamonds, on an arrow, or with
an arrow that points to the next step. All of these become ``step``, ``exclusion`` and ``reason``.
The reader is generous: it also reads labels that Mermaid itself would refuse, and lists them under
``syntax``. Whatever it had to guess is listed under ``doubts``. Standard library only.
"""

import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "view"))
from evidence_view import numbers  # noqa: E402

BLOCK = re.compile(r"(?ms)^[ \t]*```+[ \t]*(?:mermaid)?[ \t]*\n(.*?)(?:^[ \t]*```|\Z)")
START = re.compile(r"\s*(?:graph|flowchart)\b[^\n;]*", re.I)
IGNORE = re.compile(r"\s*(?:classDef|style|linkStyle|click|direction|accTitle|accDescr)\b", re.I)
NODE = re.compile(r"\w+(?:[-.]\w+)*")
ARROW = re.compile(r"[<xo]?(?:-\.+->?|-{3,}(?![>\w])|-{2,}[>xo](?!\w)|={3,}(?!>)|={2,}>|~{3,})")
TEXT_ARROW = re.compile(
    r"(?:--\s*(?P<a>[^\n]+?)\s*-{2,}[>xo]?|-\.\s*(?P<b>[^\n]+?)\s*\.+->?"
    r"|==\s*(?P<c>[^\n]+?)\s*={2,}>?)"
)
LINE_END = re.compile(r"<br\s*/?>|\\n|\n", re.I)

UNITS = (
    "patients participants individuals subjects people persons adults children infants women men"
    " cases records admissions operations procedures hospitals centres centers sites eyes unique"
    " studies reports articles total overall all in were was are"
).split()
OUT = (
    r"exclu\w*|ineligible|not (?:eligible|included|randomi[sz]ed|enrolled|analy[sz]ed|meeting)"
    r"|withdr[ae]w\w*|withdrawals?|los[ts] to|loss to|losses|drop(?:ped)?[- ]?outs?"
    r"|discontinu\w*|declined|removed|refused|did not|died|deaths?"
)
STARTS_OUT = re.compile(rf"\W*(?:total |reasons? for )?(?:{OUT})", re.I)
HAS_OUT = re.compile(rf"\b(?:{OUT})\b", re.I)
STAYS = re.compile(
    r"\b(?:after|remaining|final|included|eligible|analy[sz]\w*|cohort|randomi[sz]ed|enrolled"
    r"|assessed|screened|allocated|received|completed)\b",
    re.I,
)
OUT_NAME = re.compile(r"^(?:ex(?:c\w*|\d*)|side\w*|out|removed)$", re.I)
SHARE = re.compile(r"[(\[]\s*\d+(?:[.,]\d+)?\s?%\s*[)\]]")
TIME = r"(?:-|\s)?(?:years?|yrs?|months?|weeks?|days?|hours?|minutes?|h|min)\b"
MONTH = r"(?:jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*\.?"


def plain(text):
    """Return a label without quotes, tags, Markdown and entities."""
    text = html.unescape(text.strip().strip('"').strip())
    return re.sub(r"</?\w[^>]*>|\*\*|`", "", text)


def counts_in(line):
    """Return ``(start, end, count)`` for every number of people in one line of a label.

    A number after "n =" always counts. Without it, a number counts at the start or the end of the
    line, after a colon and in brackets, unless it is a year, a date, a duration or a percentage.
    """
    found = []
    spots = [(a, b, max(c)) for a, b, c, form in numbers(line) if c and form is not False]
    named = {}
    for a, b, n in spots:
        sign = re.search(r"\bn\s*[=:]\s*$", line[:a], re.I)
        if sign:
            named[a] = (sign.start(), b, n)
    if named:
        return list(named.values())
    for a, b, n in spots:
        before, after = line[:a], line[b:]
        if re.match(TIME, after, re.I) or re.search(r"[<>\u2264\u2265~]\s*$|\w[-\u2013]$", before):
            continue
        if re.search(rf"\b{MONTH}\s*$", before, re.I) or re.match(rf"\s*{MONTH}\b", after, re.I):
            continue
        noun = re.match(r"\s+([a-z]+)", after, re.I)
        with_unit = bool(noun) and noun[1].lower() in UNITS
        if 1900 <= n <= 2100 and line[a:b].isdigit() and not with_unit:
            continue
        first = not re.search(r"\w", before)
        marked = re.search(r"[:=(]\s*$", before)
        last = not re.search(r"\w", re.sub(r"\([^)]*%[^)]*\)", "", after))
        if first or marked or last or with_unit:
            found.append((a, b, n))
    return found[:1]


def segments(text):
    """Cut a label into ``(label, count or None, line number, count comes first)``."""
    out = []
    lines = [plain(x) for x in LINE_END.split(text.strip().strip('"'))]
    for number, raw in enumerate(x for x in lines if x.strip()):
        line, at = raw.strip().lstrip("\u2022-*\u2013 ").strip(), 0
        spots = counts_in(line)
        for i, (a, b, n) in enumerate(spots):
            share = re.match(r"\s*[(\[,;]?\s*\d+(?:[.,]\d+)?\s?%\s*[)\]]?", line[b:])
            stop = b + (share.end() if share else 0)
            if i + 1 == len(spots):
                stop = len(line)
            rest = line[b:stop][share.end() if share else 0 :]
            label = SHARE.sub("", f"{line[at:a]} {rest}")
            label = re.sub(r"\(\s*[;,]?\s*\)|^[\s,;:.)\]]+|[\s,;:(\[=]+$", "", label).strip()
            out.append((label, n, number, not re.search(r"\w", line[at:a])))
            at = stop
        if not spots and re.search(r"\w", line):
            out.append((line, None, number, False))
    return out


def bare(label):
    """Tell whether a label adds nothing to its count but a unit, such as "n = 28 patients"."""
    return all(w in UNITS or w == "excluded" for w in re.findall(r"[a-z]+", label.lower()))


def split_label(text, leaves):
    """Return ``(label, own count, [(label, count), ...])`` of a box."""
    parts = segments(text)
    counted = [p for p in parts if p[1] is not None]
    own = None
    if len(counted) == 1:
        own = counted[0]
    elif counted:
        totals = [p for p in counted if re.search(r"\b(?:total|overall)\b", p[0], re.I)]
        first = counted[0]
        if totals:
            own = totals[0]
        elif first[2] == 0 or bare(first[0]) or not (leaves or first[3]):
            own = first if first[2] == 0 or bare(first[0]) else None
    if own and own[2] == 0 and len(counted) > 1 and all(p[2] == 0 for p in counted) and leaves:
        # "Excluded: too old n = 3, too young n = 4" on one line has no total
        if not bare(STARTS_OUT.sub("", own[0])):
            own = None
    heading = [p[0] for p in parts if (p[1] is None or p is own) and p[0]]
    items = [(p[0], p[1]) for p in counted if p is not own]
    return " ".join(heading), own[1] if own else None, items


class Chart:
    """The nodes and arrows of one diagram."""

    def __init__(self, source):
        """Scan the source, statement by statement."""
        self.text, self.classes, self.shape = {}, {}, {}
        self.arrows, self.syntax, self.unread, self.titles = [], [], [], {}
        first = START.match(source)
        self.source = "\n".join(
            "" if re.match(r"\s*%%", x) else x for x in source[first.end() :].split("\n")
        )
        at = 0
        while at < len(self.source):
            if self.source[at] in " \t\r\n;":
                at += 1
                continue
            at = self.statement(at)

    def line_end(self, at):
        """Return the end of the current line."""
        end = self.source.find("\n", at)
        return len(self.source) if end < 0 else end

    def statement(self, at):
        """Read one statement and return the position after it."""
        end = self.line_end(at)
        line = self.source[at:end]
        if IGNORE.match(line) or re.match(r"end\b", line):
            return end
        group = re.match(r"subgraph\s+(?:(\w+)\s*\[(.*)\]|(.*))", line)
        if group:
            title = plain(group[2] or group[3] or "")
            self.titles[group[1] or title] = title
            return end
        named = re.match(r"class\s+([\w,\s-]+?)\s+(\w+)\s*;?\s*$", line)
        if named:
            for node in re.split(r"\s*,\s*", named[1]):
                self.classes.setdefault(node, []).append(named[2])
            return end
        nodes, at = self.nodes(at)
        if not nodes:
            self.unread.append(line.strip())
            return end
        while True:
            text, dotted, after = self.arrow(at)
            if after is None:
                break
            targets, at = self.nodes(after)
            if not targets:
                self.unread.append(line.strip())
                return self.line_end(at)
            if text is not False:  # an invisible link carries no meaning
                self.arrows += [(a, b, text, dotted) for a in nodes for b in targets]
            nodes = targets
        rest = self.source[at : self.line_end(at)].split(";")[0]
        if rest.strip():
            self.unread.append(rest.strip())
            return self.line_end(at)
        return at

    def nodes(self, at):
        """Read ``A[..] & B[..]`` and return the ids and the position after them."""
        out = []
        while True:
            at = self.skip(at)
            m = NODE.match(self.source, at)
            if not m:
                return out, at
            out.append(m.group())
            self.text.setdefault(m.group(), None)
            at = self.label(m.group(), m.end())
            name = re.compile(r":::(\w+)").match(self.source, at)
            if name:
                self.classes.setdefault(m.group(), []).append(name[1])
                at = name.end()
            joined = re.compile(r"[ \t]*&").match(self.source, at)
            if not joined:
                return out, at
            at = joined.end()

    def skip(self, at):
        """Skip blanks within a line."""
        while at < len(self.source) and self.source[at] in " \t":
            at += 1
        return at

    def label(self, node, at):
        """Read the label in brackets after an id; return the position after it."""
        new = re.compile(r"@\{[^}]*?label:\s*\"([^\"]*)\"[^}]*\}").match(self.source, at)
        if new:
            self.text[node] = new[1]
            return new.end()
        opening = re.compile(r"[\[({]+[/\\]?").match(self.source, at)
        if not opening:
            return at
        quoted = re.compile(r'\s*"([^"]*)"\s*[/\\]?[\])}]+').match(self.source, opening.end())
        if quoted:
            text, end = quoted[1], quoted.end()
        else:
            depth, stop, end = 0, self.line_end(at), None
            for i in range(at, stop):
                depth += (self.source[i] in "[({") - (self.source[i] in "])}")
                if depth == 0:
                    end = i + 1
                    break
            if end is None:  # brackets do not balance: up to the last one before the next arrow
                part = re.split(r"\s(?:-->|-\.->|==>|---)", self.source[at:stop])[0]
                end = at + max(part.rfind(c) for c in "])}") + 1
                end = end if end > at else stop
            text = self.source[opening.end() : end].rstrip("/\\")
            text = re.sub(r"[\])}]{1,%d}$" % len(opening.group().strip("/\\")), "", text)
            if re.search(r"[\[\](){}\"]", text):
                self.syntax.append(f"bracket or quotation mark without quotes: {text}")
        if self.text.get(node) is None:
            self.text[node] = text
            self.shape[node] = opening.group()[0]
        return end

    def arrow(self, at):
        """Return ``(text, dotted, position after the arrow)``; the position is None without one."""
        at = self.skip(at)
        m = ARROW.match(self.source, at)
        text = ""
        if not m:
            m = TEXT_ARROW.match(self.source, at)
            if not m:
                return "", False, None
            text = m["a"] or m["b"] or m["c"]
        elif m.group().startswith("~"):
            return False, False, m.end()
        dotted, end = "." in m.group()[:3], m.end()
        label = re.compile(r"[ \t]*\|([^|]*)\|").match(self.source, end)
        if label:
            text, end = label[1], label.end()
            if not text.strip().startswith('"') and re.search(r"[\[\](){}]", text):
                self.syntax.append(f"bracket without quotes on an arrow: {text}")
        return text, dotted, end


def to_boxes(chart, prefix=""):
    """Turn one diagram into boxes; return ``(boxes, doubts)``."""
    doubts = [f"line not read: {x}" for x in chart.unread]
    for name, title in chart.titles.items():  # a group is a box only if an arrow leads to it
        if name in chart.text and chart.text[name] is None:
            chart.text[name] = title
    into, outof = {}, {}
    for a, b, text, dotted in chart.arrows:
        if a != b:
            into.setdefault(b, []).append((a, text, dotted))
            outof.setdefault(a, []).append((b, text, dotted))
    box, extra = {}, []
    for node in chart.text:
        text = chart.text[node] if chart.text[node] is not None else node
        name = [node, *chart.classes.get(node, [])]
        leaf = node not in outof
        hint = any(OUT_NAME.match(x) for x in name)
        text = LINE_END.sub("\n", text)
        clear = bool(STARTS_OUT.match(plain(text)))
        leaves = clear or (HAS_OUT.search(text) and leaf and not STAYS.search(text))
        leaves = bool(leaves or (hint and not STAYS.match(plain(text))))
        label, count, items = split_label(text, leaves)
        box[node] = {"label": label, "value": count, "items": items, "out": leaves, "clear": clear}

    # Counts on arrows belong to the box behind the arrow, or are an exclusion of their own.
    for a, b, text, _ in chart.arrows:
        if not text:
            continue
        label, count, items = split_label(text, bool(HAS_OUT.search(text)))
        target = box[b]
        if count is None and not items:
            if STARTS_OUT.match(text) and not box[a]["out"] and not STAYS.search(target["label"]):
                target["out"] = True
            continue
        shown = {target["value"], *(n for _, n in target["items"])}
        if count in shown:
            continue
        leaving = bool(HAS_OUT.search(text))
        open_ = target["value"] is None and not target["items"]
        if open_ and (not leaving or target["out"] or not STAYS.search(target["label"])):
            target["value"], target["label"] = count, f"{label} {target['label']}".strip()
            target["out"] = target["out"] or leaving
        else:
            extra.append({"on": a, "label": label or "Excluded", "value": count, "items": items})
            if not HAS_OUT.search(text):
                doubts.append(f"count on an arrow read as an exclusion: {plain(text)}")

    # Dotted arrows next to solid ones lead to side boxes.
    for a, targets in outof.items():
        solid = [b for b, _, dotted in targets if not dotted]
        for b, _, dotted in targets:
            if dotted and solid and b not in outof and not STAYS.search(box[b]["label"]):
                box[b]["out"] = True

    kind, parent = {}, {}

    def rises(node, above):
        """Tell whether a box below an exclusion is really the next step."""
        me, up = box[node], box[above]
        if me["clear"]:
            return False
        if any(not box[b]["out"] for b, _, _ in outof.get(node, [])) or STAYS.search(me["label"]):
            return True
        if me["value"] is None or me["out"]:
            return False
        start = [box[u]["value"] for u, _, _ in into.get(above, []) if not box[u]["out"]]
        if up["value"] is not None and start and start[0] is not None:
            if me["value"] == start[0] - up["value"]:
                return True
        return up["value"] is not None and me["value"] > up["value"]

    for node, me in box.items():
        above = [u for u, _, _ in into.get(node, [])]
        steps = [u for u in above if not box[u]["out"]]
        outs = [u for u in above if box[u]["out"]]
        if me["out"]:
            onward = [b for b, _, _ in outof.get(node, []) if not box[b]["out"]]
            if outs and not steps:
                kind[node], parent[node] = "reason", outs[0]
            elif steps:
                kind[node], parent[node] = "exclusion", steps[0]
            else:  # the arrow points from the exclusion to the next step
                before = [
                    u for b in onward for u, _, _ in into[b] if u != node and not box[u]["out"]
                ]
                kind[node], parent[node] = "exclusion", (before or [None])[0]
                if not before:
                    doubts.append(f"exclusion without a step before it: {me['label']}")
        elif steps:
            kind[node], parent[node] = "step", steps[0]
            if len(set(steps)) > 1:
                doubts.append(f"box with several steps before it: {me['label']}")
        elif outs and not rises(node, outs[0]) and (into.get(outs[0])):
            kind[node], parent[node] = "reason", outs[0]
        elif outs:
            above_out = [
                u for o in outs for u, _, _ in into.get(o, []) if not box[u]["out"] and u != node
            ]
            kind[node], parent[node] = "step", (above_out or [None])[0]
        else:
            kind[node], parent[node] = "step", None

    # Diamonds without a count, such as "Eligible?", are no boxes of the flow.
    gone = {
        n
        for n, me in box.items()
        if me["value"] is None and not me["items"] and kind[n] == "step" and n in outof
        if chart.shape.get(n) == "{"
    }

    def real(node):
        seen = set()
        while node in gone and node not in seen:
            seen.add(node)
            node = parent[node]
        return None if node in gone else node

    out = []

    def add(name, above, what, label, count):
        out.append(
            {"id": name, "parent": above, "kind": what, "label": label or name, "value": count}
        )

    for node, me in box.items():
        if node in gone:
            continue
        up = real(parent[node])
        name = prefix + node
        add(name, prefix + up if up else None, kind[node], me["label"], me["value"])
        for i, (label, count) in enumerate(me["items"], 1):
            if kind[node] == "step":
                what = "exclusion" if HAS_OUT.search(label) else "step"
            else:
                what = "reason"
            add(f"{name}.{i}", name, what, label, count)
    for i, item in enumerate(extra, 1):
        above = item["on"]
        while above and kind[above] != "step":
            above = parent[above]
        above = real(above)
        top = prefix + above if above else None
        same = [b for b in out if b["parent"] == top and b["kind"] == "exclusion"]
        open_ = [b for b in same if b["value"] is None]
        if len(open_) == 1 and item["value"] is not None:  # the arrow shows the total of a side box
            open_[0]["value"] = item["value"]
            open_[0]["label"] += " " + item["label"]
            continue
        name = f"{prefix}arrow{i}"
        add(name, top, "exclusion", item["label"], item["value"])
        for j, (label, count) in enumerate(item["items"], 1):
            add(f"{name}.{j}", name, "reason", label, count)

    seen = {b["value"] for b in out}
    for title in chart.titles.values():
        doubts += [
            f"count only in the title of a group: {title}"
            for _, n, _, _ in segments(title)
            if n is not None and n not in seen
        ]
    by_id = {b["id"]: b for b in out}
    for b in out:  # break circles, which only a faulty diagram can have
        seen, p = {b["id"]}, b["parent"]
        while p is not None and p not in seen:
            seen.add(p)
            p = by_id[p]["parent"]
        if p is not None:
            doubts.append(f"arrows in a circle at: {b['label']}")
            b["parent"] = None
    return out, doubts


def read(answer):
    """Return the flow in an answer, or None if it holds no flowchart that can be read.

    The result has ``boxes``, ``before`` and ``after`` (the text around the first diagram),
    ``diagrams`` (their number), ``doubts`` and ``syntax``.
    """
    answer = re.sub(r"(?s)<think>.*?</think>", "", answer or "")
    blocks = [m for m in BLOCK.finditer(answer) if START.match(re.sub(r"(?m)^\s*%%.*$", "", m[1]))]
    boxes, doubts, syntax = [], [], []
    for i, block in enumerate(blocks, 1):
        chart = Chart(re.sub(r"(?m)^\s*%%.*$", "", block[1]).lstrip())
        some, unsure = to_boxes(chart, f"{i}:" if len(blocks) > 1 else "")
        boxes, doubts, syntax = boxes + some, doubts + unsure, syntax + chart.syntax
    if not any(b["value"] is not None for b in boxes):
        return None
    after = BLOCK.sub(" ", answer[blocks[0].start() :])
    return {
        "boxes": boxes,
        "before": answer[: blocks[0].start()],
        "after": after,
        "diagrams": len(blocks),
        "doubts": doubts,
        "syntax": syntax,
    }


def main():
    """Print the boxes of one answer."""
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    flow = read(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if flow is None:
        sys.exit("no flowchart that can be read")
    for b in flow["boxes"]:
        place = f"{b['id']:12} <- {b['parent'] or '-':12}"
        print(f"{place} {b['kind']:9} {b['value']!s:>9}  {b['label']}")
    for kind in ("doubts", "syntax"):
        for line in flow[kind]:
            print(f"{kind}: {line}")


if __name__ == "__main__":
    main()
