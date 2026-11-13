"""Fit pot-share models from equity/data.csv and compare on a holdout.
Groups: (street 3/4/5, nopp 1/2/3, range 0.4/0.15). Model: least squares on
[1, e1, emin, e1^2] per group. Prints holdout MAE vs the bot's current heuristic and emits
the coefficient table as Python to paste into the bot."""
import csv, json, sys
import numpy as np
rows = list(csv.DictReader(open(sys.argv[1] if len(sys.argv) > 1 else "equity/data.csv")))
for r in rows:
    for k in r: r[k] = float(r[k])
rng = np.random.default_rng(0)
idx = rng.permutation(len(rows)); cut = int(0.75 * len(rows))
train = [rows[i] for i in idx[:cut]]; test = [rows[i] for i in idx[cut:]]
X = lambda r: [1.0, r["e1"], r["emin"], r["e1"] ** 2]
coef = {}
for st in (3, 4, 5):
    for n in (1, 2, 3):
        for rg in (0.4, 0.15):
            g = [r for r in train if r["street"] == st and r["nopp"] == n and r["range"] == rg]
            A = np.array([X(r) for r in g]); y = np.array([r["ref"] for r in g])
            c, *_ = np.linalg.lstsq(A, y, rcond=None)
            coef[f"{st},{n},{rg}"] = [round(float(v), 4) for v in c]
def pred(r):
    c = coef[f"{int(r['street'])},{int(r['nopp'])},{r['range']}"]
    return min(0.99, max(0.0, sum(a * b for a, b in zip(c, X(r)))))
def heur(r): return r["e1"] ** (1 + 0.65 * (r["nopp"] - 1))
print(f"rows={len(rows)} train={len(train)} test={len(test)}")
print(f"{'group':14} {'n':>4} {'MAE heur':>9} {'MAE model':>9} {'bias heur':>9}")
for st in (3, 4, 5):
    for n in (1, 2, 3):
        for rg in (0.4, 0.15):
            g = [r for r in test if r["street"] == st and r["nopp"] == n and r["range"] == rg]
            if not g: continue
            mh = np.mean([abs(heur(r) - r["ref"]) for r in g]); mm = np.mean([abs(pred(r) - r["ref"]) for r in g])
            bh = np.mean([heur(r) - r["ref"] for r in g])
            print(f"{st},{n},{rg:<6}   {len(g):4d} {mh:9.3f} {mm:9.3f} {bh:+9.3f}")
mh = np.mean([abs(heur(r) - r["ref"]) for r in test]); mm = np.mean([abs(pred(r) - r["ref"]) for r in test])
print(f"OVERALL holdout MAE: heuristic={mh:.4f}  model={mm:.4f}")
json.dump(coef, open("equity/coef.json", "w"))
