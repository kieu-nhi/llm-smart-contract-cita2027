"""Rebuild the exact files given to the models and check them against the stored SHA-256 values.

    git clone https://github.com/smartbugs/smartbugs-curated.git
    git -C smartbugs-curated checkout 230e649123477eff332742a59a1c7cc6dc286cab
    python src/prepare_inputs.py --smartbugs smartbugs-curated

Set A is read from the SmartBugs clone; Set B is downloaded from GitHub at the audited commits.
All comments are removed, line numbers stay unchanged and files get neutral names (inputs/setA, inputs/setB).
"""
import argparse, hashlib, re, urllib.parse, urllib.request
from pathlib import Path
from common import DATA, INPUTS, read_csv


def strip_comments(src, pad):
    """pad=True (Set A): comments become spaces and trailing spaces are cut.
    pad=False (Set B): comments are deleted, everything else is kept. Line numbers never change."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c in "\"'":                      # string literal: copy as is
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1]); i = j + 1
        elif src.startswith("//", i):
            j = src.find("\n", i); j = n if j < 0 else j
            out.append(" " * (j - i) if pad else ""); i = j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2); j = n if j < 0 else j + 2
            out.append(re.sub(r"[^\n]", " ", src[i:j]) if pad else re.sub(r"[^\n]", "", src[i:j])); i = j
        else:
            out.append(c); i += 1
    text = "".join(out)
    return "\n".join(line.rstrip() for line in text.split("\n")) if pad else text


def save(folder, cid, text, sha, pad):
    folder.mkdir(parents=True, exist_ok=True)
    data = strip_comments(text, pad).encode("utf-8")
    (folder / f"{cid}.sol").write_bytes(data)
    if hashlib.sha256(data).hexdigest() != sha:
        print("WARNING: differs from the file used in the study:", cid)
        return 0
    return 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--smartbugs", type=Path, help="folder of the SmartBugs Curated clone (Set A)")
    a = ap.parse_args()
    if a.smartbugs:
        rows = read_csv(DATA / "setA_map.csv")
        ok = sum(save(INPUTS / "setA", r["id"], (a.smartbugs / r["path"]).read_text(encoding="utf-8", errors="replace"),
                      r["input_sha256"], True) for r in rows)
        print(f"Set A: {ok}/{len(rows)} files identical to the study")
    cache, ok, rows = {}, 0, read_csv(DATA / "setB_labels.csv")
    for r in rows:
        url = f"https://raw.githubusercontent.com/{r['repo']}/{r['commit']}/{urllib.parse.quote(r['source_file'])}"
        if url not in cache:
            with urllib.request.urlopen(url, timeout=60) as resp:
                cache[url] = resp.read().decode("utf-8", errors="replace").replace("\r\n", "\n")
        ok += save(INPUTS / "setB", r["id"], cache[url], r["input_sha256"], False)
    print(f"Set B: {ok}/{len(rows)} files identical to the study")


if __name__ == "__main__":
    main()
