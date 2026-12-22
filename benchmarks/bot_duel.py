"""Measures whether a change to the bots' card play makes them stronger.

One bot plays the working copy's card-play strategy against three bots
playing the strategy of an earlier git revision:

    python3 -m benchmarks.bot_duel --baseline HEAD --deals 3000

Every deal is first played by four baseline bots and then once more per
seat with only that seat upgraded. The upgraded seat's result is compared
with what the baseline bot earned from the very same cards, which removes
the luck of the deal from the comparison. The bidding is identical in all
runs, so the difference is down to the cards played.
"""

from __future__ import annotations

import argparse
import math
import random
import subprocess
import sys
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any

from player_classes.Player import Bot
from player_classes.card_play_strategy import choose_card_to_play
from schafkopf_classes.Schafkopf import Schafkopf

if TYPE_CHECKING:
    from card_classes.Cards import Card
    from game_classes.Game import Game
    from player_classes.card_play_strategy import CardPlayContext

CardStrategy = Callable[..., "Card"]

# Everything the card play is made of, each after what it imports. Modules
# missing here would be shared by both sides, hiding changes to them.
_STRATEGY_MODULES = (
    "score_knowledge",
    "hand_simulation",
    "partner_suspicion",
    "lookahead",
    "card_play_strategy",
)
_REPOSITORY = Path(__file__).resolve().parent.parent
_DEALS_PER_TASK = 10


class _SilentRenderer:
    """Accepts every render call and shows nothing."""

    def __getattr__(self, name: str) -> Callable[..., None]:
        return lambda *args, **kwargs: None


class _DuelBot(Bot):
    """A Bot whose card play comes from an exchangeable strategy."""

    strategy: CardStrategy

    def get_card_play_decision(
        self,
        move_validator: Callable[[Card], bool],
        context: CardPlayContext | None = None,
    ) -> Card:
        decision = self.strategy(
            player=self,
            legal_cards=[card for card in self.player_cards if move_validator(card)],
            context=context,
        )
        self.player_cards.remove(decision)
        return decision


@dataclass(frozen=True)
class PlayedDeal:
    mode: str
    # Which side each seat was on: "chooser", "partner" or "defender"
    # ("everyone" in Ramsch, where nobody chose the game).
    roles: list[str]
    money: list[int]


@dataclass(frozen=True)
class Gain:
    """Cents the candidate won over the baseline on one deal, by role."""

    mode: str
    by_role: dict[str, float]
    overall: float


def mean_and_margin(values: list[float]) -> tuple[float, float]:
    """The mean and the half-width of its 95% confidence interval."""

    mean = sum(values) / len(values)
    if len(values) < 2:
        return mean, math.inf
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    return mean, 1.96 * math.sqrt(variance / len(values))


def load_strategy(revision: str) -> CardStrategy:
    """Loads choose_card_to_play as it was in the given git revision."""

    subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}"],
        cwd=_REPOSITORY,
        check=True,
        capture_output=True,
    )
    names = [f"player_classes.{module}" for module in _STRATEGY_MODULES]
    current = {name: sys.modules.pop(name) for name in names if name in sys.modules}
    try:
        for name in names:
            path = f"{name.replace('.', '/')}.py"
            shown = subprocess.run(
                ["git", "show", f"{revision}:{path}"],
                cwd=_REPOSITORY,
                capture_output=True,
                text=True,
            )
            if shown.returncode:
                continue  # The module didn't exist yet.
            module = ModuleType(name)
            # The old modules import each other from here.
            sys.modules[name] = module
            exec(compile(shown.stdout, f"{revision}:{path}", "exec"), module.__dict__)
        return sys.modules["player_classes.card_play_strategy"].choose_card_to_play
    finally:
        for name in names:
            sys.modules.pop(name, None)
        sys.modules.update(current)


def _role(bot: Bot, game: Game) -> str:
    chooser = getattr(game, "game_chooser", None)
    if chooser is None:
        return "everyone"
    if bot is chooser:
        return "chooser"
    if game.player_teams[bot] is game.player_teams[chooser]:
        return "partner"
    return "defender"


def play_deal(
    seed: int, strategies: list[CardStrategy], only_mode: str | None = None
) -> PlayedDeal | None:
    """Plays the deal belonging to ``seed`` with one strategy per seat.
    Returns None if nobody played or it became another mode than
    ``only_mode``."""

    random.seed(seed)
    renderer: Any = _SilentRenderer()
    schafkopf = Schafkopf(
        renderer=renderer, base_price=10, call_price=20, alone_price=30
    )
    bots: list[_DuelBot] = []
    for seat, strategy in enumerate(strategies):
        bot = _DuelBot(
            bot_name=f"Bot {seat + 1}",
            renderer=renderer,
            game_decision_validator=schafkopf.game_decision_validator,
        )
        bot.strategy = strategy
        bots.append(bot)
    schafkopf.players = list(bots)
    schafkopf.starter = bots[0]

    schafkopf.prepare_players()
    schafkopf.prepare_cards()
    for player in schafkopf.players:
        if player.ask_want_choose_game(
            players_who_want_to_play_count=len(schafkopf.game_choosers)
        ):
            schafkopf.game_choosers.append(player)
    game = schafkopf.players_choose_game()
    if game is None or only_mode not in (None, game.name):
        return None
    game.play_game()
    return PlayedDeal(
        mode=game.name,
        roles=[_role(bot, game) for bot in bots],
        money=[bot.money for bot in bots],
    )


def duel(
    seeds: range,
    candidate: CardStrategy,
    baseline: CardStrategy,
    only_mode: str | None = None,
) -> list[Gain]:
    """The candidate's gain for every deal that was played."""

    results: list[Gain] = []
    for seed in seeds:
        reference = play_deal(seed, [baseline] * 4, only_mode)
        if reference is None:
            continue
        by_role: dict[str, list[int]] = defaultdict(list)
        for seat in range(4):
            strategies = [baseline] * 4
            strategies[seat] = candidate
            played = play_deal(seed, strategies)
            assert played is not None
            by_role[reference.roles[seat]].append(
                played.money[seat] - reference.money[seat]
            )
        results.append(
            Gain(
                mode=reference.mode,
                by_role={
                    role: sum(gains) / len(gains) for role, gains in by_role.items()
                },
                overall=sum(map(sum, by_role.values())) / 4,
            )
        )
    return results


_baseline: CardStrategy


_only_mode: str | None


def _init_worker(revision: str, only_mode: str | None) -> None:
    global _baseline, _only_mode
    _baseline = load_strategy(revision)
    _only_mode = only_mode


def _duel_task(seeds: range) -> list[Gain]:
    return duel(seeds, choose_card_to_play, _baseline, _only_mode)


def run_duel(
    revision: str, deals: int, first_seed: int = 0, only_mode: str | None = None
) -> list[Gain]:
    end = first_seed + deals
    tasks = [
        range(start, min(start + _DEALS_PER_TASK, end))
        for start in range(first_seed, end, _DEALS_PER_TASK)
    ]
    # A failing worker initializer is restarted forever, so let a bad
    # revision fail here first.
    load_strategy(revision)
    with Pool(initializer=_init_worker, initargs=(revision, only_mode)) as pool:
        return [
            gain
            for task_result in pool.imap_unordered(_duel_task, tasks)
            for gain in task_result
        ]


def report(gains: list[Gain]) -> str:
    """The gain overall, per game mode and per role within each mode."""

    def line(name: str, values: list[float]) -> str:
        mean, margin = mean_and_margin(values)
        return f"{name:<20} {len(values):>7} deals  {mean:+.3f} ± {margin:.3f}"

    if not gains:
        return "No hand was played."
    lines = ["Cents per hand (95% confidence)", line("All", [g.overall for g in gains])]
    by_mode: dict[str, list[Gain]] = defaultdict(list)
    for gain in gains:
        by_mode[gain.mode].append(gain)
    for mode, mode_gains in sorted(by_mode.items(), key=lambda item: -len(item[1])):
        lines.append(line(mode, [gain.overall for gain in mode_gains]))
        for role in ("chooser", "partner", "defender"):
            values = [g.by_role[role] for g in mode_gains if role in g.by_role]
            if values:
                lines.append(line(f"  {role}", values))
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--baseline", default="HEAD", help="git revision to beat")
    parser.add_argument("--deals", type=int, default=3_000)
    parser.add_argument("--first-seed", type=int, default=0)
    parser.add_argument("--mode", help="only count deals of this mode, e.g. Wenz")
    args = parser.parse_args()
    print(report(run_duel(args.baseline, args.deals, args.first_seed, args.mode)))


if __name__ == "__main__":
    main()
