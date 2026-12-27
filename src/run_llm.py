"""Query the models. Not needed to check the paper: the answers are already in results/llm_raw.

    python src/prepare_inputs.py --smartbugs smartbugs-curated       # first, to create inputs/
    python src/run_llm.py --set A --dry-run --ids A014               # print one full prompt, call nothing
    python src/run_llm.py --set A --models gpt-4.1 --runs 3          # OpenAI
    python src/run_llm.py --set B --models gpt-4.1 --runs 3          # OpenRouter

Keys are read from environment variables only: GEMINI_EXPRESS_API_KEY, OPENAI_API_KEY, OPENROUTER_API_KEY.
Answers go to new_runs/set<A|B>_<model>.jsonl; the published answers are never overwritten.
Temperature, top_p and seed are not set. Gemini runs with thinking level "high".
"""
import argparse, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from common import INPUTS, ROOT, labels_a, labels_b

MODEL_ID = {"gemini-3.1-pro": "gemini-3.1-pro-preview", "gemini-3.1-flash-lite": "gemini-3.1-flash-lite",
            "gpt-4.1": "gpt-4.1", "gpt-4.1-mini": "gpt-4.1-mini", "gpt-4o-mini": "gpt-4o-mini"}


def build_prompt(set_name, cid):
    system, user = (ROOT / "prompt.txt").read_text(encoding="utf-8").split("\n\n", 1)
    lines = (INPUTS / f"set{set_name}" / f"{cid}.sol").read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    w = len(str(len(lines)))
    code = "\n".join(f"{i:>{w}}| {l}" for i, l in enumerate(lines, 1))
    return system.strip(), user.replace("{CODE}", code)


def call_gemini(model, system, user):
    from google import genai
    from google.genai import types
    client = genai.Client(enterprise=True, api_key=os.environ["GEMINI_EXPRESS_API_KEY"])
    r = client.models.generate_content(model=model, contents=user, config=types.GenerateContentConfig(
        system_instruction=system, max_output_tokens=32000,
        thinking_config=types.ThinkingConfig(thinking_level="high")))
    u = r.usage_metadata
    return r.text or "", {"in": u.prompt_token_count, "out": u.candidates_token_count,
                          "thoughts": u.thoughts_token_count, "model_version": r.model_version}


def call_gpt(model, system, user, openrouter):
    from openai import OpenAI
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if openrouter:
        c = OpenAI(api_key=os.environ["OPENROUTER_API_KEY"], base_url="https://openrouter.ai/api/v1")
        r = c.chat.completions.create(model="openai/" + model, max_tokens=8000, messages=msgs)
    else:
        c = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        r = c.chat.completions.create(model=model, max_completion_tokens=8000, messages=msgs)
    return r.choices[0].message.content or "", {"in": r.usage.prompt_tokens, "out": r.usage.completion_tokens,
                                                "stop": r.choices[0].finish_reason}


def one(job):
    set_name, name, run, cid = job
    system, user = build_prompt(set_name, cid)
    rec = {"id": cid, "model_name": name, "model_id": MODEL_ID[name], "run": run, "date": time.strftime("%Y-%m-%d %H:%M:%S")}
    for attempt in range(4):
        try:
            raw, usage = (call_gemini(MODEL_ID[name], system, user) if name.startswith("gemini")
                          else call_gpt(MODEL_ID[name], system, user, set_name == "B"))
            rec.update(raw=raw, usage=usage, error=None)
            break
        except Exception as e:                       # failures are kept, never dropped
            rec.update(raw="", usage=None, error=f"{type(e).__name__}: {str(e)[:300]}")
            time.sleep(5 * (attempt + 1))
    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices="AB", required=True, dest="set_name")
    ap.add_argument("--models", default=",".join(MODEL_ID))
    ap.add_argument("--ids", default="")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ids = a.ids.split(",") if a.ids else sorted(labels_a() if a.set_name == "A" else labels_b())
    if a.dry_run:
        s, u = build_prompt(a.set_name, ids[0])
        sys.exit(print(f"=== SYSTEM ===\n{s}\n=== USER ===\n{u}\n[{len(ids)} files would be sent]"))
    (ROOT / "new_runs").mkdir(exist_ok=True)
    for name in a.models.split(","):
        jobs = [(a.set_name, name, r, i) for r in range(1, a.runs + 1) for i in ids]
        with open(ROOT / "new_runs" / f"set{a.set_name}_{name}.jsonl", "a", encoding="utf-8") as f, ThreadPoolExecutor(a.jobs) as ex:
            for rec in ex.map(one, jobs):
                f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
        print(name, len(jobs), "calls finished")


if __name__ == "__main__":
    main()
