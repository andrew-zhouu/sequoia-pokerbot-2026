# Pittsburgh

No-limit hold'em with three hole cards, two boards, and one discard before the river.

- You are dealt three hole cards. Blinds and preflop betting work as in no-limit hold'em.
- Two boards are dealt side by side: a flop on each, then a turn on each, then a river on each.
  There is one betting round per street, as in hold'em.
- You keep all three hole cards through the flop and turn betting. After the turn's betting,
  every player still in the hand discards one hole card face down, before the river is dealt.
  Nobody sees what anyone else discarded. The river is played with two hole cards. If players
  are all in earlier, the discard still comes after the turn and before the river.
- At showdown your hand on each board is the best five of your two hole cards and that board's
  five cards, using any number of hole cards. Every hand still in automatically shows both retained cards; there is no mucking or bot decision. Folded hands, discarded cards and a winner whose opponents all folded stay hidden.
- Each pot is split in half: one half for the best hand on each board. A tie on a board splits
  that half. When a pot does not divide evenly, the first board's half gets the odd chip.

## For your bot

- `state.phase` is `"discard"` on your discard turn, and the only legal action is `discard`.
  Return `Action("discard", cards=(i,))`, where `i` is the index in `state.cards` of the card to
  throw away. If your bot fails, times out, or sends `cards=()`, your lowest card is discarded.
- `state.variant["boards"]` holds both boards as lists of cards. `state.board` is the first
  board. `state.variant["discarded"]` holds your own discarded card once you have discarded.
- `board` events say which board they deal to in `amount`: 1 or 2. A `discard` event names the
  seat that discarded, never the card.
- In your hand history, your private `cards` for a hand are the three cards you were dealt,
  including the one you discarded. Nobody else's discard is ever made public.
- eval7's ranges and equity helpers (`HandRange`, `py_hand_vs_range_*`) assume two hole
  cards; `eval7.evaluate` ranks the best five of whatever cards it is given.

## Prize statistics

- **Scoops:** number of showdowns where one player wins outright on both boards for every contested pot. A tie on either board or different winners of contested main/side pots prevents a scoop. Uncontested fold wins do not qualify.
- **Rivers Seen:** number of hands where the player is still in when both river cards are dealt, including all-in players and players who subsequently fold on the river. It counts once per hand, rather than once per board.

Hand histories record each count as a `prize_scoops` or `prize_rivers_seen` event for the seat. These events move no chips and can come during betting or after the final `stack` events.

The admin prize table sums raw counts across scored rounds; it does not use rates or tournament weights.
