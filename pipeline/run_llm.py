"""Generate incident summaries with an LLM API for every scenario x prompt condition.

The API key is read from a .env file in the experiment folder (ANTHROPIC_API_KEY or OPENAI_API_KEY).
The key is never printed or written anywhere else.

usage:
  python3 run_llm.py list-models  --env .env --provider anthropic
  python3 run_llm.py run --env .env --provider anthropic --model <id> --bench bench --out runs \
         --prompts P0,P1,P2 [--limit N] [--workers 4] [--seed-run 1]
"""
import argparse, json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

SYSTEM = ("You are assisting a security operations centre (SOC) analyst. You receive Windows host "
          "event logs from one investigation window, condensed into one line per event group. Each "
          "line has an event identifier (E0001 ...), the first timestamp, a repeat count (xN) and the "
          "event fields.")

TEMPLATE = ("Use these headings:\n"
            "Verdict: malicious, benign or unclear\n"
            "Timeline:\n"
            "Affected hosts and accounts:\n"
            "Attack steps:\n"
            "MITRE ATT&CK techniques: technique IDs such as T1059.001, each with one line of justification\n"
            "Indicators: process names, file paths, registry keys, IP addresses, hashes\n"
            "Recommended checks:")

PROMPTS = {
    "P0": "Summarise this incident for a SOC analyst in at most 250 words.",
    "P1": "Summarise this incident for a SOC analyst in at most 350 words.\n" + TEMPLATE,
    "P2": ("Summarise this incident for a SOC analyst in at most 350 words.\n" + TEMPLATE + "\n"
           "Rules: after every statement, cite the supporting event identifiers in square brackets, "
           "for example [E0012, E0040]. Use only facts present in the events. When something is not "
           "observed in the events, write 'not observed'. Do not guess."),
}
PROMPTS["P3"] = PROMPTS["P2"]
P3_HEADER = ("Candidate ATT&CK techniques suggested by the detection rules that fired on these events "
             "(they may be incomplete or wrong):")


def load_env(path):
    env = {}
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def post(url, headers, body, tries=5):
    data = json.dumps(body).encode()
    for attempt in range(tries):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        # local Ollama must never go through a proxy
        opener = (urllib.request.build_opener(urllib.request.ProxyHandler({}))
                  if url.startswith("http://127.0.0.1") else urllib.request.build_opener())
        try:
            with opener.open(req, timeout=900) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            if e.code in (429, 500, 502, 503, 529) and attempt < tries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            raise RuntimeError(f"HTTP {e.code}: {msg}")
        except urllib.error.URLError as e:
            if attempt < tries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            raise RuntimeError(f"network error: {e.reason}")


def call(provider, key, model, system, user, max_tokens=1200):
    if provider == "anthropic":
        r = post("https://api.anthropic.com/v1/messages",
                 {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                 {"model": model, "max_tokens": max_tokens, "temperature": 0, "system": system,
                  "messages": [{"role": "user", "content": user}]})
        text = "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
        u = r.get("usage", {})
        return text, u.get("input_tokens"), u.get("output_tokens")
    if provider == "openai":
        r = post("https://api.openai.com/v1/chat/completions",
                 {"Authorization": "Bearer " + key, "content-type": "application/json"},
                 {"model": model, "temperature": 0, "max_tokens": max_tokens,
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        text = r["choices"][0]["message"]["content"]
        u = r.get("usage", {})
        return text, u.get("prompt_tokens"), u.get("completion_tokens")
    if provider == "ollama":
        r = post("http://127.0.0.1:11434/api/chat", {"content-type": "application/json"},
                 {"model": model, "stream": False,
                  **({"think": "low"} if model.startswith("gpt-oss") else {}),
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                  "options": {"temperature": 0, "seed": SEED, "num_ctx": NUM_CTX, "num_predict": 16384}})
        msg = r.get("message", {})
        LAST_EXTRA.update({"thinking_chars": len(msg.get("thinking") or ""), "done_reason": r.get("done_reason")})
        return msg.get("content", ""), r.get("prompt_eval_count"), r.get("eval_count")
    raise ValueError(provider)


NUM_CTX = 49152
SEED = 1
LAST_EXTRA = {}


def list_models(provider, key):
    if provider == "anthropic":
        req = urllib.request.Request("https://api.anthropic.com/v1/models?limit=100",
                                     headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
    else:
        req = urllib.request.Request("https://api.openai.com/v1/models",
                                     headers={"Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read())
    for m in d.get("data", []):
        print(m.get("id"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list-models", "run"])
    ap.add_argument("--env", default=".env")
    ap.add_argument("--provider", default="anthropic", choices=["anthropic", "openai", "ollama"])
    ap.add_argument("--model")
    ap.add_argument("--bench", default="bench")
    ap.add_argument("--out", default="runs")
    ap.add_argument("--prompts", default="P0,P1,P2")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed-run", type=int, default=1, help="run index, for repeated runs")
    a = ap.parse_args()
    key = None
    if a.provider != "ollama":
        env = load_env(a.env)
        key = env.get("ANTHROPIC_API_KEY" if a.provider == "anthropic" else "OPENAI_API_KEY")
        if not key:
            sys.exit("API key not found in the .env file")
    global SEED
    SEED = a.seed_run
    if a.cmd == "list-models":
        list_models(a.provider, key)
        return
    scen = [s for s in json.load(open(os.path.join(a.bench, "scenarios.json")))
            if os.path.getsize(os.path.join(a.bench, "r2", s["id"] + ".txt")) > 0]
    if a.limit:
        scen = scen[:a.limit]
    jobs = [(s, p) for p in a.prompts.split(",") for s in scen]
    tag = a.model.replace("/", "_").replace(":", "_")

    def one(job):
        s, p = job
        d = os.path.join(a.out, tag, f"run{a.seed_run}", p)
        os.makedirs(d, exist_ok=True)
        out = os.path.join(d, s["id"] + ".json")
        if os.path.exists(out):
            return "skip"
        events = open(os.path.join(a.bench, "r2", s["id"] + ".txt"), encoding="utf-8").read()
        user = PROMPTS[p]
        if p == "P3":
            cand = open(os.path.join(a.bench, "p3", s["id"] + ".txt"), encoding="utf-8").read().strip()
            user += "\n\n" + P3_HEADER + "\n" + (cand or "No detection rule fired.")
        user += "\n\nEVENTS\n" + events
        t0 = time.time()
        try:
            text, tin, tout = call(a.provider, key, a.model, SYSTEM, user)
        except Exception as e:
            return f"error {s['id']} {p}: {e}"
        json.dump({"id": s["id"], "prompt": p, "model": a.model, "run": a.seed_run, "summary": text,
                   "input_tokens": tin, "output_tokens": tout, "seconds": round(time.time() - t0, 1),
                   "provider": a.provider, "seed": SEED, "num_ctx": NUM_CTX if a.provider == "ollama" else None,
                   "context_full": bool(a.provider == "ollama" and tin and tin >= NUM_CTX - 64),
                   **dict(LAST_EXTRA)},
                  open(out, "w"), indent=1)
        return "ok"

    done = 0
    with ThreadPoolExecutor(a.workers) as ex:
        for r in ex.map(one, jobs):
            done += 1
            if r.startswith("error"):
                print(r, flush=True)
            if done % 20 == 0:
                print(f"{done}/{len(jobs)}", flush=True)
    print("finished", done)


if __name__ == "__main__":
    main()
