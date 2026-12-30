"""Read the Slither and Mythril outputs and map their warnings to DASP categories."""
import collections, json, zipfile
from pathlib import Path
from common import DATA, RESULTS, near, read_csv, labels_a, labels_b

MAP = collections.defaultdict(dict)
for _r in read_csv(DATA / "warning_to_dasp.csv"):
    MAP[_r["tool"]][_r["warning"]] = _r["dasp_category"]


def findings(tool, js):
    """List of (category, lines); warnings outside the mapping are discarded."""
    out = []
    if tool == "slither":
        for d in js.get("results", {}).get("detectors", []):
            cat = MAP[tool].get(d["check"])
            if cat:
                out.append((cat, {n for e in d.get("elements", []) for n in e.get("source_mapping", {}).get("lines", [])}))
    else:
        for i in js.get("issues", []):
            cat = MAP[tool].get(f"SWC-{i.get('swc-id')}")
            if cat:
                out.append((cat, {i["lineno"]} if i.get("lineno") else set()))
    return out


def load(set_name, tool):
    """{id: findings} for every file the tool could analyse."""
    names = {}
    if set_name == "A":
        for r in read_csv(DATA / "setA_map.csv"):
            p = Path(r["path"])
            names[f"{p.parent.name}__{p.stem}.json"] = r["id"]
    out = {}
    with zipfile.ZipFile(RESULTS / "static_raw" / f"set{set_name}_{tool}.zip") as z:
        for n in z.namelist():
            js = json.loads(z.read(n))
            if js.get("success"):
                out[names.get(n, Path(n).stem)] = findings(tool, js)
    return out


def score(set_name, tool):
    """Hits per labelled pair, plus precision at both levels."""
    lab = labels_a() if set_name == "A" else labels_b()
    found = load(set_name, tool)
    if set_name == "B":                      # Set B: only the files the tool could analyse
        lab = {i: v for i, v in lab.items() if i in found}
    else:                                    # Set A: warnings on contracts outside the 140 scored ones do not count
        found = {i: v for i, v in found.items() if i in lab}
    hits, n, tpc, tpl = {}, 0, 0, 0
    for i, fs in found.items():
        for c, ls in fs:
            n += 1
            tpc += c in lab.get(i, {})
            tpl += c in lab.get(i, {}) and near(ls, lab[i][c])
    for i, d in lab.items():
        for c, ll in d.items():
            got = [ls for k, ls in found.get(i, []) if k == c]
            hits[(i, c)] = (int(bool(got)), int(any(near(ls, ll) for ls in got)))
    return hits, (tpc / n if n else None), (tpl / n if n else None)
