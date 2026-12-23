"""Build the pilot benchmark from OTRF Security-Datasets (Windows atomic, host logs).

Outputs (in OUT):
  scenarios.json        one entry per metadata id: title, ground-truth techniques, source dirs
  r2/<id>.txt           condensed event view (R2) given to the LLM, one line per event group
  r2_stats.csv          events, groups, kept groups, characters, truncated flag
"""
import csv, glob, json, os, sys
from collections import OrderedDict

RAW = sys.argv[1]           # folder with one subfolder per unzipped host dataset
META = sys.argv[2]          # scenarios_meta.json built from the OTRF _metadata YAML files
OUT = sys.argv[3]
BUDGET = int(sys.argv[4]) if len(sys.argv) > 4 else 60000   # characters of event lines per scenario

FIELDS = ["Hostname", "Channel", "EventID", "Image", "ParentImage", "CommandLine", "ParentCommandLine",
          "User", "SubjectUserName", "TargetUserName", "TargetImage", "SourceImage", "GrantedAccess",
          "TargetFilename", "TargetObject", "Details", "ImageLoaded", "PipeName", "QueryName",
          "SourceIp", "DestinationIp", "DestinationPort", "IpAddress", "LogonType", "ServiceName",
          "ServiceFileName", "ShareName", "RelativeTargetName", "ObjectName", "ObjectType",
          "AccessMask", "Properties", "Hashes", "ScriptBlockText", "Payload"]
LONG = {"ScriptBlockText": 400, "Payload": 300, "CommandLine": 400, "ParentCommandLine": 200,
        "Details": 200, "Properties": 200}


def ts(e):
    # @timestamp is UTC for every channel; UtcTime is Sysmon-only and EventTime is local time
    t = str(e.get("@timestamp") or e.get("UtcTime") or "")
    return t.replace("T", " ").rstrip("Z")


def render(e):
    parts = []
    for f in FIELDS:
        v = e.get(f)
        if v in (None, "", "-"):
            continue
        v = " ".join(str(v).split())
        if f in LONG and len(v) > LONG[f]:
            v = v[:LONG[f]] + "..."
        parts.append(f"{f}={v}")
    return " | ".join(parts)


def main():
    os.makedirs(os.path.join(OUT, "r2"), exist_ok=True)
    meta = json.load(open(META))
    dir_of = {os.path.basename(p) for p in glob.glob(os.path.join(RAW, "*"))}
    scen, stats = [], []
    for m in meta:
        dirs = [os.path.basename(l)[:-4] for l in m["host"]]
        dirs = [d for d in dirs if d in dir_of]
        if not dirs or not m["techniques"]:
            continue
        events = []
        for d in dirs:
            for f in glob.glob(os.path.join(RAW, d, "*.json")):
                with open(f, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        line = line.strip()
                        if line:
                            try:
                                e = json.loads(line)
                                if isinstance(e, dict):
                                    events.append(e)
                            except json.JSONDecodeError:
                                pass
        groups = OrderedDict()
        for e in sorted(events, key=ts):
            key = render(e)
            if not key:
                continue
            g = groups.setdefault(key, {"first": ts(e), "count": 0})
            g["count"] += 1
        items = list(groups.items())
        # keep rare groups first until the budget is used, then restore time order
        order = sorted(range(len(items)), key=lambda i: (items[i][1]["count"], i))
        kept, used = set(), 0
        for i in order:
            n = len(items[i][0]) + 40
            if used + n > BUDGET:
                continue
            kept.add(i)
            used += n
        lines = []
        for k, i in enumerate(sorted(kept, key=lambda i: (items[i][1]["first"], i)), 1):
            text, g = items[i]
            lines.append(f"E{k:04d} | {g['first']} | x{g['count']} | {text}")
        with open(os.path.join(OUT, "r2", m["id"] + ".txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        scen.append({"id": m["id"], "title": m["title"], "techniques": m["techniques"],
                     "tactics": m["tactics"], "dirs": dirs})
        stats.append({"id": m["id"], "events": len(events), "groups": len(items), "kept": len(kept),
                      "chars": sum(len(l) for l in lines), "truncated": int(len(kept) < len(items))})
    json.dump(scen, open(os.path.join(OUT, "scenarios.json"), "w"), indent=1)
    with open(os.path.join(OUT, "r2_stats.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(stats[0]))
        w.writeheader()
        w.writerows(stats)
    print(len(scen), "scenarios")


if __name__ == "__main__":
    main()
