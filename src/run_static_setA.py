#!/usr/bin/env python3
"""Run Slither or Mythril on all 143 SmartBugs Curated contracts (Set A).

Usage:
    python src/run_static_setA.py slither --smartbugs smartbugs-curated
    python src/run_static_setA.py mythril --smartbugs smartbugs-curated

Needs slither-analyzer 0.11.6, mythril 0.24.8 and solc-select in the active environment.

Each contract is compiled with the solc version from versions.csv ("compiled version").
Outputs: new_runs/static_setA/<tool>/<category>__<name>.json and <tool>_log.csv
Already finished contracts are skipped, so the script can be re-run after a stop.
"""
import argparse, csv, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATA = None                     # set from --smartbugs
OUT = Path(__file__).resolve().parents[1] / "new_runs/static_setA"
BIN = Path(sys.executable).parent

def load_contracts():
    with open(DATA / "versions.csv", newline="") as f:
        return [(r["file"], r["compiled version"].strip()) for r in csv.DictReader(f)]

def run_one(tool, rel, ver, mythril_timeout):
    category = rel.split("/")[1]
    out_json = OUT / tool / f"{category}__{Path(rel).stem}.json"
    env = dict(os.environ, SOLC_VERSION=ver, PATH=f"{BIN}:{os.environ['PATH']}")
    if tool == "slither":
        out_json.unlink(missing_ok=True)
        cmd = [str(BIN / "slither"), rel, "--json", str(out_json)]
        limit = 300
    else:
        # Mythril needs solc >= 0.4.11 (--standard-json); older pragmas (^0.4.0 .. ^0.4.10) are
        # compiled with 0.4.11 instead. Wrapper forces the SWC-101 integer module on (see myth_wrapper.py).
        if tuple(map(int, ver.split("."))) < (0, 4, 11):
            ver = "0.4.11"
            env["SOLC_VERSION"] = ver
        cmd = [str(BIN / "python"), str(Path(__file__).with_name("myth_wrapper.py")),
               "analyze", rel, "-o", "json", "--execution-timeout", str(mythril_timeout)]
        limit = mythril_timeout + 240
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=DATA, env=env, capture_output=True, text=True, timeout=limit)
        code, stdout, stderr = p.returncode, p.stdout, p.stderr
        timed_out = False
    except subprocess.TimeoutExpired as e:
        code, stdout, stderr, timed_out = -1, "", str(e), True
    secs = round(time.time() - t0, 1)

    n_findings, status = 0, "error"
    if timed_out:
        status = "timeout"
    elif tool == "slither":
        try:
            d = json.loads(out_json.read_text())
            if d.get("success"):
                n_findings = len(d.get("results", {}).get("detectors", []))
                status = "ok"
        except Exception:
            pass
    else:
        try:
            d = json.loads(stdout)
            if d.get("success"):
                n_findings = len(d.get("issues", []))
                status = "ok"
            out_json.write_text(json.dumps(d, indent=1))
        except Exception:
            pass
    if status != "ok":
        (OUT / tool / f"{category}__{Path(rel).stem}.err.txt").write_text(
            f"$ {' '.join(cmd)}\nexit={code}\n--- stdout ---\n{stdout[-4000:]}\n--- stderr ---\n{stderr[-4000:]}")
    return dict(tool=tool, file=rel, category=category, solc=ver, status=status,
                exit_code=code, findings=n_findings, seconds=secs)

def main():
    global DATA
    ap = argparse.ArgumentParser()
    ap.add_argument("tool", choices=["slither", "mythril"])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--mythril-timeout", type=int, default=120)
    ap.add_argument("--smartbugs", type=Path, required=True)
    a = ap.parse_args()
    DATA = a.smartbugs.resolve()
    (OUT / a.tool).mkdir(parents=True, exist_ok=True)
    log = OUT / f"{a.tool}_log.csv"
    done = set()
    if log.exists():
        with open(log, newline="") as f:
            done = {r["file"] for r in csv.DictReader(f) if r["status"] == "ok"}
    todo = [c for c in load_contracts() if c[0] not in done]
    print(f"{a.tool}: {len(todo)} contracts to run ({len(done)} already done)", flush=True)
    fields = ["tool", "file", "category", "solc", "status", "exit_code", "findings", "seconds"]
    new = not log.exists()
    with open(log, "a", newline="") as f, ThreadPoolExecutor(a.jobs) as ex:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        futs = [ex.submit(run_one, a.tool, rel, ver, a.mythril_timeout) for rel, ver in todo]
        for i, fu in enumerate(futs, 1):
            r = fu.result()
            w.writerow(r); f.flush()
            print(f"[{i}/{len(todo)}] {r['status']:7} {r['findings']:3} findings {r['seconds']:6}s  {r['file']}", flush=True)

if __name__ == "__main__":
    main()
