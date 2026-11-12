"""Summarize poker-agent play JSON: points, place frequencies, failures per bot label."""
import json, sys
for path in sys.argv[1:]:
    d = json.load(open(path)); n = d["tables"]
    print(f"== {path} seed={d['seed']} tables={n}")
    for k, v in d["bots"].items():
        p = v["places"]; tot = sum(p.values())
        pl = " ".join(f"{i}:{100*p.get(str(i),0)/tot:4.1f}%" for i in range(1, 9))
        print(f"{k:18} pts={v['average_points']:6.2f} failed={v['failed_decisions']:3d}  {pl}")
