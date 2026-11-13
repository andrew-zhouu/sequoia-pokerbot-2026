"""One measurement for both the real field (tiers by round-11 points, rounds 9-11) and clone matches (by clone name).
Usage: measure.py real OUT.csv            (reads data/hh.duckdb read-only)
       measure.py clone DB.duckdb OUT.csv (a DB built by hh_etl.py + hh_load.sh from a `poker-agent play --history` file)
Output rows: grp, fam, c1, c2, c3, n, k1, k2, k3, m1  (counts per cell; fit.py / show.py turn them into rates)."""
import os, subprocess, sys

HH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "data", "hh.duckdb")
REAL_G = """g AS (
  WITH r AS (SELECT t.name, avg(points) pts FROM seats s JOIN teams t USING(rid,team)
             WHERE s.rid='r11' AND s.filler=0 AND t.is_us=0 GROUP BY 1 HAVING count(*)>=150),
  k AS (SELECT name, row_number() OVER (ORDER BY pts DESC) rk FROM r)
  SELECT t.rid, t.team, CASE WHEN rk<=5 THEN 'top5' WHEN rk<=25 THEN 'tag2' ELSE 'med2' END grp
  FROM teams t JOIN k USING(name) WHERE t.rid IN ('r9','r10','r11') AND t.is_us=0 AND rk<=80)"""
CLONE_G = "g AS (SELECT rid, team, split_part(name,'#',1) grp FROM teams)"

BODY = """
, a AS (SELECT g.grp, x.rid, x.tid, x.hand, x.aidx, x.seat, x.street, x.kind, x.raise_to, x.to_call, x.pot, x.stack, x.bb, x.eff_bb,
        x.n_alive, x.n_in, x.behind, CASE WHEN x.n_alive=2 AND x.blind>0 THEN 3-x.blind ELSE x.blind END blind, x.nraise, x.nraise_pre, x.ncall_pre, x.allin, x.facing_allin, x.is_pfa, x.first_in,
        CASE WHEN x.n_alive>=5 THEN 'A' WHEN x.n_alive=4 THEN '4' WHEN x.n_alive=3 THEN '3' ELSE 'H' END ab,
        CASE WHEN x.eff_bb<6 THEN 0 WHEN x.eff_bb<10 THEN 1 WHEN x.eff_bb<15 THEN 2 WHEN x.eff_bb<25 THEN 3 WHEN x.eff_bb<40 THEN 4 ELSE 5 END z
      FROM actions x JOIN g USING(rid,team) WHERE x.filler=0 AND {RID})
, op AS (SELECT x.rid, x.tid, x.hand, x.seat o_seat, CASE WHEN x.n_alive=2 AND x.blind>0 THEN 3-x.blind ELSE x.blind END o_blind, x.allin o_allin, x.ncall_pre o_ncall, x.raise_to o_to
         FROM actions x WHERE x.street=0 AND x.kind='r' AND x.nraise_pre=0 AND {RID})
, pre AS (SELECT a.*, o_seat, o_blind, o_allin, o_ncall, o_to,
          CASE WHEN least(a.to_call, a.stack)*1.0/a.bb<6 THEN 0 WHEN least(a.to_call, a.stack)*1.0/a.bb<10 THEN 1
               WHEN least(a.to_call, a.stack)*1.0/a.bb<15 THEN 2 WHEN least(a.to_call, a.stack)*1.0/a.bb<25 THEN 3 ELSE 4 END rz
          , coalesce(sum((a.kind='r')::int) OVER w, 0) prev_r, coalesce(sum((a.kind='c')::int) OVER w, 0) prev_c
          FROM a LEFT JOIN op USING(rid,tid,hand) WHERE a.street=0
          WINDOW w AS (PARTITION BY a.rid, a.tid, a.hand, a.seat ORDER BY a.aidx ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING))
SELECT g.grp, 'vp' fam, CASE WHEN s.n_alive>=7 THEN '7-8' WHEN s.n_alive>=5 THEN '5-6' WHEN s.n_alive=4 THEN '4' WHEN s.n_alive=3 THEN '3' ELSE '2' END c1,
       '' c2, '' c3, count(*) n, sum(s.vpip) k1, sum(s.pfr) k2, sum(s.saw_flop) k3, sum(s.showdown)*1.0 m1
  FROM seathands s JOIN g USING(rid,team) WHERE s.filler=0 AND {RIDS} GROUP BY ALL
UNION ALL
SELECT grp, 'fi', ab, least(behind,5)::VARCHAR, z::VARCHAR, count(*), sum((kind='r')::int), sum((kind='r' AND allin=1)::int), sum((kind='c')::int),
       median(CASE WHEN kind='r' AND allin=0 THEN raise_to*1.0/bb END)
  FROM pre WHERE first_in=1 AND blind<2 GROUP BY ALL
UNION ALL
SELECT grp, 'vo', CASE WHEN blind=2 AND o_blind=1 THEN 'BS' WHEN blind=2 THEN 'BB' WHEN blind=1 THEN 'SB' ELSE 'IP' END, ab, z::VARCHAR, count(*),
       sum((kind='r')::int), sum((kind='r' AND allin=1)::int), sum((kind='c')::int), median(CASE WHEN kind='r' AND allin=0 THEN raise_to*1.0/o_to END)
  FROM pre WHERE nraise_pre=1 AND ncall_pre=0 AND facing_allin=0 AND to_call>0 GROUP BY ALL
UNION ALL
SELECT grp, 'sq', CASE WHEN blind=2 THEN 'BB' WHEN blind=1 THEN 'SB' ELSE 'IP' END, ab, z::VARCHAR, count(*),
       sum((kind='r')::int), sum((kind='r' AND allin=1)::int), sum((kind='c')::int), NULL
  FROM pre WHERE nraise_pre=1 AND ncall_pre>=1 AND o_ncall=0 AND facing_allin=0 AND to_call>0 GROUP BY ALL
UNION ALL
SELECT grp, 'vl', CASE WHEN blind=2 THEN 'BB' WHEN blind=1 THEN 'SB' ELSE 'IP' END, ab, z::VARCHAR, count(*),
       sum((kind='r')::int), sum((kind='r' AND allin=1)::int), sum((kind='c')::int), NULL
  FROM pre WHERE nraise_pre=0 AND ncall_pre>=1 GROUP BY ALL
UNION ALL
SELECT grp, 'cj', CASE WHEN seat=o_seat THEN 'OP' WHEN prev_r>0 THEN 'RR' WHEN prev_c>0 THEN 'FL' WHEN nraise_pre>=2 THEN 'CC' WHEN ncall_pre>=1 THEN 'OC' WHEN blind=2 AND o_blind=1 THEN 'BS'
                       WHEN blind=2 THEN 'BB' WHEN blind=1 THEN 'SB' ELSE 'IP' END, ab, rz::VARCHAR, count(*),
       sum((kind<>'f')::int), sum((kind='r')::int), 0, avg(to_call*1.0/(pot+to_call))
  FROM pre WHERE facing_allin=1 AND to_call>0 GROUP BY ALL
UNION ALL
SELECT grp, 'f3', ab, z::VARCHAR, '', count(*), sum((kind='f')::int), sum((kind='c')::int), sum((kind='r')::int), NULL
  FROM pre WHERE nraise_pre=2 AND facing_allin=0 AND seat=o_seat AND to_call>0 GROUP BY ALL
UNION ALL
SELECT grp, 'bet', street::VARCHAR, CASE WHEN is_pfa=1 THEN 'P' ELSE 'N' END,
       (CASE WHEN n_in=2 THEN '2' ELSE '3' END) || (CASE WHEN behind=0 THEN 'i' ELSE 'o' END), count(*),
       sum((kind='r')::int), sum((kind='r' AND allin=1)::int), 0, median(CASE WHEN kind='r' AND allin=0 THEN raise_to*1.0/pot END)
  FROM a WHERE street>=1 AND to_call=0 AND nraise=0 GROUP BY ALL
UNION ALL
SELECT grp, 'fb', street::VARCHAR, (CASE WHEN q<0.4 THEN 0 WHEN q<0.75 THEN 1 WHEN q<1.2 THEN 2 ELSE 3 END)::VARCHAR,
       CASE WHEN n_in=2 THEN '2' ELSE '3' END, count(*), sum((kind='f')::int), sum((kind='r')::int), sum((kind='c')::int), NULL
  FROM (SELECT *, to_call*1.0/greatest(pot-to_call,1) q FROM a WHERE street>=1 AND to_call>0 AND nraise=1) GROUP BY ALL
UNION ALL
SELECT grp, 'fr', street::VARCHAR, '', '', count(*), sum((kind='f')::int), sum((kind='r')::int), sum((kind='c')::int), NULL
  FROM a WHERE street>=1 AND to_call>0 AND nraise>=2 GROUP BY ALL
ORDER BY 1,2,3,4,5;
"""


def main():
    mode = sys.argv[1]
    if mode == "real":
        db, out, g = HH, sys.argv[2], REAL_G
        rid, rids = "x.rid IN ('r9','r10','r11')", "s.rid IN ('r9','r10','r11')"
    else:
        db, out, g = sys.argv[2], sys.argv[3], CLONE_G
        rid = rids = "true"
    sql = "SET threads=3; WITH " + g + BODY.replace("{RIDS}", rids).replace("{RID}", rid)
    res = subprocess.run(["duckdb", "-readonly", "-csv", db, "-c", sql], capture_output=True, text=True)
    if res.returncode != 0 or not res.stdout.strip():
        sys.exit("duckdb failed: " + res.stderr[:2000])
    open(out, "w").write(res.stdout)
    print("rows", res.stdout.count("\n") - 1, "->", out)


main()
