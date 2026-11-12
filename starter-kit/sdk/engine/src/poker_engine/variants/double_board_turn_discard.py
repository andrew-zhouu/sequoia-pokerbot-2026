"""Double-board hold'em with three hole cards; each player discards one before the river."""

import random

from poker_agent_protocol.game import BlindLevel

from poker_engine.variants._double_board import DoubleBoardDiscardHand
from poker_engine.variants._sealed import SealedLog


class DoubleBoardTurnDiscard:
    name = "double_board_turn_discard"
    title = "Pittsburgh"
    public_id = "pittsburgh"
    max_players = 10
    extension = SealedLog
    board_count = 2

    def deal(
        self, *, stacks: tuple[int, ...], blinds: BlindLevel, rng: random.Random
    ) -> DoubleBoardDiscardHand:
        # The turn puts a fourth card on each board; the discard follows its betting.
        return DoubleBoardDiscardHand(
            stacks=stacks, blinds=blinds, rng=rng, hole_cards=3, discard_after=4
        )


VARIANT = DoubleBoardTurnDiscard
