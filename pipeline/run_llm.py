"""Generate incident summaries with an LLM for every scenario x prompt condition.

Providers: ollama (local), openai, anthropic, gemini.
API keys are read from the .env file (OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY).
A key is never printed or written anywhere else.

usage:
  python run_llm.py list-models --provider openai
  python run_llm.py run --provider anthropic --model <id> --prompts P0,P1,P2,P3 --workers 4 \
         --price-in 2 --price-out 10 --max-usd 40
"""
import argparse, json, os, re, sys, threading, time, urllib.request, urllib.error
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
# Revision: the same prompts with a neutral technique field that gives no example identifier,
# so the template cannot anchor the model on one technique.
TEMPLATE_N = TEMPLATE.replace("technique IDs such as T1059.001, each with one line of justification",
                              "ATT&CK technique or sub-technique IDs, each with one line of justification")
assert TEMPLATE_N != TEMPLATE
for _k in ("P1", "P2", "P3"):
    PROMPTS[_k + "n"] = PROMPTS[_k].replace(TEMPLATE, TEMPLATE_N)
P3_HEADER = ("Candidate ATT&CK techniques suggested by the detection rules that fired on these events "
             "(they may be incomplete or wrong):")

KEYS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}
NUM_CTX = 49152
MAX_OUT = 16384
SEED = 1
TEMP = 0.0


class HTTPFail(RuntimeError):
    def __init__(self, code, msg):
        super().__init__(f"HTTP {code}: {msg}")
        self.code, self.msg = code, msg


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


def post(url, headers, body, tries=6):
    data = json.dumps(body).encode()
    for attempt in range(tries):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        opener = (urllib.request.build_opener(urllib.request.ProxyHandler({}))
                  if url.startswith("http://127.0.0.1") else urllib.request.build_opener())
        try:
            with opener.open(req, timeout=1200) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:500]
            daily = e.code == 429 and re.search(r"per ?day|perday|daily", msg, re.I)
            if e.code in (408, 429, 500, 502, 503, 504, 529) and attempt < tries - 1 and not daily:
                time.sleep(min(120, 15 * (attempt + 1)))
                continue
            raise HTTPFail(e.code, msg)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < tries - 1:
                time.sleep(min(120, 15 * (attempt + 1)))
                continue
            raise RuntimeError(f"network error: {e}")


def with_fallback(send, body, optional):
    """send(body); on HTTP 400 that names an optional parameter, drop it and retry.
    Returns (response, list of parameters dropped)."""
    dropped = []
    while True:
        try:
            return send(body), dropped
        except HTTPFail as e:
            if e.code != 400:
                raise
            hit = None
            for name, path in optional:
                if name in dropped:
                    continue
                if any(w in e.msg.lower() for w in name.split("|")):
                    hit = (name, path)
                    break
            if not hit:
                raise
            d = body
            for k in hit[1][:-1]:
                d = d.get(k, {})
            d.pop(hit[1][-1], None)
            dropped.append(hit[0])


def call(provider, key, model, system, user):
    """returns text, input tokens, output tokens, extra fields"""
    if provider == "openai":
        body = {"model": model, "instructions": system, "input": user, "max_output_tokens": MAX_OUT,
                "temperature": 0, "reasoning": {"effort": "low"}, "store": False}
        r, dropped = with_fallback(
            lambda b: post("https://api.openai.com/v1/responses",
                           {"Authorization": "Bearer " + key, "content-type": "application/json"}, b),
            body, [("temperature", ["temperature"]), ("reasoning|effort", ["reasoning"])])
        text = "".join(c.get("text", "") for o in r.get("output", []) if o.get("type") == "message"
                       for c in o.get("content", []) if c.get("type") == "output_text")
        u = r.get("usage", {})
        inc = (r.get("incomplete_details") or {}).get("reason")
        return text, u.get("input_tokens"), u.get("output_tokens"), {
            "done_reason": "length" if inc == "max_output_tokens" else (inc or r.get("status")),
            "reasoning_tokens": (u.get("output_tokens_details") or {}).get("reasoning_tokens"),
            "resolved_model": r.get("model"), "params_dropped": dropped}
    if provider == "anthropic":
        body = {"model": model, "max_tokens": MAX_OUT, "temperature": 0, "system": system,
                "messages": [{"role": "user", "content": user}]}
        r, dropped = with_fallback(
            lambda b: post("https://api.anthropic.com/v1/messages",
                           {"x-api-key": key, "anthropic-version": "2023-06-01",
                            "content-type": "application/json"}, b),
            body, [("temperature", ["temperature"])])
        text = "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
        u = r.get("usage", {})
        sr = r.get("stop_reason")
        return text, u.get("input_tokens"), u.get("output_tokens"), {
            "done_reason": "length" if sr == "max_tokens" else sr, "resolved_model": r.get("model"),
            "params_dropped": dropped}
    if provider == "gemini":
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0, "maxOutputTokens": MAX_OUT,
                                     "thinkingConfig": {"thinkingLevel": "low"}}}
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        r, dropped = with_fallback(
            lambda b: post(url, {"x-goog-api-key": key, "content-type": "application/json"}, b),
            body, [("thinking", ["generationConfig", "thinkingConfig"]),
                   ("temperature", ["generationConfig", "temperature"])])
        cand = (r.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", [])
                       if not p.get("thought"))
        u = r.get("usageMetadata", {})
        fr = cand.get("finishReason")
        out_tok = (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)
        return text, u.get("promptTokenCount"), out_tok, {
            "done_reason": "length" if fr == "MAX_TOKENS" else fr,
            "reasoning_tokens": u.get("thoughtsTokenCount"), "resolved_model": r.get("modelVersion"),
            "params_dropped": dropped}
    if provider == "ollama":
        r = post("http://127.0.0.1:11434/api/chat", {"content-type": "application/json"},
                 {"model": model, "stream": False,
                  **({"think": "low"} if model.startswith("gpt-oss") else {}),
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                  "options": {"temperature": TEMP, "seed": SEED, "num_ctx": NUM_CTX, "num_predict": MAX_OUT}})
        msg = r.get("message", {})
        return msg.get("content", ""), r.get("prompt_eval_count"), r.get("eval_count"), {
            "thinking_chars": len(msg.get("thinking") or ""), "done_reason": r.get("done_reason")}
    raise ValueError(provider)


def list_models(provider, key):
    if provider == "anthropic":
        req = urllib.request.Request("https://api.anthropic.com/v1/models?limit=100",
                                     headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
    elif provider == "openai":
        req = urllib.request.Request("https://api.openai.com/v1/models",
                                     headers={"Authorization": "Bearer " + key})
    else:
        req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                                     headers={"x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read())
    ids = [m.get("id") for m in d.get("data", [])] if provider != "gemini" else \
          [m.get("name", "").replace("models/", "") for m in d.get("models", [])
           if "generateContent" in (m.get("supportedGenerationMethods") or [])]
    for i in sorted(ids):
        print(i)


def main():
    global SEED, TEMP
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list-models", "run"])
    ap.add_argument("--env", default=".env")
    ap.add_argument("--provider", default="ollama", choices=["ollama", "openai", "anthropic", "gemini"])
    ap.add_argument("--model")
    ap.add_argument("--bench", default="bench")
    ap.add_argument("--out", default="runs")
    ap.add_argument("--prompts", default="P0,P1,P2,P3")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed-run", type=int, default=1, help="run index, for repeated runs")
    ap.add_argument("--price-in", type=float, default=0.0, help="USD per 1M input tokens")
    ap.add_argument("--price-out", type=float, default=0.0, help="USD per 1M output tokens")
    ap.add_argument("--max-usd", type=float, default=0.0, help="stop starting new calls above this spend")
    ap.add_argument("--temperature", type=float, default=0.0, help="sampling temperature (ollama)")
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds to wait before each call (rate limits)")
    a = ap.parse_args()
    key = None
    if a.provider != "ollama":
        key = load_env(a.env).get(KEYS[a.provider])
        if not key:
            sys.exit(f"{KEYS[a.provider]} not found in the .env file")
    SEED = a.seed_run
    TEMP = a.temperature
    if a.cmd == "list-models":
        list_models(a.provider, key)
        return
    scen = [s for s in json.load(open(os.path.join(a.bench, "scenarios.json")))
            if os.path.getsize(os.path.join(a.bench, "r2", s["id"] + ".txt")) > 0]
    if a.limit:
        scen = scen[:a.limit]
    jobs = [(s, p) for p in a.prompts.split(",") for s in scen]
    tag = a.model.replace("/", "_").replace(":", "_")
    lock = threading.Lock()
    spend = {"usd": 0.0, "in": 0, "out": 0, "stopped": False, "quota": False}
    # spend already recorded in earlier (resumed) runs of this model
    for p in set(a.prompts.split(",")):
        d = os.path.join(a.out, tag, f"run{a.seed_run}", p)
        if os.path.isdir(d):
            for f in os.listdir(d):
                try:
                    x = json.load(open(os.path.join(d, f)))
                    spend["in"] += x.get("input_tokens") or 0; spend["out"] += x.get("output_tokens") or 0
                except Exception:
                    pass
    spend["usd"] = spend["in"] / 1e6 * a.price_in + spend["out"] / 1e6 * a.price_out
    if spend["usd"]:
        print(f"resuming: {spend['usd']:.2f} USD already spent on this model", flush=True)

    def one(job):
        s, p = job
        d = os.path.join(a.out, tag, f"run{a.seed_run}", p)
        os.makedirs(d, exist_ok=True)
        out = os.path.join(d, s["id"] + ".json")
        if os.path.exists(out):
            return "skip"
        with lock:
            if spend["quota"]:
                return "quota"
            if a.max_usd and spend["usd"] >= a.max_usd:
                spend["stopped"] = True
                return "budget"
        if a.sleep:
            time.sleep(a.sleep)
        events = open(os.path.join(a.bench, "r2", s["id"] + ".txt"), encoding="utf-8").read()
        user = PROMPTS[p]
        if p in ("P3", "P3n"):
            cand = open(os.path.join(a.bench, "p3", s["id"] + ".txt"), encoding="utf-8").read().strip()
            user += "\n\n" + P3_HEADER + "\n" + (cand or "No detection rule fired.")
        user += "\n\nEVENTS\n" + events
        t0 = time.time()
        try:
            text, tin, tout, extra = call(a.provider, key, a.model, SYSTEM, user)
        except Exception as e:
            m = str(e)
            if "429" in m[:12] and re.search(r"per ?day|perday|daily", m, re.I):
                with lock:
                    spend["quota"] = True
                return "quota"
            return f"error {s['id']} {p}: {m[:300]}"
        with lock:
            spend["in"] += tin or 0; spend["out"] += tout or 0
            spend["usd"] = spend["in"] / 1e6 * a.price_in + spend["out"] / 1e6 * a.price_out
        json.dump({"id": s["id"], "prompt": p, "model": a.model, "run": a.seed_run, "summary": text,
                   "input_tokens": tin, "output_tokens": tout, "seconds": round(time.time() - t0, 1),
                   "provider": a.provider, "seed": SEED, "temperature": TEMP if a.provider == "ollama" else 0, "max_output_tokens": MAX_OUT,
                   "num_ctx": NUM_CTX if a.provider == "ollama" else None,
                   "context_full": bool(a.provider == "ollama" and tin and tin >= NUM_CTX - 64),
                   **extra}, open(out, "w"), indent=1)
        return "ok"

    done = errors = 0
    with ThreadPoolExecutor(a.workers) as ex:
        for r in ex.map(one, jobs):
            done += 1
            if r.startswith("error"):
                errors += 1
                print(r, flush=True)
            if done % 10 == 0:
                print(f"{done}/{len(jobs)}  spent about {spend['usd']:.2f} USD "
                      f"({spend['in']:,} in / {spend['out']:,} out tokens)", flush=True)
    print(f"finished {done}, errors {errors}, spent about {spend['usd']:.2f} USD"
          + ("  [STOPPED AT BUDGET CAP]" if spend["stopped"] else "")
          + ("  [DAILY QUOTA REACHED - resume later]" if spend["quota"] else ""), flush=True)
    if spend["quota"]:
        sys.exit(3)


if __name__ == "__main__":
    main()
