# Find an example hand

Pittsburgh examples: complete synthetic tables with illustrative settings, not one configured live round.

Open `sample.jsonl` or use `read.py` to inspect the referenced table and hand. `coverage.json` contains additional locations, settings and scripted fixture expectations. Those expectations are not additional fields in a real participant download.

iteration/table/event_index/hand_index/seat are zero-based; hand is the one-based hand number.

## Tables

| Iteration / table | Scenario | Seats | Hands | Your seat | Filler |
| --- | --- | ---: | ---: | ---: | --- |
| 0 / 0 | baseline | 8 | 4 | 1 | no |
| 0 / 1 | baseline | 8 | 4 | 7 | yes |
| 1 / 0 | longer play | 8 | 8 | 3 | no |
| 2 / 0 | longer play | 8 | 8 | 3 | no |
| 3 / 0 | longer play | 8 | 8 | 3 | no |
| 4 / 0 | longer play | 8 | 8 | 4 | no |
| 5 / 0 | longer play | 8 | 8 | 7 | no |
| 13 / 1 | longer play | 8 | 8 | 4 | no |
| 20 / 0 | discard choices and fallback | 2 | 4 | 0 | no |
| 21 / 0 | all in board length 0 | 2 | 1 | 0 | no |
| 22 / 0 | all in board length 3 | 2 | 1 | 0 | no |
| 23 / 0 | all in board length 4 | 2 | 1 | 0 | no |
| 24 / 0 | all in board length 5 | 2 | 1 | 0 | no |

## Mechanics and data cases

`own_discard_index_N` identifies the discarded card in your original three-card array. Private-card arrays use hand_index; board event amounts 1 and 2 identify the two boards.

| Case | Iteration / table | Hand | Event index, if applicable |
| --- | --- | --- | --- |
| `all_in_flop` | 22 / 0 | 1 | — |
| `all_in_preflop` | 21 / 0 | 1 | — |
| `all_in_river` | 24 / 0 | 1 | — |
| `all_in_turn` | 23 / 0 | 1 | — |
| `ante` | 20 / 0 | 1 | 0 |
| `board_1_flop` | 0 / 0 | 2 | 10 |
| `board_1_river` | 0 / 0 | 2 | 38 |
| `board_1_turn` | 0 / 0 | 2 | 20 |
| `board_2_flop` | 0 / 0 | 2 | 11 |
| `board_2_river` | 0 / 0 | 2 | 39 |
| `board_2_turn` | 0 / 0 | 2 | 21 |
| `bust` | 0 / 0 | 4 | — |
| `busted_owner_empty_cards` | 2 / 0 | 7 | — |
| `changing_blinds_and_antes` | 20 / 0 | whole table | — |
| `discard` | 0 / 0 | 2 | 30 |
| `fold_after_discard` | 3 / 0 | 2 | — |
| `fold_before_discard` | 1 / 0 | 3 | — |
| `heads_up` | 20 / 0 | whole table | — |
| `own_discard_index_0` | 1 / 0 | 4 | 16 |
| `own_discard_index_1` | 1 / 0 | 2 | 21 |
| `own_discard_index_2` | 0 / 0 | 2 | 33 |
| `own_fallback_check` | 0 / 0 | 3 | 14 |
| `own_fallback_discard` | 20 / 0 | 4 | 15 |
| `own_filler_seat` | 0 / 1 | whole table | — |
| `preflop_fold` | 0 / 0 | 1 | — |
| `prize_rivers_seen` | 0 / 0 | 2 | 40 |
| `prize_scoops` | 0 / 0 | 4 | 40 |
| `show` | 0 / 0 | 2 | 56 |

## What the file cannot tell you

- Opponents' original cards and discards remain hidden. Only mandatory show events disclose their retained cards.
- Own private_events identify retained and discarded cards at the discard event; older logs without them can be ambiguous.
- Automatic markers identify your fallback actions, not the reason for failure. Opponents' fallback markers are omitted.
- Win events aggregate awards across boards and pots; they do not identify a board winner or describe individual side pots.
- Uncalled refunds have no separate event; use stack differences for exact chip changes.
- Prize events move no chips and may follow final stack events. Consume the complete hand.
- Illustrative table settings vary. The format has no final table-count marker.
