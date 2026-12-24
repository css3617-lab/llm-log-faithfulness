"""Check API keys and run the commercial models listed in tools/api_models.txt.

usage (from the experiment folder):
  python pipeline/run_api.py check      # which keys are present, model list per provider, one test call each
  python pipeline/run_api.py run        # full run (P0-P3 x 96 scenarios) for every listed model with a key

tools/api_models.txt, one model per line:
  provider  model-id  USD-per-1M-input  USD-per-1M-output  budget-cap-USD
Keys are read from .env and never printed.
"""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import run_llm as R  # noqa: E402


def models():
    rows = []
    for line in open(os.path.join(ROOT, "tools", "api_models.txt"), encoding="utf-8-sig"):
        line = line.split("#")[0].strip()
        if line:
            p, m, pin, pout, cap = line.split()
            rows.append((p, m, float(pin), float(pout), float(cap)))
    return rows


def keys():
    env = R.load_env(os.path.join(ROOT, ".env")) if os.path.exists(os.path.join(ROOT, ".env")) else {}
    return {p: bool(env.get(k)) for p, k in R.KEYS.items()}


def run_llm(args):
    cmd = [sys.executable, os.path.join(HERE, "run_llm.py")] + args
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")


def check():
    have = keys()
    for p, ok in have.items():
        print(f"{R.KEYS[p]}: {'present' if ok else 'missing'}")
    for p, m, *_ in models():
        if not have.get(p):
            print(f"[skip] {p} {m}: no key")
            continue
        r = run_llm(["list-models", "--provider", p])
        lst = os.path.join(ROOT, "tools", f"models_{p}.txt")
        open(lst, "w", encoding="utf-8").write(r.stdout)
        if r.returncode:
            print(f"[FAIL] {p}: could not list models: {r.stderr.strip()[-300:]}")
            continue
        avail = r.stdout.split()
        print(f"[ok]   {p}: {len(avail)} models listed in tools/models_{p}.txt; "
              f"configured model {m} {'FOUND' if m in avail else 'NOT FOUND - pick one from the list'}")
        if m not in avail:
            continue
        r = run_llm(["run", "--provider", p, "--model", m, "--prompts", "P2", "--limit", "1",
                     "--workers", "1", "--out", "runs_api_smoke"])
        print(f"       test call: {r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()[-300:]}")
    print("CHECK_DONE")


TOTAL = 384  # 96 scenarios x 4 prompts


def done_count(m):
    d = os.path.join(ROOT, "runs_api", m.replace("/", "_").replace(":", "_"), "run1")
    return sum(len(os.listdir(os.path.join(d, p))) for p in ("P0", "P1", "P2", "P3")
               if os.path.isdir(os.path.join(d, p)))


def run(max_passes=60, wait_s=3600):
    """repeat passes until every listed model with a key has all outputs; a daily free-tier quota
    makes the pass wait an hour and try again"""
    import time
    have = keys()
    todo = [r for r in models() if have.get(r[0])]
    for p, m, *_ in models():
        if not have.get(p):
            print(f"[skip] {p} {m}: no key", flush=True)
    for n in range(1, max_passes + 1):
        quota, progress = False, False
        for p, m, pin, pout, cap in todo:
            before = done_count(m)
            if before >= TOTAL:
                continue
            print(f"=== pass {n}: {p} {m}: {before}/{TOTAL} done, cap {cap} USD ===", flush=True)
            free = p == "gemini" and pin == 0
            cmd = [sys.executable, os.path.join(HERE, "run_llm.py"), "run", "--provider", p, "--model", m,
                   "--prompts", "P0,P1,P2,P3", "--workers", "1" if free else "4", "--out", "runs_api",
                   "--price-in", str(pin), "--price-out", str(pout), "--max-usd", str(cap)]
            if free:
                cmd += ["--sleep", "6"]
            rc = subprocess.run(cmd, cwd=ROOT).returncode
            quota |= rc == 3
            progress |= done_count(m) > before
        left = {m: TOTAL - done_count(m) for p, m, *_ in todo if done_count(m) < TOTAL}
        if not left:
            break
        if not quota and not progress:
            print(f"no progress and no quota stop; stopping. Remaining: {left}", flush=True)
            break
        if quota:
            print(f"daily quota reached; waiting {wait_s // 60} min. Remaining: {left}", flush=True)
            time.sleep(wait_s)
    print("API_RUN_DONE", {m: done_count(m) for p, m, *_ in todo}, flush=True)


if __name__ == "__main__":
    {"check": check, "run": run}[sys.argv[1]]()
