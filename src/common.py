"""Shared paths, labels and matching rules."""
import collections, csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA, RESULTS = ROOT / "data", ROOT / "results"
INPUTS = ROOT / "inputs"          # created by prepare_inputs.py, not stored in the repository
TOL = 2                           # line tolerance, fixed before any result was seen
RUNS = (1, 2, 3)
CATS = ["reentrancy", "access_control", "arithmetic", "unchecked_low_level_calls", "denial_of_service",
        "bad_randomness", "front_running", "time_manipulation", "short_addresses"]
MODELS = {"gemini-3.1-pro": "Gemini 3.1 Pro", "gemini-3.1-flash-lite": "Gemini 3.1 Flash-Lite",
          "gpt-4.1": "GPT-4.1", "gpt-4.1-mini": "GPT-4.1-mini", "gpt-4o-mini": "GPT-4o-mini"}


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def parse_lines(text):
    """'719-734' -> {719..734}; '822, 841' -> {822, 841}"""
    out = set()
    for part in text.split(","):
        a, _, b = part.strip().partition("-")
        out.update(range(int(a), int(b or a) + 1))
    return out


def labels_a():
    """{id: {category: lines}} for the 140 contracts of Set A ('other' is dropped)."""
    by_path = {}
    for c in json.loads((DATA / "smartbugs_vulnerabilities.json").read_text(encoding="utf-8")):
        d = collections.defaultdict(set)
        for v in c["vulnerabilities"]:
            if v["category"] in CATS:
                d[v["category"]].update(v["lines"])
        by_path[c["path"]] = dict(d)
    return {r["id"]: by_path[r["path"]] for r in read_csv(DATA / "setA_map.csv") if by_path[r["path"]]}


def labels_b():
    """{id: {category: lines}} for the 40 findings of Set B."""
    return {r["id"]: {r["dasp_category"]: parse_lines(r["error_lines"])}
            for r in read_csv(DATA / "setB_labels.csv")}


def near(a, b):
    return any(abs(x - y) <= TOL for x in a for y in b)


def parse_answer(raw):
    """Read a model answer. Returns (list of (category, lines), readable?)."""
    a, b = raw.find("{"), raw.rfind("}")
    try:
        items = json.loads(raw[a:b + 1])["vulnerabilities"]
        assert isinstance(items, list)
    except Exception:
        return [], False
    out = []
    for x in items:
        if not isinstance(x, dict):
            continue
        ls = x.get("lines", x.get("line", []))
        ls = [ls] if isinstance(ls, int) else ls if isinstance(ls, list) else []
        out.append((x.get("category"), {v for v in ls if isinstance(v, int)}))
    return out, True


def load_llm(set_name, model):
    """{run: {id: findings}} from results/llm_raw. Failed calls and unreadable answers count as no finding."""
    out = {r: {} for r in RUNS}
    with open(RESULTS / "llm_raw" / f"set{set_name}_{model}.jsonl", encoding="utf-8") as f:
        for line in f:
            x = json.loads(line)
            out[int(x["run"])][x["id"]] = [] if x.get("error") else parse_answer(x.get("raw", ""))[0]
    return out
