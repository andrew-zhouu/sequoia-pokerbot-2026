"""Parallel ETL: round hand-history JSONL -> flat CSV shards (actions, seathands, hands, seats).
Stdlib only. One worker per core replays every hand once; DuckDB then answers any question in SQL.

Usage: python3 -I tools/hh_etl.py OUT_DIR ROUND_ID=path.jsonl[.gz] [ROUND_ID=path ...]
Then:  tools/hh_load.sh OUT_DIR   (builds OUT_DIR/hh.duckdb)

Tables (columns in COLS below):
  actions   one row per fold/check/call/raise by any seat, with the state *before* the action
  seathands one row per live seat per hand (net chips, equity, vpip/pfr, shown cards, our hole cards)
  hands     one row per hand (blinds, players, boards, pot)
  seats     one row per seat per table (team, points, place)
"""
import csv, gzip, json, multiprocessing as mp, os, sys

COLS = {
    "actions": "rid tid hand aidx seat team is_us filler street kind added raise_to to_call pot stack eff_bb bb "
               "n_alive n_in behind from_btn blind nraise nraise_pre ncall_pre allin facing_allin is_pfa "
               "auto first_in hero".split(),
    "seathands": "rid tid hand seat team is_us filler stack_before stack_after net_bb eq_before eq_after bb n_alive "
                 "vpip pfr saw_flop saw_river showdown shown scoop hero kept disc blind from_btn won".split(),
    "hands": "rid tid hand sb bb ante n_alive button n_flop n_river n_show pot b1 b2 nraise_pre allin_pre".split(),
    "seats": "rid tid seat team filler is_us points place bust_hand n_hands payouts final_stack".split(),
}
KIND = {"fold": "f", "check": "x", "call": "c", "raise": "r"}
W = {}


def init(out):
    pid = os.getpid()
    for name in COLS:
        f = open(os.path.join(out, f"{name}_{pid}.csv"), "w", newline="")
        W[name] = csv.writer(f)
        W[name + "_f"] = f


def opener(path):
    return gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")


def index(path):
    """Byte offsets of every line (plain files only), so workers can seek."""
    offs, off = [], 0
    with open(path, "rb") as f:
        for line in f:
            offs.append((off, len(line)))
            off += len(line)
    return offs


def work(task):
    rid, path, pairs, teams = task
    n = 0
    with open(path, "rb") as f:
        for tid, (o1, l1), (o2, l2) in pairs:
            f.seek(o1)
            pub = json.loads(f.read(l1))
            f.seek(o2)
            you = json.loads(f.read(l2))["you"]
            table(rid, tid, pub, you, teams)
            n += len(pub["hands"])
    for name in COLS:
        W[name + "_f"].flush()
    return n


def table(rid, tid, pub, you, teams):
    seats = pub["seats"]
    n = len(seats)
    fill = pub["fillers"]
    me = you["seat"]
    team = [teams.get(s, -1) for s in seats]
    hands = pub["hands"]
    kept, disc = {}, {}
    for pe in you.get("private_events") or []:
        if pe.get("kind") == "kept":
            kept[pe["hand"]] = "".join(pe["cards"])
        elif pe.get("kind") == "discarded":
            disc[pe["hand"]] = "".join(pe["cards"])
    auto = {(a[0], a[1]) for a in (you.get("automatic") or [])}
    mycards = you.get("cards") or []
    bust = {}
    wa, ws, wh = W["actions"].writerow, W["seathands"].writerow, W["hands"].writerow
    for hi, h in enumerate(hands):
        sb_, bb_, ante = (list(h["blinds"]) + [0, 0, 0])[:3]
        bb = bb_ or 1
        hn = h["hand"]
        sbef, saft = h["stacks_before"], h["stacks_after"]
        button = h["button"]
        alive = [s for s in range(n) if sbef[s] > 0]
        na = len(alive)
        order = sorted(alive, key=lambda x: (x - button - 1) % n)
        frombtn = {s: na - 1 - i for i, s in enumerate(order)}
        stack = list(sbef)
        bet = [0] * n
        folded, allin, acted = set(), set(), set()
        street = pot = nraise = nraise_pre = ncall_pre = aidx = 0
        pfa = -1
        last_ai = False
        allin_pre = 0
        vpip, pfr, sawflop, sawriver, scoop = set(), set(), set(), set(), set()
        shown, won, blind = {}, {}, {}
        boards = ["", ""]
        hero = "".join(mycards[hi]) if hi < len(mycards) and mycards[hi] else ""
        for ei, e in enumerate(h["events"]):
            k = e["kind"]
            if k in KIND:
                s = e["seat"]
                amt = e.get("amount") or 0
                tc = max(bet) - bet[s]
                added = amt - bet[s] if k == "raise" else amt if k == "call" else 0
                is_ai = int(added > 0 and added >= stack[s])
                live = [x for x in alive if x not in folded]
                behind = sum(1 for x in live if x != s and x not in allin and x not in acted)
                others = [stack[x] + bet[x] for x in live if x != s]
                eff = min(stack[s] + bet[s], max(others) if others else 0) / bb
                first_in = int(street == 0 and nraise_pre == 0 and ncall_pre == 0)
                wa((rid, tid, hn, aidx, s, team[s], int(s == me), int(fill[s]), street, KIND[k], added,
                    amt if k == "raise" else 0, tc, pot, stack[s], round(eff, 2), bb, na, len(live), behind,
                    frombtn.get(s, -1), blind.get(s, 0), nraise, nraise_pre, ncall_pre, is_ai, int(last_ai),
                    int(pfa == s), int(s == me and (hn, ei) in auto), first_in, hero if s == me else ""))
                aidx += 1
                if k == "fold":
                    folded.add(s)
                elif k != "check":
                    stack[s] -= added
                    bet[s] += added
                    pot += added
                    if stack[s] <= 0:
                        allin.add(s)
                        if street == 0:
                            allin_pre = 1
                    if street == 0:
                        vpip.add(s)
                    if k == "raise":
                        nraise += 1
                        last_ai = bool(is_ai)
                        acted = set()
                        if street == 0:
                            nraise_pre += 1
                            pfr.add(s)
                            pfa = s
                    elif street == 0:
                        ncall_pre += 1
                acted.add(s)
            elif k == "blind":
                s, amt = e["seat"], e.get("amount") or 0
                blind[s] = 1 if not blind else 2
                stack[s] -= amt
                bet[s] += amt
                pot += amt
                if stack[s] <= 0:
                    allin.add(s)
            elif k == "ante":
                s, amt = e["seat"], e.get("amount") or 0
                stack[s] -= amt
                pot += amt
                if stack[s] <= 0:
                    allin.add(s)
            elif k == "board":
                b = (e.get("amount") or 1) - 1
                boards[b] += "".join(e.get("cards") or [])
                if b == 0:
                    st = {6: 1, 8: 2, 10: 3}.get(len(boards[0]), street)
                    if st != street:
                        live = {x for x in alive if x not in folded}
                        if street == 0:
                            sawflop = live
                        if st == 3:
                            sawriver = live
                        street = st
                        bet = [0] * n
                        nraise = 0
                        acted = set()
                        last_ai = False
            elif k == "show":
                shown[e["seat"]] = "".join(e.get("cards") or [])
            elif k == "win":
                won[e["seat"]] = won.get(e["seat"], 0) + (e.get("amount") or 0)
            elif k == "prize_scoops":
                scoop.add(e["seat"])
        eqb, eqa = h.get("equity_before") or [0] * n, h.get("equity_after") or [0] * n
        for s in alive:
            mine = s == me
            ws((rid, tid, hn, s, team[s], int(mine), int(fill[s]), sbef[s], saft[s], round((saft[s] - sbef[s]) / bb, 3),
                eqb[s], eqa[s], bb, na, int(s in vpip), int(s in pfr), int(s in sawflop), int(s in sawriver),
                int(s in shown), shown.get(s, ""), int(s in scoop), hero if mine else "", kept.get(hn, "") if mine else "",
                disc.get(hn, "") if mine else "", blind.get(s, 0), frombtn.get(s, -1), won.get(s, 0)))
            if saft[s] == 0:
                bust[s] = (hi, sbef[s])
        wh((rid, tid, hn, sb_, bb_, ante, na, button, len(sawflop), len(sawriver), len(shown), pot, boards[0], boards[1],
            nraise_pre, allin_pre))
    if not hands:
        return
    last = hands[-1]
    fin = last["stacks_after"]
    eq = last.get("equity_after") or [0] * n
    rank = sorted(range(n), key=lambda s: (s not in bust, fin[s] if s not in bust else 0, bust.get(s, (10 ** 9, 0))),
                  reverse=True)
    pay = "/".join(str(p) for p in pub.get("payouts") or [])
    for s in range(n):
        W["seats"].writerow((rid, tid, s, team[s], int(fill[s]), int(s == me), eq[s], rank.index(s) + 1,
                             hands[bust[s][0]]["hand"] if s in bust else 0, len(hands), pay, fin[s]))


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    tasks, names = [], []
    for spec in sys.argv[2:]:
        rid, path = spec.split("=", 1)
        if path.endswith(".gz"):  # Seeking needs a plain file.
            plain = os.path.join(out, f"{rid}.jsonl")
            with gzip.open(path, "rb") as src, open(plain, "wb") as dst:
                while chunk := src.read(1 << 24):
                    dst.write(chunk)
            path = plain
        offs = index(path)
        with open(path, "rb") as f:
            hdr = json.loads(f.read(offs[0][1]))
        teams = {}
        for e in hdr["entries"]:
            names.append((rid, len(teams), e["team_name"], int(e["entry_id"] == hdr["you"])))
            teams[e["entry_id"]] = len(teams)
        pairs = [(i, offs[1 + 2 * i], offs[2 + 2 * i]) for i in range((len(offs) - 1) // 2)]
        tasks += [(rid, path, pairs[i:i + 40], teams) for i in range(0, len(pairs), 40)]
    with open(os.path.join(out, "teams.csv"), "w", newline="") as f:
        csv.writer(f).writerows(names)
    tasks.sort(key=lambda t: -len(t[2]))
    with mp.Pool(max(2, (os.cpu_count() or 4) - 2), initializer=init, initargs=(out,)) as pool:
        total = sum(pool.imap_unordered(work, tasks, chunksize=1))
    print(f"hands={total} tasks={len(tasks)}")


if __name__ == "__main__":
    main()
