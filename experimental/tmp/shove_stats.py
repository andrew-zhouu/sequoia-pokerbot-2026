import gzip, json, sys, collections
p = sys.argv[1]; NT = int(sys.argv[2])
B = [6, 10, 15, 25, 50, 1e9]; BN = ['<=6', '6-10', '10-15', '15-25', '25-50', '50+']
def bk(x):
    for i, b in enumerate(B):
        if x <= b: return i
def kb(k): return 0 if k <= 1 else 1 if k == 2 else 2 if k <= 4 else 3
KN = ['1', '2', '3-4', '5+']
S = collections.defaultdict(lambda: [0, 0, 0.0, 0.0])
team = collections.defaultdict(lambda: [0, 0.0, 0, 0, 0])
names = {}; nt = 0
with gzip.open(p, 'rt') as f:
    h = json.loads(f.readline()); you = h['you']
    for e in h['entries']: names[e['entry_id']] = e['team_name']
    for line in f:
        t = json.loads(line)
        if 'hands' not in t: continue
        nt += 1
        if nt > NT: break
        seats = t['seats']; hands = t['hands']
        if not hands: continue
        last = hands[-1]
        for i, s in enumerate(seats):
            team[s][0] += 1; team[s][1] += last['equity_after'][i]
        for hd in hands:
            bb = hd['blinds'][1] or 1
            sb4 = hd['stacks_before']; sa = hd['stacks_after']; eb = hd['equity_before']; ea = hd['equity_after']
            live = [i for i, x in enumerate(sb4) if x > 0]
            for i in live: team[seats[i]][2] += 1
            folded = set(); opener = None; resp = False; limp = False; amt = 0
            for ev in hd['events']:
                k = ev['kind']
                if k in ('board', 'win', 'show'): break
                s = ev.get('seat')
                if opener is None:
                    if k == 'fold': folded.add(s)
                    elif k == 'call': limp = True
                    elif k == 'raise': opener = s; amt = ev['amount']
                elif k in ('call', 'raise') and s != opener:
                    resp = True; break
            if opener is None or limp: continue
            stack = sb4[opener]
            shove = amt >= 0.97 * stack
            behind = len([i for i in live if i != opener and i not in folded])
            r = S[('shove' if shove else 'raise', bk(stack / bb), kb(behind))]
            r[0] += 1; r[1] += (not resp); r[2] += ea[opener] - eb[opener]; r[3] += (sa[opener] - stack) / bb
            tm = team[seats[opener]]; tm[4] += 1; tm[3] += shove
print('tables', nt - 1, 'you', names.get(you, you))
for typ in ('shove', 'raise'):
    print('==', typ, 'first-in | rows: opener stack bb | cols: players behind | n / all-fold% / avg ICM pts / avg bb')
    for i, bn in enumerate(BN):
        row = []
        for j, kn in enumerate(KN):
            n, af, eq, d = S.get((typ, i, j), [0, 0, 0, 0])
            row.append(f"{kn}: {n:6d} {100*af/max(1,n):5.1f}% {eq/max(1,n):+.3f} {d/max(1,n):+.2f}bb")
        print(f"{bn:>6} | " + ' | '.join(row))
rows = [(v[1] / v[0], names.get(k, k[:6]), v[0], v[4] / max(1, v[2]), v[3] / max(1, v[4]), 100 * v[3] / max(1, v[2]), k) for k, v in team.items() if v[0] >= 20]
rows.sort(reverse=True)
print('teams', len(rows), 'mean pts', sum(r[0] for r in rows) / len(rows))
print('rank team tables pts open/hand shove-share shoves/100hands')
for i, r in enumerate(rows):
    if i < 15 or r[6] == you or i >= len(rows) - 4:
        print(f"{i+1:3d} {r[1][:18]:18s} {r[2]:5d} {r[0]:6.2f} {r[3]:.3f} {r[4]:.2f} {r[5]:.2f}" + ('  <== US' if r[6] == you else ''))
import statistics as st
xs = [r[5] for r in rows]; ys = [r[0] for r in rows]; xo = [r[3] for r in rows]
def corr(a, b):
    ma, mb = st.mean(a), st.mean(b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (len(a) * st.pstdev(a) * st.pstdev(b) + 1e-9)
print('corr(points, shoves/100h)=%.2f corr(points, open/hand)=%.2f' % (corr(ys, xs), corr(ys, xo)))
top = rows[:15]
print('top15 avg: open/hand %.3f shoves/100h %.2f | field avg: %.3f %.2f' % (st.mean(r[3] for r in top), st.mean(r[5] for r in top), st.mean(xo), st.mean(xs)))
