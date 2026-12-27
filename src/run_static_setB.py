#!/usr/bin/env python3
"""Run Slither and Mythril on the original source files of Set B, at the audited commits.

    python src/run_static_setB.py

Downloads the 16 repositories (several GB) to repos/. Files with a result are skipped.
Outputs: new_runs/static_setB/<tool>/<id>.json and <tool>_log.csv
"""
import csv, json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
REPOS = ROOT / "repos"
OUT = ROOT / "new_runs/static_setB"
BIN = Path(sys.executable).parent
rows = list(csv.DictReader(open(ROOT / "data/setB_labels.csv", encoding="utf-8")))

def safe(s): return re.sub(r"[^A-Za-z0-9._-]", "_", s)

def prep(repo, commit):
    d = REPOS / safe(repo + "@" + commit[:10])
    if (d / ".ok").exists():
        return d
    d.mkdir(parents=True, exist_ok=True)
    url = f"https://github.com/{repo}"
    def g(*a, t=600):
        return subprocess.run(["git", *a], cwd=d, capture_output=True, text=True, timeout=t)
    if not (d / ".git").exists(): g("init", "-q")
    g("remote", "remove", "origin"); g("remote", "add", "origin", url)
    r = g("fetch", "-q", "--depth", "1", "origin", commit)
    if r.returncode: r = g("fetch", "-q", "origin")   # fallback: fetch everything
    g("checkout", "-q", "-f", commit)
    g("submodule", "update", "--init", "--recursive", "--depth", "1", t=900)
    for cfg in ("foundry.toml",):       # Slither would call forge if this file exists; use solc instead
        if (d / cfg).exists(): (d / cfg).rename(d / (cfg + ".off"))
    (d / ".ok").write_text("ok")
    return d

ART = Path.home() / ".solc-select/artifacts"
def solc_for(f):
    txt = f.read_text(encoding="utf-8", errors="replace") if f.exists() else ""
    m = re.search(r"pragma solidity\s*([^;]+);", txt)
    v = re.search(r"0\.8\.(\d+)", m.group(1)) if m else None
    minor = int(v.group(1)) if v else 24
    avail = sorted(int(p.name.split("-0.8.")[1]) for p in ART.glob("solc-0.8.*"))
    pick = min([a for a in avail if a >= minor] or avail[-1:])
    return ART / f"solc-0.8.{pick}" / f"solc-0.8.{pick}"

def remaps_for(d: Path):
    out = []
    rf = d / "remappings.txt"
    if rf.exists():
        for line in rf.read_text(errors="replace").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                out.append(line)
    nm = d / "node_modules"
    if nm.exists():
        for p in sorted(nm.iterdir()):
            if p.name.startswith("."):
                continue
            if p.name.startswith("@") and p.is_dir():
                for q in sorted(p.iterdir()):
                    out.append(f"{p.name}/{q.name}/={q.relative_to(d)}/")
            else:
                out.append(f"{p.name}/={p.relative_to(d)}/")
    seen, res = set(), []
    for r in out:
        k = r.split("=")[0]
        if k not in seen:
            seen.add(k); res.append(r)
    return res


def run(tool, job):
    bid, d, rel = job
    R = remaps_for(d)
    sfile = d / "_myth_settings.json"
    sfile.write_text(json.dumps({"remappings": R}))
    f = d / rel
    out = OUT / tool / f"{bid}.json"
    if out.exists(): return bid, tool, "skip"
    if not f.exists(): return bid, tool, "file_missing"
    if tool == "slither":
        cmd = [str(BIN / "slither"), rel, "--compile-force-framework", "solc", "--solc", str(solc_for(f)), "--solc-remaps", " ".join(R), "--json", "-", "--disable-color"]; to = 600
    else:
        sv = solc_for(f).parent.name.replace("solc-", "")
        cmd = [str(BIN / "myth"), "analyze", rel, "-o", "json", "-t", "1", "--execution-timeout", "180", "--solv", sv, "--solc-json", str(sfile)]; to = 360
    try:
        p = subprocess.run(cmd, cwd=d, capture_output=True, text=True, timeout=to)
        txt = p.stdout.strip()
        try:
            status = "ok" if json.loads(txt).get("success") else "error"
        except Exception:
            status = "error"
        if status == "ok":
            out.parent.mkdir(parents=True, exist_ok=True); out.write_text(txt)
        return bid, tool, f"{status}({p.returncode})"
    except subprocess.TimeoutExpired:
        return bid, tool, "timeout"

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    repos = {}
    for r in rows:
        repos.setdefault((r["repo"], r["commit"]), None)
    with ThreadPoolExecutor(4) as ex:
        dirs = dict(zip(repos, ex.map(lambda k: prep(*k), repos)))
    jobs = [(r["id"], dirs[(r["repo"], r["commit"])], r["source_file"]) for r in rows]
    logs = {"slither": [], "mythril": []}
    with ThreadPoolExecutor(4) as ex:
        for tool in ("slither", "mythril"):
            for res in ex.map(lambda j: run(tool, j), jobs):
                logs[tool].append(res)
                print(*res, flush=True)
    for tool, res in logs.items():
        with open(OUT / f"{tool}_log.csv", "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["id", "tool", "status"]); w.writerows(res)

if __name__ == "__main__":
    main()
