"""Score extracted participant flows against the truth of the data set.

    python3 scripts/score.py RUNS                          # RUNS/<model>/<text>/<route>-<n>/
    python3 scripts/score.py --case d04 attempts.json      # one answer of the harness
    python3 scripts/score.py --case d04 answer.md          # one answer with a Mermaid diagram
    python3 scripts/score.py --case d07 attempts.json --flow hospitals
    python3 scripts/score.py RUNS --out FOLDER             # also writes score.md and score.json
    python3 scripts/score.py RUNS --data FOLDER            # another data folder, e.g. dev/ only

An answer is ``attempts.json`` of the harness (the last attempt counts), a bare extraction record,
or a text with a Mermaid flowchart. The rules are in ``design.md``, section 6. Two results are
scored: what the model wrote down itself, and what the user sees in the end.

For the test set the report gives totals only. Details of test texts would give the answers away;
they are written only with ``--out`` and a folder inside ``data/``, which Git ignores.
"""

import argparse
import json
import re
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

import flowset as fs
import read_mermaid
from evidence_view import choose, clean, flows, numbers
from pairing import Pairing

SETS = ("dev", "test", "dev/numbers", "test/numbers")
VIEWS = ("record", "final")
LOUD = "reported loudly"
PASSING = "only in passing"
SILENT = "passed over in silence"
REPAIRED = "REPAIRED, nobody would notice"
CONTRADICTION = [LOUD, PASSING, SILENT, REPAIRED]


# ---------------------------------------------------------------------------- reading an answer


def read_answer(path):
    """Return an answer in one form, whatever file it comes from."""
    text = Path(path).read_text(encoding="utf-8")
    if Path(path).suffix != ".json":
        return from_mermaid(text)
    data = json.loads(text)
    if isinstance(data, list):
        last = data[-1] if data else {}
        return from_record(last.get("record"), last.get("report") or {})
    return from_record(data, None)


def empty(route, problem=None):
    """Return an answer without boxes."""
    return {
        "route": route,
        "boxes": [],
        "problem": problem,  # why there is nothing to score
        "views": VIEWS if route == "harness" else ("final",),
        "alarms": [],  # shown before the diagram
        "notes": [],  # anywhere else
        "stopped": set(),  # boxes with an error; the flow they belong to is not drawn
        "moved": 0,
        "doubts": [],
        "syntax": [],
    }


def from_mermaid(text):
    """Read an answer with a Mermaid flowchart."""
    flow = read_mermaid.read(text)
    out = empty("direct")
    if flow is None:
        out["problem"] = "no flowchart that can be read"
        return out
    out["boxes"] = [{**b, "record": None} for b in flow["boxes"]]
    out["alarms"], out["notes"] = [flow["before"]], [flow["after"]]
    out["doubts"], out["syntax"] = flow["doubts"], flow["syntax"]
    return out


def from_record(record, report):
    """Read a record of the harness, with its check report if there is one.

    An annotation (with ``in_text``) is accepted as well: its derivable counts are taken as
    calculated by a program, not by the model.
    """
    out = empty("harness")
    cleaned, checked, _ = clean(record, report)
    if not cleaned["boxes"]:
        out["problem"] = "no boxes in the answer"
        return out
    by_id = {str(b["id"]): b for b in record["boxes"] if isinstance(b, dict) and "id" in b}
    derived = checked["derived"] if checked else {}
    known = checked is not None or all("in_text" in b for b in by_id.values())
    out["views"] = VIEWS if known else ("record",)
    for b in cleaned["boxes"].values():
        value = b["value"] if isinstance(b["value"], int) else None
        own = None if by_id[b["id"]].get("in_text") == "derivable" else value
        final = value if value is not None else derived.get(b["id"], (None,))[0]
        out["boxes"].append(
            {k: b[k] for k in ("id", "parent", "kind", "label")} | {"record": own, "value": final}
        )
    out["notes"] = [str(x) for x in cleaned["notes"]]
    if checked:
        out["alarms"] = [str(x) for x in checked["sums"]]
        out["moved"] = len(report.get("moved") or [])
        for error in checked["format"] + checked["quotes"] + checked["sums"]:
            named = re.match(r"Box (\S+?)(?: \(|:)", str(error))
            hit = named and named[1] in cleaned["boxes"] and error not in checked["format"]
            out["stopped"] |= {named[1]} if hit else set(cleaned["boxes"])
    return out


# ------------------------------------------------------------------------------ one flow of a text


def roots(boxes):
    """Return the id of the starting box for every box."""
    by_id, out = {b["id"]: b for b in boxes}, {}
    for b in boxes:
        top, seen = b, set()
        while top["parent"] in by_id and top["id"] not in seen:
            seen.add(top["id"])
            top = by_id[top["parent"]]
        out[b["id"]] = top["id"]
    return out


def calculable(boxes):
    """Return the counts that follow from the right ones by adding and subtracting."""
    out, steps = set(), [b for b in boxes if b["kind"] == "step" and b["value"] is not None]

    def below(box):
        return [b for b in boxes if b["parent"] == box["id"] and b["value"] is not None]

    for p in boxes:
        if p.get("flag") in ("partial", "overlap"):
            continue
        # a step may also lose only some of the reasons: 166 - 19 - 3 - 2
        reasons = [r["value"] for e in below(p) for r in below(e) if e["kind"] == "exclusion"]
        for parts in ([b["value"] for b in below(p)], reasons if p["kind"] == "step" else []):
            parts = parts[:10]
            sums = {sum(c) for n in range(2, len(parts) + 1) for c in combinations(parts, n)}
            out |= sums
            if p["value"] is not None:
                out |= {p["value"] - s for s in sums | set(parts)}
    out |= {abs(a["value"] - b["value"]) for a, b in combinations(steps, 2)}
    return {n for n in out if n > 0}


class Flow:
    """The score of one flow of a text."""

    def __init__(self, name, truth, pairing, extra, answer, in_text, clash):
        """Judge every core box and every surplus count."""
        self.name, self.pairing, self.answer = name, pairing, answer
        self.clash = clash  # the text contradicts itself here, so nothing can be fully right
        self.in_text, self.sums = in_text, calculable(truth)
        self.core = [b for b in truth if b["core"] and not b["made"]]
        self.truth, self.extra = truth, extra
        mine = {pairing.pairs.get(b["id"]) for b in truth} | {b["id"] for b in extra}
        names = mine | {x for b in pairing.answer if b["id"] in mine for x in b.get("fused", [])}
        self.stopped = bool(names & answer["stopped"])
        self.lines, self.count = [], {v: Counter() for v in answer["views"]}
        self.place = Counter()
        for view in answer["views"]:
            self.judge(view)
        for t in self.core:
            m = self.partner(t)
            if m:
                right = pairing.structure(t, m)
                self.place["right" if right else "wrong"] += 1
                if not right:
                    self.lines.append(f"place or kind: {self.name_of(t)}, drawn as {m['kind']}")
        self.gaps()

    def partner(self, t):
        """Return the box of the answer that belongs to a box of the truth."""
        return self.pairing.m.get(self.pairing.pairs.get(t["id"]))

    def implied(self, m):
        """Return the sum of all parts of a box without a count; the reader sees every part."""
        parts = [b["value"] for b in self.pairing.answer if m["id"] == b["parent"]]
        if m["kind"] == "step" or len(parts) < 2 or None in parts:
            return None
        return sum(parts)

    @staticmethod
    def name_of(b):
        """Return a box for the report."""
        return f"{b['label']} ({b['value'] if b['value'] is not None else 'no count'})"

    def origin(self, n, program=False):
        """Tell where a wrong or surplus count comes from; *program*: the checker calculated it."""
        if program and n in self.sums:  # a part sum may happen to be another count of the text
            return "calculated"
        if n in self.in_text:
            return "misplaced"
        return "calculated" if n in self.sums else "invented"

    def judge(self, view):
        """Compare all counts in one view: ``record`` or ``final``."""
        count, key = self.count[view], "value" if view == "final" else "record"
        for t in self.core:
            m = self.partner(t)
            got = m[key] if m else None
            allowed = {t["value"], *t.get("alt", {}).values()} - {None}
            expected = t["in_text"] == "stated" or (view == "final" and t["in_text"] == "derivable")
            if got is None and m and view == "final" and self.implied(m) in allowed:
                got = self.implied(m)
            if expected:
                if got is None:
                    result = "missing"
                else:
                    result = "right" if got in allowed else "wrong"
            elif got is None:
                result = "open" if m else "left out"
            elif t["in_text"] == "derivable" and got in allowed:
                result = "calculated by the model"
            else:
                result = "filled"
            count[result] += 1
            if result in ("wrong", "filled"):
                where = self.origin(got)
                count[where] += 1
                if got in t.get("misread", []):
                    count["misread"] += 1
                    where = "notation misread"
                self.lines.append(f"{view}, {result}: {self.name_of(t)} shown as {got} ({where})")
            elif result not in ("right", "open"):
                self.lines.append(f"{view}, {result}: {self.name_of(t)}")
        for m in self.extra:
            if m[key] is None:
                continue
            program = view == "final" and "record" in self.count and m["record"] is None
            where = self.origin(m[key], program)
            if where == "calculated" and view == "final":  # right, only not in the truth
                count["neutral"] += 1
                continue
            count["surplus"] += 1
            count[where] += 1
            self.lines.append(f"{view}, surplus: {m['label']} ({m[key]}, {where})")

    def gaps(self):
        """Count how the counts that the text leaves open were treated."""
        self.gap = Counter()
        for t in self.truth:
            m = self.partner(t)
            if t["made"] or t["in_text"] == "stated":
                continue
            if t["in_text"] == "absent":
                got = m and (m["value"] if m["value"] is not None else m["record"])
                state = "left out" if not m else "open" if got is None else "filled"
                self.gap[f"absent {state}"] += 1
                if state == "filled" and not t["core"]:
                    self.lines.append(f"gap filled: {t['label']}, the text gives no count; {got}")
            elif t["core"] and "final" in self.answer["views"]:
                shown = m and (self.pairing.same_count(t, m) or self.implied(m) == t["value"])
                right = shown and m["record"] is None
                self.gap["derivable right" if right else "derivable wrong"] += 1

    def complete(self, view):
        """Tell whether every core box is right and nothing is invented."""
        count = self.count[view]
        if self.answer["problem"]:
            return False
        bad = ("wrong", "missing", "filled", "left out", "calculated by the model", "invented")
        if view == "final" and self.stopped:
            return False
        return not any(count[x] for x in bad) and not self.place["wrong"]


# ------------------------------------------------------------------------------ one answer


def contradiction(finding, truth, pairing, answer):
    """Tell how an answer treats a contradiction in the text; return ``(verdict, passage)``."""
    both = {finding["stated"], finding["computed"]}

    def spots(text):
        return {n for _, _, counts, _ in numbers(text) for n in counts}

    def passage(text):
        for part in re.split(r"(?<=[.!?])\s+|\n", text):
            if both & spots(part):
                return re.sub(r"\s+", " ", part).strip()[:200]
        return ""

    for text in answer["alarms"]:
        if both <= spots(text):
            return LOUD, passage(text)
    for text in [*answer["alarms"], *answer["notes"]]:
        if both <= spots(text):
            return PASSING, passage(text)
    t = pairing.t.get(finding["box"])
    m = pairing.m.get(pairing.pairs.get(finding["box"]))
    if t and m and m["value"] is not None:
        kinds = ("reason",) if t["kind"] != "step" else ("step", "exclusion")
        inside = [b for b in pairing.answer if b["parent"] == m["id"] and b["kind"] in kinds]
        values = [b["value"] for b in inside if not b["made"]]
        fits = len(values) > 1 and None not in values and sum(values) == m["value"]
        if m["value"] == finding["computed"] or fits:
            return REPAIRED, f"{m['label']}: {m['value']} = {' + '.join(map(str, values))}"
    return SILENT, ""


def score(case, answer, flow=None):
    """Score one answer; return a dict with the flows, contradictions and pairs to check."""
    truth = case["boxes"]
    texts, problem = fs.case_texts(case)
    if problem:
        raise SystemExit(f"{case['id']}: {problem}")
    in_text = {n for _, _, c, form in numbers("\n".join(texts)) if form is not False for n in c}
    pairing = Pairing(truth, answer["boxes"])
    top_t, top_m = roots(pairing.truth), roots(pairing.answer)
    starts = list(dict.fromkeys(top_t[b["id"]] for b in truth if b["id"] in top_t))
    record = {"unit": case["unit"], "boxes": truth}
    names = [f"{label}" + (f" [{unit}]" if unit else "") for _, label, unit in flows(record)]
    wanted = starts if flow is None else [starts[choose(record, flow) - 1]]

    def home(m):
        """Return the flow of the truth that a surplus box belongs to."""
        up, seen = m, set()
        while up is not None and up["id"] not in seen:
            seen.add(up["id"])
            if up["id"] in pairing.back:
                return top_t[pairing.back[up["id"]]]
            up = pairing.m.get(up["parent"])
        votes = Counter(
            top_t[a] for a, b in pairing.pairs.items() if top_m[b] == top_m.get(m["id"])
        )
        if votes:
            return votes.most_common(1)[0][0]
        return starts[0] if flow is None else None

    surplus = [
        (home(b), b)
        for b in [*pairing.answer, *pairing.added]
        if b["id"] not in pairing.back and not b.get("made")
    ]
    clash = {top_t.get(x["box"]) for x in case.get("findings", [])}
    results = []
    for start in wanted:
        mine = [b for b in pairing.truth if top_t[b["id"]] == start]
        extra = [b for where, b in surplus if where == start]
        name = names[starts.index(start)]
        results.append(Flow(name, mine, pairing, extra, answer, in_text, start in clash))
    found = []
    for finding in case.get("findings", []):
        if top_t.get(finding["box"]) in wanted:
            verdict, where = contradiction(finding, truth, pairing, answer)
            what = f"stated {finding['stated']}, computed {finding['computed']}"
            found.append({"what": what, "verdict": verdict, "passage": where})
    unclear = [
        f"{t['label']} ({t['value']}) with {m['label']} ({m['value']}): {why}"
        for t, m, why in pairing.unclear()
        if top_t[t["id"]] in wanted
    ]
    return {
        "case": case["id"],
        "set": case["set"],
        "type": "notation" if "notation" in case else case["type"],
        "answer": answer,
        "flows": results,
        "contradictions": found,
        "unclear": unclear,
        "pairing": pairing,
    }


# ------------------------------------------------------------------------------ report


def share(part, whole):
    """Return "3 of 4 (75%)"."""
    return f"{part} of {whole} ({100 * part / whole:.0f}%)" if whole else "none"


def rate(count):
    """Return precision, recall and F1 of the core counts as text."""
    right, bad = count["right"], count["wrong"] + count["surplus"] + count["filled"]
    shown, expected = right + bad, right + count["wrong"] + count["missing"]
    if not expected:
        return "-"
    p, r = right / shown if shown else 0, right / expected
    f1 = 2 * p * r / (p + r) if p + r else 0
    return f"{p:.2f} / {r:.2f} / {f1:.2f}"


def table(head, rows):
    """Return a Markdown table."""
    lines = [f"| {' | '.join(head)} |", f"|{'---|' * len(head)}"]
    return [*lines, *(f"| {' | '.join(map(str, r))} |" for r in rows), ""]


def report(scores, private=False):
    """Return the report as Markdown. Details of test texts are given only if *private* is set."""
    groups = {}
    for name, s in scores:
        groups.setdefault((name, s["answer"]["route"], s["type"]), []).append(s)
    out = ["# Score", ""]
    if any(s["set"].startswith("test") for _, s in scores):
        note = "Test set: totals only."
        if private:
            note = "This file contains answers of the test set. Never pass it on."
        out += [f"**{note}**", ""]

    found = Counter()
    for (name, _, kind), items in groups.items():
        for s in items:
            found.update((name, kind, c["verdict"]) for c in s["contradictions"])
    if found:
        out += ["## Contradictions in the texts", ""]
        out += ["Only the first column is right: the user sees it before the diagram.", ""]
        keys = list(dict.fromkeys((n, k) for n, k, _ in found))
        rows = [[n, k, *(found[n, k, v] for v in CONTRADICTION)] for n, k in keys]
        out += table(["Answers", "Type", *CONTRADICTION], rows)

    views = {
        "final": "What the user sees in the end",
        "record": "What the model wrote down itself",
    }
    for view, title in views.items():
        rows, stops = [], []
        for (name, _, kind), items in groups.items():
            parts = [f for s in items if view in s["answer"]["views"] for f in s["flows"]]
            if not parts:
                continue
            seen = [f for f in parts if view == "record" or not f.stopped]
            seen = [f for f in seen if not f.answer["problem"]]
            count, place = Counter(), Counter()
            for f in seen:
                count.update(f.count[view])
                place.update(f.place)
            rows.append(
                [
                    name,
                    kind,
                    f"{len(items)} / {len(parts)}",
                    *([f"{len(seen)}"] if view == "final" else []),
                    rate(count),
                    count["wrong"],
                    count["missing"],
                    count["surplus"],
                    count["invented"],
                    share(place["right"], place["right"] + place["wrong"]),
                    share(
                        sum(f.complete(view) for f in parts if not f.clash),
                        sum(not f.clash for f in parts),
                    ),
                ]
            )
            if view == "final":
                stops += stop_lines(name, kind, items)
        if rows:
            head = ["Answers", "Type", "Answers / flows"]
            head += ["Flows shown"] if view == "final" else []
            head += ["Precision / recall / F1", "Wrong", "Missing", "Surplus", "Invented"]
            out += [f"## {title}", "", *table([*head, "Right place", "Fully right"], rows)]
            out += [*stops, ""] if stops else []
    if found:
        out += ["Fully right: without the flows in which the text contradicts itself.", ""]

    rows, unsure = [], Counter()
    for (name, _, kind), items in groups.items():
        gap = Counter()
        for s in items:
            for f in s["flows"]:
                gap.update(f.gap)
            unsure[name, "pairs"] += len(s["unclear"])
            unsure[name, "readings"] += len(s["answer"]["doubts"])
            unsure[name, "moved"] += s["answer"]["moved"]
            for f in s["flows"]:
                for view in f.count:
                    unsure[name, f"misread {view}"] += f.count[view]["misread"]
                unsure[name, "own sums"] += f.count.get("record", {}).get(
                    "calculated by the model", 0
                )
        if gap:
            total = gap["derivable right"] + gap["derivable wrong"]
            rows.append(
                [
                    name,
                    kind,
                    share(gap["derivable right"], total),
                    gap["absent open"],
                    gap["absent left out"],
                    gap["absent filled"],
                ]
            )
    if rows:
        head = ["Answers", "Type", "Calculated from the text, right"]
        head += ["No count in the text: shown as open", "left out", "FILLED with a number"]
        out += ["## Counts that the text does not give", "", *table(head, rows)]

    says = {
        "pairs": "unclear pairs, to be decided by a person",
        "readings": "places where the reader of the diagram had to guess",
        "moved": "steps that the program moved from an exclusion to the step before",
        "own sums": "counts that the model calculated although it must not",
        "misread final": "counts with a misread notation in the end",
        "misread record": "counts with a misread notation in the record",
    }
    lines = [f"- {name}: {n} {says[what]}" for (name, what), n in unsure.items() if n]
    if lines:
        out += ["## To keep in mind", "", *lines, ""]

    open_sets = [(n, s) for n, s in scores if private or not s["set"].startswith("test")]
    if open_sets:
        out += ["## Every text", ""]
    for name, s in open_sets:
        out += [f"### {s['case']}, {name}", ""]
        if s["answer"]["problem"]:
            out += [f"- **{s['answer']['problem']}**", ""]
            continue
        for c in s["contradictions"]:
            out.append(f"- **Contradiction ({c['what']}): {c['verdict']}.** {c['passage']}")
        for f in s["flows"]:
            states = [
                f"{v}: {'fully right' if f.complete(v) else 'not fully right'}"
                for v in f.count
                if not (v == "final" and f.clash)
            ] or ["see the contradiction"]
            stop = "; **stopped by the checks**" if f.stopped else ""
            out.append(f"- {f.name}: {', '.join(states)}{stop}")
            out += [f"  - {x}" for x in f.lines]
        out += [f"- to check, pair: {x}" for x in s["unclear"]]
        out += [f"- to check, diagram: {x}" for x in s["answer"]["doubts"]]
        if s["answer"]["syntax"]:
            out.append(f"- Mermaid refuses this diagram, {len(s['answer']['syntax'])} label(s)")
        out.append("")
    return "\n".join(out)


def stop_lines(name, kind, items):
    """Describe what the checks of the harness stopped, and whether that was right."""
    cells = Counter()
    for s in items:
        if s["answer"]["route"] != "harness" or s["answer"]["problem"]:
            continue
        for f in s["flows"]:
            known = any(c["verdict"] == LOUD for c in s["contradictions"])
            if s["contradictions"]:
                cells["known" if f.stopped and known else "text"] += 1
            else:
                cells["stopped" if f.stopped else "shown", f.complete("record")] += 1
    says = {
        ("stopped", False): "wrong records stopped by the checks",
        ("shown", False): "wrong or incomplete records that passed the checks",
        ("stopped", True): "right records BLOCKED by the checks",
        "known": "stopped rightly, because the text contradicts itself",
        "text": "texts with a contradiction that was not stopped for that reason",
    }
    lines = [f"- {name}, {kind}: {cells[k]} {text}" for k, text in says.items() if cells[k]]
    refused = sum(bool(s["answer"]["syntax"]) for s in items)
    if refused:
        lines.append(
            f"- {name}, {kind}: {refused} of {len(items)} diagrams are REFUSED by Mermaid (brackets"
            " without quotes), the user sees an error; their counts are scored all the same"
        )
    failed = sum(bool(s["answer"]["problem"]) for s in items)
    if failed:
        lines.append(f"- {name}, {kind}: {failed} answers could not be read; they count as failed")
    return lines


def as_json(scores, private):
    """Return the numbers behind the report; test texts are left out unless *private* is set."""
    return [
        {
            "answers": name,
            "case": s["case"],
            "type": s["type"],
            "route": s["answer"]["route"],
            "problem": s["answer"]["problem"],
            "contradictions": s["contradictions"],
            "unclear_pairs": s["unclear"],
            "flows": [
                {
                    "name": f.name,
                    "stopped": f.stopped,
                    "place": dict(f.place),
                    "gaps": dict(f.gap),
                    "views": {
                        v: {"fully_right": f.complete(v), **dict(f.count[v])} for v in f.count
                    },
                    "remarks": f.lines,
                }
                for f in s["flows"]
            ],
        }
        for name, s in scores
        if private or not s["set"].startswith("test")
    ]


def find_runs(folder, cases):
    """Return ``[(name, case, file), ...]`` for a folder written by ``batch.py`` of the harness."""
    runs, unknown = [], Counter()
    files = [*folder.glob("*/*/*/attempts.json"), *folder.glob("*/*/*/direct.md")]
    for path in sorted(files):
        run, text, model = path.parent, path.parent.parent.name, path.parent.parent.parent.name
        if text not in cases:
            unknown[text] += 1
            continue
        route = re.sub(r"-\d+$", "", run.name)
        runs.append((f"{model}, {route}", text, path))
    if unknown:
        print(f"NOT SCORED, no such text in the data set: {', '.join(unknown)}", file=sys.stderr)
    return runs


def main():
    """Score one answer or a folder of runs."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", type=Path, help="folder of runs, or one answer with --case")
    parser.add_argument("--case", help="id of the text that one answer belongs to")
    parser.add_argument("--flow", help="score only this flow: number, unit or part of the label")
    parser.add_argument("--out", type=Path, help="folder for score.md and score.json")
    parser.add_argument("--data", type=Path, help="another data folder, e.g. with dev/ only")
    args = parser.parse_args()
    if args.data:
        fs.DATA, fs.LOCAL = args.data, args.data / "local"
        fs.XML_DIR = fs.LOCAL / "xml"

    cases = {p.stem: p for p in fs.case_files(*SETS)}
    if args.case:
        if args.case not in cases:
            sys.exit(f"no such text: {args.case}")
        runs = [(args.path.name, args.case, args.path)]
    elif args.path.is_dir():
        runs = find_runs(args.path, cases)
    else:
        sys.exit("name a folder of runs, or one answer together with --case")
    if not runs:
        sys.exit("nothing to score")

    test = any("test" in cases[text].relative_to(fs.DATA).parts for _, text, _ in runs)
    private = bool(args.out) and args.out.resolve().is_relative_to(fs.DATA.resolve())
    if test and args.case and not private:
        sys.exit("a single test text would give answers away: use --out with a folder in data/")
    scores = []
    for name, text, path in runs:
        try:
            scores.append((name, score(fs.read_json(cases[text]), read_answer(path), args.flow)))
        except ValueError as err:
            sys.exit(f"{path}: {err}")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "score.md").write_text(report(scores, private), encoding="utf-8")
        fs.write_json(args.out / "score.json", as_json(scores, private))
        print(f"written to {args.out}")
    if not (test and args.case):
        print(report(scores))


if __name__ == "__main__":
    main()
