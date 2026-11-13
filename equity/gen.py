"""Labelled dataset: heuristic features vs reference pot share. Writes CSV rows:
street,nopp,range,e1,emin,ref   (e1 = bot.postflop_strength, emin = weaker board of best pair)
Usage: python equity/gen.py OUT.csv N_PER_RANGE [samples]"""
import csv, random, sys
from multiprocessing import Pool
sys.path.insert(0, __file__.rsplit("/", 1)[0]); import ref
bot = ref.bot
out, n = sys.argv[1], int(sys.argv[2]); S = int(sys.argv[3]) if len(sys.argv) > 3 else 300

def features(hero, b1, b2):
    holds = [(hero[i], hero[j]) for i, j in ref.PAIRS] if len(hero) == 3 else [tuple(hero)]
    best = max(holds, key=lambda h: bot.board_value(h, b1) + bot.board_value(h, b2))
    v1, v2 = bot.board_value(best, b1), bot.board_value(best, b2)
    return (v1 + v2) / 2, min(v1, v2)

def one(args):
    k, r = args
    rng = random.Random(1000003 * k + int(r * 100))
    street = rng.choice((3, 4, 5)); nopp = rng.choice((1, 2, 3))
    while True:
        d = ref.ALL[:]; rng.shuffle(d)
        nh = 3 if street < 5 else 2
        hero = d[:nh]
        if nh == 2 or bot.percentile(hero) >= 0.5: break
    b1, b2 = d[nh:nh + street], d[nh + street:nh + 2 * street]
    e1, emin = features(hero, b1, b2)
    return street, nopp, r, round(e1, 4), round(emin, 4), round(ref.equity(hero, b1, b2, nopp, r=r, samples=S, seed=k), 4)

if __name__ == "__main__":
    jobs = [(k, r) for r in (0.4, 0.15) for k in range(n)]
    with Pool(2) as p, open(out, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["street", "nopp", "range", "e1", "emin", "ref"])
        for row in p.imap_unordered(one, jobs, chunksize=20): w.writerow(row)
