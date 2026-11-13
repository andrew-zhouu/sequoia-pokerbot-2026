# Pittsburgh: the ideal strategy, derived from four practice rounds

Written 2026-11-12 on branch `compute`. Load this file when designing or tuning strategy; it is deliberately long and is **not** in the always-loaded set.
Sections 0-11 were written from rounds 1-4. **Section 12 has rounds 5-8 and section 13 has the S007 build, S011 and rounds 9-11; where they differ from earlier sections, the later section wins.**
Every number comes from the four practice-round downloads (4,334,242 hands) unless it says otherwise. Section 9 maps each rule to the code in `bot/agent.py` (S004)
and section 10 lists what is not built yet.

## 0. The strategy in twelve rules

1. **Points come from winning tables.** Across 108 opponents, first-place rate tracks points closely (correlation 0.92, partly mechanical since first pays half the points); within the top half, second and third place rates barely differ. Play to accumulate and close, not to ladder.
2. **Do not bust early.** Top-12 teams bust by hand 40 in 8.4% of tables; we did in 30-36% (rounds 3-4). Early chips are worth about 5 points per 1,000 and a bust is worth 0.
3. **Raise or fold preflop. Never limp, never cold-call a raise** (outside the big blind short-handed and heads-up). Open-limping is the strongest marker of a losing bot; our cold-calls lost 1.6-2.3 bb per hand from every seat.
4. **Deep and 5+ handed, play only high-card and high-pair hands**: TT+ pairs, an ace with two more broadway cards, a suited ace with one broadway card. Suitedness and connectedness without high cards lose money in this game.
5. **Loosen as players drop**: VPIP about 22% at 7-8 players, 31% at 4-6, 47% at three, 54% heads-up. That schedule, not overall looseness, is what the best teams share.
6. **Shove first-in at 15 bb or less, and shove wide.** A first-in jam of 6-25 bb folds everyone out 55-80% of the time (61-80% with four or fewer players behind). Shove before the stack falls under 6 bb, where fold equity collapses.
7. **Call all-ins tightly**: facing more than 6 bb, a pair TT+ (plus the best ace-broadway hands at 6-15 bb against late-position jams). Facing 30 bb+, only the very top. The field's jams are strong and calling them wide cost us 3 points per table in round 3.
8. **Re-jam over opens at 8-30 bb.** Openers fold 68-76% to a 3-bet shove at 8-30 bb and 61-70% to an ordinary 3-bet.
9. **Postflop, a hand is worth its weaker board.** Two pair is the median winning hand on a board; strong on one board and weak on the other loses at showdown. Commit stacks only with top pair or better on the weaker board.
10. **Bluff only heads-up on the flop.** Turn, river and multiway bluffs, bluff-raises and bluff-shoves do not get enough folds on average against this field; the flop bluff itself is only about break-even without equity.
11. **Value bet thin and big; fold to turn and river pressure.** Callers continue about 54-58% against a pot-sized river bet, and their bets and raises are almost never bluffs (shown river bluffs 1-3%; raises 6-7% of responses; check-raises 1%).
12. **Heads-up is pure chip EV.** Win probability is within 1-2 points of chip share (the leader wins 73.0% with 71.6% of the chips), so there is no survival premium: open about 76% of buttons, 3-bet about 37% against an open, shove wide under 15 bb.

## 1. Data and method

### 1.1 What was analysed
| Round | Tournament id | Tables in file | Our scored tables | Our bot |
|---|---|---:|---:|---|
| r1 | `e74fdd75-f093-415f-aadb-8042fa474d07` | 2,677 | 2,500 | S001 (`f065577`) |
| r2 | `13b7f112-0c6d-4c0e-ab18-e02a41110afd` | 5,194 | 5,000 | S001 (`f065577`) |
| r3 | `78b91f28-8987-4e48-88f7-ae77da7c6300` | 10,656 | 10,000 | S002 (`ce793cb`) |
| r4 | `c6824739-c363-4ec1-a891-6ce3f80a0173` | 10,467 | 10,000 | S003 v3b (`e16e08b`) |

Totals: 28,994 tables, 4,334,242 hands, 29,116,336 voluntary actions, 21,849,434 seat-hands, 146 entries (109 teams with at least 150 tables).
The bot version per round was identified from fingerprints: open size 3.5 bb in r1/r2 against 2.5/2.2 bb in r3/r4, first-in jam rate at 12-15 bb of 0% / 0% / 50.7% / 0%, and call-versus-jam rate of 7% / 7% / 52% / 19%.
All four rounds used 50/30/20 payouts on every table and no antes.

### 1.2 The pipeline (how to rerun it in under two minutes)
- Raw downloads live in `data/rounds/<tournament_id>/hands.jsonl.gz`. `data/` is gitignored: the files are 44-168 MB each and private, so they stay on disk and are never committed.
- `tools/hh_etl.py` replays every hand once on all cores and writes four flat tables as CSV shards (49 s for all four rounds on 16 cores).
- `tools/hh_load.sh` loads the shards into one DuckDB file (25 s). The result is `data/hh.duckdb` (1.3 GB). Any question is then one SQL query that runs in under a second.
- `tools/build_preflop.py` computes all-in pot share for every three-card hand by Monte Carlo and writes `bot/preflop_eq.bin` (39 s).

```sh
python3 -I tools/hh_etl.py /tmp/hh r1=data/rounds/e74fdd75-f093-415f-aadb-8042fa474d07/hands.jsonl.gz r2=... r3=... r4=...
tools/hh_load.sh /tmp/hh data/hh.duckdb
duckdb -readonly data/hh.duckdb "select rid, count(*), round(avg(points),2) from seats where is_us=1 and filler=0 group by 1 order by 1"
```

Tables in `data/hh.duckdb` (join teams on `(rid, team)`; the team index is per round):
- `actions`: one row per fold/check/call/raise with the state before the action (`street`, `kind`, `added`, `raise_to`, `to_call`, `pot`, `stack`, `eff_bb`, `n_alive`, `n_in`, `behind`, `from_btn`, `blind`, `nraise`, `nraise_pre`, `ncall_pre`, `allin`, `facing_allin`, `is_pfa`, `first_in`, `auto`, and `hero` = our three cards).
- `seathands`: one row per live seat per hand (`net_bb`, `eq_before`, `eq_after` in tournament points, `vpip`, `pfr`, `saw_flop`, `saw_river`, `showdown`, `shown`, `scoop`, our `hero`/`kept`/`disc`).
- `hands`: blinds, players alive, both boards, pot. `seats`: team, points, place, bust hand per table (`bust_hand = 0` means the seat never busted: filter `bust_hand > 0` before counting early busts). `teams`: names.
- Eight analysts each took one lens (our results, leaderboard, preflop population, postflop population, showdown strength, tournament dynamics, our starting hands and discards, all-ins). Their full findings are in `data/lens_findings.json`.

### 1.3 What the data cannot say
- Every table in our download contains our bot, so opponent statistics are conditional on sharing a table with us.
- Opponents' cards are visible only at showdown, and only the two cards they kept. Bluffs that worked are invisible, so "shown bluff" rates are a lower bound on bluffing.
- Relations between style and points across teams are correlations and are confounded by skill. About ten entries are broken or passive bots that inflate correlations; the within-top-half figures are quoted where they differ.
- Our own results by hand class reflect how our bot played those hands, including its postflop leaks. A class that lost for us may be playable by a better postflop player.
- Local simulations in this document used our own earlier versions as opponents, not the field.

## 2. What the four rounds say about our three bots

| | r1 (S001) | r2 (S001) | r3 (S002) | r4 (S003) |
|---|---:|---:|---:|---:|
| Points per table (par is 12.5) | 14.48 | 14.28 | 10.34 | 11.31 |
| Rank among teams | 38 of 82 | 42 of 100 | 76 of 105 | 69 of 107 |
| 1st / 2nd / 3rd % | 5.8 / 21.6 / 25.5 | 4.1 / 22.8 / 26.9 | 15.2 / 5.7 / 5.1 | 14.7 / 8.2 / 7.6 |
| 7th + 8th % | 8.5 | 5.8 | 43.7 | 38.8 |
| Median bust hand | 128 | 123 | 48 | 59 |
| VPIP / PFR % | 11.0 / 9.3 | 10.9 / 9.2 | 40.3 / 27.2 | 37.3 / 27.3 |
| Call a preflop raise % | 2.3 | 2.2 | 28.7 | 20.2 |
| Call a preflop jam % | 7.2 | 7.1 | 51.9 | 19.1 |
| Fold to a bet, flop / turn / river % | 23 / 14 / 17 | 26 / 15 / 14 | 40 / 15 / 14 | 39 / 14 / 13 |
| Failed (automatic) decisions | 0 | 0 | 0 | 0 |

Pooled over all four rounds we rank 65th of 109 with 11.79 points; the best team (Pluto) averages 21.92 and the top-12 average 19.70.

### 2.1 Where each version made and lost points (points per table)
| Situation | r1 | r2 | r3 | r4 |
|---|---:|---:|---:|---:|
| 8-7 players alive | +2.15 | +2.11 | -1.53 | -1.17 |
| 6-5 players alive | +1.24 | +1.03 | -0.91 | -0.24 |
| 4-3 players alive | -0.98 | -0.70 | -0.08 | +0.01 |
| Heads-up | -0.49 | -0.67 | +0.35 | +0.18 |
| Hands we did not play | -12.43 | -11.03 | -0.91 | -2.46 |
| Played, no flop | +9.32 | +7.67 | +5.50 | +4.62 |
| Saw a flop, no showdown | +0.97 | +1.05 | +1.32 | +1.45 |
| Showdowns | +4.05 | +4.07 | -8.08 | -4.83 |

The two styles are complementary. The tight S001 earns its points 5-8 handed and deep, then cannot close: it converts heads-up only 15-21% of the time. The loose S002/S003 close well (heads-up conversion 64-73%) but give everything back in the first 40 hands.

### 2.2 The leaks, ranked by size
1. **Cold-calling preflop raises** (S002/S003): 67k and 56k hands, -1.62 and -1.78 bb per hand, **-2.87 and -2.67 points per table**. It loses from every seat at 5+ handed, including the big blind (-2.0 bb per hand against -1 bb for folding). These hands reach showdown 56% of the time and scoop only 11.8%.
2. **Calling all-ins too wide** (S002): 52% call rate, -3.89 bb per hand, **-3.07 points per table**. S003 fixed most of it but still loses 6.6 bb per call at 25 bb+.
3. **Calling down postflop**: showdowns reached by calling only cost -7.6 / -7.2 bb per hand and **-4.67 / -4.85 points per table** in r3/r4. Showdowns where we only bet earn +7.0 / +6.3 bb per hand. We fold to turn and river bets 14% of the time; the top-12 fold 39%.
4. **Opening then folding to a 3-bet or jam** (S003, new in r4): 12,957 hands, **-1.47 points per table**, caused by min-opening 45-50% of hands at 10-15 bb instead of shoving.
5. **Never closing** (S001): heads-up VPIP 27% against 61% for S002. Lifting heads-up conversion from 21% to 50% is worth about +1.6 points per table.
6. **Deep stack-offs**: 29% of all busts in the field start with 15 bb or more and most of those are postflop.

What already works in every version: first-in jams (+2.0 to +2.7 points per table in r3/r4), 3-bets (+0.7 to +1.4), opens that win without a showdown, and the discard (section 7).

## 3. The field

### 3.1 Tournament clock
| Hand | Big blind | Players alive (avg) | Median stack (bb) | P(3 or fewer alive) |
|---:|---:|---:|---:|---:|
| 20 | 20 | 7.32 | 99 | 0% |
| 40 | 40 | 6.58 | 51 | 0.3% |
| 60 | 60 | 5.82 | 38 | 2.5% |
| 80 | 100 | 4.94 | 26.5 | 11.8% |
| 100 | 160 | 3.95 | 20.6 | 35.9% |
| 120 | 250 | 2.90 | 17.3 | 70.3% |
| 150 | 600 | 1.67 | 10.9 | 97.2% |

- Median table length is 149 hands (interquartile range 132-166). The 250-hand cap was reached in 4 of 28,994 tables, so cap logic is irrelevant.
- Busts are spread evenly: 10-15% of all busts fall in every 20-hand bin up to hand 140. There is no safe early period.
- Deep-stack play only exists in hands 1-40. From hand 60 it is a 15-40 bb game and from hand 100 it is push/fold. Hands with 2-4 players alive are 42% of all hands dealt at a table; heads-up alone is 16%.
- 98.5% of tables reach heads-up, at a median of hand 126 with about 20 bb each, and heads-up lasts a median of 19 hands.
- A bot that folds every hand is blinded out at hand 87-105 with a median of four players left: it cashes 30% of the time and scores about 6.7 points. Seats with VPIP under 8% in the first 40 hands score 10.32.

### 3.2 Value of chips (ICM measured from the data)
| Players alive | Points per 1,000 chips won | per 1,000 lost | Ratio (bubble factor) | Equity needed for an even-money all-in |
|---:|---:|---:|---:|---:|
| 8 | 5.17 | 5.94 | 1.15 | 53.5% |
| 7 | 5.02 | 5.86 | 1.17 | 54% |
| 6 | 4.75 | 5.78 | 1.22 | 55% |
| 5 | 4.32 | 5.67 | 1.31 | 57% |
| 4 (bubble) | 3.52 | 5.25 | 1.49 | 60% |
| 3 | 1.92 | 2.30 | 1.20 | 54.5% |
| 2 | 1.25 | 1.25 | 1.00 | 50% |

Stack at hand 60 against final points: busted 0.03, under 1,000 chips 5.04, 1,000-2,000 10.80, 2,000-3,000 17.21, 3,000-5,000 23.73, 5,000+ 33.57. Surviving to hand 60 with a below-starting stack is already below par, so early accumulation matters more than early survival, as long as the accumulation does not come from coin-flips for the whole stack.

### 3.3 Preflop population
- **First-in raise rate depends on table size, not stack depth**: 21-22% at 7-8 handed, 25-29% at 5-6, 39-42% at 3-4, 57-62% heads-up. By position at 30 bb+: early 16%, hijack 22%, cutoff 29%, button 41%, small blind 48% plus 15% limps.
- **Open sizes**: 2.5x is the mode (33%); 85-90% of opens are 2.0-2.5x. Limps are 4-7% of first-in actions.
- **Facing one open, the field over-folds everywhere**:

| Open size | Non-blind seat fold / call / 3-bet % | Small blind | Big blind |
|---|---|---|---|
| 2x | 86.1 / 8.3 / 5.7 | 65.1 / 20.7 / 14.2 | 56.2 / 31.4 / 12.5 |
| 2.1-2.5x | 86.8 / 7.8 / 5.4 | 80.2 / 11.7 / 8.1 | 60.8 / 28.6 / 10.6 |
| 2.6-3.5x | 88.8 / 6.2 / 5.0 | 82.9 / 9.4 / 7.7 | 69.5 / 20.9 / 9.7 |
| bigger | 90.0 / 4.8 / 5.1 | 85.7 / 7.6 / 6.7 | 76.6 / 15.1 / 8.4 |

- **Openers give up to 3-bets**: against an ordinary 3-bet they fold 61% at 30 bb+, 70% at 15-30 bb, 67% at 8-15 bb. Against a 3-bet shove they fold 76% at 15-30 bb, 68% at 8-15 bb, 66% at 30 bb+, and only 42% under 8 bb.
- **Re-shove fold equity depends on its size relative to the open**: 34% folds at 2.5x the open or less, 51% at 2.5-4x, 66% at 4-6x, 74% at 6-10x, 75% above.
- **Limpers are weak**: they fold 47-58% to an isolation raise and 63-81% to an isolation shove. The big blind raises limps only 27-35%.
- **Steals**: when folded to the small blind the field raises 45-55% and folds 34-40%. The big blind folds to a small-blind raise 58.5% at 2.1-2.5x, 68.2% at 2.6-3.5x and 79.3% at larger sizes.
- **Hand types**: 69-70% of hands are single-raised pots, 5% are limped flops, and a preflop all-in happens in 12% of hands at 7-8 handed, 24% at 5-6, 38% at 3-4 and 39% heads-up.

### 3.4 All-in population (the push/fold inputs)
Probability that everyone folds to a first-in jam, by the jammer's stack and the number of players still to act:

| Jam size | 1 behind | 2 behind | 3 behind | 4 behind | 5+ behind |
|---|---:|---:|---:|---:|---:|
| 6 bb or less | .594 | .461 | .431 | .389 | .306 |
| 6-10 bb | .769 | .693 | .662 | .611 | .548 |
| 10-15 bb | .803 | .748 | .721 | .676 | .607 |
| 15-25 bb | .798 | .753 | .726 | .682 | .605 |
| 25 bb+ | .804 | .746 | .734 | .714 | .648 |

- Per-player call rate against a first-in jam of 6-25 bb: about 8% for a non-blind seat and 14-20% for the blinds. For jams of 6 bb or less: 15% and 32-37%.
- The population's average result from a first-in jam is positive in every cell up to 25 bb: +0.50 to +0.95 bb and +0.26 to +1.01 points per jam. It turns negative only for 25 bb+ jams with five or more players behind (-1.08 bb).
- When a jam is called the jammer loses only 0.1-1.4 bb on average at 15 bb or less, because two boards split so often: a small-blind jam called by the big blind ends with the jammer ahead in chips only 20-25% of the time, but behind far less often than in hold'em.
- Population jam frequencies are far below what this fold equity justifies: at 6-10 bb they shove about 48-52% / 33% / 23% / 19% / 16% with 1 / 2 / 3 / 4 / 5+ behind; at 10-15 bb about 27-32% / 17% / 11% / 8% / 6% (the 1-behind figure depends on own versus effective stack).
- Callers of jams are pair-heavy: at 6-15 bb, 44-49% of shown calling hands contain a pair and 33-38% contain TT+. Jammers who get called show a pair 24-28% of the time and "junk" 33-43%.
- 59% of all busts start the hand with 10 bb or less, and 22% start with 2 bb or less, most of them blinded out without acting. Seats that reach 5 bb lose 0.4-0.6 points from that moment; seats that jam first-in at 8-12 bb gain 0.75-1.4.

### 3.5 Postflop population
- Hands that see a flop are heads-up (2.15 players on average) and go to showdown: 68-74% of flops and 92% of rivers.
- The preflop aggressor continuation-bets 61% heads-up, 32-35% three-way, 22-24% four-way. Median bet is 0.60 pot on every street; size carries little information unless it is an all-in.
- Fold / call / raise against a heads-up bet, with the fold rate a pure bluff needs to break even:

| Bet size (of pot) | Flop fold % | Turn fold % | River fold % | Break-even fold % |
|---|---:|---:|---:|---:|
| under 0.35 | 21.8 | 13.6 | 15.4 | 24.8 |
| 0.35-0.6 | 33.9 | 24.7 | 26.4 | 33.3 |
| 0.6-0.9 | 43.3 | 30.7 | 34.7 | 39.8 |
| 0.9-1.3 | 53.4 | 41.7 | 45.5 | 50.0 |
| over 1.3 | 61.6 | 54.1 | 56.2 | 60.0 |

  Opponents only (our own calls excluded); all-in bets are handled separately. An independent recomputation gives turn 11 / 24 / 30 / 40 / 54 and river 11 / 25 / 33 / 42 / 56.
  On these fold rates a zero-equity bluff is roughly break-even on the heads-up flop at any size from 0.35 pot up (+0.00 to +0.05 pot; the margins are 0.5-3.5 points, about the size of the definition noise) and negative on the turn and river at every size (-0.13 to -0.25 pot).
- Multiway, the first bet takes the pot down 12-39% of the time against a break-even of 25-50%: never bluff into two or more players.
- After betting, the field folds to a raise only 21% on the flop, 16% on the turn and 12% on the river. Bluff-raising burns chips.
- Raises are rare and strong: 6-7% of responses to a bet heads-up, 3-4% multiway, check-raises 1%. Half of river raises are all-in.
- River callers continue 76% against less than a third of the pot, 66% against 0.35-0.6, 59% against 0.6-0.9, 48% against 0.9-1.3, and 80% against an all-in.
- Postflop all-ins are 5% of flop bets, 12% of turn bets and 22% of river bets. They come from 13-15 bb stacks, are sized around half the pot, and are value.

### 3.6 What wins at showdown
- **Winning hand per board, heads-up**: nothing 1.6%, weak pair 15.5%, top pair or overpair 11.9%, **two pair 33.8%**, trips 11.7%, straight 8.4%, flush 6.9%, full house or better 10.2%. Trips or better wins a board 37% of the time heads-up and 46% four-way.
- A shown hand holds a straight or better on a given board 25.5% of the time heads-up; 44.6% of heads-up showdowns include a straight or better on at least one board. 42% of boards are paired.
- **The second board decides profit** (heads-up, pot share / net bb; S = two pair or better, T = top pair or overpair, w = weak pair, n = nothing):

| Profile (better board + worse board) | Pot share | Net bb | Scoop % |
|---|---:|---:|---:|
| S + T | 0.579 | +6.31 | 41.6 |
| T + T | 0.569 | +5.39 | 42.0 |
| S + S | 0.552 | +5.01 | 37.9 |
| S + w (32% of showdown hands) | 0.411 | -1.84 | 16.2 |
| S + n | 0.369 | -2.10 | 5.7 |
| T + w | 0.410 | -3.11 | |
| w + w | 0.268 | -4.90 | |
| n + n | 0.126 | -4.74 | |

- Even a monster on one board only breaks even when the other board is weak: trips with a weak pair on the other board earns +0.1 bb, a flush with a weak pair +0.3, a full house with a weak pair +1.4. Add top pair on the other board and the same hands earn +10.0, +9.3 and +13.4 bb.
- Heads-up showdowns are scooped 46.4% of the time, three-way 24.6%, four-way 18.5%.
- The hand-class figures in this section come from a 153,328-showdown sample of the 1,074,181 heads-up showdowns in rounds 1-4; they were not re-verified on the full set.
- River bettors at showdown are value-heavy: 72% of bets of two-thirds pot or more are trips or better on one board, and only 1.4-3.5% of shown bettors hold a weak pair or worse.
- River callers' return on the chips they call: +1.88 against less than a third of the pot, +0.46 against one to two thirds, 0.00 against two thirds to pot, -0.30 against overbets. Against two-thirds pot or more: weak pair -0.73, top pair -0.28, two pair -0.23, trips -0.02, straight +0.18, flush +0.25, full house +0.31.

### 3.7 What the best teams do
| Trait | Top 12 | Median 12 | Bottom 12 | Us (pooled) |
|---|---:|---:|---:|---:|
| Points per table | 19.70 | about 13.4 | 3.67 | 11.79 |
| 1st / 2nd / 3rd % | 25.1 / 14.5 / 13.9 | 13.0 / 13.7 / 12.8 | 1.4 / 4.1 / 8.6 | 12.1 / 11.2 / 11.8 |
| Bust by hand 40 % | 8.3 | 15.7 | 24.4 | 24.9 |
| VPIP / PFR % | 30.4 / 25.3 | 27.3 / 21.7 | 30.3 / 6.7 | 27.7 / 20.2 |
| Open-limp % | 0.5 | 1.2 | 23.6 | 1.4 |
| First-in raise %, 7-8 / 4-6 / 3 or fewer players | 27 / 40 / 70 | 25 / 36 / 60 | 9 / 11 / 17 | 23 / 31 / 54 |
| Median open (bb) | 2.28 | 2.57 | 2.63 | 2.50 |
| 3-bet % facing one raise | 10.4 | 7.2 | 2.0 | 8.0 |
| Jam % under 8 bb / 8-15 / 15-25 | 32.7 / 18.8 / 6.2 | 20.9 / 12.8 / 1.9 | 4.0 / 1.3 / 0.1 | 29.2 / 16.6 / 3.9 |
| Call a preflop jam %, under 8 bb / 8-15 / 15-25 / 25+ | 38 / 17 / 15 / 16 | 24 / 18 / 19 / 21 | | 33 / 32 / 34 / 43 (r3-r4) |
| Facing a raise (4+ alive, 15 bb+): fold / call / raise % | 80 / 9 / 10 | 83 / 10 / 7 | 65 / 34 / 2 | 64 / 24 / 12 (r3-r4) |
| Fold to a bet, flop / turn / river % | 46 / 39 / 39 | 43 / 33 / 35 | | 38 / 15 / 14 |
| Postflop bets and raises per call | 2.55 | 2.13 | 0.99 | 1.28 |
| Flop continuation bet % | 65.0 | 58.4 | 40.7 | 45.2 |
| Showdown % of hands | 10.1 | 10.3 | 16.6 | 12.1 |
| Heads-up facing an open: fold / call / raise % | 45 / 19 / 37 | 59 / 25 / 16 | | 63 / 23 / 14 (r3-r4) |

By players alive (VPIP / PFR and tournament points gained per 100 hands): 7-8 players top-12 22/18 and +5.1 against our -1.0; 4-6 players 31/26 and +7.2 against -0.6; three players 47/39 and +7.9 against -2.2; heads-up 54/43 and +9.2 against +0.6.
In the first two blind levels the top-12 make +28.9 bb per 100 hands while going to showdown in only 6.6-6.8% of hands and winning +4.7 bb per showdown.

Traits most correlated with points across teams (Spearman, all teams / top half): jam rate at 8-15 bb 0.78 / 0.40, jam rate under 8 bb 0.77 / 0.50, first-in raise rate with three or fewer players 0.74 / 0.43, PFR 0.65 / 0.45, open-limp -0.65 / -0.33, bust by hand 40 -0.40 / -0.38. Overall VPIP is only 0.18 / 0.44.

## 4. Hand valuation

### 4.1 Preflop: three-card hands
What the hand can become matters less than in hold'em and what it already is matters more, because every opponent also has three cards and two boards to hit.

Our results per played hand, deep (25 bb+), by class:
| Class | Net bb per played hand | Verdict |
|---|---:|---|
| Pair TT+ (any third card) | +4.15 (showdown win 75.8%) | Always raise. A broadway third card is best (+4.9), an ace kicker worst (+3.3). |
| Ace + two more broadway, suited / offsuit | +1.07 / +0.83 | Always raise. |
| Ace + one broadway, suited / offsuit | +0.20 / -0.13 | Suited: play. Offsuit: late position only. |
| Three non-ace broadway, suited / offsuit | -0.68 / -0.14 | Fold deep. |
| Two non-ace broadway, suited / offsuit | -0.77 / -0.89 | Fold deep. |
| Suited ace + two low cards | -0.71 | Fold deep. |
| Pair 66-99 | -2.62 / -2.40 (r3 / r4) | Fold deep; the biggest single losing class. |
| Pair 22-55 | -0.76 / -0.66 | Fold deep. |
| Trips | -1.72 / -2.92 | Treat as the pair with a dead out: TTT+ only. |

- By suit count, deep: rainbow -0.28 bb per played hand, two-suited -0.35, three-suited -0.65. By connectedness: gapped -0.32, two connected -0.34, run of three -0.47. **Suited and connected bonuses do not belong in a deep preflop score.** Three cards of one suit is a liability: only two are kept and one out is dead.
- A simple score (best two-card Chen value plus a quarter of the other two pairings) separates profit cleanly. Deep: 8-9 loses 1.08 bb per played hand, 10-11 loses 0.94, 12-13 loses 0.38, 14-15 wins 0.75, 16-17 wins 2.92, 18-19 wins 4.83, 22+ wins about 12.5. Short (under 25 bb): 8-9 +0.04, 10-11 +0.38, 12-13 +0.92, 14-15 +1.37.
- Folding costs about 0.2 bb per hand, so any class worse than -0.3 bb when played is a clear fold.
- These results come from our bot, whose postflop play leaked. The profitable set is a floor: the top-12 teams play 22% of hands at 7-8 handed and profit.

### 4.2 Preflop: all-in equity (`bot/preflop_eq.bin`)
Pot share at showdown when all the money goes in preflop, from `tools/build_preflop.py` (13,000 Monte Carlo deals per suit-isomorphism class; both players see both turns, keep their best two cards, then the rivers fall).

| Hand | Percentile | vs random | vs top 50% | vs top 30% | vs top 20% | vs top 12% | vs top 6% |
|---|---:|---:|---:|---:|---:|---:|---:|
| A♠ A♥ K♠ | 0.99 | .776 | .784 | .788 | .788 | .776 | .761 |
| A♠ A♥ A♦ | 0.98 | .765 | .776 | .780 | .780 | .784 | .788 |
| A♠ K♠ Q♠ | 0.91 | .620 | .612 | .588 | .565 | .506 | .435 |
| A♥ K♦ Q♣ | 0.91 | .612 | .608 | .592 | .565 | .518 | .475 |
| 9♠ 9♦ 2♣ | 0.91 | .616 | .537 | .482 | .435 | .341 | .224 |
| K♥ J♣ 6♣ | 0.76 | .537 | .463 | .420 | .388 | .361 | .290 |
| A♣ 9♥ 5♦ | 0.69 | .525 | .471 | .420 | .388 | .345 | .318 |
| 7♥ 6♥ 5♥ | 0.19 | .424 | .380 | .357 | .345 | .322 | .314 |
| 7♣ 4♦ 2♥ | 0.02 | .357 | .325 | .298 | .278 | .247 | .212 |

Three lessons from the table:
- **Equities are compressed against a random hand** (the worst hand has 36%, a strong ace-high hand 62%), so fold equity, not card strength, decides a shove.
- **Equities spread out against tight ranges.** A middle pair has 62% against a random hand and 22% against a top-6% range, because it is dominated by bigger pairs on both boards. Big cards hold up far better (A-K-Q keeps 44-48%). This is why calling shoves with middle pairs and weak aces loses and why shoving them is still fine.
- Three aces are not better than two aces with a king: the third ace is a dead out.

The file holds seven byte columns of 22,100 entries (`value / 255`): percentile, then pot share against a random hand and against top 50 / 30 / 20 / 12 / 6% ranges. Index of a hand = `C(c2,3) + C(c1,2) + c0` for sorted card ids `c0 < c1 < c2`, id = `rank * 4 + suit` with 2♣ = 0 and A♠ = 51. S004 does not read it yet (section 10).

### 4.3 Postflop: score each board, then take the weaker one seriously
- Per board, rank the hand on the scale nothing / weak pair / top pair or overpair / two pair / trips / straight / flush / full house+. The median winner of a board is two pair; top pair wins a board outright only about 12% of the time.
- Before the discard, evaluate each of the three two-card holdings on both boards and judge the hand by the best single holding. The same two cards must play both boards after the turn.
- Summarise a hand as `hi` (better board) and `lo` (worse board). `lo` at top pair or better is the line between a hand that earns +5 to +13 bb at showdown and one that earns about zero.
- Discount two pair and trips when the board is paired or has three to a straight or flush, and discount everything multiway.

## 5. Preflop strategy

### 5.1 First in
| Stage | Target first-in raise | Notes |
|---|---|---|
| 7-8 alive, 25 bb+ | early 10-12%, hijack 15%, cutoff 22%, button 40%, small blind 70-100% | Top-12 average 27% overall. Play the classes of 4.1; widen only in the steal seats. |
| 5-6 alive, 25 bb+ | about 30-40% overall | Each orbit now costs 4-8% of a starting stack. |
| 3-4 alive | about 60-70% of non-shove spots | Top-12 raise first-in 70% with three or fewer players. |
| Heads-up | 76% of buttons (44% as shoves at 10-12 bb) | Fold the bottom 20%; do not limp. |

- **Size**: 2.2 bb. Smaller opens are cheaper steals and lose less to 3-bets; 2x lowers the big blind's fold rate to 56%. From the small blind against the big blind use 3x: it needs 62.5% folds and gets 68%; 2.5x needs 57% and gets 58.5%.
- **Never open-limp.** Against limpers, raise a wide range (the limper folds about half the time and limp-reraises 4-6%); at 8-20 bb shove over a limp (the limper folds about 80%).
- **25 bb+ with four or more behind**: never open-shove; the population loses 1.08 bb per attempt there.

### 5.2 Facing an open
- **3-bet or fold.** Top-12 facing a raise with 15 bb+: fold 80%, call 9%, raise 10%.
- **Re-jam at 8-30 bb effective** with a wide value-and-blocker range (any pair TT+, ace-broadway, the best two-broadway hands): the opener folds 68-76% and each player behind adds about 8-10% call risk. The shove should be at least four times the open (66%+ folds); a shove of 2.5x the open or less gets only 34% folds and is a value play.
- An open from a stack of 8 bb or less is committed (it folds only 42% to a re-jam): re-jam for value only.
- **Deep 3-bets** go to about 3x the open; the opener folds 61% at 30 bb+.
- **Big blind**: the field's big blind folds 61% to 2.5x. Our flat-calls there lost 2 bb per hand at 5+ handed, so fold or 3-bet until postflop play is good enough to defend by calling. At 3-4 handed calling lost 0.4-0.7 bb per hand (better than the 1 bb a fold costs), and heads-up 0.25-0.56 bb, so defending by calling is correct there.
- **Heads-up facing an open**: fold 45%, call 19%, raise 37% (mostly shoves at 10-12 bb effective).

### 5.3 Facing a 3-bet or a shove after opening
- Open only hands that have a plan. At 10-15 bb shove instead of min-opening: opening then folding cost 1.5 points per table.
- Against a re-shove of four times the open or less, call with nearly everything opened (the price is 32% or better). Against larger re-shoves continue with the calling range of 5.5.

### 5.4 Shove-or-fold (15 bb or less)
Recommended first-in shove fraction of all hands. The first number is the chip-EV maximum given the measured fold equity and 32-52% equity when called; the second is a conservative value to ship.

| Stack | 1 behind | 2 behind | 3 behind | 4 behind | 5+ behind |
|---|---|---|---|---|---|
| 6 bb or less | 100 → 100 | 100 → 85 | 100 → 70 | 100 → 60 | 88 → 50 |
| 6-10 bb | 100 → 95 | 100 → 75 | 100 → 60 | 98 → 50 | 83 → 40 |
| 10-15 bb | 100 → 85 | 100 → 60 | 100 → 45 | 86 → 35 | 70 → 28 |
| 15-25 bb | 95 → 60 | 77 → 35 | 70 → raise | 60 → raise | 49 → raise |

- Break-even equity when called is below 38% in almost every cell at 15 bb or less, and the worst hand has 36% against a random hand, so nearly any hand is a profitable shove from the small blind and button.
- The prime window is 8-12 bb. Shove before falling under 6 bb: below that only 31-59% of jams get through.
- When called at 6-15 bb the caller holds a pair about half the time (TT+ a third of the time). At the margin prefer hands with an ace or two live high cards over low connected hands.
- Tighten with five or more behind and on the bubble as a middle stack (5.6); widen as the chip leader at 4-5 alive.

### 5.5 Calling all-ins
Our results when calling, by amount to call and hand class (net bb per call):

| To call | Pair TT+ | Pair 22-99 | Ace-high | Other |
|---|---:|---:|---:|---:|
| 6 bb or less | +1.82 | -0.12 | +0.19 | -0.35 |
| 6-15 bb | +3.37 | -1.12 | -0.22 | -1.64 |
| 15-30 bb | +2.92 | -4.97 | -2.00 | -3.23 |
| 30 bb+ | -1.15 | -18.98 | -14.31 | -16.51 |

- **More than 6 bb to call: pair TT+ only**, plus the best ace-with-two-broadway hands at 6-15 bb against small-blind and button jams.
- **30 bb+** (usually a 3-bet or 4-bet shove): QQ+ and AA-type hands only.
- **6 bb or less**: call wider, about the top 40-45% against a small-blind jam; the price needs only about 36% equity.
- Use the jammer's position and stack as the range estimate: late-position jams are the top 15-45% of hands, early-position jams the top 6-20%. The calling range must be tighter than the shoving range, and 4.2 shows how fast middle pairs and weak aces lose value against tight ranges.
- Target call rates: about 38% under 8 bb, 15-17% at 8 bb and above (top-12 figures); heads-up about 22-26% against 6-15 bb jams.

### 5.6 ICM adjustments
- Add to the equity needed for a call-off: +3 to +5 points at 6-8 alive, +7 at five, +10 at four, +4.5 at three, nothing heads-up (table in 3.2).
- On the bubble the field calls 6-10 bb jams only 16% of the time and jams only 29% of hands first-in. Shove wider than at any other stage when first in; call tighter.
- A big stack risks cheap chips (about 4.8 points per 1,000) against short stacks' expensive chips (10-14 points per 1,000): as chip leader at 4-5 alive shove into middle stacks; as a middle stack avoid the chip leader.
- Because two boards chop so often, an all-in has lower variance than in hold'em and the ICM penalty for shoving is small. The penalty for calling remains.

## 6. Postflop strategy

### 6.1 When we can bet (checked to us or first to act)
| Spot | Action |
|---|---|
| Flop, heads-up, as the preflop raiser or after a check, any hand | Bet 0.66-1.0 pot. Target a continuation-bet rate of 60-65%. |
| Flop, three or more players | Bet for value only. A multiway bet is called by someone 75-80% of the time. |
| Turn or river without showdown value | Check and give up. Never barrel as a bluff. |
| Turn or river, `hi` trips+ with any pair on the other board, or two pair with top pair+ on the other | Bet about half to 0.6 pot. Callers at that size win only 38% of the pot. |
| Turn or river, `hi` straight+ with top pair+ on the other board, or two pair+ on both with trips+ on one | Bet 0.9-1.1 pot or shove; 54% still call a pot-sized bet and 80% call an all-in. |
| One pair on one board | A bluff-catcher heads-up and near worthless multiway: check it down, do not bet it. |
| One-board monster with a weak other board | Bet sizes that worse hands call; do not build a stack-sized pot. |

- A check from this field carries almost no trap risk (check-raise 1%), so thin value bets and flop stabs after a check are safe.
- Check-raising for value is unexploited because nobody does it.

### 6.2 Facing a bet
| Spot | Action |
|---|---|
| Flop, heads-up, bet of 0.35-0.9 pot | The bettor's range is wide (61% of hands). Continue with at least 60% of hands: any pair with a second-board draw, any top pair, strong draws. |
| Flop, multiway bet | Strong range (22-35% frequency). Fold marginal hands. |
| Turn bet | Value-weighted. Fold weak one-board hands; target a fold rate of 35-40%. |
| River, under one third pot | Call top pair or better; a weak pair is defensible on price. |
| River, one to two thirds pot | Call top pair or better on the better board; fold weak pair. |
| River, two thirds pot or more | Fold two pair and worse. Trips is break-even: call only with top pair+ on the other board. Call straight or better. |
| River, small all-in needing 21-25% equity | Call with two pair or better, or decent value on both boards. |
| Any raise or check-raise | Near the nuts. Continue only with a straight or better plus a real second board, or at a price under 25%. |

### 6.3 Raising
- Raise for value only: a straight or better on one board with top pair or better on the other, or a hand that is strong on both. 80-90% of bettors continue and 17-20% re-raise; fold to the re-raise without the nuts on a board.
- Non-nut two pair is a calling hand, never a raising hand.

### 6.4 Stack-off rules by stage
- Hands 1-40 (7-8 alive, 50-100 bb): commit a stack only with strong value on **both** boards. This is where the top-12 make +28.9 bb per 100 hands and where we lost our points.
- Hands 41-80: the same test, relaxed when the stack-to-pot ratio is under about 1.5.
- Short stacks: the pot odds decide; `lo` still breaks ties.

## 7. The discard
- Rule: keep the two cards whose made hands are strongest in total across the two turn boards, counting draws for the one card to come. Ties go to the holding whose weaker board is stronger.
- Boards won per showdown (out of 2), from 20,000 showdowns with rivers enumerated: our actual discards 0.926, the simple turn-strength-sum rule 0.921, best-single-board 0.912, best-worst-board 0.896, discard-lowest (the automatic fallback) 0.833, perfect information 0.969.
- The fallback costs about 10% of boards, so the discard must never fail or time out. The remaining gap to perfect information (0.043 boards) needs knowledge of opponents' cards and is not worth more engineering.
- We keep a pair 90% of the time when we hold one. Breaking a pair is right about one time in ten (a made straight or flush with the other two cards).
- Balanced strength beats concentration: a holding that is decent on both boards beats one that is excellent on one and dead on the other.

## 8. Opponents, side prizes and engineering

### 8.1 Adapting to seats
- Seats are anonymous per table, but each bot is deterministic. Per-seat counters in `memory` (opens, shoves, fold to 3-bet, call-versus-jam) converge in 20-40 hands; S004 keeps the S003 counters and priors.
- Archetypes and the exploit: **limpers** (bottom-12, limp 24%): isolate wide, value bet relentlessly, never bluff. **Nits** (VPIP under 10%): steal their blinds every orbit, fold to their raises. **Maniacs** (VPIP 45%+, bust by hand 40 half the time): tighten up and let them bust; call their shoves by the 5.5 chart with the range estimate widened. **Top-12 style** (raise-or-fold, 2.0-2.3 bb opens, fold to pressure): 3-bet their late opens, do not pay off their turn and river bets.
- The twelve strongest teams over these rounds: Pluto 21.92, Team bp 20.47, Claude Mythos 5.5 20.46, LLinusLLoveBot 20.08, Cold Decks 20.02, Ferdabot II 19.92, Parity 19.63, MY STREET 19.52, Team 114 18.94, SIGSEGV 18.62, 72o Exploiter 18.43, TnT 18.41.

### 8.2 Side prizes
- **Rivers Seen**: three of four flops reach the river anyway. Do not pay to see rivers.
- **Scoops**: heads-up showdowns scoop 46%, three-way 24.5%. Our tight range scooped 27% of its showdowns against 17-19% for the loose one, so the points-optimal style is also the scoop-efficient one. The discard can add at most about 3 points of scoop rate.
- Whether either prize has value is still open (DIRECTIVES Q2). Until it does, never trade tournament points for them.

### 8.3 Engineering facts
- No version had a single failed decision in 3.33 million actions, so every point difference between rounds is strategic.
- S004 latency on this Mac over 4,845 decisions: p50 34 µs, p99 178 µs; the discard is the hot path at p99 309 µs and max 389 µs. One preflop decision took 7 ms, believed to be scheduler jitter and not reproduced in the previous run (max 177 µs).
- The upload test match has no time bank. Keep the discard under about 300 µs on tournament hardware.

## 9. How S004 implements this (`bot/agent.py`)

| Rule | Where | Status |
|---|---|---|
| Tight first-in ranges deep and 5+ handed | `decide_preflop`: `frac *= 0.6` (7-8 alive) or `0.75` (5-6) when `eff_bb >= 25` and three or more players are behind | Done. Steal seats keep the S003 ranges. |
| Open 2.2 bb, small blind 3x | `decide_preflop`: `size` | Done. |
| Never limp | `decide_preflop`: the small-blind completion is removed | Done. |
| No cold-calls | `decide_preflop`: `can_flat` is true only against a shove, heads-up, or in the big blind with 4 or fewer alive | Done. |
| Shove or fold at 15 bb or less | `JAM_LATE = JAM_EARLY = 15` | Done with the S003 percentile formula, not the 5.4 chart. |
| Jam-call caps | `decide_preflop`: `cap` by `risk_bb` (40% / 16% / 7%; heads-up 50% / 26% / 10%) | Done as a percentile cap on the Chen-style score, not by hand class. |
| Heads-up 3-bet and defend more | `decide_preflop`: `defend >= 0.55`, `reraise >= 0.30` when `bucket` is heads-up | Done. |
| Hand strength per board with `hi` and `lo` | `postflop_strength` returns `(average, hi, lo)` | Done on the S002 category heuristic (`_made`). |
| Flop stab heads-up at 0.7 pot | `decide_postflop` with `street_context` (aggressor or checked-to), capped at 15% of the stack | Done. |
| No turn or river bluffs; value sizing 0.6 / 0.9 pot | `decide_postflop`: `monster`, `strong2` | Done. |
| Fold to pressure | `decide_postflop`: turn margin +0.10, river thresholds by bet size, raises and early stack-offs need a two-board hand | Done. |
| Discard | `choose_discard`, every other river card | Done (speed only). |
| Per-seat adaptation | `update_stats`, `rate` (unchanged from S003) | Preflop only. |

Local result: 250 eight-seat tables on one seed against three S001, two S002 and two S003: S004 14.52 points, S003 9.08, S001 13.96 in the same seat, 0 failed decisions. S004 finished first 22.8% of the time and still finished 7th-8th 23% of the time.

## 10. Not built yet (in order of expected value)
1. **Class-based deep ranges.** Replace the Chen-style percentile with the 4.1 ranking: remove suited and connected bonuses deep, fold 22-99 and non-ace broadway hands deep. `bot/preflop_eq.bin` gives the all-in ranking; the deep ranking needs a separate score.
2. **Chart-driven push/fold with ICM.** Use the 3.4 fold-equity table, `bot/preflop_eq.bin` for equity against the calling range (the caller's range is about the top 8-20% of hands), and the 3.2 bubble factors. The same calculation decides calls of all-ins and re-shoves over opens.
3. **Re-shove over opens at 8-30 bb** as an explicit play sized at four times the open or more.
4. **Measured postflop strength.** Replace `_made` with the share of opponent holdings beaten on each board (sampled, about 100 evaluations), then shrink that share according to the opponent's line. The category heuristic misreads paired and connected boards.
5. **Flop continuation-bet rate of 60-65%** and a wider heads-up defence against flop bets.
6. **Per-seat postflop counters** (bets, folds to bets) in `memory`, to bluff only seats that fold and value bet seats that call.
7. **Big-blind defence** by calling, once 4 makes calling profitable.
8. **Field-clone opponents** for local simulation, fitted from sections 3.3-3.5, so that local results predict round results.
9. **Blind-out guard**: shove any hand before the stack falls under 5 bb.

## 11. Reproducing the numbers
Section 3.4 fold-equity table:
```sql
with j as (select rid, tid, hand, aidx, eff_bb, behind from actions
           where street=0 and first_in=1 and allin=1 and kind='r' and filler=0),
     c as (select j.*, exists(select 1 from actions a where a.rid=j.rid and a.tid=j.tid and a.hand=j.hand
                              and a.street=0 and a.aidx>j.aidx and a.kind in ('c','r')) as called from j)
select case when eff_bb<=6 then '<=6' when eff_bb<=10 then '6-10' when eff_bb<=15 then '10-15'
            when eff_bb<=25 then '15-25' else '25+' end as jam, least(behind,5) as behind,
       count(*) as n, round(avg((not called)::int),3) as p_all_fold
from c group by 1,2 order by 1,2;
```
Our points by players alive (section 2.1):
```sql
select rid, case when n_alive>=7 then '8-7' when n_alive>=5 then '6-5' when n_alive>=3 then '4-3' else 'HU' end as alive,
       round(sum(eq_after-eq_before)/count(distinct tid),2) as pts_per_table
from seathands where is_us=1 and filler=0 group by 1,2 order by 1,2;
```
Fold to a heads-up bet by street and size (section 3.5):
```sql
select street, case when to_call*1.0/(pot-to_call)<0.35 then 'a <0.35' when to_call*1.0/(pot-to_call)<0.6 then 'b 0.35-0.6'
                    when to_call*1.0/(pot-to_call)<0.9 then 'c 0.6-0.9' when to_call*1.0/(pot-to_call)<1.3 then 'd 0.9-1.3'
                    else 'e >1.3' end as size,
       count(*) as n, round(100*avg((kind='f')::int),1) as fold_pct
from actions where street>0 and to_call>0 and nraise=1 and n_in=2 and is_us=0 and filler=0 and pot>to_call
group by 1,2 order by 1,2;
```

## 12. Round 6: S004 in the real field, and the S005 tuning

Round 6 (`d44e4147-da50-4cac-8d93-120920759d3e`, first 10,000 tables of the download, 1,498,149 hands) is the first round S004 played. Round 5
(`b808eec7-42a9-4d04-bb4a-54be58de6102`, 5,000 tables) was played by S001 again. Both are in `data/hh.duckdb` as `r5` and `r6`.

| Round | Bot | Points per table | 1st / 2nd / 3rd % | 7th + 8th % | Median bust hand | Rank |
|---|---|---:|---|---:|---:|---|
| r5 | S001 | 12.75 ± 0.22 | 6.1 / 17.6 / 22.1 | 8.5 | 119 | |
| r6 | S004 | **14.31 ± 0.20** | 17.9 / 11.0 / 10.4 | 24.8 | 90 | 35 of 111 (best 19.63, top decile 16.69, median 12.78) |

S001 fell from 14.4 (r1/r2) to 12.75 (r5), so the field has become tougher; S004 is +1.56 over S001 one round later and +3.0 over S003 (r4). 0 failed decisions.

### 12.1 Where S004's points come from (points per table, round 6)
| Preflop line | Hands | bb per hand | Points per table | Showdown % |
|---|---:|---:|---:|---:|
| Open (not re-raised) | 84,352 | +1.42 | +3.33 | 19 |
| First-in shove | 80,999 | +0.53 | +2.46 | 31 |
| Re-shove over an open | 20,755 | +2.26 | +2.42 | 37 |
| 3-bet (not all-in at first) | 33,959 | +1.30 | +0.72 | 19 |
| Call a shove | 13,578 | +0.79 | +0.61 | 95 |
| Raise over limpers | 9,673 | +0.77 | +0.23 | 26 |
| Flat-call a raise (big blind 3-4 handed, heads-up) | 5,487 | -0.46 | -0.23 | 46 |
| **Open, then fold to a re-raise** | 18,742 | -3.21 | **-2.24** | 0 |
| Fold | 708,815 | -0.26 | -6.11 | 0 |

By stage: 8-7 alive +0.40, 6-5 alive +0.80, 4-3 alive +0.41, heads-up +0.21 (S003 in r4: -1.17 / -0.23 / +0.03 / +0.18).

### 12.2 Us against the fifteen best teams of round 6
| Measure | Top 15 | Us (S004) | Rest of field |
|---|---|---|---|
| First-in raise %, 15 bb+, with 1 / 2 / 3 / 4 / 5 / 6 behind | 71 / 47 / 30 / 20 / 16 / 12 | 74 / 51 / 31 / 23 / 17 / 11 | 57 / 46 / 33 / 24 / 20 / 16 |
| First-in shove %, 6-15 bb, with 1 / 2 / 3 / 4 / 5+ behind | 54 / 30 / 17 / 13 / 10 | 91 / 79 / 60 / 46 / 33 | 41 / 27 / 19 / 13 / 10 |
| Facing one open at 25 bb or less (not big blind): fold / call / raise % | 74 / 3 / 23 | 83 / 2 / 15 | 82 / 9 / 9 |
| Facing one open above 25 bb: fold / call / raise % | 88 / 2 / 10 | 87 / 0 / 13 | 86 / 8 / 6 |
| Call a first-in shove %, to call under 6 / 6-12 / 12-25 / 25+ bb | 42 / 16 / 14 / 15 | 27 / 17 / 14 / 13 | 27 / 13 / 13 / 15 |
| Opener calls a re-raise all-in % (25 bb or less) | 28 | 19 | 30 |
| Big blind facing one open, 5+ alive: fold / call / raise % | 57 / 18 / 25 | 83 / 0 / 17 | 67 / 23 / 9 |
| Bet when checked to, heads-up: flop / turn / river % | 60 / 51 / 42 | 76 / 23 / 25 | 48 / 43 / 41 |
| Fold to a bet: flop / turn / river % | 45 / 38 / 42 | 38 / 28 / 50 | 39 / 30 / 31 |
| Raise when facing a postflop bet % | 7.3 | 5.2 | 6.2 |
| Points gained per 100 hands at 8-7 / 6-5 / 4-3 alive / heads-up | 2.95 / 5.86 / 6.59 / 7.26 | 0.73 / 3.08 / 2.71 / 3.94 | -0.61 / -1.54 / -1.74 / -2.25 |

We already open like the top 15 and shove two to three times as often (each of our shoves still averaged +0.4 to +0.7 bb). The gaps are re-raising opens,
defending the big blind, calling re-shoves after opening, calling very short shoves, and betting the turn and river when checked to.

### 12.3a What the round-6 numbers changed in S005
| Finding (round 6) | Number | Change in S005 |
|---|---|---|
| Re-shoves over an open earn the most per hand and we make too few | +1.6 to +2.3 bb each at 6-25 bb; we re-raise 15%, the top 15 23% | Re-shove range x1.4 at 25 bb or less. |
| We fold 81% of the time when our open is re-shoved, and the calls we make win | Opens at 15-25 bb are re-raised 25-28%; our calls earn +2.5 to +3.3 bb; the top 15 call 28% | Call a re-shove by price: top 35 / 24 / 16 / 10% of hands when the price is under 34 / 38 / 42% / above. |
| Calls of very short shoves are too tight | We call 27% under 6 bb for +0.58 bb each; the top 15 call 42% | Call at least the top 38% under 6 bb. |
| Calls of 8-15 bb shoves are profitable | +1.16 bb per call at 6-10 bb, +1.79 at 10-15 bb, at the top-15's own frequency | Caps raised slightly: 20% at 8-12 bb, 18% at 12-15 bb (was 16%). |
| Deep preflop stack-offs lose | 3-bet pots all-in at 40 bb+: -6.36 bb (1,139 hands). Open then all-in at 40 bb+: -8.33 bb. Call a shove at 40 bb+: -2.77 bb; at 25-40 bb: -0.47 | At 40 bb+ continue against a re-raise with the top 2.5% only; call caps 5% at 25-40 bb and 2.5% at 40 bb+. |
| Our big blind folds too much | We fold 83% at 5+ alive (top 15: 57%). Our 3-bets earn +1.6 to +2.2 bb. Calls cost 0.41 bb (ours, 3-4 alive) and 0.56 bb (top 20, 5+ alive) against 1 bb for a fold | Big blind 3-bets at least 20% (26% at 4 or fewer alive) and may call a single open of 2.7x or less at any table size when nobody else has called. |
| Deep opens from early and middle seats | +0.53 to +0.84 bb per open with 3-6 behind, at frequencies equal to the top 15 | Multipliers 0.6 / 0.75 nudged to 0.66 / 0.82 only. |
| First-in shoves | Profitable in every cell, and already far above the top 15 | No change. |
| Turn and river bets when checked to | We bet 23-25%, the top 15 42-51% | Thin value bet of half the pot heads-up after a check with a pair or better on both boards and top pair+ on one, or trips+ with a pair on the other. |
| River folds | We fold 50%, the top 15 42%; our calls of 0.33-0.66 pot net +0.78 bb | Margin for calling a 0.33-0.66 pot river bet lowered from +0.08 to +0.05. |

### 12.3 Postflop in round 6 (no change made yet)
- Flop bets work: heads-up as the preflop raiser we bet 82.5% for +2.78 bb per hand against -1.94 when we check; the bet wins without a showdown 51% of the time. Heads-up as the caller we bet 41% for +1.20 against -1.47.
- We fold to bets 38% on the flop, 28% on the turn and 50% on the river (top-12: 46 / 39 / 39). River folds cost 11 bb each on average (-1.11 points per table), but the population's calling results (section 3.6) say folding two pair and worse to two-thirds pot is right, so the cost is upstream: turn calls of 0.33-0.66 pot net -2.54 bb per hand and of two-thirds pot or more -4.84 bb.
- We bet only 23-24% when checked to on the turn and river (top-12: 36-38%). Thin value bets there are the next postflop gain.
- A measured hand-strength model (section 10 item 4) is being tested separately.

### 12.4 Rounds 7 and 8: S005 in the real field
Round 7 (`ca825b02-0e0e-4306-9d7b-ef0ff04e51d4`, first 10,000 tables) and round 8 (`242e19e4-657a-4a4f-9819-85b9850570fa`, 10,000 tables) were both played by S005
(big blind calls 12.6% and 3-bets 23.1% with 5+ alive, against 0% and 16.9% for S004).

| Round | Bot | Points per table | 1st / 2nd / 3rd % | 7th + 8th % | Median bust hand |
|---|---|---:|---|---:|---:|
| r6 | S004 | 14.31 ± 0.20 | 17.9 / 11.0 / 10.4 | 24.8 | 90 |
| r7 | S005 | **15.30 ± 0.20** | 18.8 / 12.6 / 10.6 | 19.9 | 92 |
| r8 | S005 | **15.30 ± 0.20** | 19.1 / 12.2 / 10.4 | 19.5 | 91 |

Real-field sequence so far: S003 11.31 → S004 14.31 → S005 15.30. Each step came from tuning the previous bot on its own per-line results, and the local paired test predicted the direction
both times (S005 over S004: +1.9 ± 0.6 on 1,200 tables with the old harness, +2.8 ± 0.6 and +1.4 ± 0.5 on 1,600 tables per mix with `bench/ab.py`; real field +1.0).
Round 5's bot was S001 with a heads-up patch (heads-up it opened 79% at 2.2 bb), not pure S001.

### 12.5 Field drift seen in round 5 (clean comparison: rounds 1-2 against round 5)
- The field opens more and limps less: first-in raise 20.9 → 24.5% at 7-8 alive, 27.1 → 32.2% at 5-6, 40.5 → 47.0% at 3-4, 57.8 → 69.8% heads-up; open-limps at 7-8 alive 6.9 → 2.8%.
- Fold equity of first-in shoves fell a little and the field shoves more itself: all-fold rate at 6-10 bb 82.1 → 76.7% (1 behind) and 75.0 → 71.1% (2 behind); at 10-15 bb 86.9 → 82.6% and 80.0 → 77.6%.
- The field folds more to postflop bets: heads-up fold to a 0.6-0.9 pot bet 41.6 → 46.1% on the flop, 29.1 → 34.9% on the turn, 33.2 → 37.1% on the river.
- The top of the leaderboard is stable (nine of the earlier top 12 are still in the top 12). Their heads-up play moved to about 59% VPIP / 48% PFR and an 80% flop continuation bet.
- Rounds 3-4 are distorted as a field reference because our own loose bots sat at every table (for example the all-fold rate at 10-15 bb with 5+ behind reads 54% there against 68% either side).

### 12.6 S006 and S007a (local evidence only so far)
- S006 (small blind attacks 88% when folded to; shove at least the top 70% at 6 bb or less): against S005 on 1,600 paired tables per mix, +0.34 ± 0.23 on the old mix and +0.17 ± 0.22 on the field-clone mix.
- S007a = S006 plus four fixes from the code review of S004: (1) **calls are priced on the chips we can actually put in** (the engine reports `to_call` even when it exceeds our stack; short stacks were folding at 5:1 and better: 124 folds in 211 such spots in a test, 27 of them at 5.7:1 or better), with price floors for small calls; (2) memory of the wrong shape is reset instead of raising every turn; (3) the import-time heap is frozen out of garbage collection; (4) the opener's statistics are never read from our own seat.

### 12.7 How to test a change now
`bench/ab.py` plays several hero bots on the same tables in-process (same seed, same seat, same opponents) and reports the paired difference per table.
It is 5-10 times faster than `poker-agent play`, machine load cannot cause timeouts, and 1,600 tables give a standard error of about 0.25 points.
`bench/setup_bots.sh` materialises the sparring bots (old versions from git and the four field clones in `bench/clones/`). The three standard mixes are
OLD `v1 v1 v3 v3 s4 s4 s4`, CLONE `tag tag tag med med station maniac`, and STRONG `s5b s5b tag tag tag med med`.
The clones are S004's engine with profile constants fitted to the field (`bench/clones/gen.py`): `tag` = top-12 profile, `med` = median, `station` = the limp/call profile, `maniac` = the 45%+ VPIP profile.

## 13. The S007 build and S011 (2026-11-12/13)

Seven upgrade candidates were built in parallel on S007a, each from real-round numbers (rounds 6-8) and each paired-tested on three opponent mixes with `bench/ab.py`.
Six were merged, three verifiers attacked the result, and their fixes produced S011. Full agent outputs: `data/s007_workflow_results.json` (gitignored).

### 13.1 The method that changed: judge all-in decisions in tournament points, not chips
Our `icm()` reproduces the organizers' `equity_before` to 0.0001 points, so the points gained by any all-in against folding can be computed exactly from a round download.
Doing that overturned a chip-based conclusion: first-in shoves with three or more players behind **won chips but lost points** in the weaker hands
(rounds 7-8: the 15,858 shoves the new ranking drops averaged +0.15 bb but -0.12 points; the 131,444 it keeps +0.53 bb and +0.31 points).
Use points (ICM equity after minus before, action minus fold in the same cell) for every push/fold question from now on.

### 13.2 Real-round verdicts on S005's changes (round 6 = S004 against rounds 7-8 = S005)
| S005 change | What happened in the field | Verdict |
|---|---|---|
| Preflop continues at 40 bb+ only with the top 2.5% | Those three lines went from -0.35 to +0.17 points per table: S005's largest gain, about +0.5 | Keep |
| Big blind 3-bets at least 20% (26% at 4 or fewer alive) | 17 → 23% and 18 → 29% (top 15: 41% and 51%); the big-blind-versus-open spot went -1.70 → -1.39 | Widen further |
| Call a re-shove after we open, by price | 19 → 42% (top 15: 31%); each call still +3.6 bb against folding | Keep, narrow the bottom tiers |
| Re-shove range x1.4 over one open at 25 bb or less | 15 → 22% (top 15: 27%); +2.42 → +2.65 points per table | Widen further |
| Big blind may call one small open | At 5+ alive above 25 bb: -1.37 bb per call against -1.00 for a fold | Revert at 5+ alive |
| Deep opens with 3+ behind slightly wider | The added hands lost 0.21 bb each | Revert to 0.60 / 0.75 |
| Shove-call caps 20% at 8-12 bb and 18% at 12-15 bb | Calls outside the top 10% lose to folding | Narrow: 16 / 11 / 9 / 6% at 6-8 / 8-12 / 12-15 / 15-25 bb when not heads-up |
| Call at least the top 38% under 6 bb | Neutral (about +0.01) | Keep |
| Thin value bets after a check | Profitable on the river measured directly; small | Keep and widen |
| River call margin +0.08 → +0.05 | 12 extra calls per 10,000 tables, no effect | Replace with a hand-class rule |

### 13.3 Where the 1.9-point gap to the 15 best teams sat in rounds 7-8
| Spot | Gap (points per table) | What they do |
|---|---:|---|
| Big blind facing one open | 1.0 | Fold 48% (5+ alive) and 37% (3-4 alive) where we fold 65% and 60%; raise 41% and 51% |
| Paying on the flop or turn, then folding the river | 0.7 | Half as many such hands (2.5k against 4.7k per 10,000 tables) |
| Heads-up as the big blind | 0.5 | Call shoves 69 / 45 / 35 / 28% at under 6 / 6-8 / 8-12 / 12-15 bb where we call 32 / 30 / 17 / 18% |
| First-in ranges with 3+ behind under 25 bb | 0.3 | Half our frequency for more than twice the gain |
| Calling shoves when not heads-up | 0.2 | Fewer calls, twice our gain per call |
Elsewhere we matched or beat them in rounds 7-8: first-in play overall, non-blind play against an open, re-shoves.
On the bubble (4 alive) we played 48% of cutoff hands and 51% of button hands where they play 29% and 36%, and won more chips but fewer points.

### 13.4 What S011 contains (module → evidence → local result of that candidate alone)
| Module | What it does | Evidence (rounds 6-8) | Candidate alone, pooled |
|---|---|---|---:|
| Push/fold in points | The all-in equity table is embedded (1,755 suit classes). First-in shoves at 15 bb or less follow `SHOVE_PTS` (100% from the small blind and heads-up; 60 / 45 / 26% with 3 behind at 6 / 10 / 15 bb). Calls of all-ins use `CALL_PTS` floors and caps by chips at risk and seat. Re-shove floors over one open at 25 bb or less: big blind 45%, small blind 30%, heads-up 60% | Points per hand against a fold, by hand-rank band | +1.92 ± 0.34 |
| Postflop retune | Fold thin flop and turn calls (margins 0.15 / 0.20 by bet size), call more rivers, bet thin value more, lower the heads-up flop bet line | 367,747 of our own postflop decisions; 108,427 field river calls with shown cards | +1.51 ± 0.26 |
| Preflop caps | First-in raises at 15-40 bb capped (the dropped hands lost 0.25 bb each over 46,159 hands); deep-stack ranking at 25 bb+ (QQ+ on top, no suited or connected bonus); small blind 72% at 15-25 bb; no big-blind flat above 25 bb | Net bb by percentile band for every line | +1.38 ± 0.41 |
| Short-handed | With 4 or fewer alive: cutoff and button caps, re-raise floors, call floors | Points per 100 hands by line against the top 15 | +0.67 ± 0.21 |
| Exact ICM | Malmuth-Harville equity for our seat; shoves and calls with 3-6 alive compare fold with win / split / lose outcomes (two boards chop often) | +0.165 points per table on our own all-ins; same sign in rounds 1-5 | +0.15 ± 0.12 over push/fold |
| Per-seat adaptation | 20 counters per seat in a byte layout (398 bytes at most): steal range by the big blind's fold rate, shove-call caps by the shover's record, heads-up postflop rules by the opponent's fold and bet rates | Team spread 0.10-0.19 on the useful statistics | +0.37 ± 0.29 |
| Bet sizing | Rejected: every size we use sits on a flat part of the curve; shoving 15-18 bb from late seats tested -0.18 ± 0.17 | | not merged |

Verifier fixes in S011: exact ICM only when at most three places are paid; a counter overflow guard in the memory writer; `PRIOR_CALLJAM` 0.27 → 0.19 (the field value);
the rare-shover cut no longer applies to the top 10% of hands (it folded KK and QQ); a made straight or better on one board is never folded to a single flop or turn bet.

### 13.5 Local results (paired per table, 0 failed hero decisions throughout)
| Comparison | Tables | Result (points per table) |
|---|---|---:|
| Integrated S007 − S007a, integrator | 2,000 x 3 mixes | +4.50 ± 0.33 |
| Integrated S007 − S007a, independent verifier | 2,400 x 4 mixes | +4.48 ± 0.26 |
| **S011 − S010** | 1,200 x 4 mixes | **+1.90 ± 0.36** (OLD +1.94, CLONE +1.36, STRONG +3.12, FIELD2 +1.13) |
| Integrated S007 − S010 | 1,200 x 4 mixes | +1.67 ± 0.37 |
| S010 − S007a | 1,200 x 4 mixes | +2.00 ± 0.25 |
| S009 "berserk" − S008 | 500 x 3 mixes | -0.61 ± 0.45 (dead) |
| S008 − S007a | 800 x 3 mixes | +0.21 ± 0.27 |

S011 points per table on the four mixes: 20.86 (OLD), 18.82 (CLONE), 17.73 (STRONG), 21.03 (FIELD2); first place 21.8-30.7%.
Latency on a quiet machine (30 tables, 3,982 decisions, 0 illegal): wall p50 24.9 / p99 86.2 / max 147 µs; CPU p50 24.8 / p99 83.7 / max 93.5 µs; import 0.07 s; file 88,988 bytes.
Local gains overstate field gains (S005: +1.4 to +2.8 locally, +1.0 in the field), and the clone opponents were fitted on rounds 1-4.

### 13.6 Rounds 9-11 in the field
| Round | Bot (fingerprints) | Points per table | Rank | Field median / top decile |
|---|---|---:|---|---|
| r7 | S005 | 15.30 | 24 of 112 | 12.77 / 16.11 |
| r8 | S005 | 15.30 | 19 of 112 | 12.89 / 15.93 |
| r9 (`3c389150`) | S006 | 14.68 | 26 of 112 | 12.90 / 16.38 |
| r10 (`269048db`) | not this line of bots (S004-like preflop, bets 49% of rivers) | 13.39 | 54 of 112 | 13.35 / 16.94 |
| r11 (`85b14143`) | S006 or S007a | 14.08 | 36 of 112 | 13.18 / 16.28 |

- S006's two wildcard changes were about neutral spot by spot (small blind at 15-25 bb: -0.107 → -0.073 bb per spot; at 25 bb+: +0.008 → -0.049; shoves at 6 bb or less with 4+ behind improved).
  The drop from 15.30 was spread evenly over every stage: the field got stronger.
- Field drift from rounds 7-8 to rounds 9 and 11, our first-in shoves at 15 bb or less: everyone folds 1-3 points less often; the shove's gain over a fold in points fell with 2-4 players behind
  (10-15 bb, 2 behind: +0.216 → +0.145; 6-10 bb, 3 behind: +0.086 → -0.029; 6-10 bb, 4 behind: +0.292 → +0.076) and held from the small blind (+0.40 to +0.92).
- No real-round result exists yet for S008, S010 or S011.

### 13.7 On "risky" strategies
The score is the average over about 10,000 tables per round, so extra variance per table does not move the rank; only a higher average does.
The maximum-aggression file (S009: shove up to 20-25 bb from late seats, wider steals) tested 0.6 points worse. The aggression that pays in this field is
re-raising from the blinds and heads-up (section 13.3), not open-shoving, which we already did two to three times as often as the best teams.

## 14. The S012 build (2026-11-13): second pass on S011
Method: six candidates built in parallel on frozen S011 (`bigblind`, `headsup`, `river`, `teamintel`, `wildcards`, `priors`) plus clones refitted to rounds 9-11; an integrator merged them one at a time
behind a paired gate; three verifiers attacked the result (safety and latency, logic review, independent paired test). Data: rounds 7-11, newest first (round 10 for field rows only: our bot there was not this line).
All "points" are tournament points (ICM) against a fold in the same cell unless stated. Code: `bot/agent.py`; file: `strategies/S012-second-pass-blinds-headsup-river-trap.md`.

### 14.1 Blinds facing one open above 25 bb (`blind_3bet_wide`)
- **An opener's fold rate to a big-blind 3-bet depends on the opener's seat, not on our size.** Small blind 85-87%, button 79-81%, cutoff 72-75%, hijack 65-68%, earlier 58-62%.
  Over the three late seats it was 79.8 / 79.9 / 78.8 / 78.9% in rounds 7 / 8 / 9 / 11: no drift.
- **Break-even with no equity is 63-64% folds.** A 3-bet that is given up costs 2.2 points at 25-40 bb and 1.1 at 40 bb+; a fold wins 1.25 and 0.65.
- Size: against the button, 77 / 79 / 81 / 83% folds at 2.5x / 2.7x / 3x / 3.5x, so the value is flat from 2.7x to 3.5x. 3x stays.
- Our own big-blind 3-bets against small-blind / button / cutoff opens (13,744 hands, picked by S005/S006 as the Chen top 21%): +0.48 to +0.81 points a hand at 25-40 bb and
  +0.30 to +0.39 at 40 bb+ in every band under the top 6%. Against the hijack +0.20 to +0.56 and +0.06 to +0.24. Against earlier seats -0.13 to +0.10.
- Teams that 3-bet half or more of their big blinds (15 team-rounds, six of round 11's 15 best) 3-bet 78-87% against the three late seats and make +0.13 / +0.19 / +0.27 points per spot
  against cutoff / button / small blind at 25-40 bb. We (21%) made -0.21 / -0.15 / -0.15.
- **Never call above 25 bb.** Our big-blind calls lost 0.08-0.22 points to a fold in every hand band. A call beats a fold only against a small-blind open (+0.14), where a 3-bet is worth +0.58.
- Non-folders exist: 13 of 103 teams in round 11 fold under half the time to these 3-bets (nine of them 26%); 69 fold 70%+. It is uncorrelated with their big-blind fold rate (0.03),
  so only the direct counter finds them. Hence the ramp: full range at an estimated fold-to-3-bet of 0.60, zero at 0.50.
- Once the 3-bet is called the whole hand makes -0.38 points (us) and -0.40 (15 best): the value is the 72-79% of the time it ends preflop.
  An air continuation bet out of position loses (the caller folds 26-29%, a 0.7-pot bet needs 41%), so the flop plan stays "bet 0.40+ equity, check air".

| 3-bet share above 25 bb, one open, no callers | vs small blind | vs button | vs cutoff | vs hijack | earlier |
|---|---|---|---|---|---|
| Big blind, 5+ alive | 85% | 80% | 80% | 40% (25-40 bb) / 32% (40 bb+) | S011's 28% / 24% |
| Big blind, 3-4 alive | 60% | 60% | 50% | | |
| Small blind, 5+ alive | | 50% | 32% | S011's 24% / 19% | same |
| Small blind, 3-4 alive | | 36% (3 alive) / 30% (4 alive) | | | |

Each share is multiplied by min(1, opener's open rate / 0.18) and by the ramp. Nothing changes at 25 bb or less.

### 14.2 Heads-up: a solved shove/fold game and what the field does instead
- Solver: 819 million deals with the real rules gave the pot share of every suit class against every other (1,755 classes); fictitious play solved shove/fold against call/fold in chips
  (exploitability under 0.0001 bb). A second, independent Monte Carlo (273 million deals) reproduced every best-response cell within 0.01.

| Stack (bb) | 2 | 3 | 4 | 5 | 6 | 8 | 10 | 12 | 15 | 20 | 25 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Equilibrium shove % | 97 | 85 | 78 | 75 | 72 | 68 | 64 | 60 | 55 | 48 | 41 |
| Equilibrium call % | 100 | 99 | 91 | 77 | 67 | 54 | 45 | 39 | 32 | 24 | 20 |

- **The field calls less than equilibrium at every stack**: the 15 best teams by 5-12 points, the rest by 20-45. The best teams shove 5-8 points more than equilibrium at 4-8 bb;
  the rest shove 5-18 less at 3-8 bb. From 12 bb up everyone shoves far less and raises small, so a shove there is a capped, weak range.
- Size of the gap in rounds 9-11: we made +0.57 points per 100 heads-up hands, the 15 best +7.07, the rest -1.29. At 5.4 heads-up hands per table that is about 0.35 points per table.
- **Re-shoving over a small raise is the largest piece** (9-25 bb, 95,000 raises faced). Teams that re-shove under 15% of the time make -0.38 bb per raise faced; 30-45% +0.07; 60-75% +0.47;
  75%+ (they re-shove 87%) +0.71. Openers fold to it 63% under 13 bb and 77% at 13-25 bb. S006 re-shoved 30%.
- Our small raises as small blind at 15-21 bb (15,600 raises, a fold is -0.5 bb): only the top 22% beat a fold (+1.04 to +1.24 bb); the 60-78th percentile made -0.26 to -0.40 and
  everything lower -0.5 to -0.85. Shoving the middle bands at 12-15 bb made about 0 to +0.33.
- Our shoves at 12 bb or less beat a fold in every rank band. Our calls at 2-3.5 bb: we folded about 2,500 hands whose band made -0.67 to +0.24 where a fold is -1.
- Rules now in the bot: small blind first in at 15 bb or less shoves the best response to that big blind's call record (unknown seat: 100% to 6 bb, 99 / 98 / 95 / 79% at 8 / 10 / 12 / 15 bb);
  at 15-21 bb the top 22% raise small and the rest shove, raise or fold by expected value (at field rates: shove the 28-78th percentile, fold below);
  the big blind calls a shove at least as wide as the best response to that seat's shove frequency; the big blind re-shoves over a small raise at 22 bb or less whenever the model puts it
  0.4 bb above a fold (against an unknown opener: every hand).
- Tested and dropped: a fixed shove band at 15-21 bb without the read (-0.13 ± 0.07 heads-up); re-raising the whole continuing range above 22 bb (about -0.2 ± 0.1).
- Limits: the solver uses the discard of `tools/build_preflop.py`; with the bot's own discard for both players the best responses are 1-8 points wider, so the embedded tables are slightly tight on calls.
  The small blind may only shove or fold in the model, which is why it guides play above 15 bb rather than deciding it.

### 14.3 Hands that are strong on one board only; river calls; two mediocre boards
- Method: every one of our 535,198 postflop decisions in rounds 7, 8, 9 and 11 was rebuilt and S011's own `decide_postflop` run on it; field river hands come from 1.09 million shown river holdings.
- River **calling** in S011 was already right (the field folds 23% to bet-bet-bet, our old bots folded 46%, S011's rules 24%). The corrections are worth about +0.05 points per table.
- **The leak was not betting.** Heads-up, a checked-through showdown is usually one board each, so a bet that folds the opponent wins the half we would have lost.

| Field fold rate to a river bet (rounds 9-11) | 0.4-0.66 pot | 0.66-1 pot |
|---|---|---|
| Checked to us after two checked streets | 50% | 59% |
| After a flop bet, then a checked turn | 46% | 58.5% |
| The turn bettor checks to us | 41.5% | 53% |
| The opponent called a turn bet | 36% | 48% |
| We lead into a checked-through turn | 37-39% | 48% |
| We lead into the turn bettor | 19-22%, and it raises 16-18% | never do it |

- Share of the pot kept on the river, checked to us after a checked-through turn: trips or better with a dead second board 0.55-0.57 when checked against 0.70 when bet;
  two pair 0.53-0.58 against 0.68-0.78; top pair 0.49 against 0.64-0.77 (a selected, stronger sample). Teams that bet 60%+ in that spot keep 0.68-0.73 of the pot; teams under 20% keep 0.59-0.61.
- No river bluff with no pair: the field folds 50-59% in general but only 38-53% to our own bets there, and checking back already keeps 0.14-0.27 of the pot.
- **Two mediocre boards** (a pair on both, top pair on neither), heads-up, calls of 0.33-0.66 pot: flop -0.54 points each (n=2,149), turn -0.49 (1,540). The bot now asks for +0.10 more margin.
- Paying and then folding the river cost 0.80-1.03 points per table under the old bots; under S011's rules 0.25-0.28 remain.
- Rules now in the bot (heads-up, nobody has bet): trips or better on one board bets 0.75 pot on turn and river; two pair or an overpair TT+ bets 0.66 pot on the river;
  top pair or a pair with the board's pair bets 0.5 pot on the river and 0.6 on the turn; second pair bets 0.5 pot only after two checks. Never into the previous street's bettor;
  one-pair bets are skipped against a seat that rarely folds.
- **Main risk**: our heads-up betting frequency about doubles (turn 34 → 63%, river 38 → 75% of no-bet spots; the 15 best bet 54% and 49%). Our round-10 bot bet 49% of rivers and got 38-41% folds
  where the field average is 46-50%. If the one-pair bets get called more than about 60% in a real round, remove the two `hi >= 0.55` branches first.

### 14.4 Wildcards: one rare line pays, and variance alone never does
- **The limp trap.** One top team ("Poker is all you need", second over rounds 9-11) limps 4.5% of first-in hands: 3,974 limps, +0.97 points each. Shown hands at 25 bb or less:
  AA 149, KK 131, QQ 117, JJ 81, TT 55, ace-x 63. No other top-20 team limps with chips behind. Their limps are raised 75-78% of the time at every depth.
- In the rule's cells (non-blind seat, 2-4 behind, 3-6 alive) their limps made +2.35 ± 0.29 at 6-15 bb (n=541) and +2.20 ± 0.24 at 15-25 bb (n=470). The same hands in our play made
  +1.26 ± 0.03 (shove) and +1.60 ± 0.05 (small raise): a difference of +1.08 ± 0.29 and +0.60 ± 0.24. Mechanism: the limp reaches a showdown 59-68% of the time, our shove 27-29%.
- No gain at 25-40 bb or with 7-8 alive, so the rule stops there. Eligible hands: 0.31 a table at 6-15 bb and 0.25 at 15-25 bb; at most +0.4 points per table (another team's execution, an upper estimate).
- Rule: limp the top 7% at 6-15 bb (`TRAP_RANK = 0.93`), and half of the top 5% at 15-25 bb (`TRAP_RANK_25 = 0.95`, `TRAP_PCT_25 = 50`, picked by a hash of our cards and the hand number);
  when raised, go all-in. **Check in the first real round how often our limp is raised; under half, set both ranks to 2.0.**
- **Variance alone buys nothing.** With exact ICM on real stacks from rounds 9 and 11 there is no spot where a 50% double-or-bust gamble gains: the win chance needed is 0.500 heads-up and
  higher everywhere else. The shortest stack with 4 alive loses 3.4 points per coin flip.
- Not in the bot: the river "lock bet" (the river module already bets that class); the chip-leader "bully" shove on the bubble (+0.28 to +0.39 points over a fold in real data, but 0.13 extra
  shoves a table is about +0.03, and it lost locally).
- Side finding: our big blind raises 88% over a first-in limp at 25 bb or less. That makes +0.30 points a spot against ordinary limpers and -4.5 a spot against the trapping team
  (n=87 in 20,000 tables). It matters only if more teams start trapping.

### 14.5 Field archetypes (measured, not in the bot)
- Six archetypes describe the field. The **blind attacker** is the winning and growing one: 21% of opponent seats in round 6, 35% in round 11, and 13 of the 15 best teams every round since round 7.
- Our counters identify a seat's archetype only 42-58% of the time after 20-80 hands (the largest class is 36%).
- On held-out rounds the archetype read beat the raw counters in exactly one spot: our small-blind steal at 15-25 bb. An attacker in the big blind turns every hand below the top 20% into a loss
  (-0.31 to -0.38 points per raise); every other archetype pays 0.0 to +0.33. Worth +2.9 ± 0.8 (round 11) and +3.4 ± 0.7 (round 9) points per 100 such raises, about +0.03 points per table.
  Locally it measured -0.10 ± 0.05 over three samples, so it was not merged. The per-seat counters already do most of this work.
- A seat's past open and shove counters predict its later rates worse than a constant (they drift with table size and stack depth); its 3-bet, bet frequency and big-blind fold rates are predictable.
- Button raises with the 50-80th percentile above 15 bb lost 10-44 points per 100 against attacker, re-raiser and shover big blinds in rounds 7-9 and 11.

### 14.6 Field drift from round 7 to round 11, and the refreshed constants (`priors`)
- The big blind re-raises opens more: with 5+ alive 19.6 → 24.2% at 15-25 bb and 14.2 → 18.8% at 40 bb+. It folds less to a raise (0.623 → 0.591, down every round).
  Openers fold less to a re-raise (0.71 → 0.68). Calls of first-in shoves rose every round (0.192 → 0.202). Everyone folds 1-4 points less to our first-in shoves with 2-4 behind.
- Shove bands that turned negative in rounds 9 and 11: 6-10 bb with 3 behind, rank 0.40-0.45: -0.50 ± 0.28; with 4 behind, 0.35-0.45: -0.61 ± 0.28 (it was +0.43 in rounds 7-8);
  10-15 bb with 3 behind, 0.20-0.26: -0.29 ± 0.15.
- **Open caps sat where chips cross zero; in points the crossing is tighter.** Button at 15-20 bb, the 13-22% band: -0.18 ± 0.04 (n=4,516). Three behind at 15-25 bb, 11-16%: -0.32.
  Three behind at 25-40 bb, 14-22%: -0.10 ± 0.04.
- Calling a 40 bb+ re-shove after our own open: the 1.5-2.5% band (most KK) made -1.66 ± 0.40 (n=490), the top 1.5% +5.74. `RE_40 = 0.015`. There is no evidence for it with 4 or fewer alive (n=1).
- The re-shove floors hold: big blind 0.38-0.45 band +1.47 ± 0.15, small blind 0.20-0.30 +0.89 ± 0.07, heads-up 0.30-0.45 +1.03 ± 0.09.
- Constants changed: `P_ALLFOLD` (all rows), `JAM_WIDTH` (6-10 and 10-15 bb), caller split 3 : 2 : 1 → 2.1 : 1.45 : 1, `SHOVE_PTS` (5 cells), `CALL_PTS` (2 cells), `OPEN_15`, `OPEN_25`, `OPEN_15_BTN20`,
  `PRIOR_OPEN` (.40 → .44 with 3-4 alive, .58 → .70 heads-up), `PRIOR_SHOVE`, `PRIOR_F3` .61 → .68, `PRIOR_CALLJAM` .19 → .203, `P_BBF` .63 → .60, `P_3B` .12 → .14, and the anchors `A_BBF`, `A_3B`
  that keep `steal_adjust` fitted where it was measured. Against unknown seats the button's steal range drops from about 40% to 29%.
- Two side effects found by the reviewer: the button's re-raise against a cutoff open widens (16.9 → 22.3% above 25 bb, 23.8 → 31.6% re-shove at 25 bb or less; those bands made +0.34 to +0.42 points
  at 25 bb or less in real play), and the ICM veto bites harder (6 alive, equal 9 bb stacks: the button plays 44% against 62.5%; the shoves it drops made about 0 in real play).

### 14.7 Local results (paired per table, 0 failed hero decisions in every run)
| Comparison | Tables | Result (points per table) |
|---|---|---:|
| S012 − S011, integrator | 2,000 x 5 mixes | **+1.90 ± 0.23** (OLD +1.08, CLONE +1.84, STRONG +3.87, FIELD2 +1.48, CLONE2 +1.22) |
| S012 − S011, independent verifier | 2,400 x 6 mixes | **+2.07 ± 0.19** (OLD +2.39, CLONE +2.33, STRONG +2.83, FIELD2 +1.80, CLONE2 +0.72, MIRROR +2.58) |
| S012 − S011, logic verifier | 800 x 4 mixes | +2.51 ± 0.40 |
| S012 (final bytes) − S011 | 1,000 x 6 mixes | **+1.82 ± 0.29** (OLD +0.73, CLONE +2.67, STRONG +2.39, FIELD2 +2.19, CLONE2 +1.32, MIRROR +1.42) |
| Same, on the two newest-field mixes over all three runs | CLONE2 5,400; STRESS 4,400 | CLONE2 **+1.01 ± 0.29**; STRESS **+0.86 ± 0.33** |
| S012 − S005 | 2,000 x 5 mixes | +6.61 ± 0.26 (S011 − S005 on the same tables: +4.70 ± 0.25) |
| Heads-up matches, S012 − S011 | 1,000-2,000 per opponent | tag +1.3 to +1.4; s5b +1.3 to +1.5; tag2 +1.0 to +1.1; med2 +1.1; top5 +0.5 to +0.7; s10 -0.13 ± 0.23, +0.50 ± 0.26, +0.67 ± 0.17 |

Merge chain at 600 tables x 5 mixes (step itself): headsup +0.18 ± 0.07, river +0.25 ± 0.21, trap +0.31 ± 0.16, bigblind +0.12 ± 0.31, priors +0.32 ± 0.33, teamintel -0.12 ± 0.08 (rejected).
The same chain on the final 2,000 tables: headsup + river + trap +1.23 ± 0.14, bigblind +0.72 ± 0.18, priors -0.08 ± 0.19.
S012 points per table (final bytes): 21.02 OLD, 21.38 CLONE, 20.36 STRONG, 22.02 FIELD2, 16.84 CLONE2, 16.28 MIRROR, 17.01 STRESS; first place 20-32%.
**Expected against the real field: about +0.7 to +1.0 points per table over S011, not the pooled +2.** The clones nearest to rounds 9-11 give the smallest gains, and local gains have overstated before.
Latency (quiet machine, 40 tables, 4,964 decisions): wall p50 25.2 / p99 81.8 / max 152 µs; CPU p50 25.1 / p99 81.1 / max 156 µs. Real 1 ms limit through `poker-agent play`:
0 failed decisions in 190 eight-seat tables and 60 upload-format matches. File 125,059 bytes; memory about 500 bytes at 8 seats (27 counters per seat, first byte 0xA9).

### 14.8 What the verifiers found (all minor)
- Fixed: heads-up with small blind equal to big blind, the 15-21 bb fold branch returned a fold when a check was free (`act()` rescued it; it cannot happen with the default blinds).
- Added: `update_stats` is skipped when one call carries more than 1,200 events (two seats min-raising each other 500 bb+ deep cost more than the decision budget; never reached at 100 bb).
- Left as they are, with their cost: one observed heads-up call moves the shove range 14-28 points (`HU_WC = 2`; 4 would be as good, about 0.01 points per table);
  the trap limp skips the exact-ICM veto (0.003); the two-mediocre-boards margin also hits a pair plus a draw (about 5 spots per 1,000 tables);
  one heads-up counter overflows after 17-25 small-blind hands and halves that seat's record (10-19 tables per 1,000, ratios kept).
- Safety: 187,451 fuzzed decisions over 53 table setups (2-10 seats, antes, 1-chip stacks, odd payouts) and 13,614 corrupted memory blobs: 0 illegal actions, 0 escaped exceptions.

### 14.9 Refitted clones and test mixes
- Tiers by round-11 points: `top5` (5 teams, 17.15-18.68), `tag2` (ranks 6-25, 14.89-17.06), `med2` (ranks 26-80, 10.96-14.76). Real seats per 7 opponents in rounds 9-11:
  0.31 top5, 1.27 tag2, 3.47 med2, 1.95 from ranks 81+ (those average 7.8 points).
- Built by `bench/clones/gen2/c2.py` from `target.csv` (S004's engine, every preflop frequency set to the tier's own rate by players alive, seat and stack). About 105 key cells per clone, 1-4 of them off by
  more than 4 points; turn and river fold-to-bet are 4-10 points off.
- Mixes: **CLONE2** `tag2 tag2 med2 med2 med2 station maniac` (field-proportional; S005's opens are re-raised 39-42% there, as in round 11), **STRESS** `top5 top5 tag2 tag2 med2 med2 station`,
  **MIRROR** `s11 s11 s10 s10 tag med station`.
- Levels do not carry over (S005 scores 12.4 on CLONE2 against 15.30 real): use the mixes for paired differences. There is no clone for ranks 81+ (24% of real seats), and at 5+ alive everyone folds
  to our first-in shoves 58.6% locally against 65-66% real.
- **Data note**: heads-up, the engine posts the big blind first, so in `data/hh.duckdb` `blind = 1` is the big blind and `blind = 2` the button when `n_alive = 2`.
  Any earlier heads-up statistic split by `blind` has the two seats swapped.

### 14.10 Not built yet (evidence in hand, by expected value)
1. Play after our wide 3-bet is called, flop betting and multiway pots: S012 3-bets 2.9 times a table at 25 bb+ against 1.3 for S011, with a range the postflop rules were not fitted on.
2. Calls of first-in shoves: the pot share our calls realised implies shover ranges much wider than `JAM_WIDTH` (10-15 bb: .57 / .41 / .32 / .25 / .21 against .33 / .215 / .14 / .10 / .08).
3. Seat-dependent re-shove floors at 25 bb or less (about 55% against button and small-blind opens).
4. Open caps tighter still in points (15-25 bb: 0.11 / 0.12 / 0.08 / 0.10 / 0.05 / 0.05; 40 bb+ with 3-6 behind: 0.12 / 0.10 / 0.09 / 0.05).
5. Cold re-raises with 3+ behind at 40 bb+ with the 5-10% band made -0.16 ± 0.04 (n=3,312); cold calls of all-ins under 3 bb with the 12-25% band made -0.39 ± 0.13.
6. The 15-25 bb trap at 100% with 3-4 alive (+1.06 ± 0.37 there).
7. A clone for ranks 81+, and adversarial clones (openers who never fold to a 3-bet, river callers, trappers) to test S012's guards.
