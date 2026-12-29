"""Offline tests of the evidence view: ``python3 test_evidence_view.py`` or ``pytest``."""

import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import evidence_view as ev

TEXT = (
    "Of 4. 380 patients screened in 2019, 312 were excluded: nine had died and 303 declined."
    " We analysed the remaining 4\u202f068 (92.9%). Mean age was 61,5 years; 250 were women."
)


def box(id_, parent, kind, value, quote, label="Label"):
    """Return a box of the extraction record."""
    return {"id": id_, "parent": parent, "kind": kind, "label": label} | {
        "value": value,
        "quote": quote,
    }


def record(*boxes, notes=()):
    """Return an extraction record."""
    return {"unit": "patients", "boxes": list(boxes), "notes": list(notes)}


GOOD = record(
    box("a", None, "step", 4380, "Of 4. 380 patients screened", "Screened"),
    box("b", "a", "exclusion", 312, "312 were excluded", "Excluded"),
    box("c", "b", "reason", 9, "nine had died", "Died"),
    box("d", "b", "reason", 303, "303 declined", "Declined"),
    box("e", "a", "step", 4068, "the remaining 4 068", "Analysed"),
)


def counts(text):
    """Return the readings of all numbers in *text*."""
    return [n[2] for n in ev.numbers(text)]


def test_notations():
    """One count, many ways to write it."""
    for text in ("4380 4,380 4.380 4'380 4\u2019380").split():
        assert counts(text) == [{4380}], text
    for text in ("4 380", "4\u00a0380", "4\u2009380", "4, 380", "4. 380", "4\n380"):
        assert 4380 in counts(text)[0] and 380 in counts(text)[0], text
    assert counts("12,34,567") == counts("1,234,567") == counts("1.234.567") == [{1234567}]
    assert counts("four thousand three hundred and eighty") == [{4380}]
    assert counts("two million and five") == [{2000005}]


def test_numbers_that_are_no_counts():
    """Decimals and percentages have no count; neighbours are not joined."""
    assert counts("1.5 1,5 1\u00b75 12.5% 12% 12 % 1,234.5") == [set()] * 7
    assert counts("In 2019, 380 patients") == [{2019}, {380}]
    assert counts("In 2019 380 patients") == [{2019}, {380}]
    assert counts("0.385") == [set()]


def test_page_shows_where_counts_come_from():
    """Every count is marked with the number of its box; unused numbers are underlined."""
    page = ev.build(TEXT, GOOD)
    for number, count in ((1, "4. 380"), (2, "312"), (3, "nine"), (4, "303"), (5, "4\u202f068")):
        assert re.search(rf'<span class="n"[^>]*>{count}</span><sup>{number}</sup>', page), count
    assert "<u>250</u>" in page and "<u>2019</u>" in page
    assert "<u>61,5</u>" not in page and "<u>92.9</u>" not in page
    assert "written “4. 380”" in page and "Please look at these boxes" not in page
    plain = html.unescape(
        re.sub(r"<sup>.*?</sup>|<[^>]+>", "", page.split("<h2>Source text</h2>")[1])
    )
    assert plain.startswith(TEXT)  # nothing of the text is lost or changed


def test_doubtful_boxes_are_named():
    """Wrong passages, wrong counts, repeated passages and gaps are pointed out."""
    text = "We saw 50 patients. We saw 50 patients. Then 20 left."
    page = ev.build(
        text,
        record(
            box("a", None, "step", 50, "We saw 50 patients", "Twice"),
            box("b", "a", "exclusion", 21, "Then 20 left", "Wrong"),
            box("c", "a", "step", 30, "30 stayed", "Invented"),
            box("d", "c", "step", None, None, "Gap"),
        ),
    )
    assert "1. Twice: the passage occurs more than once" in page
    assert "2. Wrong: the passage does not contain this number" in page
    assert "3. Invented: passage not found in the text" in page
    assert "4. Gap: not given in the text" in page


def test_report_of_the_checker():
    """Problems, calculated counts and remarks are shown."""
    rec = record(box("a", None, "step", 9, "nine"), box("b", "a", "step", None, None), notes=["Hm"])
    report = {"format": [], "quotes": ["No quote"], "sums": [], "derived": {"b": [7, "9 - 2"]}}
    page = ev.build(TEXT, rec, report | {"passed": False})
    assert "in the text (1)" in page and "No quote" in page and "Hm" in page
    assert "Contradiction" not in page
    assert "calculated, not in the text: 9 - 2" in page
    page = ev.build(TEXT, GOOD, {"passed": True, "derived": {}})
    assert "All automatic checks passed" in page


def test_contradictions_are_loud():
    """A wrong sum is the first thing on the page and marks every count involved."""
    report = {"sums": ["Box b (Excluded, 312): its reasons add up to 311."], "passed": False}
    page = ev.build(TEXT, GOOD, report)
    main = page.split("<main>")[1]
    assert main.startswith('<section class="alarm" role="alert"><h2>⚠ Contradiction')
    assert "Box 2 (Excluded, 312): its reasons add up to 311." in main
    assert "<title>⚠ Contradiction" in page and "All automatic checks passed" not in page
    red = re.findall(r'<tr class="\w+ clash" data-b="(\d)"', page)
    assert red == ["2", "3", "4"]  # the exclusion and its reasons, not the steps
    assert len(re.findall(r'<span class="n clash" data-b', page)) == 3
    balance = {
        "sums": ["Box a (Screened, 4380): 312 excluded and 4068 in the next step(s) make 1."]
    }
    page = ev.build(TEXT, GOOD, balance)
    assert re.findall(r'<tr class="\w+ clash" data-b="(\d)"', page) == ["1", "2", "5"]
    quotes = {"quotes": ["Box a (Screened): the quote does not contain 4380."]}
    page = ev.build(TEXT, GOOD, quotes)
    assert "Box 1 (Screened): the quote does not contain 4380. This page finds it there" in page
    assert "2 contradictions" in ev.build(TEXT, GOOD, {"sums": ["One", "Two"]})
    assert "have not been checked" in ev.build(TEXT, GOOD)


def test_cut_numbers_are_not_confirmed():
    """A quote that begins or ends inside a number does not confirm a part of it."""
    text = (
        "In 2024, 4380 patients were seen; 1516 (51.3%) were women, aged 76.4 years. 45 639 left."
    )
    for count, quote, whole in (
        (380, "380 patients were seen", "4380"),
        (51, "1516 (51", "51.3"),
        (76, "aged 76", "76.4"),
        (4, "In 2024, 4", "4380"),
    ):
        page = ev.build(text, record(box("a", None, "step", count, quote)), {"passed": True})
        assert f"cuts a longer number: the text says “{whole}”" in page, count
        assert "All automatic checks passed" not in page and ">in the text<" not in page
    page = ev.build(text, record(box("a", None, "step", 639, "45 639 left")), {})
    assert "only a part of “45 639”" in page
    page = ev.build("group 1 234 patients", record(box("a", None, "step", 234, "234 patients")), {})
    assert "only a part of “1 234”; check whether these are two numbers" in page


def test_number_words():
    """Neighbouring number words stay apart; every kind of hyphen works; words are underlined."""
    assert counts("nine and seven") == [{9}, {7}] and counts("two nine") == [{2}, {9}]
    assert counts("twenty\u2010eight") == counts("twenty-eight") == [{28}]
    assert counts("one hundred and twelve thousand and five") == [{112005}]
    page = ev.build(
        "Of 9 people, thirty-two or one or none", record(box("a", None, "step", 9, "9"))
    )
    assert "<u>thirty-two</u>" in page and "<u>one</u>" not in page and "<u>none</u>" not in page


def test_remarks_of_the_model_are_loud():
    """A contradiction that only the model reports comes first, without the green box."""
    rec = GOOD | {"notes": ["The text gives 4068 and 4058."]}
    page = ev.build(TEXT, rec, {"passed": True})
    assert page.split("<main>")[1].startswith('<section class="alarm amber" role="alert">')
    assert "All automatic checks passed" not in page and "<title>⚠ " in page


def test_faulty_format_is_loud():
    """If the checker stopped at the format, the page says that nothing else was checked."""
    report = {"format": ["Box e: an exclusion needs a parent.", "Box 1: needs the keys ['id']."]}
    page = ev.build(TEXT, GOOD, report | {"passed": False})
    assert "sums were NOT checked" in page and "Box 5: an exclusion needs a parent." in page
    assert "Entry 2 of the list: needs the keys" in page and "This page finds it" not in page
    numbered = record(*({**b, "id": i} for i, b in enumerate(GOOD["boxes"][:1])))
    page = ev.build(TEXT, numbered, {"passed": True})
    assert page.count("<tr class=") == 1 and "All automatic checks passed" in page
    twice = record(GOOD["boxes"][0], GOOD["boxes"][0])
    assert "missing below: 1." in ev.build(TEXT, twice, {"passed": True})
    assert "No boxes were read" in ev.build(TEXT, record(), {"passed": True})
    assert "All automatic checks passed" not in ev.build(TEXT, record(), {"passed": True})


def test_warnings_stay_next_to_a_contradiction():
    """The label does not decide what is red, and other warnings are still listed."""
    rec = record(
        box("a", None, "step", 312, "312 were excluded", "Screened (reasons below)"),
        box("b", "a", "exclusion", 9, "nine", "Left"),
        box("c", "a", "step", None, None, "Unknown"),
    )
    message = "Box a (Screened (reasons below), 312): 9 excluded and 1 in the next step(s) make 10."
    page = ev.build(TEXT, rec, {"sums": [message], "passed": False})
    assert re.findall(r'<tr class="\w+ clash" data-b="(\d)"', page) == ["1", "2", "3"]
    assert "3. Unknown: not given in the text" in page


TWO = record(
    box("p1", None, "step", 90, "90 patients", "Patients seen"),
    box("p2", "p1", "exclusion", 20, "20 refused", "Refused"),
    box("p3", "p1", "step", 70, "70 took part", "Took part"),
    box("h1", None, "step", 8, "8 hospitals", "Hospitals asked") | {"unit": "hospitals"},
    box("h2", "h1", "step", 5, "5 of them agreed", "Hospitals that agreed"),
)
TWO_TEXT = "Of 90 patients, 20 refused and 70 took part. We asked 8 hospitals; 5 of them agreed."


def test_one_of_several_flows():
    """A flow can be chosen by number, unit or label; a bad choice names the flows."""
    assert ev.flows(TWO) == [(1, "Patients seen", "patients"), (2, "Hospitals asked", "hospitals")]
    for choice in ("hospitals", "Hospitals", 2, "2", "hospitals asked"):
        part = ev.only(TWO, choice)
        assert [b["id"] for b in part["boxes"]] == ["h1", "h2"] and part["unit"] == "hospitals"
    assert [b["id"] for b in ev.only(TWO, "patients")["boxes"]] == ["p1", "p2", "p3"]
    for choice in ("schools", "", "3", "e"):
        try:
            ev.only(TWO, choice)
        except ValueError as error:
            assert "1: Patients seen (patients); 2: Hospitals asked (hospitals)" in str(error)
        else:
            raise AssertionError(choice)
    bare = record(*({k: v for k, v in b.items() if k != "unit"} for b in TWO["boxes"]))
    assert [unit for _, _, unit in ev.flows(bare)] == ["", ""]  # nobody says what is counted
    assert ev.only(bare, "hospitals")["unit"] == "not named"


def test_page_with_several_flows():
    """The page separates the flows, shows the chosen one first and keeps every warning."""
    page = ev.build(TWO_TEXT, TWO, {"passed": True}, flow="hospitals")
    assert page.count('<tr class="flow"') == 2 and "Flow 2: Hospitals asked (counted: hosp" in page
    assert 'data-f="2" aria-pressed="true">hospitals<' in page
    assert re.findall(r'data-b="(\d)" data-f="(\d)"', page) == [*zip("12345", "11122")]
    sums = {"sums": ["Box p1 (Patients seen, 90): 20 excluded and 70 in the next step(s) make 1."]}
    assert "Contradiction" in ev.build(TWO_TEXT, TWO, sums, flow="hospitals")
    single = ev.build(TEXT, GOOD, {"passed": True})
    assert 'id="pick"' not in single and '<tr class="flow"' not in single
    assert "(counted: patients)" in single


def test_wrong_types():
    """No field of the record or the report can stop the page."""
    for value in ([50], {"x": 1}, "50", 5.5, True, 10**5000, -1):
        assert "</html>" in ev.build(TEXT, record(box("a", None, "step", value, "312 were")))
    odd = {"id": "a", "kind": [], "parent": [], "label": {}, "value": 312, "quote": 7}
    assert "</html>" in ev.build(TEXT, {"unit": [], "boxes": [odd], "notes": 5})
    for report in ("x", ["x"], 5, {"sums": None}, {"sums": 5}, {"derived": None}, {"derived": [1]}):
        assert "</html>" in ev.build(TEXT, GOOD, report)
    for derived in ({"a": 7}, {"a": []}, {"a": ["x", "y"]}, {"a": [1, None]}):
        assert "</html>" in ev.build(TEXT, GOOD, {"derived": derived})
    for text in ("7" * 5000, " ".join(["123"] * 3000), "1,234" * 2000):
        assert "</html>" in ev.build(text, GOOD)
    chain = [box(str(i), str(i - 1) if i else None, "step", 312, "312 were") for i in range(3000)]
    assert ev.build(TEXT, record(*chain)).count("<tr class=") == 3000


def test_hostile_and_broken_input():
    """Markup stays text; a faulty record never stops the page."""
    evil = '<script>alert(1)</script><img src=x onerror="alert(1)">'
    rec = record(box("a", None, "step", 5, f"5 {evil}", evil), notes=[evil])
    page = ev.build(f"5 {evil} __ROWS__", rec | {"unit": evil}, {"sums": [evil]}, evil)
    assert page.count("<script>") == 1 and "<img" not in page and "__ROWS__" in page
    for broken in (None, [], {}, {"boxes": None}, {"boxes": [1, {}, {"id": "x"}, {"id": 3}]}):
        assert "</html>" in ev.build("Text 5", broken)
    circle = record(box("a", "b", "step", 5, "5"), box("b", "a", "step", 5, "5"))
    assert ev.build("5", circle).count("<tr class=") == 2
    assert "</html>" in ev.build("", record(box("a", None, "step", 5, "")))


def test_command_line():
    """The last attempt counts, and a figure next to it is embedded."""
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        (folder / "text.txt").write_bytes(TEXT.encode())
        attempts = [{"record": None, "report": None}, {"record": GOOD, "report": {"passed": True}}]
        (folder / "attempts.json").write_text(json.dumps(attempts), encoding="utf-8")
        (folder / "flow.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
        script = Path(ev.__file__)
        command = [sys.executable, script, folder / "text.txt", folder / "attempts.json"]
        subprocess.run(command, check=True, capture_output=True)
        page = (folder / "evidence.html").read_text(encoding="utf-8")
        assert "data:image/svg+xml;base64," in page and "Declined" in page


OPEN = record(
    box("a", None, "step", 4960, "4960 patients", "Screened"),
    box("b", "a", "exclusion", 2505, "2505 left", "Excluded"),
    box("c", "b", "reason", 511, "511 without data", "No data"),
    box("d", "b", "reason", 261, "261 declined", "Declined"),
    box("e", "b", "reason", None, None, "Other reasons"),
    box("f", "a", "step", 2455, "2455 stayed", "Analysed"),
)
OPEN_TEXT = (
    "Of 4960 patients, 2505 left; two major reasons: 511 without data, 261 declined. 2455 stayed."
)


def test_other_reasons():
    """Other reasons stay without a count, with a warning above the diagram; this can be changed."""
    report = {"passed": True, "derived": {"e": [1733, "2505 - 511 - 261"]}}

    def page(**more):
        whole = ev.build(OPEN_TEXT, OPEN, report, figure=("image/png", b"x"), **more)
        row = re.search(r'<tr[^>]*data-b="5".*?</tr>', whole, re.S).group()
        return whole, re.search(r'<td class="c">(.*?)</td>', row)[1], row

    whole, count, row = page()
    assert count == "?" and "calculated" not in row and "may overlap" in row
    warning = whole.index("is shown without a count")
    assert warning < whole.index('id="figure"') and "it would be 1,733" in whole
    assert "All automatic checks passed" not in whole and "Please look at" not in whole
    whole, count, row = page(others="remainder")
    assert count == "1,733" and "calculated" in row and "the text does not say so" in whole
    assert report["derived"] == {"e": [1733, "2505 - 511 - 261"]}  # the report is not changed

    boxes = ev.in_order(ev.clean(OPEN, None)[0]["boxes"])
    derived = {}  # the same without help from the checker
    assert list(ev.other_reasons(boxes, derived, "remainder")) == ["e"] and derived["e"][0] == 1733
    try:
        ev.other_reasons(boxes, {}, "guess")
    except ValueError:
        pass
    else:
        raise AssertionError("an unknown mode must be refused")


def test_other_reasons_that_are_no_problem():
    """A reason with a name, a count in the text or a missing total gives no such warning."""
    for id_, change in (
        ("e", {"label": "Moved away"}),
        ("e", {"value": 1733}),
        ("b", {"value": None}),
    ):
        rows = [{**b, **change} if b["id"] == id_ else b for b in OPEN["boxes"]]
        boxes = ev.in_order(ev.clean(record(*rows), None)[0]["boxes"])
        derived = {"e": (1733, "sum")} if "label" in change else {}
        assert not ev.other_reasons(boxes, derived), change
        assert "label" not in change or derived  # a named reason keeps its calculated count
    rows = [{**b, "value": 2400} if b["id"] == "c" else b for b in OPEN["boxes"]]
    boxes = ev.in_order(ev.clean(record(*rows), None)[0]["boxes"])
    assert "more than the total" in ev.other_reasons(boxes, {}, "remainder")["e"]


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
