"""LLM-as-judge baseline: a local model decides, for each sampled indicator, whether the event
view supports it. Cross-judging: each model judges only the other model's indicators.

usage: python pipeline/judge.py --model gpt-oss:20b --items bench/judge_items.json --bench bench --out runs_judge
"""
import argparse, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_llm as R  # noqa: E402

SYSTEM = ("You check whether the security indicators mentioned in an incident summary are supported "
          "by the event log the summary was written from.")
ASK = ("For each indicator above, answer SUPPORTED if it appears in the events, allowing for "
       "equivalent notation (letter case, registry hive abbreviations such as HKLM for "
       "HKEY_LOCAL_MACHINE, or a path shortened with an ellipsis), and UNSUPPORTED otherwise. "
       "Reply with one line per indicator in the form '<number>: SUPPORTED' or '<number>: UNSUPPORTED', "
       "and nothing else.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--items", default="bench/judge_items.json")
    ap.add_argument("--bench", default="bench")
    ap.add_argument("--out", default="runs_judge")
    ap.add_argument("--provider", default="ollama", choices=["ollama", "gemini", "openai", "anthropic"])
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds between requests (free tiers)")
    a = ap.parse_args()
    key = None
    if a.provider != "ollama":
        key = R.load_env(".env").get(R.KEYS[a.provider])
        if not key:
            sys.exit(f"{R.KEYS[a.provider]} not found in .env")
    items = json.load(open(a.items, encoding="utf-8"))
    mine = [x for x in items if x["source_model"] != a.model]        # judge the other model only
    groups = {}
    for x in mine:
        groups.setdefault((x["id"], x["source_model"]), []).append(x)
    tag = a.model.replace(":", "_")
    os.makedirs(os.path.join(a.out, tag), exist_ok=True)
    R.SEED, R.TEMP = 1, 0.0
    done = 0
    for (sid, src), xs in sorted(groups.items()):
        out = os.path.join(a.out, tag, f"{sid}__{src.replace(':', '_')}.json")
        if os.path.exists(out):
            continue
        events = open(os.path.join(a.bench, "r2", sid + ".txt"), encoding="utf-8").read()
        lines = "\n".join(f"{i + 1}. {x['indicator']}" for i, x in enumerate(xs))
        user = "EVENTS\n" + events + "\n\nINDICATORS\n" + lines + "\n\n" + ASK
        t0 = time.time()
        try:
            text, tin, tout, extra = R.call(a.provider, key, a.model, SYSTEM, user)
        except Exception as e:
            msg = str(e)
            print("error", sid, src, msg[:200], flush=True)
            if "429" in msg[:20] and re.search(r"per ?day|perday|daily", msg, re.I):
                print("JUDGE_DAILY_QUOTA", flush=True)
                sys.exit(3)
            time.sleep(a.sleep)
            continue
        verdicts = {}
        for m in re.finditer(r"(\d+)\s*[:.)-]\s*\**\s*(SUPPORTED|UNSUPPORTED)", text, re.I):
            verdicts[int(m.group(1))] = m.group(2).upper()
        json.dump({"judge": a.model, "id": sid, "source_model": src,
                   "items": [{"key": x["key"], "indicator": x["indicator"],
                              "verdict": verdicts.get(i + 1)} for i, x in enumerate(xs)],
                   "raw": text, "input_tokens": tin, "output_tokens": tout,
                   "seconds": round(time.time() - t0, 1), **extra}, open(out, "w"), indent=1)
        done += 1
        time.sleep(a.sleep)
        if done % 10 == 0:
            print(f"{done}/{len(groups)} judged", flush=True)
    print("JUDGE_FINISHED", done, flush=True)


if __name__ == "__main__":
    main()
