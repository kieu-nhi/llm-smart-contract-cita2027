"""Extra checks on Set B reported in the paper: clustered bootstrap, findings that do not share a file, files of
similar length, the 16 findings whose files Slither could analyse, precision when a warning may match any label
of its file, and the alternative category of finding B012.

    python src/sensitivity.py        # writes results/tables/setB_sensitivity.csv

The length comparison was added after the main results were known and is exploratory.
"""
import collections
import numpy as np
import analyse as A
from common import CATS, DATA, MODELS, RESULTS, RUNS, read_csv, parse_lines, write_csv

DRAWS = 10_000
META = {r["id"]: r for r in read_csv(DATA / "setB_labels.csv")}
LINES = {(r["set"], r["id"]): int(r["lines"]) for r in read_csv(DATA / "file_lengths.csv")}
BINS = {"100-299 lines": (100, 300), "300 lines or more": (300, 10**9)}


def clustered_gap(h_a, cat_a, h_b, cat_b, clusters):
    """95% interval of observed minus expected recall when whole clusters of findings are resampled."""
    rng = np.random.default_rng(7)
    names = sorted(set(clusters))
    k = np.array([names.index(c) for c in clusters])
    w = {c: float((cat_b == c).mean()) for c in CATS if (cat_b == c).any()}
    a = h_a.mean(0)
    exp = sum(w[c] * rng.choice(a[cat_a == c], (DRAWS, int((cat_a == c).sum()))).mean(1) for c in w)
    weight = np.stack([np.bincount(x, minlength=len(names)) for x in rng.integers(0, len(names), (DRAWS, len(names)))])[:, k]
    return np.percentile((weight * h_b.mean(0)).sum(1) / weight.sum(1) - exp, [2.5, 97.5])


def main():
    out, ids = [], list(META)
    add = lambda check, model, n, value, low="", high="": out.append(
        [check, model, n] + [round(float(v), 3) if v != "" else "" for v in (value, low, high)])
    cat = {s: np.array([c for _, c in A.PAIRS[s]]) for s in "AB"}
    by_file = [(META[i]["repo"], META[i]["source_file"]) for i in ids]
    by_repo = [META[i]["repo"] for i in ids]
    analysed = np.array([i in {k for k, _ in A.STATIC["B"]["slither"][0]} for i in ids])
    count = collections.Counter(by_file)
    single = np.array([count[f] == 1 for f in by_file])       # findings that are alone in their file
    single_repo = [r for r, s in zip(by_repo, single) if s]
    file_cats = collections.defaultdict(set)                  # every labelled category of a file
    for i, f in zip(ids, by_file):
        file_cats[f].add(META[i]["dasp_category"])
    for m in MODELS:
        h = A.hits("B", m)[:, single]
        add("recall, findings alone in their file", MODELS[m], int(single.sum()), h.mean())
        p = []
        for r in RUNS:
            fs = [(c, f) for i, f in zip(ids, by_file) for c, _ in A.LLM["B"][m][r].get(i, [])]
            p.append(sum(c in file_cats[f] for c, f in fs) / len(fs) if fs else 0.0)
        add("precision, warning may match any label of its file", MODELS[m], len(ids), np.mean(p))
    for m in ("gemini-3.1-pro", "gemini-3.1-flash-lite"):
        h = {s: A.hits(s, m) for s in "AB"}
        w = {c: float((cat["B"] == c).mean()) for c in set(cat["B"])}
        gap = h["B"].mean() - sum(w[c] * h["A"][:, cat["A"] == c].mean() for c in w)
        for label, cl in (("gap, resampling files", by_file), ("gap, resampling repositories", by_repo)):
            add(label, MODELS[m], len(set(cl)), gap, *clustered_gap(h["A"], cat["A"], h["B"], cat["B"], cl))
        hb, cb = h["B"][:, single], cat["B"][single]
        ws = {c: float((cb == c).mean()) for c in set(cb)}
        gs = hb.mean() - sum(ws[c] * h["A"][:, cat["A"] == c].mean() for c in ws)
        add("gap, findings alone in their file, resampling repositories", MODELS[m], len(set(single_repo)), gs,
            *clustered_gap(h["A"], cat["A"], hb, cb, single_repo))
        for s in "AB":
            n = np.array([LINES[s, i] for i, _ in A.PAIRS[s]])
            for label, (lo, hi) in BINS.items():
                pick = (n >= lo) & (n < hi)
                add(f"recall, Set {s}, {label}", MODELS[m], int(pick.sum()), h[s][:, pick].mean())
        add("recall, 16 findings whose files Slither analysed", MODELS[m], int(analysed.sum()), h["B"][:, analysed].mean())
    # B012 can also be read as denial of service: score Set B once more with that category
    A.LAB["B"]["B012"] = {"denial_of_service": parse_lines(META["B012"]["error_lines"])}
    A.PAIRS["B"] = [(i, c) for i, d in A.LAB["B"].items() for c in d]
    for m in MODELS:
        s = A.summary("B", m, np.random.default_rng(20261220))
        for k, label in ((3, "recall"), (6, "F1"), (12, "line recall")):
            add(f"{label}, B012 as denial_of_service", MODELS[m], len(ids), *s[k:k + 3])
    write_csv(RESULTS / "tables" / "setB_sensitivity.csv", ["check", "model", "n", "value", "ci_low", "ci_high"], out)
    print("Table written to", RESULTS / "tables" / "setB_sensitivity.csv")


if __name__ == "__main__":
    main()
