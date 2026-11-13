"""Audit the bot's discard and postflop strength against the reference evaluator.
Usage: python equity/audit.py [n_discard] [n_strength]"""
import random, statistics, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0]); import ref
bot = ref.bot
nd = int(sys.argv[1]) if len(sys.argv) > 1 else 300
ns = int(sys.argv[2]) if len(sys.argv) > 2 else 600
rng = random.Random(42)

def deal(nh, nb):
    while True:
        d = ref.ALL[:]; rng.shuffle(d)
        hero = d[:nh]
        if nh == 2 or bot.percentile(hero) >= 0.5: break
    return hero, d[nh:nh + nb], d[nh + nb:nh + 2 * nb]

print("== DISCARD audit (boards at 4 cards; opponents top 40%, cheap discard)")
for nopp in (1, 2):
    loss_bot, loss_cheap, agree, big = [], [], 0, 0
    for k in range(nd // 2):
        hero, b1, b2 = deal(3, 4)
        eqs = ref.discard_equities(hero, b1, b2, nopp, samples=500, seed=k)
        best = max(eqs)
        i = bot.choose_discard(list(hero), [b1, b2]); kept = [p for p in range(3) if 3 - sum(ref.PAIRS[p]) == i][0]
        loss = best - eqs[kept]; loss_bot.append(loss)
        agree += loss < 1e-9; big += loss > 0.05
        ch = ref.cheap_keep(hero, b1, b2); kc = [p for p, (a, b) in enumerate(ref.PAIRS) if {hero[a], hero[b]} == set(ch)][0]
        loss_cheap.append(best - eqs[kc])
    n = len(loss_bot)
    print(f" opps={nopp}: n={n} bot picks best {100*agree/n:.0f}%  mean loss={statistics.mean(loss_bot):.4f}  "
          f"loss>0.05 in {100*big/n:.0f}%  max loss={max(loss_bot):.3f} | cheap mean loss={statistics.mean(loss_cheap):.4f}")

print("== STRENGTH audit: heuristic eq (as used for betting) vs reference pot share")
rows = []
for k in range(ns):
    street = rng.choice((3, 4, 5)); nopp = rng.choice((1, 2, 3))
    hero, b1, b2 = deal(3 if street < 5 else 2, street)
    e1 = bot.postflop_strength(hero, [b1, b2])
    heur = e1 ** (1 + 0.65 * (nopp - 1))
    r = ref.equity(hero, b1, b2, nopp, samples=300, seed=k)
    rows.append((street, nopp, heur, r))
def corr(a, b):
    ma, mb = statistics.mean(a), statistics.mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return num / ((sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5)
print(f" overall corr={corr([r[2] for r in rows], [r[3] for r in rows]):.3f}")
for street in (3, 4, 5):
    for nopp in (1, 2, 3):
        sel = [r for r in rows if r[0] == street and r[1] == nopp]
        if not sel: continue
        h = [r[2] for r in sel]; t = [r[3] for r in sel]
        mae = statistics.mean(abs(a - b) for a, b in zip(h, t))
        print(f" street={street} opps={nopp}: n={len(sel):3d} heur_mean={statistics.mean(h):.3f} ref_mean={statistics.mean(t):.3f} "
              f"bias={statistics.mean(h)-statistics.mean(t):+.3f} MAE={mae:.3f} corr={corr(h, t):.2f}")
print(" calibration (all streets): heuristic bin -> mean reference")
for lo in (0, .2, .4, .6, .8):
    sel = [r for r in rows if lo <= r[2] < lo + .2]
    if sel: print(f"  heur {lo:.1f}-{lo+.2:.1f}: n={len(sel):3d} ref={statistics.mean(r[3] for r in sel):.3f}")
