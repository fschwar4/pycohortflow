"""Pair the boxes of an answer with the boxes of the truth (rules: ``design.md``, section 6).

A box of an answer has ``id, parent, kind, label``, ``value`` (what the user sees in the end) and
``record`` (what the model wrote down itself). Different drawings of the same flow are made alike
first, then the pairs with the most points in total are found. Standard library only.
"""

import re
import unicodedata
from itertools import permutations

CLEAR = 0.5  # labels at least this similar belong together even if the counts differ
WEAK = 0.2  # below this, two labels have nothing in common
# Words that say little about which group is meant.
GENERIC = set(
    "a an and any as at by did for from had has have in into is no not of on or other out over per"
    " than that the their these they this to was were which who with without"
    " patient participant individual subject people person adult record case admission operation"
    " hospital unique exclude excluded exclusion exclud reason total number count box side cohort"
    " group final initial include included study all remain remaining"
    " unspecified unknown unreported".split()
)
NOT = set(
    "no not non without never neither nor lack lacking missing absent insufficient incomplete"
    " inadequate unavailable".split()
)
SPELLING = [("ae", "e"), ("oe", "e"), ("our", "or"), ("yse", "yze"), ("ise", "ize"), ("isa", "iza")]


def words(label):
    """Return ``(specific words, all words)`` of a label, folded and cut to a stem."""
    text = unicodedata.normalize("NFKD", label.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    out = []
    for word in re.findall(r"[a-z]+|\d+", text):
        for old, new in SPELLING:
            word = word.replace(old, new)
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(word)
    return [w for w in out if w not in GENERIC], out


def alike(a, b):
    """Tell whether two words share their stem, e.g. "admitted" and "admission"."""
    if a == b:
        return True
    if a.isdigit() or b.isdigit():
        return False
    short = min(len(a), len(b))
    same = next((i for i in range(short) if a[i] != b[i]), short)
    return same >= 5 or (same == short and short >= 3) or (same >= 4 and short <= 6)


def similarity(one, two):
    """Return how much two labels have in common, from 0 to 1."""
    (a, all_a), (b, all_b) = words(one), words(two)
    if not a or not b:
        if a or b:
            return 0.0
        common = 2 * len(set(all_a) & set(all_b))
        return common / (len(set(all_a)) + len(set(all_b))) if common else 0.0
    if any(w.isdigit() for w in a) and any(w.isdigit() for w in b):
        # "cohort 2018" and "cohort 2019" are different groups
        if not {w for w in a if w.isdigit()} & {w for w in b if w.isdigit()}:
            return 0.0
    hits_a = sum(any(alike(x, y) for y in b) for x in a)
    hits_b = sum(any(alike(x, y) for y in a) for x in b)
    # "reflow" and "no reflow" share their words and mean the opposite
    opposite = 0.4 if bool(NOT & set(all_a)) != bool(NOT & set(all_b)) else 1.0
    whole = (hits_a + hits_b) / (len(a) + len(b))
    part = max(hits_a / len(a), hits_b / len(b))
    # A long label may contain a short one, but a single common word proves less.
    sure = 1.0 if min(len(a), len(b)) > 1 else 0.7
    return opposite * max(whole, sure * (whole + part) / 2)


def normalise(boxes):
    """Return copies of the boxes in which different drawings of the same flow look alike.

    An exclusion with a single reason of the same count is one box. Several exclusions after the
    same step hang on one box made for them (``made``). Each may be called an exclusion or a reason.
    """
    out = [
        {**b, "kinds": {b["kind"]}, "labels": [b["label"]], "above": [b["parent"]], "made": False}
        for b in boxes
    ]
    by_id = {b["id"]: b for b in out}

    def below(box, kind):
        return [b for b in out if b["parent"] == box["id"] and b["kind"] == kind]

    for e in [b for b in out if b["kind"] == "exclusion"]:
        inside = below(e, "reason")
        if len(inside) != 1 or e.get("flag") == "partial":
            continue
        r = inside[0]
        if r["value"] is None or e["value"] not in (None, r["value"]):
            continue
        e["value"] = r["value"]
        if e.get("record") is None:
            e["record"] = r.get("record")
        if "in_text" in e and "stated" in (e["in_text"], r["in_text"]):
            e["in_text"] = "stated"
        if "core" in e:
            e["core"] = e["core"] or r["core"]
        e["labels"] = [*e["labels"], *r["labels"], f"{e['label']} {r['label']}"]
        e["fused"] = [*e.get("fused", []), r["id"]]
        for b in out:
            if b["parent"] == r["id"]:
                b["parent"] = e["id"]
                b["above"] = [e["id"]]
        out.remove(r)
        del by_id[r["id"]]

    for s in [b for b in out if b["kind"] == "step"]:
        left = [b for b in below(s, "exclusion") if b.get("flag") != "aside"]
        if len(left) < 2:
            continue
        values = [b["value"] for b in left]
        total = {
            "id": f"{s['id']}+",
            "parent": s["id"],
            "kind": "exclusion",
            "label": "Excluded",
            "value": None if None in values else sum(values),
            "record": None,
            "kinds": {"exclusion"},
            "labels": ["Excluded"],
            "above": [s["id"]],
            "made": True,
            "core": False,
            "in_text": "derivable",
        }
        out.append(total)
        for b in left:
            b["kinds"] = {"exclusion", "reason"}
            b["above"] = [s["id"], total["id"]]
            for r in out:
                if r["parent"] == b["id"]:
                    r["above"] = [b["id"], total["id"]]
    return out


def assign(points):
    """Return the row-to-column pairs with the most points in total (Hungarian method).

    *points* is a matrix; an entry of None means that the two must not be paired.
    """
    rows, cols = len(points), len(points[0]) if points else 0
    if not rows or not cols:
        return []
    size, big = max(rows, cols), 10**6
    cost = [
        [
            -points[i][j] if i < rows and j < cols and points[i][j] is not None else 0
            for j in range(size)
        ]
        for i in range(size)
    ]
    u, v, p, way = [0.0] * (size + 1), [0.0] * (size + 1), [0] * (size + 1), [0] * (size + 1)
    for i in range(1, size + 1):
        p[0], j0 = i, 0
        least, used = [float(big)] * (size + 1), [False] * (size + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], float(big), 0
            for j in range(1, size + 1):
                if used[j]:
                    continue
                now = cost[i0 - 1][j - 1] - u[i0] - v[j]
                if now < least[j]:
                    least[j], way[j] = now, j0
                if least[j] < delta:
                    delta, j1 = least[j], j
            for j in range(size + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    least[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            p[j0] = p[way[j0]]
            j0 = way[j0]
    return [
        (p[j] - 1, j - 1)
        for j in range(1, size + 1)
        if p[j] - 1 < rows and j - 1 < cols and points[p[j] - 1][j - 1] is not None
    ]


def label_points(t, m):
    """Return the similarity of the labels of two boxes, the best over all their labels."""
    return max(similarity(a, b) for a in t["labels"] for b in m["labels"])


def without(boxes, gone):
    """Return the boxes without some steps; what hung on them hangs on the step above."""
    up = {b["id"]: b["parent"] for b in boxes}

    def above(p):
        seen = set()
        while p in gone and p not in seen:
            seen.add(p)
            p = up[p]
        return p

    return [{**b, "parent": above(b["parent"])} for b in boxes if b["id"] not in gone]


class Pairing:
    """The pairs between the boxes of the truth and the boxes of an answer.

    Steps in between that only one side has are taken out before the exclusions are compared:
    optional ones of the truth, and those of the answer that fit no box. The latter are kept in
    ``added``, because their counts still have to be judged.
    """

    def __init__(self, truth, answer):
        """Make both alike and find the best pairs."""
        self.added = []
        for _ in range(4):
            self.find(truth, answer)
            back = set(self.pairs.values())
            inner = {b["parent"] for b in truth}
            missing = {
                b["id"]
                for b in truth
                if b["kind"] == "step" and not b["core"] and b["parent"] and b["id"] in inner
                if b["id"] not in self.pairs
            }
            inner = {b["parent"] for b in answer if b["kind"] == "step"}
            extra = {
                b["id"]
                for b in answer
                if b["kind"] == "step" and b["parent"] and b["id"] in inner and b["id"] not in back
            }
            if not missing and not extra:
                break
            self.added += [b for b in answer if b["id"] in extra]
            truth, answer = without(truth, missing), without(answer, extra)

    def find(self, truth, answer):
        """Find the best pairs."""
        self.truth, self.answer = normalise(truth), normalise(answer)
        self.t = {b["id"]: b for b in self.truth}
        self.m = {b["id"]: b for b in self.answer}
        self.like = {
            (t["id"], m["id"]): label_points(t, m) for t in self.truth for m in self.answer
        }
        self.pairs, best = {}, None
        seen = set()
        for _ in range(8):  # the parents help to tell equal boxes apart, so repeat until stable
            matrix = [[self.points(t, m) for m in self.answer] for t in self.truth]
            found = assign(matrix)
            total = sum(matrix[i][j] for i, j in found)
            pairs = {self.truth[i]["id"]: self.answer[j]["id"] for i, j in found}
            if best is None or total > best[0] + 1e-9:
                best = (total, pairs)
            key = frozenset(pairs.items())
            self.pairs = pairs
            if key in seen:
                break
            seen.add(key)
        self.pairs = best[1]
        self.swapped, self.by_place = set(), set()
        self.swaps()
        self.last_ones()
        self.back = {m: t for t, m in self.pairs.items()}

    def swaps(self):
        """Find counts that changed places, such as two reasons with each other's count.

        By the count alone, such boxes fit the wrong partner. If the labels of two or three boxes
        clearly belong crosswise, they are paired by label, which shows the wrong counts.
        """
        same = [
            a
            for a, b in self.pairs.items()
            if self.t[a]["core"] and self.same_count(self.t[a], self.m[b])
        ]
        for size in (2, 3):
            for group in permutations(same, size):
                if group[0] != min(group) or self.swapped & set(group):
                    continue
                new = {a: self.pairs[group[(i + 1) % size]] for i, a in enumerate(group)}
                if all(
                    self.like[a, b] >= max(CLEAR, self.like[a, self.pairs[a]] + 0.25)
                    and self.t[a]["kinds"] & self.m[b]["kinds"]
                    and not self.same_count(self.t[a], self.m[b])
                    for a, b in new.items()
                ):
                    self.pairs.update(new)
                    self.swapped |= set(group)

    def last_ones(self):
        """Pair two boxes that are the only ones left at the same place: one wrong count."""
        rest_t = [t for t in self.truth if t["core"] and t["id"] not in self.pairs]
        used = set(self.pairs.values())
        rest_m = [m for m in self.answer if m["id"] not in used and not m["made"]]
        rest_m = [m for m in rest_m if m["value"] is not None]
        fits = [(t, m) for t in rest_t for m in rest_m if self.structure(t, m)]
        for t, m in fits:
            if sum(x is t for x, _ in fits) == 1 and sum(y is m for _, y in fits) == 1:
                self.pairs[t["id"]] = m["id"]
                self.by_place.add(t["id"])

    def same_count(self, t, m):
        """Tell whether the counts agree, in the main unit or in the second one."""
        return m["value"] is not None and m["value"] in (t["value"], *t.get("alt", {}).values())

    def points(self, t, m):
        """Return the points of a pair, or None if the two must not be paired."""
        like, kind = self.like[t["id"], m["id"]], bool(t["kinds"] & m["kinds"])
        same, place = self.same_count(t, m), self.same_parent(t, m)
        if t["made"] or m["made"]:
            if not kind or not (same or place):
                return None
            return 0.4 + 0.3 * place + same * (1 + 0.6 * t["core"])
        if not same:
            open_ = t["value"] is None or m["value"] is None
            if like >= CLEAR and (kind or open_):
                if not (t["core"] or open_):  # an optional box needs the same count
                    return None
                if self.pairs and not place and like < 0.75:
                    return None
            elif not (m["value"] is None and kind and place):
                return None
        points = 0.5 * kind + 0.5 * like + 0.3 * place
        if same:
            points += 1 + 0.6 * t["core"]
        return points

    def climb(self, box, boxes, passable):
        """Return the parents of a box, and those above steps that may be missing or added."""
        out, todo, seen = set(), list(box["above"]), set()
        while todo:
            p = todo.pop()
            out.add(p)
            if p is None or p in seen or p not in boxes:
                continue
            seen.add(p)
            if boxes[p]["kind"] == "step" and passable(boxes[p]):
                todo += boxes[p]["above"]
        return out

    def same_parent(self, t, m):
        """Tell whether two boxes hang on the same box; optional steps in between do not count."""
        back = {b: a for a, b in self.pairs.items()}

        def extra(box):
            return box["id"] not in back or not self.t[back[box["id"]]]["core"]

        above_t = self.climb(t, self.t, lambda box: not box["core"])
        above_m = self.climb(m, self.m, extra)
        if None in above_t and None in above_m:
            return True
        return any(self.pairs.get(p) in above_m for p in above_t if p is not None)

    def structure(self, t, m):
        """Tell whether kind and parent of a pair are right."""
        return bool(t["kinds"] & m["kinds"]) and self.same_parent(t, m)

    def unclear(self):
        """Return the pairs that a person should look at, as ``(truth, answer, why)``."""
        out = []
        for a, b in self.pairs.items():
            t, m = self.t[a], self.m[b]
            if t["made"] or m["made"] or not t["core"] or m["value"] is None:
                continue
            like = self.like[a, b]
            if self.same_count(t, m):
                if like >= WEAK:
                    continue
                beside = [x for x in self.truth if x["parent"] == t["parent"] and x is not t]
                mixed = any(x["kind"] == t["kind"] and not x["made"] for x in beside)
                named = words(" ".join(t["labels"]))[0] and words(" ".join(m["labels"]))[0]
                if not self.structure(t, m):
                    out.append((t, m, "same count, but another label and another place"))
                elif mixed and named:
                    out.append((t, m, "same count, but the labels have nothing in common"))
            elif a in self.swapped:
                out.append((t, m, "counts changed places"))
            elif a in self.by_place:
                out.append((t, m, "paired by place only, the counts and the labels differ"))
            elif like < 0.75:
                out.append((t, m, "paired by similar labels, the counts differ"))
        return out
