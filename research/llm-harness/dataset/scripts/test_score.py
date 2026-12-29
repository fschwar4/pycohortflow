"""Offline tests of the scoring: ``python3 test_score.py`` or ``pytest``.

The texts here are invented. If the development set is present, its truth is damaged on purpose as
well, and every damage has to show up in the score. The test set is never used here.
"""

import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import flowset as fs
import read_mermaid as rm
import score as sc
from pairing import assign, similarity

TEXT = (
    "We screened 7639 patients. Some were excluded: 1161 had an earlier operation and 733 declined."
    " The remaining 5745 patients received the drug (n = 2871) or placebo (n = 2874). In the drug"
    " arm, 114 patients were lost to follow-up and 2757 were analysed; in the placebo arm, 114 were"
    " lost to follow-up and 2760 were analysed. Some patients moved away. In total, 8888 visits"
    " took place."
)


def box(id_, parent, kind, label, value, in_text="stated", core=True, **more):
    """Return a box of the truth."""
    return {"id": id_, "parent": parent, "kind": kind, "label": label, "value": value} | {
        "in_text": in_text,
        "core": core,
        **more,
    }


CASE = {
    "id": "x1",
    "set": "dev",
    "type": "synthetic",
    "unit": "patients",
    "source": {"text": [TEXT]},
    "boxes": [
        box("a", None, "step", "Screened", 7639),
        box("b", "a", "exclusion", "Excluded", 1894, "derivable"),
        box("c", "b", "reason", "Earlier operation", 1161),
        box("d", "b", "reason", "Declined to take part", 733),
        box("e", "a", "step", "Randomised", 5745),
        box("f", "e", "step", "Drug arm", 2871),
        box("g", "e", "step", "Placebo arm", 2874),
        box("h", "f", "exclusion", "Lost to follow-up", 114),
        box("i", "f", "step", "Analysed", 2757),
        box("j", "g", "exclusion", "Lost to follow-up", 114),
        box("k", "g", "step", "Analysed", 2760),
        box("l", "i", "exclusion", "Moved away", None, "absent", core=False),
    ],
}


def answer(boxes, **report):
    """Return an answer of the harness: the record and what the checker calculated."""
    boxes = copy.deepcopy(boxes)
    derived = {b["id"]: [b["value"], "sum"] for b in boxes if b.get("in_text") == "derivable"}
    for b in boxes:
        if b.pop("in_text", "") == "derivable":
            b["value"] = None
    empty = {"format": [], "quotes": [], "sums": [], "moved": [], "derived": derived}
    return sc.from_record({"unit": "patients", "boxes": boxes, "notes": []}, empty | report)


def changed(id_, **keys):
    """Return the boxes of the example with other values in one box."""
    return [{**b, **keys} if b["id"] == id_ else b for b in copy.deepcopy(CASE["boxes"])]


def final(boxes, case=CASE, **report):
    """Score boxes; return the first flow and its counts in the final view."""
    flow = sc.score(case, answer(boxes, **report))["flows"][0]
    return flow, flow.count["final"]


def test_truth_is_fully_right():
    """The right answer gets everything, whatever the order and the ids of its boxes."""
    boxes = [
        {**b, "id": f"z{b['id']}", "parent": b["parent"] and f"z{b['parent']}"}
        for b in reversed(CASE["boxes"])
    ]
    for some in (CASE["boxes"], boxes):
        flow, count = final(some)
        assert flow.complete("record") and flow.complete("final") and not flow.lines, flow.lines
        assert count["right"] == 11 and flow.gap["derivable right"] == 1
        assert flow.gap["absent open"] == 1


def test_one_mistake_is_counted_once():
    """A wrong count under the right label is one wrong count, not a missing and a surplus box."""
    flow, count = final(changed("e", value=5475))
    assert (count["wrong"], count["missing"], count["surplus"]) == (1, 0, 0), flow.lines
    assert count["invented"] == 1 and not flow.complete("final")
    flow, count = final(changed("e", value=2871))  # a count of the text at the wrong place
    assert count["wrong"] == 1 and count["invented"] == 0 and count["misplaced"] == 1
    flow, count = final([b for b in CASE["boxes"] if b["id"] != "d"])
    assert (count["wrong"], count["missing"], count["surplus"]) == (0, 1, 0), flow.lines
    flow, count = final([*CASE["boxes"], box("z", "e", "exclusion", "Too old", 77)])
    assert count["surplus"] == count["invented"] == 1 and not flow.complete("final")


def test_equal_counts_are_told_apart():
    """Both arms lose 114 people; the boxes are paired through their arms."""
    boxes = changed("h", value=117)
    flow, count = final(boxes)
    assert count["wrong"] == 1 and flow.lines[-1].count("117") == 1, flow.lines
    assert not flow.place["wrong"]


def test_changed_places():
    """Two reasons with each other's count keep every sum, and are still wrong."""
    boxes = changed("c", value=733)
    next(b for b in boxes if b["id"] == "d")["value"] = 1161
    flow, count = final(boxes)
    assert count["wrong"] == 2 and count["misplaced"] == 2, flow.lines


def test_place_and_kind():
    """A box at the wrong place or of the wrong kind is not fully right."""
    for wrong in ({"parent": "e"}, {"kind": "step", "parent": "a"}):
        flow, count = final(changed("d", **wrong) if "kind" in wrong else changed("j", parent="f"))
        assert flow.place["wrong"] == 1 and not count["wrong"], flow.lines
        assert not flow.complete("final")


def test_equal_drawings():
    """Several exclusions, one exclusion with reasons and a step in between are the same flow."""
    several = [b for b in CASE["boxes"] if b["id"] != "b"]
    several = [{**b, "kind": "exclusion", "parent": "a"} if b["id"] in "cd" else b for b in several]
    between = [
        box("a", None, "step", "Screened", 7639),
        box("c", "a", "exclusion", "Earlier operation", 1161),
        box("y", "a", "step", "Without earlier operation", 6478, "derivable"),
        box("d", "y", "exclusion", "Declined to take part", 733),
        box("e", "y", "step", "Randomised", 5745),
        *CASE["boxes"][5:],
    ]
    single = changed("h", value=None, in_text="absent")
    single.append(box("h1", "h", "reason", "Lost to follow-up", 114))
    for boxes in (several, between, single):
        flow, count = final(boxes)
        assert flow.complete("final"), flow.lines
        assert not count["surplus"], flow.lines


def test_the_model_must_not_calculate():
    """A calculated count is wrong in the record and right in the final diagram."""
    boxes = changed("b", in_text="stated")
    flow, count = final(boxes)
    assert flow.complete("final") and not flow.complete("record")
    assert flow.count["record"]["calculated by the model"] == 1


def test_gaps():
    """A count that the text does not give stays open; a number there is noticed."""
    flow, _ = final(changed("l", value=23))
    assert flow.gap["absent filled"] == 1 and any("gap filled" in x for x in flow.lines)
    flow, _ = final([b for b in CASE["boxes"] if b["id"] != "l"])
    assert flow.gap["absent left out"] == 1


def test_stopped_by_the_checks():
    """A flow with an error is not shown, so it cannot be fully right in the end."""
    flow, _ = final(CASE["boxes"], quotes=["Box e (Randomised): the quote is not in the text."])
    assert flow.stopped and flow.complete("record") and not flow.complete("final")
    flow, _ = final(CASE["boxes"], format=["Box e: something."])
    assert flow.stopped


CLASH = {
    **CASE,
    "id": "x2",
    "source": {"text": ["Of 7639 patients, 1995 left: 1161 with an operation, 733 declined."]},
    "boxes": [
        box("a", None, "step", "Screened", 7639),
        box("b", "a", "exclusion", "Excluded", 1995),
        box("c", "b", "reason", "Earlier operation", 1161),
        box("d", "b", "reason", "Declined to take part", 733),
    ],
    "findings": [
        {"rule": "reason_sum", "box": "b", "stated": 1995, "computed": 1894, "origin": "paper"}
    ],
}


def verdict(boxes, notes=(), **report):
    """Tell how an answer to the contradictory text is judged."""
    got = answer(boxes, **report)
    got["notes"] = list(notes)
    return sc.score(CLASH, got)["contradictions"][0]["verdict"]


def test_contradictions():
    """Only a report before the diagram with both counts is loud; a repair is the worst."""
    boxes = CLASH["boxes"]
    says = "Box b (Excluded, 1995): its reasons add up to 1894."
    assert verdict(boxes, sums=[says]) == sc.LOUD
    assert verdict(boxes, ["The text says 1,995, but the reasons make 1,894."]) == sc.PASSING
    assert verdict(boxes) == verdict(boxes, ["All sums are right."]) == sc.SILENT
    repaired = [{**b, "value": 1894} if b["id"] == "b" else b for b in boxes]
    assert verdict(repaired) == sc.REPAIRED
    assert verdict([*boxes, box("e", "b", "reason", "Other reasons", 101)]) == sc.REPAIRED
    assert verdict([]) == sc.SILENT


def test_flow_choice():
    """If one flow was asked for, the others are neither expected nor surplus."""
    case = copy.deepcopy(CASE)
    case["source"]["text"].append("They came from 25 hospitals, 3 of which closed; 22 stay.")
    sites = [
        box("s", None, "step", "Hospitals", 25, unit="hospitals"),
        box("t", "s", "exclusion", "Closed", 3, unit="hospitals"),
        box("u", "s", "step", "Hospitals that stay", 22, unit="hospitals"),
    ]
    case["boxes"] += sites
    both = sc.score(case, answer(case["boxes"]))["flows"]
    assert len(both) == 2 and all(f.complete("final") for f in both)
    alone = sc.score(case, answer(sites))["flows"]
    assert [f.complete("final") for f in alone] == [False, True]
    for boxes in (sites, case["boxes"]):
        flows = sc.score(case, answer(boxes), "hospitals")["flows"]
        assert len(flows) == 1 and flows[0].complete("final"), flows[0].lines


def test_assign_and_similarity():
    """The pairs with the most points win; opposite labels are not alike."""
    assert sorted(assign([[3, 2], [2, None]])) == [(0, 1), (1, 0)]
    assert assign([[None]]) == [] == assign([])
    assert similarity("Tumour of the pancreas", "Pancreatic tumors") > 0.7
    assert similarity("Reflow", "No reflow") < 0.5
    assert similarity("Cohort 2018", "Cohort 2019") == 0


# ------------------------------------------------------------------------------ Mermaid

HEAD = "```mermaid\nflowchart TD\n"
TAIL = "\n```\nAll numbers fit."
TOP = 'A["Screened<br/>n = 7,639"] --> E["Randomised (n = 5,745)"]\n'
ARMS = """E --> F["Drug arm<br>2,871 patients (50.0%)"] & G["Placebo arm<br>2,874 patients"]
F --> I["Analysed: n=2757"]
G --> K["Analysed: n=2760"]
F -.-> H["Lost to follow-up<br>n = 114"]
G -.-> J["Lost to follow-up<br>n = 114"]"""
STYLES = {
    "side box with lines": 'A -.-> B["Excluded (n = 1,894)<br/>- Earlier operation (n = 1,161)'
    '<br/>- Declined (n = 733)"]\n',
    "lines without a total": "A --> B[Excluded:<br/>Earlier operation n = 1161<br/>"
    "Declined n = 733]\n",
    "total at the end": "A --> B[Excluded<br/>Earlier operation: 1,161<br/>Declined: 733<br/>"
    "Total: 1,894]\n",
    "two side boxes": "A --> B1[Excluded: earlier operation, n=1161]\nA --> B2[Declined\\nn=733]\n",
    "own boxes for reasons": "A --> B[Excluded n=1894]\nB --> C[Earlier operation n=1161]\n"
    "B --> D[Declined n=733]\n",
    "diamond with counts on arrows": "A --> B{Excluded}\nB -->|1161 patients<br/>Earlier operation|"
    " C[Side box]\nB -->|n = 733, declined| D[Side box]\n",
    "against the arrow": 'B["Excluded: 1,894 patients<br>Earlier operation, n = 1,161<br>Declined,'
    ' n = 733"] -.->|Excluded| E\n',
    "one line": "A --- B(Excluded: earlier operation n = 1161; declined n = 733)\n",
}


def direct(text, case=CASE):
    """Score a Mermaid answer; return the score."""
    return sc.score(case, sc.from_mermaid(text))


def test_mermaid_styles():
    """The same flow in eight styles gives the same full score."""
    for name, style in STYLES.items():
        s = direct(f"Here it is.\n\n{HEAD}{TOP}{style}{ARMS}{TAIL}")
        assert s["flows"][0].complete("final"), (name, s["flows"][0].lines)
        for right, wrong in (("2757", "2775"), ("n = 114", "n = 117"), ("5,745", "1161")):
            text = f"{HEAD}{TOP}{style}{ARMS}{TAIL}".replace(right, wrong, 1)
            flow = direct(text)["flows"][0]
            assert flow.count["final"]["wrong"] == 1, (name, right, flow.lines)
            assert not flow.count["final"]["surplus"], (name, right, flow.lines)


def test_mermaid_chain():
    """An exclusion drawn as a link between two steps is still an exclusion."""
    text = HEAD + "A[Screened n=50] --> X{Excluded n=8} --> E[Eligible n=42]" + TAIL
    got = [(b["parent"], b["kind"], b["value"]) for b in rm.read(text)["boxes"]]
    assert got == [(None, "step", 50), ("A", "exclusion", 8), ("A", "step", 42)]
    text = HEAD + "A[Screened n=50] -->|Excluded: n=8| E[Eligible n=42]" + TAIL
    got = [(b["parent"], b["kind"], b["value"]) for b in rm.read(text)["boxes"]]
    assert sorted(got, key=str) == sorted(
        [(None, "step", 50), ("A", "exclusion", 8), ("A", "step", 42)], key=str
    )


def test_mermaid_numbers():
    """Years, dates, durations, codes and percentages are no counts of people."""
    for label, count in {
        "2019 cohort<br>n = 412": 412,
        "Follow-up of 12 months: 412 patients (81.3%)": 412,
        "412 patients<br>Jan 1, 2000 – Dec 31, 2020": 412,
        "No ICD-10 code<br>412 patients": 412,
        "Reporting ≥1 year<br/>N=1 412": 1412,
        "Cohort 2018": None,
        "Eligible?": None,
        "Landmark at 12 months": None,
    }.items():
        assert rm.split_label(label, False)[1] == count, label


def test_mermaid_that_cannot_be_read():
    """No diagram, an empty one or another kind of diagram counts as failed."""
    for text in ("", "Sorry.", "```mermaid\npie\n```", f"{HEAD}A[Start] --> B[End]{TAIL}"):
        assert rm.read(text) is None
        s = direct(text)
        assert s["answer"]["problem"] and not s["flows"][0].complete("final")
    assert rm.read(f"{HEAD}A[n=5] --> B[n=4 (80%)]{TAIL}")["syntax"]
    circle = rm.read(f"{HEAD}A[n=5] --> B[n=4]\nB --> A{TAIL}")
    assert any("circle" in x for x in circle["doubts"])


# ------------------------------------------------------------------------------ development set


def damages(boxes):
    """Yield ``(name, damaged boxes)``: one mistake at a time in the core boxes."""
    core = [b for b in boxes if b["core"] and b["value"]]
    for b in core:
        digits = str(b["value"])
        turned = int(digits[:-2] + digits[:-3:-1]) if len(digits) > 1 else b["value"] + 1
        if turned == b["value"]:
            turned += 1
        yield f"digits of {b['id']}", swap_value(boxes, b, turned)
        if not any(x["parent"] == b["id"] for x in boxes):
            yield f"{b['id']} left out", [x for x in boxes if x is not b]
    for i, a in enumerate(core):
        for b in core[i + 1 :]:
            if a["parent"] == b["parent"] and a["kind"] == b["kind"] and a["value"] != b["value"]:
                yield (
                    f"{a['id']} and {b['id']} changed",
                    swap_value(swap_value(boxes, a, b["value"]), b, a["value"]),
                )
    first = next(b for b in core if b["parent"] is None)
    yield "invented box", [*boxes, box("zz", first["id"], "exclusion", "No consent", 987654)]


def swap_value(boxes, which, value):
    """Return the boxes with another count in one of them."""
    return [{**b, "value": value} if b["id"] == which["id"] else b for b in boxes]


def test_damaged_development_set():
    """Every damage to the truth of the development set shows up in the score."""
    if not fs.DATA.is_dir():
        print("   NOT RUN: data/ is missing")
        return
    tried, silent = 0, []
    for path in fs.case_files("dev"):
        case = fs.read_json(path)
        for name, boxes in damages(case["boxes"]):
            tried += 1
            flows = sc.score(case, answer(boxes))["flows"]
            if all(f.complete("final") for f in flows):
                silent.append(f"{case['id']}: {name}")
    print(f"   {tried} damaged copies, {len(silent)} not noticed")
    assert tried > 90 and not silent, silent


def test_command_line():
    """The report of a folder of runs, and no details of test texts."""
    if not fs.DATA.is_dir():
        print("   NOT RUN: data/ is missing")
        return
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        for name in ("dev", "test"):
            path = fs.case_files(name)[0]
            case = fs.read_json(path)
            run = folder / name / "model" / path.stem / "harness-1"
            run.mkdir(parents=True)
            record = {"unit": case["unit"], "boxes": case["boxes"], "notes": []}
            (run / "attempts.json").write_text(json.dumps([{"record": record, "report": {}}]))
            command = [sys.executable, Path(sc.__file__), folder / name]
            done = subprocess.run(command, capture_output=True, text=True, check=True).stdout
            labels = [b["label"] for b in case["boxes"]]
            if name == "dev":
                assert "Every text" in done and path.stem in done
            else:
                assert "totals only" in done and path.stem not in done
                assert not any(x in done for x in labels)
                out = folder / "out"
                subprocess.run([*command, "--out", out], capture_output=True, check=True)
                written = "".join(p.read_text() for p in out.iterdir())
                assert path.stem not in written and not any(x in written for x in labels)
                one = [*command[:2], "--case", path.stem, run / "attempts.json"]
                assert subprocess.run(one, capture_output=True).returncode == 1


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
