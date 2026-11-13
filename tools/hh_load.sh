#!/bin/sh
# Load the CSV shards written by tools/hh_etl.py into one DuckDB file.
# Usage: tools/hh_load.sh OUT_DIR [DB_PATH] [append]   then:  duckdb -readonly DB_PATH "select ..."
# With "append", the shards (a new round run through hh_etl.py into its own OUT_DIR) are added to an existing DB.
set -e
OUT="$1"
DB="${2:-$OUT/hh.duckdb}"
if [ "${3:-}" = "append" ]; then C="insert into"; A=""; else C="create table"; A="as"; rm -f "$DB"; fi
duckdb "$DB" <<SQL
$C teams $A select * from read_csv('$OUT/teams.csv', header=false,
  columns={'rid':'VARCHAR','team':'INTEGER','name':'VARCHAR','is_us':'INTEGER'});
$C actions $A select * from read_csv('$OUT/actions_*.csv', header=false, columns={
  'rid':'VARCHAR','tid':'INTEGER','hand':'INTEGER','aidx':'INTEGER','seat':'INTEGER','team':'INTEGER','is_us':'INTEGER',
  'filler':'INTEGER','street':'INTEGER','kind':'VARCHAR','added':'BIGINT','raise_to':'BIGINT','to_call':'BIGINT',
  'pot':'BIGINT','stack':'BIGINT','eff_bb':'DOUBLE','bb':'INTEGER','n_alive':'INTEGER','n_in':'INTEGER',
  'behind':'INTEGER','from_btn':'INTEGER','blind':'INTEGER','nraise':'INTEGER','nraise_pre':'INTEGER',
  'ncall_pre':'INTEGER','allin':'INTEGER','facing_allin':'INTEGER','is_pfa':'INTEGER','auto':'INTEGER',
  'first_in':'INTEGER','hero':'VARCHAR'});
$C seathands $A select * from read_csv('$OUT/seathands_*.csv', header=false, columns={
  'rid':'VARCHAR','tid':'INTEGER','hand':'INTEGER','seat':'INTEGER','team':'INTEGER','is_us':'INTEGER','filler':'INTEGER',
  'stack_before':'BIGINT','stack_after':'BIGINT','net_bb':'DOUBLE','eq_before':'DOUBLE','eq_after':'DOUBLE',
  'bb':'INTEGER','n_alive':'INTEGER','vpip':'INTEGER','pfr':'INTEGER','saw_flop':'INTEGER','saw_river':'INTEGER',
  'showdown':'INTEGER','shown':'VARCHAR','scoop':'INTEGER','hero':'VARCHAR','kept':'VARCHAR','disc':'VARCHAR',
  'blind':'INTEGER','from_btn':'INTEGER','won':'BIGINT'});
$C hands $A select * from read_csv('$OUT/hands_*.csv', header=false, columns={
  'rid':'VARCHAR','tid':'INTEGER','hand':'INTEGER','sb':'INTEGER','bb':'INTEGER','ante':'INTEGER','n_alive':'INTEGER',
  'button':'INTEGER','n_flop':'INTEGER','n_river':'INTEGER','n_show':'INTEGER','pot':'BIGINT','b1':'VARCHAR',
  'b2':'VARCHAR','nraise_pre':'INTEGER','allin_pre':'INTEGER'});
$C seats $A select * from read_csv('$OUT/seats_*.csv', header=false, columns={
  'rid':'VARCHAR','tid':'INTEGER','seat':'INTEGER','team':'INTEGER','filler':'INTEGER','is_us':'INTEGER',
  'points':'DOUBLE','place':'INTEGER','bust_hand':'INTEGER','n_hands':'INTEGER','payouts':'VARCHAR',
  'final_stack':'BIGINT'});
select 'actions' t, count(*) n from actions union all select 'seathands', count(*) from seathands
union all select 'hands', count(*) from hands union all select 'seats', count(*) from seats;
SQL
