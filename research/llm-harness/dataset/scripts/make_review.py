"""Write the review sheet: one HTML page per set in ``data/local/``, to open in a browser.

    python3 scripts/make_review.py           # review_dev.html and review_test.html

Every text is shown next to its draft boxes. The page works offline, keeps the entries in the
browser and saves them as a JSON file. It contains article text and, for the test set, the answers:
do not commit or share it.
"""

# ruff: noqa: E501 (page template)

import argparse
import html
import json
import sys

import flowset as fs
import validate as vd

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Review: %(set)s set</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font:15px/1.5 system-ui,sans-serif;margin:0;color:#1c2430;background:#f4f5f7}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #cfd4dc;padding:.6rem 1.2rem;z-index:2;
display:flex;gap:1rem;align-items:center;flex-wrap:wrap}
header b{font-size:1.05rem} main{padding:1rem 1.2rem;max-width:1500px;margin:auto}
details.help{background:#fff;border:1px solid #cfd4dc;border-radius:6px;padding:.6rem 1rem;margin-bottom:1rem}
section{background:#fff;border:1px solid #cfd4dc;border-radius:6px;padding:.8rem 1rem;margin-bottom:1.2rem}
section.done{border-left:6px solid #2e7d4f} section.issue{border-left:6px solid #b3541e}
h2{font-size:1.05rem;margin:0 0 .5rem} h2 small{font-weight:400;color:#56606e}
.cols{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:1.2rem}
@media(max-width:1000px){.cols{grid-template-columns:1fr}}
mark{background:#ffe9a8;padding:0 .1em;border-radius:2px} mark sup{color:#7a5a00;font-size:.68em;margin-left:.1em}
mark.on{background:#ffb84d} u{text-decoration:underline dotted #b3541e 2px;text-underline-offset:3px}
.cols p{white-space:pre-wrap} .ws{color:#a51d1d;font-size:.62em;font-weight:700}
table{border-collapse:collapse;width:100%%;font-size:.9rem} td,th{padding:.22rem .4rem;text-align:left;
border-bottom:1px solid #e5e8ec;vertical-align:top} th{color:#56606e;font-weight:600}
label{white-space:nowrap} td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap} tr.opt{color:#66707d}
tr.reason td.l::before{content:"\\2022 "} tr.exclusion td.l{font-style:italic} tr.step.core td.l{font-weight:600}
tr.bad{background:#fdeee4} tr:hover{background:#f3f7ff} .flag{font-size:.78rem;color:#7a5a00}
input[type=text],textarea{width:100%%;box-sizing:border-box;font:inherit;border:1px solid #cfd4dc;border-radius:4px;
padding:.15rem .35rem} textarea{min-height:2.6em;margin-top:.5rem}
.alarm{background:#a51d1d;color:#fff;border-radius:5px;padding:.6rem .9rem;margin:.3rem 0 .8rem;font-weight:600}
tr.clash,tr.clash:hover{background:#fbe3e3} tr.clash td.n{color:#a51d1d;font-weight:700}
button{font:inherit;padding:.25rem .8rem;border:1px solid #8a94a3;border-radius:5px;background:#fff;cursor:pointer}
button.main{background:#1f4e8c;color:#fff;border-color:#1f4e8c} .note{font-size:.86rem;color:#56606e;margin:.4rem 0}
</style>
<header><b>Review: %(set)s set</b><span id="count"></span>
<label>Your initials <input type="text" id="who" style="width:5rem"></label>
<button class="main" id="save">Save review as file</button></header>
<main><details class="help" open><summary><b>How to review</b></summary>
<p>Read the text, compare the boxes. <mark>Yellow</mark> passages are the evidence, with the number of the box.
<u>Dotted</u> numbers are not used in any box: check that none of them belongs to the flow.
Rows marked "core" count in the evaluation; grey rows are optional and count neither for nor against a model.</p>
<p>If everything is right, press <b>All correct</b>. Otherwise tick <b>wrong</b> in the row and write the
correction next to it; missing boxes go into the field below the table. Entries stay in this browser until you save
them with the button at the top right.</p>
<p>Numbers in italics are not in the text: they follow from the others by adding or subtracting.
&ldquo;not given&rdquo; means that the text mentions the box but its number cannot be worked out.</p></details>
%(cases)s</main>
<script>
const KEY='flow-review-%(set)s', HASH=%(hashes)s;
let state={}; try{state=JSON.parse(localStorage.getItem(KEY))||{}}catch(e){}
state.cases=state.cases||{};
const who=document.getElementById('who'); who.value=state.who||'';
who.oninput=()=>{state.who=who.value;keep()};
function keep(){try{localStorage.setItem(KEY,JSON.stringify(state))}catch(e){}; paint()}
function get(c){return state.cases[c]=state.cases[c]||{verdict:'',boxes:{},comment:''}}
function paint(){let n=0; document.querySelectorAll('section').forEach(s=>{const c=get(s.id);
 const issue=Object.values(c.boxes).some(b=>b.wrong||b.text)||c.comment.trim();
 s.classList.toggle('issue',!!issue); s.classList.toggle('done',c.verdict==='correct'&&!issue);
 s.querySelector('.ok').textContent=c.verdict==='correct'?'All correct \\u2713':'All correct';
 if(c.verdict==='correct'||issue)n++;
 s.querySelectorAll('tr[data-b]').forEach(r=>r.classList.toggle('bad',!!(c.boxes[r.dataset.b]||{}).wrong));});
 document.getElementById('count').textContent=n+' of '+document.querySelectorAll('section').length+' texts reviewed'}
document.querySelectorAll('section').forEach(s=>{const c=get(s.id);
 s.querySelector('.ok').onclick=()=>{c.verdict=c.verdict==='correct'?'':'correct';keep()};
 const t=s.querySelector('textarea'); t.value=c.comment; t.oninput=()=>{c.comment=t.value;keep()};
 s.querySelectorAll('tr[data-b]').forEach(r=>{const b=c.boxes[r.dataset.b]||{};
  const w=r.querySelector('input[type=checkbox]'),x=r.querySelector('input[type=text]');
  w.checked=!!b.wrong; x.value=b.text||'';
  const set=()=>{c.boxes[r.dataset.b]={wrong:w.checked,text:x.value};
   if(!w.checked&&!x.value)delete c.boxes[r.dataset.b]; if(w.checked)c.verdict='';keep()};
  w.onchange=set; x.oninput=set;
  const m=[...s.querySelectorAll('mark')].filter(e=>e.dataset.b.split(' ').includes(r.dataset.b));
  r.onmouseenter=()=>m.forEach(e=>e.classList.add('on'));
  r.onmouseleave=()=>m.forEach(e=>e.classList.remove('on'))})});
document.getElementById('save').onclick=()=>{const d={set:'%(set)s',reviewer:state.who||'',
 date:new Date().toISOString().slice(0,10),case_sha256:HASH,cases:state.cases};
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([JSON.stringify(d,null,1)],{type:'application/json'}));
 a.download='review_%(set)s_'+(state.who||'x').replace(/\\W/g,'')+'.json'; a.click()};
paint();
</script></html>
"""


def marked(text, number, boxes):
    """Return the paragraph as HTML with evidence and unused numbers marked."""
    tags = [set() for _ in text]
    for b in boxes:
        for p, start, end in b.get("evidence", []):
            if p == number:
                for i in range(start, end):
                    tags[i].add(b["id"])
    unused = [m.span() for m in fs.NUMBER.finditer(text) if not any(tags[slice(*m.span())])]
    cuts = {0, len(text)} | {i for i in range(1, len(text)) if tags[i] != tags[i - 1]}
    cuts |= {i for span in unused for i in span}
    cuts = sorted(cuts)
    out = []
    for a, z in zip(cuts, cuts[1:]):
        part = html.escape(text[a:z])
        ids = sorted(tags[a], key=lambda x: int(x[1:]))
        if ids:
            sup = ",".join(i[1:] for i in ids)
            part = f'<mark data-b="{" ".join(ids)}">{part}<sup>{sup}</sup></mark>'
        elif (a, z) in unused:
            part = f"<u>{part}</u>"
        out.append(part)
    return "".join(out)


def ordered(boxes):
    """Yield ``(depth, box)``: exclusions with their reasons first, then the next steps."""
    rank = {"reason": 0, "exclusion": 1, "step": 2}

    def walk(parent, depth):
        below = [b for b in boxes if b["parent"] == parent]
        steps = sum(b["kind"] == "step" and b.get("flag") != "aside" for b in below)
        for b in sorted(below, key=lambda b: rank[b["kind"]]):
            deeper = b["kind"] != "step" or steps > 1 or b.get("flag") == "aside"
            level = depth + (1 if parent and deeper else 0)
            yield level, b
            yield from walk(b["id"], level)

    return walk(None, 0)


def row(depth, b, unit, clash=False):
    """Return the table row of a box."""
    e = html.escape
    n = "not given" if b["value"] is None else f"{b['value']:,}"
    n += "".join(f"<br>{v:,} {e(k)}" for k, v in b.get("alt", {}).items())
    if b["in_text"] == "derivable":
        n = f"<i>{n}</i>"
    words = {
        "aside": "beside the main line",
        "overlap": "reasons may overlap",
        "partial": "only some reasons named",
        "unit_change": "unit changes",
    }
    extra = [words[b["flag"]]] if "flag" in b else []
    if b.get("unit", unit) != unit:
        extra.append(f"unit: {b['unit']}")
    if "note" in b:
        extra.append(b["note"])
    more = f'<div class="flag">{e("; ".join(extra))}</div>' if extra else ""
    return (
        f'<tr data-b="{b["id"]}" class="{b["kind"]} {"core" if b["core"] else "opt"}{" clash" if clash else ""}">'
        f'<td>{b["id"][1:]}</td><td class="l" style="padding-left:{0.4 + 1.3 * depth}rem">'
        f'{e(b["label"])}{more}</td><td class="n">{n}</td><td>{b["kind"]}</td>'
        f"<td>{'core' if b['core'] else 'optional'}</td>"
        f'<td><label><input type="checkbox"> wrong</label></td><td><input type="text" '
        f'aria-label="Correction for box {b["id"][1:]}"></td></tr>'
    )


def section(case, texts):
    """Return the block of one case."""
    e, src = html.escape, case["source"]
    if "pmcid" in src:
        meta = fs.article_meta(fs.load_xml(src["pmcid"]))
        link = f'<a href="https://europepmc.org/article/PMC/{src["pmcid"]}">{src["pmcid"]}</a>'
        head = f"{e(meta['first_author'])} et al., {e(meta['journal'])}, CC BY, {link}"
        title = e(meta["title"])
    else:
        head, title = "invented text", "Invented text"
        if "notation" in case:
            title += f": {e(case['notation']['style'] or case['notation']['trap'])}"
    if "review" in case:
        head += f"; confirmed by {e(case['review']['by'])}"
    body = "".join(f"<p>{marked(t, i, case['boxes'])}</p>" for i, t in enumerate(texts))
    if "notation" in case:  # make the invisible characters visible
        for char, name in (
            ("\n", "line break"),
            ("\u00a0", "NBSP"),
            ("\u202f", "NNBSP"),
            ("\u2009", "thin"),
        ):
            body = body.replace(char, f'<span class="ws">[{name}]</span>{char}')
    clash = {f["box"] for f in case.get("findings", [])}
    rows = "".join(row(d, b, case["unit"], b["id"] in clash) for d, b in ordered(case["boxes"]))
    notes = list(case.get("notes", []))
    rules = {"reason_sum": "reasons", "balance": "boxes below", "rises": "box above"}
    alarm = ""
    for f in case.get("findings", []):
        alarm += e(
            f"\u26a0 Contradiction. The text contradicts itself at box {f['box'][1:]}: {f['stated']:,} stated,"
            f" {f['computed']:,} from the {rules[f['rule']]} ({f['origin']}). "
        )
    if alarm:
        alarm = f'<div class="alarm" role="alert">{alarm}</div>'
    notes = "".join(f'<div class="note">{e(n)}</div>' for n in notes)
    return (
        f'<section id="{case["id"]}"><h2>{case["id"]} &middot; {title} <small>({case["type"]}, unit:'
        f" {e(case['unit'])}; {head})</small></h2>"
        f'{alarm}<div class="cols"><div>{body}{notes}</div><div><table><tr><th>#</th><th>Box</th><th>Count</th>'
        f"<th>Kind</th><th>Role</th><th></th><th>Correction</th></tr>{rows}</table>"
        f'<textarea placeholder="Missing boxes, remarks"></textarea>'
        f'<button class="ok">All correct</button></div></div></section>'
    )


def main():
    """Write the sheets."""
    parser = argparse.ArgumentParser()
    parser.add_argument("sets", nargs="*", default=["dev", "test"])
    for name in parser.parse_args().sets:
        blocks, hashes = [], {}
        for path in fs.case_files(name):
            case = fs.read_json(path)
            texts, problem = fs.case_texts(case)
            if problem:
                sys.exit(f"{case['id']}: {problem}")
            blocks.append(section(case, texts))
            hashes[case["id"]] = vd.case_hash(case)
        out = fs.LOCAL / f"review_{name.replace('/', '_')}.html"
        out.write_text(
            PAGE % {"set": name, "cases": "\n".join(blocks), "hashes": json.dumps(hashes)},
            encoding="utf-8",
        )
        print(out)


if __name__ == "__main__":
    main()
