"""Shared hand for double-board hold'em with one face-down discard. Not a variant itself:
modules whose names start with an underscore are helpers, shipped only in the kits of the
variants that import them.

Every player is dealt `hole_cards` cards and two boards are dealt side by side. Once each board
shows `discard_after` cards and that street's betting is over, every player still in the hand
discards one card face down, before anything else is dealt. Hands are revealed only at the
showdown, after the discard. Every pot is split between the boards: half to the best hand on
each board (the odd chip to the first board), with ties on a board splitting that half.

PokerKit plays the betting: blinds, antes, raises, all-ins, side pots and uncalled bets. It is
stopped before its own showdown payouts, which know nothing of discards; this module deals,
runs the discard, and pays the pots.
"""

import random
from collections import deque

from poker_agent_protocol.game import Action, BlindLevel, LegalAction
from pokerkit import (
    AntePosting,
    Automation,
    BlindOrStraddlePosting,
    BoardDealing,
    CheckingOrCalling,
    CompletionBettingOrRaisingTo,
    Folding,
    HoleDealing,
)

from poker_engine.holdem import DECK, strength
from poker_engine.variant import HandEvent, HandView
from poker_engine.variants._hole_cards import holdem_game

# No hand killing, chip pushing or pulling: the hand ends where PokerKit would pay the pots.
AUTOMATIONS = (
    Automation.ANTE_POSTING,
    Automation.BET_COLLECTION,
    Automation.BLIND_OR_STRADDLE_POSTING,
)
BOARDS = 2
RANKS = "23456789TJQKA"


class DoubleBoardDiscardHand:
    def __init__(
        self,
        *,
        stacks: tuple[int, ...],
        blinds: BlindLevel,
        rng: random.Random,
        hole_cards: int,
        discard_after: int,
    ) -> None:
        self._total = sum(stacks)
        self._discard_after = discard_after
        self._state = holdem_game(hole_cards).create_state(
            AUTOMATIONS,
            True,
            blinds.ante,
            (blinds.small_blind, blinds.big_blind),
            blinds.big_blind,
            stacks,
            len(stacks),
            starting_board_count=BOARDS,
        )
        # PokerKit shuffles with the global RNG; replace its deck before anything is dealt.
        deck = list(DECK)
        rng.shuffle(deck)
        self._state.deck_cards = deque(deck)
        self._events: list[HandEvent] = []
        self._recorded = 0
        self._dealt: list[tuple[str, ...]] = [()] * len(stacks)
        self._shown: list[tuple[str, ...]] = [()] * len(stacks)
        self._discarded: list[tuple[str, ...]] = [()] * len(stacks)
        self._discarding: deque[int] = deque()  # Players still to discard, in turn.
        self._discard_started = False
        self._sealed: list[HandEvent] = []  # Kept and discarded cards, organizer log only.
        self._final: tuple[int, ...] | None = None
        self._river_counted = False

    def actor(self) -> int | None:
        state = self._state
        while self._final is None:
            if not self._river_counted and all(
                len(tuple(state.get_board_cards(board))) == 5 for board in range(BOARDS)
            ):
                self._sync()
                self._river_counted = True
                for player in state.player_indices:
                    if state.statuses[player]:
                        self._events.append(HandEvent("prize_rivers_seen", player))
            if self._discarding:
                return self._discarding[0]
            if state.actor_index is not None:  # Betting: nothing can be dealt or shown now.
                return state.actor_index
            if state.can_deal_hole():
                state.deal_hole()
            elif state.can_burn_card():
                # The next street is about to be dealt: the discard may come first.
                if not self._start_discard():
                    state.burn_card()
            elif state.can_deal_board():
                state.deal_board()
            elif state.showdown_index is not None:
                if state.street_index == len(state.streets) - 1:
                    # The river's betting is over and the showdown is ours. Revealing to
                    # PokerKit would only make it judge hands it never pays.
                    if not self._start_discard():
                        self._settle()
                else:
                    # PokerKit's own reveal, which it wants before an all-in runout. It decides
                    # nothing: hands reach the other players only at the real showdown.
                    state.show_or_muck_hole_cards(True)
            elif not self._start_discard():
                if not (state.can_kill_hand() or state.can_push_chips()):
                    raise RuntimeError("The hand stopped somewhere it should not.")
                self._settle()
        return None

    def legal_actions(self) -> tuple[LegalAction, ...]:
        if self._discarding:
            # One card. The fallback, and an empty `cards`, discards the lowest card.
            return (LegalAction("discard", 1, 1),)
        state = self._state
        actor = state.actor_index
        assert actor is not None
        legal = []
        if state.can_fold():
            legal.append(LegalAction("fold"))
        if state.can_check_or_call():
            legal.append(LegalAction("check" if max(state.bets) == state.bets[actor] else "call"))
        # As `can_complete_bet_or_raise_to()`, which works both amounts out several times.
        low = state.min_completion_betting_or_raising_to_amount
        high = state.max_completion_betting_or_raising_to_amount
        if low is not None and high is not None and low <= high:
            legal.append(LegalAction("raise", low, high))
        return tuple(legal)

    def apply(self, action: Action) -> None:
        state = self._state
        if self._discarding:
            self._discard(action)
        elif action.kind == "fold":
            state.fold()
        elif action.kind in ("check", "call"):
            state.check_or_call()
        elif action.kind == "raise":
            state.complete_bet_or_raise_to(action.amount)
        else:
            raise ValueError(f"There is no {action.kind} action now.")

    def view(self, player: int) -> HandView:
        state = self._state
        self._sync()
        boards = [[repr(card) for card in state.get_board_cards(board)] for board in range(BOARDS)]
        discarding = bool(self._discarding)
        return HandView(
            cards=tuple(repr(card) for card in state.hole_cards[player]),
            board=tuple(boards[0]),
            pot=self._total - sum(state.stacks),
            to_call=0 if discarding else max(state.bets) - state.bets[player],
            stacks=tuple(state.stacks),
            bets=tuple(state.bets),
            folded=tuple(not status for status in state.statuses),
            shown=tuple(self._shown),
            variant={"boards": boards, "discarded": list(self._discarded[player])},
            phase="discard" if discarding else "betting",
        )

    def events(self) -> tuple[HandEvent, ...]:
        self._sync()
        return tuple(self._events)

    def sealed(self) -> tuple[HandEvent, ...]:
        return tuple(self._sealed)

    def dealt(self) -> tuple[tuple[str, ...], ...]:
        self._sync()
        return tuple(self._dealt)

    def stacks(self) -> tuple[int, ...]:
        return self._final if self._final is not None else tuple(self._state.stacks)

    def _start_discard(self) -> bool:
        """Begin the discard if it is due now: once, with each board at `discard_after` cards,
        while two or more players are still in the hand. Returns whether it began."""
        state = self._state
        contenders = [player for player in state.player_indices if state.statuses[player]]
        due = (
            not self._discard_started
            and len(contenders) > 1
            and len(tuple(state.get_board_cards(0))) == self._discard_after
        )
        if due:
            self._discard_started = True
            self._discarding.extend(contenders)
        return due

    def _discard(self, action: Action) -> None:
        if action.kind != "discard":
            raise ValueError("Every player still in the hand discards one card now.")
        state = self._state
        player = self._discarding[0]
        hole = state.hole_cards[player]
        if not action.cards:
            index = min(
                range(len(hole)), key=lambda i: (RANKS.index(repr(hole[i])[0]), repr(hole[i]))
            )
        elif len(action.cards) == 1 and 0 <= action.cards[0] < len(hole):
            index = action.cards[0]
        else:
            raise ValueError("Discard exactly one of your cards, by its index.")
        self._sync()  # Keep this event after everything PokerKit did before it.
        card = hole.pop(index)
        state.hole_card_statuses[player].pop(index)
        self._discarded[player] = (repr(card),)
        self._events.append(HandEvent("discard", player))
        self._sealed.append(HandEvent("kept", player, cards=tuple(map(repr, hole))))
        self._sealed.append(HandEvent("discarded", player, cards=(repr(card),)))
        self._discarding.popleft()

    def _settle(self) -> None:
        """Reveal the hands still in, split every pot between the boards, and end the hand."""
        self._sync()
        state = self._state
        players = len(state.stacks)
        contenders = [player for player in state.player_indices if state.statuses[player]]
        boards = [list(state.get_board_cards(board)) for board in range(BOARDS)]
        hands = {}
        if len(contenders) > 1:
            for player in contenders:
                self._shown[player] = tuple(repr(card) for card in state.hole_cards[player])
                self._events.append(HandEvent("show", player, cards=self._shown[player]))
                hands[player] = [strength([*state.hole_cards[player], *board]) for board in boards]
        won = [0] * players
        scoopers = set(contenders)
        contested = False
        for pot in state.pots:
            eligible = sorted(player for player in pot.player_indices if state.statuses[player])
            if len(eligible) == 1:
                won[eligible[0]] += pot.amount
                continue
            contested = True
            half, odd = divmod(pot.amount, BOARDS)
            for board in range(BOARDS):
                share = half + (odd if board == 0 else 0)
                best = max(hands[player][board] for player in eligible)
                winners = [player for player in eligible if hands[player][board] == best]
                scoopers.intersection_update(winners if len(winners) == 1 else ())
                each, extra = divmod(share, len(winners))
                # Odd chips go to the winners first after the button.
                for place, player in enumerate(winners):
                    won[player] += each + (1 if place < extra else 0)
        if contested and len(scoopers) == 1:
            self._events.append(HandEvent("prize_scoops", next(iter(scoopers))))
        # An uncalled bet is still in front of its player: PokerKit returns it only when it
        # pays the pots, which it never does here.
        stacks = [stack + bet for stack, bet in zip(state.stacks, state.bets, strict=True)]
        for player, amount in enumerate(won):
            if amount:
                stacks[player] += amount
                self._events.append(HandEvent("win", player, amount))
        if sum(stacks) != self._total:
            raise RuntimeError("The pots did not add up.")
        for player, stack in enumerate(stacks):
            self._events.append(HandEvent("stack", player, stack))
        self._final = tuple(stacks)

    def _sync(self) -> None:
        """Convert new public PokerKit operations. Deals and burns stay private."""
        state = self._state
        operations = state.operations
        for operation in operations[self._recorded :]:
            match operation:
                case HoleDealing(player_index=player, cards=cards):
                    self._dealt[player] += tuple(map(repr, cards))
                case AntePosting(player_index=player, amount=amount):
                    self._events.append(HandEvent("ante", player, amount))
                case BlindOrStraddlePosting(player_index=player, amount=amount):
                    self._events.append(HandEvent("blind", player, amount))
                case BoardDealing(cards=cards):
                    # `amount` names the board: 1 or 2.
                    first = set(state.get_board_cards(0))
                    board = 1 if all(card in first for card in cards) else 2
                    self._events.append(
                        HandEvent("board", amount=board, cards=tuple(map(repr, cards)))
                    )
                case Folding(player_index=player):
                    self._events.append(HandEvent("fold", player))
                case CheckingOrCalling(player_index=player, amount=amount):
                    self._events.append(HandEvent("call" if amount else "check", player, amount))
                case CompletionBettingOrRaisingTo(player_index=player, amount=amount):
                    self._events.append(HandEvent("raise", player, amount))
        self._recorded = len(operations)
