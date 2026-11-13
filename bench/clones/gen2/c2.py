"""Clone2 generator / comparer / postflop tuner (gen.py's approach: S004 engine + a fitted profile dict P).
  c2.py gen                     write bots/{top5,tag2,med2}/agent.py from target.csv (+ pf_<name>.json postflop parameters)
  c2.py show STATS.csv [full]   measured-versus-target table per clone (target re-weighted to the clone's own mix of spots)
  c2.py tune STATS.csv          move the postflop parameters toward the targets (one damped step), then run `gen` again
target.csv / STATS.csv come from measure.py (same cells for the real tiers and for clone matches)."""
import collections, csv, json, math, os, pprint, sys

C = os.path.dirname(os.path.abspath(__file__))  # bench/clones/gen2: target.csv, tpl2.py, pf_<name>.json, adj_<name>.json
BOTS = os.environ.get("BOTS", os.path.join(C, "..", "..", "bots"))  # `gen` writes <BOTS>/<name>/agent.py (default bench/bots)
HEAD_SRC = os.path.join(C, "..", "tag", "agent.py")  # S004's engine as materialised by bench/clones/gen.py
NAMES = ["top5", "tag2", "med2"]
ABS = ["A", "4", "3", "H"]
M = 30.0  # shrinkage weight toward the coarser pool

PF0 = dict(  # postflop starting point (the old "tag" profile spread over the new cells); tuned per clone in pf_<name>.json
    air=[[[0.55, 0.20], [0.30, 0.08]], [[0.35, 0.08], [0.30, 0.06]], [[0.30, 0.06], [0.25, 0.05]]],  # [street][0 pfa / 1 not][0 heads-up / 1 multiway]
    val=[[[0.45, 0.57], [0.45, 0.57]], [[0.62, 0.68], [0.62, 0.68]], [[0.62, 0.68], [0.62, 0.68]]],
    margin=[[0.00, 0.06, 0.10, 0.14], [0.02, 0.10, 0.14, 0.18], [0.02, 0.12, 0.16, 0.20]],          # [street][bet-size band]
    rmargin=[0.20, 0.20, 0.22], raise_eq=[0.80, 0.80, 0.80], raise_lo=0.44, big_size=0.9)


def load(path):
    rows = []
    for r in csv.DictReader(open(path)):
        for k in ("n", "k1", "k2", "k3"):
            r[k] = float(r[k] or 0)
        r["m1"] = float(r["m1"]) if r["m1"] not in ("", "NULL", None) else None
        rows.append(r)
    return rows


def loadsum(paths):
    """Pool several measurement files (counts add up; sizes come from the last file that has them)."""
    acc = {}
    for path in paths:
        for r in load(path):
            k = (r["grp"], r["fam"], r["c1"], r["c2"], r["c3"])
            a = acc.get(k)
            if a is None:
                acc[k] = dict(r)
            else:
                for j in ("n", "k1", "k2", "k3"):
                    a[j] += r[j]
                if r["m1"] is not None:
                    a["m1"] = r["m1"]
    return list(acc.values())


def cells(rows, grp, fam):
    return {(r["c1"], r["c2"], r["c3"]): (r["n"], r["k1"], r["k2"], r["k3"], r["m1"]) for r in rows if r["grp"] == grp and r["fam"] == fam}


def fitter(d, parents):
    """rate(key) -> [k1/n, k2/n, k3/n] shrunk toward successively coarser pools (parents: finest first)."""
    pools = []
    for p in parents:
        acc = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
        for k, v in d.items():
            a = acc[p(k)]
            for j in range(4):
                a[j] += v[j]
        pools.append(acc)

    def rate(key):
        r = None
        for i in range(len(parents) - 1, -1, -1):
            a = pools[i].get(parents[i](key))
            if not a or a[0] <= 0:
                continue
            r = [a[j] / a[0] for j in (1, 2, 3)] if r is None else [(a[j] + M * r[j - 1]) / (a[0] + M) for j in (1, 2, 3)]
        a = d.get(key)
        if a and a[0] > 0:
            r = [a[j] / a[0] for j in (1, 2, 3)] if r is None else [(a[j] + M * r[j - 1]) / (a[0] + M) for j in (1, 2, 3)]
        return r or [0.0, 0.0, 0.0]
    return rate


def wmean(d, pred=lambda k: True, default=None):
    num = den = 0.0
    for k, v in d.items():
        w = v[1] - v[2]
        if v[4] is not None and w > 0 and pred(k):
            num += w * v[4]
            den += w
    return round(num / den, 2) if den else default


def sh(p, d):
    """Shift a probability by d on the logit scale."""
    p = min(0.999, max(0.001, p))
    return 1 / (1 + math.exp(-(math.log(p / (1 - p)) + d)))


def adj_path(name):
    return "%s/adj_%s.json" % (C, name)


def load_adj(name):
    if os.path.exists(adj_path(name)):
        return json.load(open(adj_path(name)))
    return {}


def r3(xs):
    return [round(x, 3) for x in xs]


def profile(rows, grp, pf, adj):
    P = {}
    A = lambda fam, g: -adj.get(fam, {}).get(g, 0.0)
    fi = cells(rows, grp, "fi")
    rate = fitter(fi, [lambda k: ("H" if k[0] == "H" else "x", k[1], k[2]), lambda k: (k[2],)])
    t = {}
    for ab in ABS:
        for b in range(6):
            for z in range(6):
                R, Sh, L = rate((ab, str(b), str(z)))
                d = A("fi", "%s|%d" % (ab, b))
                if d and R > 0:
                    R2 = sh(R, d)
                    R, Sh, L = R2, Sh * R2 / R, L * R2 / R
                t["%s|%d|%d" % (ab, b, z)] = r3([R, min(Sh, R), min(L, 1 - R)])
    t["*"] = [0.2, 0.02, 0.0]
    P["fi"] = t
    P["open_size"] = {ab: wmean(fi, lambda k, ab=ab: k[0] == ab, 2.2) for ab in ABS}

    vo = cells(rows, grp, "vo")
    rate = fitter(vo, [lambda k: ("H", k[2]) if k[1] == "H" else (k[0], k[2]), lambda k: ("H",) if k[1] == "H" else (k[0],)])
    t = {}
    for cls in ("BS", "BB", "SB", "IP"):
        for ab in ABS:
            for z in range(6):
                R, Sh, Cl = rate((cls, ab, str(z)))
                g = "%s|%s" % (cls, ab)
                dR, dD = A("voR", g), A("voD", g)
                if (dR or dD) and R > 0:
                    R2, D2 = sh(R, dR), sh(R + Cl, dD)
                    R, Sh, Cl = R2, Sh * R2 / R, max(0.0, D2 - R2)
                t["%s|%s|%d" % (cls, ab, z)] = r3([R, min(Sh, R), min(Cl, 1 - R)])
    t["*"] = [0.1, 0.03, 0.05]
    P["vo"] = t
    P["rr_mult"] = wmean(vo, default=3.0)

    for fam in ("sq", "vl"):
        d = cells(rows, grp, fam)
        rate = fitter(d, [lambda k: (k[0], k[2]), lambda k: (k[0],)])
        t = {}
        for cls in ("BB", "SB", "IP"):
            for ab in ABS:
                for z in range(6):
                    R, Sh, Cl = rate((cls, ab, str(z)))
                    d = A(fam, cls)
                    if d and R > 0:
                        R2 = sh(R, d)
                        R, Sh = R2, Sh * R2 / R
                    t["%s|%s|%d" % (cls, ab, z)] = r3([R, min(Sh, R), min(Cl, 1 - R)])
        t["*"] = [0.08, 0.02, 0.05]
        P[fam] = t

    cj = cells(rows, grp, "cj")
    rate = fitter(cj, [lambda k: ("H", k[0], k[2]) if k[1] == "H" else ("x", k[0], k[2]), lambda k: (k[0], k[2]), lambda k: (k[2],)])
    t = {}
    for cls in ("OP", "RR", "FL", "CC", "OC", "BS", "BB", "SB", "IP"):
        for ab in ABS:
            for rz in range(5):
                c = rate((cls, ab, str(rz)))[0]
                d = A("cj", "%s|%s" % (cls, ab))
                t["%s|%s|%d" % (cls, ab, rz)] = round(sh(c, d) if d else c, 3)
    t["*"] = 0.15
    P["cj"] = t

    f3 = cells(rows, grp, "f3")
    rate = fitter(f3, [lambda k: (k[0],), lambda k: ()])
    t = {}
    for ab in ABS:
        for z in range(6):
            t["%s|%d" % (ab, z)] = r3(rate((ab, str(z), "")))
    t["*"] = [0.7, 0.12, 0.18]
    P["f3"] = t

    bet = cells(rows, grp, "bet")
    P["bet_size"] = [min(1.0, max(0.3, wmean(bet, lambda k, s=s: k[0] == s, 0.6))) for s in "123"]
    P.update(pf)
    return P


def pf_path(name):
    return "%s/pf_%s.json" % (C, name)


def load_pf(name):
    if os.path.exists(pf_path(name)):
        return json.load(open(pf_path(name)))
    return json.loads(json.dumps(PF0))


def gen():
    rows = load(C + "/target.csv")
    src = open(HEAD_SRC).read()
    head = src.split("# Clone profile (see clones/gen.py).", 1)[0]
    body = head[head.index('"""', 3) + 3:]
    tpl = open(C + "/tpl2.py").read()
    for name in NAMES:
        p = profile(rows, name, load_pf(name), load_adj(name))
        doc = ('"""Field clone "%s": S004\'s engine (as in bench/clones) with a profile fitted to rounds 9-11, for local gauntlets.\n'
               'Tier by points in round 11: top5 = the 5 best teams, tag2 = ranks 6-25, med2 = ranks 26-80.\n'
               'Generated by clones2/c2.py (profile tables keyed like clones2/measure.py). Not a submission."""' % name)
        out = doc + body + "# Clone2 profile (see clones2/c2.py).\nP = " + pprint.pformat(p, width=150, compact=True) + "\n\n\n" + tpl
        d = os.path.join(BOTS, name)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "agent.py"), "w").write(out)
        print("wrote", os.path.join(d, "agent.py"), len(out), "bytes")


# ---------------------------------------------------------------- comparison

ZG = {"0": "<15", "1": "<15", "2": "<15", "3": "15-25", "4": "25+", "5": "25+"}
RZN = ["<6", "6-10", "10-15", "15-25", "25+"]
ZN = ["<6", "6-10", "10-15", "15-25", "25-40", "40+"]
BAND = ["<0.4p", "0.4-0.75p", "0.75-1.2p", "1.2p+"]
# (label, family, group key or None to skip the cell, numerator index (1..3) or a function of the cell tuple, key calibration stat?)
LINES = [
    ("first-in raise %  [alive|behind]", "fi", lambda k: k[0] + "|" + k[1] if k[1] != "0" else None, 1, True),
    ("first-in raise %  [stack bb]", "fi", lambda k: ZN[int(k[2])] if k[1] != "0" else None, 1, True),
    ("first-in shove %  [stack bb|behind]", "fi", lambda k: ZN[int(k[2])] + "|" + ("1" if k[1] == "1" else "2" if k[1] == "2" else "3+") if k[1] != "0" and k[2] in "0123" else None, 2, False),
    ("first-in limp %", "fi", lambda k: "all" if k[1] != "0" else None, 3, False),
    ("3-bet % v open  [seat|alive]", "vo", lambda k: k[0] + "|" + k[1], 1, True),
    ("3-bet % v open  [seat|stack bb]", "vo", lambda k: k[0] + "|" + ZG[k[2]], 1, True),
    ("re-shove % v open  [seat|stack bb]", "vo", lambda k: k[0] + "|" + ZG[k[2]], 2, True),
    ("flat % v open  [seat|alive]", "vo", lambda k: k[0] + "|" + k[1], 3, False),
    ("big-blind defence % (call+raise)  [alive]", "vo", lambda k: k[1] if k[0] in ("BB", "BS") else None, lambda v: v[1] + v[3], False),
    ("raise % v open+caller  [seat]", "sq", lambda k: k[0], 1, False),
    ("raise % v limp  [seat]", "vl", lambda k: k[0], 1, False),
    ("call % v shove  [seat|risk bb]", "cj", lambda k: k[0] + "|" + RZN[int(k[2])], 1, True),
    ("call % v shove  [seat|alive]", "cj", lambda k: k[0] + "|" + k[1], 1, True),
    ("fold % to 3-bet  [alive]", "f3", lambda k: k[0], 1, False),
    ("bet % when checked to  [street|pfa|pot]", "bet", lambda k: "FTR"[int(k[0]) - 1] + "|" + ("pfa" if k[1] == "P" else "not") + "|" + ("hu" if k[2][0] == "2" else "multi"), 1, False),
    ("fold % to bet  [street|size]", "fb", lambda k: "FTR"[int(k[0]) - 1] + "|" + BAND[int(k[1])], 1, False),
    ("raise % v bet  [street]", "fb", lambda k: "FTR"[int(k[0]) - 1], 2, False),
    ("fold % to raise  [street]", "fr", lambda k: "FTR"[int(k[0]) - 1], 1, False),
]
VPN = ["7-8", "5-6", "4", "3", "2"]


def num(v, j):
    return j(v) if callable(j) else v[j]


def compare(mrows, trows, grp):
    """-> list of (label, cell, n, measured %, target % at the clone's mix, raw target %, key?)."""
    out = []
    mv, tv = cells(mrows, grp, "vp"), cells(trows, grp, "vp")
    for j, lab in ((1, "VPIP %  [alive]"), (2, "PFR %  [alive]")):
        for c in VPN:
            a, b = mv.get((c, "", "")), tv.get((c, "", ""))
            if a and b and a[0]:
                out.append((lab, c, a[0], 100 * a[j] / a[0], 100 * b[j] / b[0], 100 * b[j] / b[0], True))
    for lab, fam, keyf, j, key in LINES:
        md, td = cells(mrows, grp, fam), cells(trows, grp, fam)
        acc = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0.0])  # n_meas, k_meas, expected k at target rates, n_tgt, k_tgt
        for k, v in td.items():
            g = keyf(k)
            if g is not None:
                acc[g][3] += v[0]
                acc[g][4] += num(v, j)
        for k, v in md.items():
            g = keyf(k)
            t = td.get(k)
            if g is None or not t or t[0] < 30:
                continue
            a = acc[g]
            a[0] += v[0]
            a[1] += num(v, j)
            a[2] += v[0] * num(t, j) / t[0]
        for g in sorted(acc):
            a = acc[g]
            if a[0] > 0 and a[3] > 0:
                out.append((lab, g, a[0], 100 * a[1] / a[0], 100 * a[2] / a[0], 100 * a[4] / a[3], key))
    return out


def show(path, full=False):
    mrows, trows = loadsum(path.split(",")), load(C + "/target.csv")
    for grp in NAMES:
        res = compare(mrows, trows, grp)
        if not res:
            continue
        print("=" * 100)
        print("%s   (n = clone decisions; tgt = tier rate at the clone's own mix of spots; raw = tier rate in rounds 9-11)" % grp)
        last, bad, keyn = None, [], 0
        for lab, cell, n, m, t, raw, key in res:
            se = (max(t, 1.0) * max(100 - t, 1.0) / n) ** 0.5
            off = abs(m - t) > 4 and abs(m - t) > 2 * se
            if key and n >= 150:
                keyn += 1
                if off:
                    bad.append((lab, cell, n, m, t))
            if not full and (n < 100 and not off):
                continue
            if lab != last:
                print("-- " + lab)
                last = lab
            print("   %-22s n=%6d  clone %5.1f  tgt %5.1f  diff %+5.1f%s   raw %5.1f" % (cell, n, m, t, m - t, " !!" if off else "   ", raw))
        md, td = cells(mrows, grp, "fi"), cells(trows, grp, "fi")
        vo_m, vo_t = cells(mrows, grp, "vo"), cells(trows, grp, "vo")
        bm, bt = cells(mrows, grp, "bet"), cells(trows, grp, "bet")
        print("-- sizes: open bb by alive  clone %s  tgt %s | 3-bet multiple clone %s tgt %s | bet/pot F,T,R clone %s tgt %s" % (
            [wmean(md, lambda k, ab=ab: k[0] == ab) for ab in ABS], [wmean(td, lambda k, ab=ab: k[0] == ab) for ab in ABS],
            wmean(vo_m), wmean(vo_t), [wmean(bm, lambda k, s=s: k[0] == s) for s in "123"], [wmean(bt, lambda k, s=s: k[0] == s) for s in "123"]))
        print("## %s: %d of %d key cells (VPIP/PFR, first-in raise, 3-bet/re-shove v open, call v shove; n>=150) are off by more than 4 points (and 2 SE)" % (grp, len(bad), keyn))
        for b in bad:
            print("##    %s  %s  n=%d  clone %.1f  tgt %.1f" % b)


# ---------------------------------------------------------------- postflop tuning (one damped step)

def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def tune(path, gain=0.8):
    mrows, trows = load(path), load(C + "/target.csv")
    for grp in NAMES:
        pf = load_pf(grp)
        bm, bt = cells(mrows, grp, "bet"), cells(trows, grp, "bet")
        if not bm:
            continue
        log = []
        for si in range(3):
            for who, wn in ((0, "P"), (1, "N")):
                for hu, hn in ((0, "2"), (1, "3")):
                    f = lambda d: [sum(v[j] for k, v in d.items() if k[0] == str(si + 1) and k[1] == wn and k[2][0] == hn) for j in (0, 1)]
                    (nm, km), (nt, kt) = f(bm), f(bt)
                    if nm < 60 or nt < 100:
                        continue
                    d = gain * (kt / nt - km / nm)
                    air, val = pf["air"][si][who][hu], pf["val"][si][who][hu]
                    new = air + d / 0.65
                    if new > 0.97:
                        val -= 0.5 * (new - 0.97) * 0.65
                        new = 0.97
                    elif new < 0:
                        val += 0.5 * (-new) * 0.65
                        new = 0.0
                    pf["air"][si][who][hu], pf["val"][si][who][hu] = round(new, 3), round(clamp(val, 0.25, 0.9), 3)
                    log.append("bet %s%s%s %+.0f" % ("FTR"[si], wn, hn, 100 * d / gain))
        fm, ft = cells(mrows, grp, "fb"), cells(trows, grp, "fb")
        for si in range(3):
            for band in range(4):
                f = lambda d, j: sum(v[j] for k, v in d.items() if k[0] == str(si + 1) and k[1] == str(band))
                nm, nt = f(fm, 0), f(ft, 0)
                if nm < 60 or nt < 100:
                    continue
                d = gain * (f(ft, 1) / nt - f(fm, 1) / nm)
                pf["margin"][si][band] = round(clamp(pf["margin"][si][band] + (0.5, 0.8, 1.0)[si] * d, -0.2, 0.6), 3)
                log.append("fold %s%d %+.0f" % ("FTR"[si], band, 100 * d / gain))
            f = lambda d, j: sum(v[j] for k, v in d.items() if k[0] == str(si + 1))
            nm, nt = f(fm, 0), f(ft, 0)
            if nm >= 150 and nt >= 100:
                d = gain * (f(ft, 2) / nt - f(fm, 2) / nm)
                pf["raise_eq"][si] = round(clamp(pf["raise_eq"][si] - 1.0 * d, 0.55, 0.97), 3)
                log.append("raise %s %+.0f" % ("FTR"[si], 100 * d / gain))
        rm, rt = cells(mrows, grp, "fr"), cells(trows, grp, "fr")
        for si in range(3):
            a, b = rm.get((str(si + 1), "", "")), rt.get((str(si + 1), "", ""))
            if a and b and a[0] >= 50:
                d = gain * (b[1] / b[0] - a[1] / a[0])
                pf["rmargin"][si] = round(clamp(pf["rmargin"][si] + 0.9 * d, -0.1, 0.7), 3)
                log.append("foldraise %s %+.0f" % ("FTR"[si], 100 * d / gain))
        json.dump(pf, open(pf_path(grp), "w"))
        print(grp, "tuned (target - clone, points):", "; ".join(log))


CAL = [  # (adj family, measurement family, fine group, coarse group, numerator)
    ("fi", "fi", lambda k: k[0] + "|" + k[1], lambda k: k[1], 1),
    ("voR", "vo", lambda k: k[0] + "|" + k[1], lambda k: k[0], 1),
    ("voD", "vo", lambda k: k[0] + "|" + k[1], lambda k: k[0], lambda v: v[1] + v[3]),
    ("sq", "sq", lambda k: k[0], lambda k: "", 1),
    ("vl", "vl", lambda k: k[0], lambda k: "", 1),
    ("cj", "cj", lambda k: k[0] + "|" + k[1], lambda k: k[0], 1),
]


def calib(path, gain=0.9, nmin=250):
    """Preflop feedback: per group, shift the thresholds by logit(measured) - logit(target at the clone's mix).
    Needed because hands are not uniform once others have folded (the folded hands were weak)."""
    mrows, trows = load(path), load(C + "/target.csv")
    for grp in NAMES:
        adj = load_adj(grp)
        log = []
        for afam, fam, fine, coarse, j in CAL:
            md, td = cells(mrows, grp, fam), cells(trows, grp, fam)
            if not md:
                continue
            accs = (collections.defaultdict(lambda: [0.0, 0.0, 0.0]), collections.defaultdict(lambda: [0.0, 0.0, 0.0]))
            for k, v in md.items():
                t = td.get(k)
                if not t or t[0] < 30:
                    continue
                for acc, gf in zip(accs, (fine, coarse)):
                    a = acc[gf(k)]
                    a[0] += v[0]
                    a[1] += num(v, j)
                    a[2] += v[0] * num(t, j) / t[0]
            lg = lambda a: math.log(min(0.995, max(0.005, a[1] / a[0])) / (1 - min(0.995, max(0.005, a[1] / a[0])))) - \
                math.log(min(0.995, max(0.005, a[2] / a[0])) / (1 - min(0.995, max(0.005, a[2] / a[0]))))
            groups = {fine(k): coarse(k) for k in md}
            for g, cg in sorted(groups.items()):
                a = accs[0][g]
                if a[0] < nmin:
                    a = accs[1][cg]
                    if a[0] < nmin:
                        continue
                d = max(-1.0, min(1.0, lg(a)))
                adj.setdefault(afam, {})[g] = round(adj.get(afam, {}).get(g, 0.0) + gain * d, 4)
                if abs(a[1] - a[2]) / a[0] > 0.03 and accs[0][g][0] >= nmin:
                    log.append("%s %s %+.1f" % (afam, g, 100 * (a[1] - a[2]) / a[0]))
        json.dump(adj, open(adj_path(grp), "w"))
        print(grp, "calibrated; groups off by 3+ points before this step (clone - target):", "; ".join(log) or "none")


def calib2(paths, n0=600.0, nmin=150):
    """One-shot preflop correction from pooled matches played WITHOUT shifts: per group, the logit bias
    (measured against the target at the clone's mix), shrunk by n / (n + n0) so small groups are barely moved."""
    mrows, trows = loadsum(paths), load(C + "/target.csv")
    for grp in NAMES:
        adj, log = {}, []
        for afam, fam, fine, coarse, j in CAL:
            md, td = cells(mrows, grp, fam), cells(trows, grp, fam)
            acc = collections.defaultdict(lambda: [0.0, 0.0, 0.0])
            for k, v in md.items():
                t = td.get(k)
                if not t or t[0] < 30:
                    continue
                a = acc[fine(k)]
                a[0] += v[0]
                a[1] += num(v, j)
                a[2] += v[0] * num(t, j) / t[0]
            for g, a in sorted(acc.items()):
                if a[0] < nmin:
                    continue
                pm, pt = (min(0.995, max(0.005, a[i] / a[0])) for i in (1, 2))
                d = (math.log(pm / (1 - pm)) - math.log(pt / (1 - pt))) * a[0] / (a[0] + n0)
                adj.setdefault(afam, {})[g] = round(max(-1.0, min(1.0, d)), 4)
                if abs(pm - pt) > 0.025 and a[0] >= 600:
                    log.append("%s %s %+.1f (n=%d)" % (afam, g, 100 * (pm - pt), a[0]))
        json.dump(adj, open(adj_path(grp), "w"))
        print(grp, "one-shot shifts written; groups off by 2.5+ points with n>=600 before the shift:", "; ".join(log) or "none")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "gen":
        gen()
    elif cmd == "show":
        show(sys.argv[2], len(sys.argv) > 3)
    elif cmd == "calib2":
        calib2(sys.argv[2].split(","))
    elif cmd == "calib":
        calib(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 0.9)
    elif cmd == "tune":
        tune(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 0.8)
