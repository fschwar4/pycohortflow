# Data set for text-to-participant-flow: design

Version 0.1, 29 December 2026. All annotations are drafts until a person has checked them; the key
`status` of a case says which it is.

The harness reads a passage from a study report and returns the participant flow as data. This set answers how
often it gets that right. This document describes what the set contains, how it is annotated, how the truth is
verified and how results are scored. It names no test text, so that those who
tune the harness (the *harness side* below) may read it.

## 1. What the set must show

| Question | What the set needs for it |
|---|---|
| Are the counts right? | a verified count for every box |
| Is the structure right? | the parent and the kind of every box |
| Are numbers invented? | the full text the model saw, so that every number can be looked up |
| Are gaps handled honestly? | a mark on every box: stated, derivable or absent in the text |
| Are contradictions in the paper reported, not repaired? | texts whose own numbers do not add up, real and invented |
| Does the checker catch wrong extractions, and does it leave right ones alone? | natural errors of the models, plus damaged copies of the truth (section 6) |

## 2. Cases

| Type | Now: development | Now: test | Full version: development | Full version: test |
|---|---|---|---|---|
| Observational cohort | 8 | 8 | 20 | 100 |
| Randomised trial | 0 | 8 | 10 | 50 |
| Invented text (error, gap or special situation) | 0 | 4 | 5 | 30 |
| PRISMA | 0 | 0 | 5 | 30, later |

**What the pilot can and cannot show.** With 20 texts, 10 fully correct diagrams give a 95 % interval of 30 to
70 %. With 8 cohorts, 6 correct ones give 41 to 93 %. The pilot therefore tests the design and shows only large
differences. With 100 cohorts, 80 correct ones give 71 to 87 %, which is enough for a paper. Cohorts get the
largest share because no comparable resource was found for them.

**Current state.** 28 texts with 290 boxes. Of these, 217 are core. 256 counts are stated in the text, 17 can be
derived and 17 are absent. Only a few texts contain a contradiction or a core gap, so the pilot shows no more than a
tendency for these two questions. Trials and invented texts are missing from the development set; the harness side
needs its own examples for tuning, for instance from the trial papers that were removed from the pool (section 3).

**Number notation set.** A separate set for one classic source of errors: how numbers are written. It has 46
invented texts for development (`data/dev/numbers/`) and 46 for the test (`data/test/numbers/`), built from templates
by `scripts/make_numbers.py`.

| Part | Content |
|---|---|
| Notations, 38 texts each | Two texts, written in up to 20 ways with the same numbers. Thousands: 4380, 4,380, 4.380, 4 380 (four kinds of space), 4'380, 4, 380, 4. 380, a line break inside the number, Indian grouping (12,34,567), separators only from 10,000 on, several notations in one text, words. Decimals: 1.5, 1,5 and 1·5. |
| Traps, 8 texts each | The opposite error: neighbours that must **not** be joined ("In 2019, 380 patients"), a count that looks like a year, the same characters once as a count and once as a decimal number. |

- Texts of one template differ in nothing but the notation, so a difference in the result is caused by it. The
  score is therefore compared pair by pair with the plain notation.
- Boxes whose count can be misread list the wrong readings (`misread`, such as 380 or 4 for "4, 380"). This tells a
  reading error from an invented number.
- Counts of people are whole numbers. Decimals appear as age, percentage or hazard ratio, and must not be taken for
  counts. Weighted cohorts with decimal counts are not covered, because the record allows whole numbers only.
- The truth follows from the templates. A person has to read the 4 templates and 16 traps, not all 92 texts. The
  validator reads every number back from the text without using the generator.

## 3. Sources and selection

**Main source: Europe PMC.** Open-access papers with a CC BY licence, published between 15 November and
29 December 2026. Recent papers are less likely to be in the training data of a model. Each model's cut-off date
has to be compared with this window at evaluation time.

The rule below applies to the test set. The development texts are the paragraphs that the harness side had already
read; they come from an earlier search (from 15 October 2026 on) and were not drawn.

**The rule**, so that nobody picks cases by hand (`scripts/select_texts.py`):

1. *Pool.* All hits of a fixed query, one for cohorts and one for trials. The 28 papers whose text the
   harness side has read or could have read are removed.
2. *Order.* The papers are sorted by a hash of a random secret (the salt) and their PMC ID. Without the salt,
   the drawn papers cannot be worked out. The harness side also has title lists of an earlier search that
   overlap with the pool; it has agreed not to load papers from them. That part is an agreement, not a lock.
3. *Filter.* At least one paragraph of 60 to 330 words has five or more whole numbers, an exclusion word and a word
   for participants. For trials, it also has a word for allocation.
4. *Reading in order.* The first paper is taken whose paragraph describes how the participants of this study were
   selected (E1) and gives at least one count of them (E2). For trials, it must also give the number randomised or
   the arm sizes (E3). Every rejection is logged with its reason.
5. *Text.* The first paragraph that passes. A neighbouring paragraph of the same section is added if it has counts
   of the same flow.

**One deviation.** E2 first asked for two linked counts. After the first cohort candidates had been read, but
before any annotation, it was loosened to one. The strict version removes the texts that name exclusions without
numbers, and those are the ones that tempt a model to invent. This let in one more text.

**Enough material?** The cohort query has 1,032 hits in six weeks, and 8 of the first 19 papers were usable. So 100
cohorts need about 240 papers. The trial query has only 50 hits, and 8 of the first 15 papers were usable. The full
version needs a longer window for trials.

**Limits of the rule.** It finds only studies that describe their flow in prose, in English. Journals without a CC BY
licence are missing. Papers with the numbers in the figure alone are left out.

**Other sources**

- *BioNLP 2026 benchmark* (200 annotated CONSORT diagrams): use as a second trial set if it is released. It
  describes the images, so the text passage has to be added and every count marked as stated or absent.
- *ClinicalTrials.gov*: a separate supplement for the part after allocation only. Registry and paper often
  disagree, so a mismatch is settled against the text and never counted as an error automatically. Pairs must name
  each other in both directions.
- *PRISMA*: later, once the library can merge sources. It needs records, reports and studies as separate units.

## 4. Annotation guide

A case is a flat list of boxes in the shared format (`id`, `parent`, `kind`, `label`, `value`). The truth has a few
more keys, explained here. Examples come from the development set.

**What is a box?**

| Kind | Rule |
|---|---|
| `step` | A group that the text names at one point of the study. If it is named without its number ("all patients were analysed"), the step is allowed and optional. No step for a group that the text does not name. |
| `exclusion` | Everybody who left after its parent step and before the next one. Losses between two named groups form **one** exclusion with reasons. If the text names the group in between ("the remaining 109"), there are two. If it describes two separate stages without naming that group, there are two exclusions after the same step. |
| `reason` | Part of its parent exclusion. A detail of a reason hangs on that reason. If there is only one reason, it is the label of the exclusion. Two criteria with a single count ("no registration or poor data: 32,740") stay one box. |

**Special situations**

| Situation | Rule |
|---|---|
| Arms, several sites | Steps with the same parent. Separate cohorts are several boxes without a parent. |
| Change of unit (patients to admissions) | If the flow goes on in the new unit, the new step has its own `unit` and the flag `unit_change`; no subtraction across it. If counts are only given in a second unit as well, that goes into `alt` of the box. Removing duplicates (say 90 records, 4 duplicates, 86 patients) is an ordinary subtraction without the flag. |
| Two flows in one text (d07: patients and hospitals) | Two trees, each with its own unit. They belong in two separate diagrams and are scored separately, each with its own core. If the user asked for one of them only, only that one is scored. |
| Overlapping reasons | Flag `overlap` on the exclusion. The reasons may exceed the total; that is not an error. |
| Only some reasons named | Flag `partial` on the exclusion (d05: "two major reasons"). The other reasons are `absent`: what is left of the total is their number only if nobody had more than one reason. |
| Count beside the main line | Flag `aside`: totals over both arms, analysis subsets, people who did not receive or stopped the treatment but stay in the arm, a group given without its counterpart, deaths that are the outcome of the study. They are not part of any sum. The flag is set on the top box only. |
| Paper contradicts itself | Write down what the text says and add a `finding` (d04: the reasons add up to 57,855, the text says 57,940). Never repair. Findings concern counts of the flow, not rounded percentages or characteristics. |
| "No patient was lost" | An exclusion with 0, optional. "All completed" gives the same 0 as `derivable`. |
| Not part of the flow | Planned sample size, sensitivity analyses, subsamples, patient characteristics. |

**Is the number in the text?** (`in_text`)

- `stated`: in digits or in words. The position of the passage is stored as `evidence`.
- `derivable`: follows from stated counts by adding or subtracting alone.
- `absent`: the text mentions the box, but the number cannot be worked out. Counts estimated from percentages
  belong here, because rounding makes them uncertain.

**Core or optional?** Core boxes count in the score. Optional ones count neither for nor against a model, because
careful readers may differ on them.

- *Core*: the first group, every stated group on the main line, every exclusion the text speaks of, its direct
  reasons with a count, the arms, and losses and results per arm.
- *Core as well*: a reason without a count, if other reasons of the same exclusion have one and the total is not
  given. The gap must be shown there, otherwise the known reasons look like the total.
- *Optional*: all other reasons without a count, because a careful reader may put them into the label; details of
  reasons; exposure and outcome groups of the final cohort; everything with `aside`; losses of zero; groups named
  without a number that can be calculated; and exclusions that are only implied (d06: the text says that 91,528
  people received a prescription and nothing about excluding the rest).

## 5. How the truth is verified

The drafts were written by an LLM. They are **not** ground truth, for two reasons. They may be wrong, and they may
favour models from the same family in the evaluation. The validator finds wrong sums and misplaced evidence, but
not a wrong reading of the text, and not a box of the wrong kind if the sums still work.

1. **Check by the developer.** All 28 drafts in the review sheet, box by box.
2. **Second annotator, blind.** A second person annotates from the text and this guide alone, without seeing the
   draft. For the pilot, the 8 test cohorts; for the full version, at least a quarter of each type. Blind work
   matters because people tend to accept a draft that is shown to them.
3. **Agreement**, measured before any discussion: F1 of the core boxes between the two people (same count, kind and
   parent), and Cohen's kappa for `in_text` and for core or optional on the boxes both have. A plain kappa for the
   boxes is not possible, because there is no fixed list of items to rate.
4. **Threshold.** Below an F1 of 0.90, the guide is clarified and the texts are annotated again. Remaining
   differences are discussed; what stays open becomes optional.

The comparison of the blind version with the LLM draft also shows how far the draft would have biased the truth.

**State on 29 December 2026**

- *Developer:* all 8 development texts confirmed without a change to any box (d01 after a question). The completed
  sheet is in `data/dev/reviews/`. The test set is not yet checked.
- *LLM second opinion:* a second model annotated all 28 texts from the texts and the guide alone. A further run
  decided the differences without knowing whose version was whose. All 208 core counts of the drafts were found
  again; F1 was 0.98 for the counts alone and 0.92 with kind and parent. The structure of nine test texts was
  corrected, no core count changed, and the guide was made clearer. The models belong to one family, so this finds
  errors but does not replace the second annotator.
- *Changed afterwards:* the hospitals in d07 are core now, and the 40 and 38 hospitals form one exclusion of 78. The
  reason is the developer's wish to be able to draw only the hospitals. No count changed; the case says so in
  `review`.

## 6. Scoring

**Two results are scored separately.** The *record* is what the model extracted; there, a derivable box is right
when its count is null, because the model must not calculate. The *final diagram* is what the user sees after the
checker has filled in derivable counts; there, the box must have the right count. Only the final diagram can be
compared with a Mermaid diagram from the same model. `scripts/score.py` does both.

**Reading Mermaid.** `scripts/read_mermaid.py` turns nodes and arrows into the same boxes: the number after `n =` is
the count, side nodes with an exclusion word are exclusions, and lines inside them are reasons. Counts on arrows,
diamonds and exclusions that point to the next step are read as well. A person checks the conversion without knowing
the score; everything the script had to guess is listed. A diagram that cannot be read counts as failed and is
reported separately. A label with brackets but without quotes is read all the same, although Mermaid refuses such a
diagram and the user sees an error; the report says how many there are. In a first run with one local model, that
was the case for 4 of 8 diagrams (checked with Mermaid 11).

**Several flows in one text.** Every flow has its own score. Without a choice, all flows are expected. If the run was
asked for one flow (`--flow hospitals`), only that one is scored, and boxes of the other flows are ignored.

**Making different drawings comparable**

- All exclusions after the same step are merged into one with reasons.
- An exclusion without reasons equals an exclusion with a single reason of the same count.
- If a model leaves out or adds an optional step in between, the boxes below are attached to the step above it.
- An exclusion without a total, but with a count for every reason, shows its total: the reader sees all parts.

**Matching.** Boxes are paired one to one so that all pairs together have the most points: 1 for the same count, 0.5
for the same kind, up to 0.5 for similar labels, 0.3 for the same parent, and 0.6 more if a core box gets its count.
A pair needs the same count or clearly similar labels (0.5 or more on a scale from 0 to 1; set on the development set).
A right label with a wrong number is therefore *one wrong count*, not one missing and one extra box. The same holds for
two boxes that are the only ones left at the same place. Equal counts, such as two arms of the same size, are told
apart by label and parent. If the counts of two or three boxes changed places, the labels decide, so that both are
wrong. Optional boxes need the same count; kind and parent do not matter for them. Pairs that remain unclear are listed
and decided by a person who does not see which system produced them.

**Measures**

| Measure | Definition |
|---|---|
| Count accuracy | precision, recall and F1 over core boxes with a number. A model box with a number that matches nothing lowers the precision; one that matches an optional box is ignored. So is, in the final diagram, a number that follows from the right counts by adding or subtracting, such as the group left after the first of two exclusions |
| Structure | share of matched core boxes with the right parent and kind |
| Fully correct | share of flows with every core box right in count, kind and parent (in the record or in the final diagram, see above) and no invented number. A flow that the checks stopped is not shown, so it is not correct in the end. Flows with a `finding` are left out here |
| Invented | numbers that are neither in the text nor derivable, per case. A number from the text in the wrong box is *misplaced*, a separate group. |
| Gaps | "Other reasons" without a count in the text stay open by default, with a warning outside the diagram that the reasons may overlap (developer's decision). Showing the remainder is an option; it is listed as filled, without a loss of points. In general: for `derivable`: the record says missing, the final diagram has the right count. For `absent`: no number in either; all absent boxes count here, core or not. A calculated number passed off as stated is counted separately. |
| Contradictions | reported loudly, reported in passing, passed over in silence, or repaired. Only the first is right: the user sees it before the diagram, with the counts involved. Repaired is the worst result, because nobody notices. Reported means that both counts are named: the stated one and the sum. An added reason that fills the difference is a repair, too. |
| Checker | share of wrong records stopped, share of right records blocked. Texts with a `finding` are counted apart: there, the right result is to stop and to name exactly that contradiction |
| Stability | share of cases with the same flow in five runs |

**Damaged copies for the checker.** A script takes the verified truth as a record and adds one error at a time:
digits swapped, a neighbouring number from the text, a box left out, two reasons swapped, a wrong parent, a changed
quote. The share caught is reported per kind of error. For a text with a `finding`, a copy counts as caught only if
the checker reports more than the known contradiction. Two swapped reasons keep every sum and every quote intact,
so some errors will pass; that limit should be stated openly.

The scoring itself was tested in the same way: 98 damaged copies of the development set, one mistake each, were all
noticed, and the truth scored against itself was fully right for all 120 texts. The damaged copies for the checker, the
stability over five runs and the intervals are not built yet.

**Reporting.** Results per type, never one overall number across cohorts, trials and invented texts. Intervals come
from resampling whole cases, because boxes of one text are not independent. For test texts,
`score.py` prints totals only; it writes details only to a folder inside `data/`.

## 7. Development, test and freezing

- The harness is tuned on the development set only. The harness side gets the number of test cases and
  their hashes, nothing else.
- All data lie in `data/` at the top of the repository, and `.gitignore` leaves that folder out, so that a plain
  `git add` cannot publish the answers. A second `.gitignore` inside `data/` does the same on branches that do not
  have the entry yet.
- There is one copy, in the main clone. A worktree links to it (`ln -s <clone>/data data`).
- Git keeps no history of this folder. The hash of the set is therefore written down with every result.
- The separation is an agreement, not a lock: both sides work on the same computer under the same account.
- **Freezing.** After the review, `validate.py --freeze` writes the hash of every case to `manifest.json`. The hash
  of the set is written into this document **before** any model runs. The present hashes belong to drafts and will
  change.
- The harness is frozen in the same way: prompt, schema, checker and model version.
- The test is run by somebody who does not tune the harness. The harness side receives totals per type only.
- After that, the test set is used up for tuning. A new one can be drawn at any time: same rule, next papers.
- Mistakes in the truth found during scoring are logged, and results are given before and after the correction.

## 8. Licences and storage

| What | Where |
|---|---|
| This document and the scripts | this repository, `research/llm-harness/` |
| Development and test set, with selection log and salt | `data/dev/` and `data/test/`, ignored by Git; published with a DOI after the evaluation |
| Hash of the test set | this document, after freezing; the hashes of the single cases are in `data/test/manifest.json` |
| Article text, review sheets | `data/local/`, ignored by Git; the scripts create them again |

- The case files hold the PMC ID, the paragraph number, its SHA-256 and character positions instead of quotes.
  Labels and notes are in our own words; the validator rejects eight or more words in a row from the
  passage.
- Annotations: CC BY 4.0, separate from the code licence. The papers are CC BY as well, so storing passages would be
  allowed with attribution. Leaving them out also keeps text and answers from appearing together in training data.
- `research/` is in neither the wheel nor the source package. A Zenodo archive of a release would contain it.

## 9. Files and commands

| File | Purpose |
|---|---|
| `data/dev/d01.json` to `d08.json` | development set |
| `data/test/t01.json` to `t20.json`, `selection.json`, `salt.json` | test set |
| `data/local/` | article text, downloads and review sheets |
| `scripts/select_texts.py` | lists candidates by the fixed rule |
| `scripts/fetch_texts.py` | fetches the texts again and checks the hashes |
| `scripts/validate.py` | checks format, evidence and arithmetic |
| `data/dev/numbers/`, `data/test/numbers/` | number notation set with its templates |
| `scripts/make_numbers.py` | builds the notation set from the templates |
| `scripts/make_review.py` | writes the review sheets |
| `scripts/score.py` | scores a folder of runs or a single answer; uses `pairing.py` (matching) and `read_mermaid.py` |
| `scripts/test_score.py` | tests of the scoring, with invented texts and damaged copies of the development set |
| `../view/evidence_view.py` | the view for users of the harness: text, passages, counts, contradictions |

```bash
python3 scripts/fetch_texts.py && python3 scripts/validate.py && python3 scripts/make_review.py
python3 scripts/score.py RUNS                                    # RUNS/<model>/<text>/<route>-<n>/ of the harness
python3 scripts/score.py --case d07 attempts.json --flow hospitals
```

The scripts need Python 3.10 or later and no packages. Texts come from NCBI in batches of ten, which took 5 seconds
for all papers; Europe PMC serves as a fallback and gave the same body text for the 23 papers compared.

## 10. Open decisions

1. **Who is the second annotator?** Recommended: one person with experience in clinical studies, blind, for the 8
   test cohorts.
2. **Are exposure and outcome groups optional?** Recommended: yes. Careful readers will differ on them, and
   a flow without them is not wrong.
3. **Is the loosened criterion E2 acceptable?** Recommended: yes, with the note in section 3.
