"""Recompute every number, table and figure of the paper from the raw outputs. No API key is needed.

    python src/analyse.py        # writes results/tables/*.csv and results/figures/*.png
"""
import numpy as np
from scipy.stats import binomtest
from common import CATS, MODELS, RESULTS, RUNS, labels_a, labels_b, load_llm, near, write_csv
import static_tools

NB = 2000
LAB = {"A": labels_a(), "B": labels_b()}
PAIRS = {s: [(i, c) for i, d in LAB[s].items() for c in d] for s in LAB}
LLM = {s: {m: load_llm(s, m) for m in MODELS} for s in LAB}
TOOLS = {"slither": "Slither", "mythril": "Mythril"}
STATIC = {s: {t: static_tools.score(s, t) for t in TOOLS} for s in LAB}
TAB = RESULTS / "tables"


def hits(s, m, level=0):
    """3 x n array: item detected in run r (level 0 = contract, 1 = line)."""
    out = np.zeros((3, len(PAIRS[s])), int)
    for k, r in enumerate(RUNS):
        for j, (i, c) in enumerate(PAIRS[s]):
            got = [ls for cc, ls in LLM[s][m][r].get(i, []) if cc == c]
            out[k, j] = bool(got) if level == 0 else any(near(ls, LAB[s][i][c]) for ls in got)
    return out


def summary(s, m, rng):
    """Mean of three runs with 95% percentile bootstrap intervals (resampling contracts or findings)."""
    ids = list(LAB[s])
    idx = rng.integers(0, len(ids), (NB, len(ids)))
    point, boot = [], []
    for r in RUNS:
        a = []
        for i in ids:
            fs, lab = LLM[s][m][r].get(i, []), LAB[s][i]
            a.append([len(fs), sum(c in lab for c, _ in fs), sum(c in lab and near(ls, lab[c]) for c, ls in fs),
                      sum(any(c == k for c, _ in fs) for k in lab),
                      sum(any(c == k and near(ls, lab[k]) for c, ls in fs) for k in lab), len(lab)])
        a = np.array(a, float)
        for x, store in ((a.sum(0)[None], point), (a[idx].sum(1), boot)):
            nf, tpc, tpl, hc, hl, n = x.T
            with np.errstate(divide="ignore", invalid="ignore"):
                res = []
                for tp, h in ((tpc, hc), (tpl, hl)):
                    p, rec = np.where(nf > 0, tp / nf, 0.0), h / n
                    res += [p, rec, np.where(p + rec > 0, 2 * p * rec / (p + rec), 0.0)]
            store.append(res)
    point, boot = np.mean(point, axis=0)[:, 0], np.mean(boot, axis=0)
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=1)
    return [round(float(v), 3) for t in zip(point, lo, hi) for v in t]


def holm(ps):
    order, out, run = sorted(range(len(ps)), key=lambda i: ps[i]), [0.0] * len(ps), 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i]))
        out[i] = run
    return out


def expected_gap(h_a, cat_a, h_b, cat_b, rng):
    """Observed recall on B minus recall on A re-weighted to the category mix of B."""
    w = {c: float((cat_b == c).mean()) for c in dict.fromkeys(CATS) if (cat_b == c).any()}
    pos = {c: np.where(cat_a == c)[0] for c in w}
    exp = lambda ix: sum(w[c] * h_a[:, ix[c]].mean() for c in w)
    e, o, n = exp(pos), h_b.mean(), h_b.shape[1]
    g = np.empty(NB)
    for b in range(NB):
        ea = exp({c: rng.choice(pos[c], len(pos[c]), replace=True) for c in w})
        g[b] = h_b[:, rng.integers(0, n, n)].mean() - ea
    return [round(float(v), 3) for v in (e, o, o - e, *np.percentile(g, [2.5, 97.5]))]


def main():
    # ---- scores -------------------------------------------------------------------------------
    rng = np.random.default_rng(20261220)
    cols = [f"{k}{x}" for k in ("precision", "recall", "f1", "line_precision", "line_recall", "line_f1")
            for x in ("", "_low", "_high")]
    rows = {"A": [[n, *summary("A", m, rng)] for m, n in MODELS.items()]}
    static_rows, n = [], len(LAB["A"])
    for t, name in TOOLS.items():
        h, p, pl = STATIC["A"][t]
        x = np.array([h[k] for k in PAIRS["A"]], float)
        b = x[rng.integers(0, n, (NB, n))].mean(1)
        q = np.percentile(b, [2.5, 97.5], axis=0)
        r, rl = x.mean(0)
        static_rows.append([name] + [round(float(v), 3) for v in
                                     (p, r, q[0, 0], q[1, 0], 2 * p * r / (p + r), pl, rl, q[0, 1], q[1, 1])])
    rows["B"] = [[n_, *summary("B", m, rng)] for m, n_ in MODELS.items()]
    write_csv(TAB / "setA_llm_scores.csv", ["model"] + cols, rows["A"])
    write_csv(TAB / "setA_static_scores.csv", ["tool", "precision", "recall", "recall_low", "recall_high", "f1",
                                               "line_precision", "line_recall", "line_recall_low", "line_recall_high"], static_rows)
    empty = {m: sum(not LLM["B"][m][r][i] for r in RUNS for i in LAB["B"]) for m in MODELS}
    write_csv(TAB / "setB_llm_scores.csv", ["model"] + cols + ["empty_answers", "answers"],
              [r + [empty[m], 3 * len(LAB["B"])] for r, m in zip(rows["B"], MODELS)])

    # ---- recall by category -------------------------------------------------------------------
    H = {s: {m: hits(s, m) for m in MODELS} for s in LAB}
    HS = np.array
    stat_a = {t: HS([[STATIC["A"][t][0][k][0] for k in PAIRS["A"]]]) for t in TOOLS}
    cat = {s: HS([c for _, c in PAIRS[s]]) for s in LAB}
    per = {"A": [], "B": []}
    for s in LAB:
        systems = list(H[s].values()) + (list(stat_a.values()) if s == "A" else [])
        for c in CATS:
            if (cat[s] == c).any():
                per[s].append([c, int((cat[s] == c).sum())] + [round(float(h[:, cat[s] == c].mean()), 3) for h in systems])
        write_csv(TAB / f"set{s}_recall_by_category.csv",
                  ["category", "n"] + list(MODELS.values()) + (list(TOOLS.values()) if s == "A" else []), per[s])

    # ---- paired tests, stability, runs combined -----------------------------------------------
    maj = {(s, MODELS[m]): (H[s][m].sum(0) >= 2) for s in LAB for m in MODELS}
    maj.update({("A", TOOLS[t]): stat_a[t][0] > 0 for t in TOOLS})
    P, F, G, M, O = MODELS.values()
    tests = []
    for s, cmp_ in (("A", [(P, F), (P, M), (P, G), (M, G), (G, O), (P, O), (P, "Slither"), (P, "Mythril"), ("Slither", "Mythril")]),
                    ("B", [(P, F), (P, M), (P, G)])):
        part = []
        for x, y in cmp_:
            a, b_ = maj[s, x], maj[s, y]
            b, c = int((a & ~b_).sum()), int((~a & b_).sum())
            part.append([s, x, y, b, c, min(1.0, binomtest(min(b, c), b + c, 0.5).pvalue) if b + c else 1.0])
        tests += [r[:5] + [round(r[5], 4), round(q, 4)] for r, q in zip(part, holm([r[5] for r in part]))]
    write_csv(TAB / "mcnemar_tests.csv", ["set", "system_1", "system_2", "b_only_1", "c_only_2", "p_exact", "p_holm"], tests)
    st = []
    for s in LAB:
        for m, name in MODELS.items():
            k = H[s][m].sum(0)
            st.append([s, name, len(k), int((k == 3).sum()), int((k == 0).sum()), int(((k > 0) & (k < 3)).sum()),
                       int((k >= 2).sum()), int((k >= 1).sum())])
    write_csv(TAB / "stability.csv", ["set", "model", "items", "all_runs", "no_run", "some_runs",
                                      "found_by_majority", "found_in_any_run"], st)

    # ---- expected versus observed recall on Set B ---------------------------------------------
    rng = np.random.default_rng(20261221)
    gap = [[name, len(PAIRS["B"]), *expected_gap(H["A"][m], cat["A"], H["B"][m], cat["B"], rng)] for m, name in MODELS.items()]
    sl = STATIC["B"]["slither"][0]
    gap.append(["Slither", len(sl), *expected_gap(stat_a["slither"], cat["A"], HS([[v[0] for v in sl.values()]]),
                                                  HS([c for _, c in sl]), rng)])
    write_csv(TAB / "setB_expected_vs_observed.csv", ["system", "items", "expected", "observed", "gap", "gap_low", "gap_high"], gap)
    figures(per["A"], gap)
    print("Tables written to", TAB)


def figures(per, gap):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out = RESULTS / "figures"
    out.mkdir(exist_ok=True)
    names = list(MODELS.values()) + list(TOOLS.values())
    mat = np.array([r[2:] for r in per]).T
    f, a = plt.subplots(figsize=(9, 4.2))
    im = a.imshow(mat, vmin=0, vmax=1, cmap="Blues", aspect="auto")
    for (i, j), v in np.ndenumerate(mat):
        a.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8, color="white" if v > .55 else "black")
    a.set_yticks(range(len(names)), names)
    a.set_xticks(range(len(per)), [r[0].replace("_", "_\n") + f"\n(n={r[1]})" for r in per], fontsize=7)
    a.axhline(len(MODELS) - .5, color="black", lw=1)
    f.colorbar(im, fraction=.03, pad=.02)
    f.savefig(out / "fig1_setA_recall_by_category.png", dpi=300, bbox_inches="tight"); plt.close(f)

    f, a = plt.subplots(figsize=(5.6, 2.35))
    for i, (n, k, e, o, g, lo, hi) in enumerate(gap):
        c = "#B35900" if n == "Slither" else "#1F4E78"
        a.plot([o, e], [i, i], color=c, lw=1.6, alpha=.45, zorder=1)
        a.scatter(e, i, s=34, facecolor="white", edgecolor=c, lw=1.4, zorder=2)
        a.scatter(o, i, s=34, color=c, zorder=2)
        a.text(1.05, i, f"{g:+.2f} [{lo:+.2f}, {hi:+.2f}]".replace("-", "−"), va="center", fontsize=7.5)
    a.axhline(len(gap) - 1.5, color="#999", lw=.7, ls=":")
    a.grid(axis="x", color="#eee"); a.set_axisbelow(True); a.spines[["top", "right"]].set_visible(False)
    a.set_yticks(range(len(gap)), [r[0] + (f" ({r[1]} contracts)" if r[0] == "Slither" else " †" if "GPT" in r[0] else "") for r in gap], fontsize=8)
    a.set_ylim(len(gap) - .4, -.6); a.set_xlim(0, 1); a.set_xlabel("Contract-level recall", fontsize=8)
    a.text(1.05, -.95, "Gap [95% CI]", fontsize=7.5, fontweight="bold")
    a.scatter([], [], s=34, facecolor="white", edgecolor="#444", lw=1.4, label="Expected from Set A")
    a.scatter([], [], s=34, color="#444", label="Observed on Set B")
    a.legend(loc="lower left", bbox_to_anchor=(0, 1), ncol=2, frameon=False, fontsize=7.5)
    f.savefig(out / "fig2_setB_expected_vs_observed.png", dpi=300, bbox_inches="tight"); plt.close(f)


if __name__ == "__main__":
    main()
