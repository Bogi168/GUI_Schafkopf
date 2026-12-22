"""Measures whether a change to the bots makes them stronger.

One bot of the working copy plays against three bots of an earlier git
revision:

    python3 -m benchmarks.bot_duel --baseline HEAD --deals 3000

Every deal is first played by four baseline bots and then once more per
seat with only that seat upgraded. The upgraded seat's result is compared
with what the baseline bot earned from the very same cards, which removes
the luck of the deal from the comparison.

``--part cards`` upgrades only the card play, so the bidding is identical in
all runs. ``--part bidding`` upgrades everything but the card play: which
game is chosen, doubling and shooting. Results are listed by the game and
role the baseline bot had; use ``--unit`` to leave out doubles, which make
rare expensive hands drown out everything else.

Games that are barred by default (such as Geier) are only allowed with ``--mode``.
Bots know games by their rank, so revisions from before a change of the ranks
don't work as baseline.
"""

from __future__ import annotations

import argparse
import inspect
import math
import random
import subprocess
import sys
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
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

# Everything the bots are made of, each after what it imports. Modules
# missing here would be shared by both sides, hiding changes to them.
_STRATEGY_MODULES = (
    "score_knowledge",
    "bot_strategy",
    "hand_simulation",
    "bidding_clues",
    "game_evaluation",
    "game_choice",
    "partner_suspicion",
    "lookahead",
    "shooting",
    "card_play_strategy",
    "Player",
)
_REPOSITORY = Path(__file__).resolve().parent.parent
_DEALS_PER_TASK = 10
# Gain.mode of a deal the baseline bots threw in.
NOT_PLAYED = "Not played"


class _SilentRenderer:
    """Accepts every render call and shows nothing."""

    def __getattr__(self, name: str) -> Callable[..., None]:
        return lambda *args, **kwargs: None


class _StrategyMixin:
    """Gives a Bot of any revision an exchangeable card play."""

    strategy: CardStrategy

    def get_card_play_decision(
        self,
        move_validator: Callable[[Card], bool],
        context: CardPlayContext | None = None,
    ) -> Card:
        player_cards: list[Card] = self.player_cards  # type: ignore[attr-defined]
        decision = self.strategy(
            player=self,
            legal_cards=[card for card in player_cards if move_validator(card)],
            context=context,
        )
        player_cards.remove(decision)
        return decision

    def ask_shoot(self, **kwargs: Any) -> bool:
        ask: Callable[..., bool] = super().ask_shoot  # type: ignore[misc]
        # Older revisions don't look at the table before shooting.
        if "context" not in inspect.signature(ask).parameters:
            kwargs.pop("context", None)
        # However much luck this uses up, the card play gets the same.
        state = random.getstate()
        decision = ask(**kwargs)
        random.setstate(state)
        return decision


@dataclass(frozen=True)
class Brain:
    """How a seat plays: the Bot class makes every decision except which card
    to play."""

    cards: CardStrategy
    bot: type[Bot] = Bot


@dataclass(frozen=True)
class PlayedDeal:
    mode: str
    # Which side each seat was on: "chooser", "partner" or "defender"
    # ("everyone" in Ramsch, where nobody chose the game).
    roles: list[str]
    money: list[int]
    doubles: int = 0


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


def load_brain(revision: str) -> Brain:
    """Loads the bots as they were in the given git revision."""

    subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}"],
        cwd=_REPOSITORY,
        check=True,
        capture_output=True,
    )
    names = [f"player_classes.{module}" for module in _STRATEGY_MODULES]
    current = {name: sys.modules.pop(name) for name in names if name in sys.modules}
    package = sys.modules["player_classes"]
    attributes = dict(vars(package))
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
        return Brain(
            cards=sys.modules["player_classes.card_play_strategy"].choose_card_to_play,
            bot=sys.modules["player_classes.Player"].Bot,
        )
    finally:
        for name in names:
            sys.modules.pop(name, None)
        sys.modules.update(current)
        vars(package).update(attributes)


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
    seed: int,
    brains: list[Brain],
    only_mode: str | None = None,
    extra_game: str | None = None,
) -> PlayedDeal | None:
    """Plays the deal belonging to ``seed`` with one brain per seat.
    Returns None if nobody played or it became another mode than
    ``only_mode``. ``extra_game`` may be played even if it is barred by
    default."""

    random.seed(seed)
    renderer: Any = _SilentRenderer()
    schafkopf = Schafkopf(
        renderer=renderer, base_price=10, call_price=20, alone_price=30
    )
    validator = schafkopf.game_decision_validator
    validator.barred_games = frozenset(
        game for game in validator.barred_games if game.name != extra_game
    )
    bots: list[Any] = []
    for seat, brain in enumerate(brains):
        bot_class = type("DuelBot", (_StrategyMixin, brain.bot), {})
        bot = bot_class(
            bot_name=f"Bot {seat + 1}",
            renderer=renderer,
            game_decision_validator=schafkopf.game_decision_validator,
        )
        bot.strategy = staticmethod(brain.cards)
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
    # However much luck the bidding used up, the card play gets the same.
    random.seed(seed)
    game.play_game()
    return PlayedDeal(
        mode=game.name,
        roles=[_role(bot, game) for bot in bots],
        money=[bot.money for bot in bots],
        doubles=game.amount_game_value_doubles,
    )


def duel(
    seeds: range,
    candidate: Brain,
    baseline: Brain,
    only_mode: str | None = None,
    in_units: bool = False,
) -> list[Gain]:
    """The candidate's gain for every deal the baseline bots play. With
    ``in_units`` the doubles are left out of the results."""

    def result(deal: PlayedDeal | None, seat: int) -> float:
        if deal is None:
            return 0.0
        return deal.money[seat] / (2**deal.doubles if in_units else 1)

    results: list[Gain] = []
    for seed in seeds:
        reference = play_deal(seed, [baseline] * 4, only_mode, only_mode)
        if reference is None and only_mode is not None:
            continue
        by_role: dict[str, list[float]] = defaultdict(list)
        for seat in range(4):
            brains = [baseline] * 4
            brains[seat] = candidate
            played = play_deal(seed, brains, extra_game=only_mode)
            role = reference.roles[seat] if reference else "everyone"
            by_role[role].append(result(played, seat) - result(reference, seat))
        results.append(
            Gain(
                mode=reference.mode if reference else NOT_PLAYED,
                by_role={
                    role: sum(gains) / len(gains) for role, gains in by_role.items()
                },
                overall=sum(map(sum, by_role.values())) / 4,
            )
        )
    return results


def pick_part(part: str, candidate: Brain, baseline: Brain) -> Brain:
    """The baseline bot with only ``part`` of it upgraded."""

    return Brain(
        cards=baseline.cards if part == "bidding" else candidate.cards,
        bot=baseline.bot if part == "cards" else candidate.bot,
    )


_task: Callable[[range], list[Gain]]


def _init_worker(revision: str, part: str, only_mode: str | None, units: bool) -> None:
    global _task
    baseline = load_brain(revision)
    candidate = pick_part(part, Brain(choose_card_to_play), baseline)
    _task = partial(
        duel,
        candidate=candidate,
        baseline=baseline,
        only_mode=only_mode,
        in_units=units,
    )


def _duel_task(seeds: range) -> list[Gain]:
    return _task(seeds)


def run_duel(
    revision: str,
    deals: int,
    first_seed: int = 0,
    only_mode: str | None = None,
    part: str = "all",
    in_units: bool = False,
) -> list[Gain]:
    end = first_seed + deals
    tasks = [
        range(start, min(start + _DEALS_PER_TASK, end))
        for start in range(first_seed, end, _DEALS_PER_TASK)
    ]
    # A failing worker initializer is restarted forever, so let a bad
    # revision fail here first.
    load_brain(revision)
    with Pool(
        initializer=_init_worker, initargs=(revision, part, only_mode, in_units)
    ) as pool:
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
    parser.add_argument("--part", choices=("all", "cards", "bidding"), default="all")
    parser.add_argument("--unit", action="store_true", help="leave out doubles")
    parser.add_argument("--mode", help="only count deals of this mode, e.g. Wenz")
    args = parser.parse_args()
    gains = run_duel(
        args.baseline, args.deals, args.first_seed, args.mode, args.part, args.unit
    )
    print(report(gains))


if __name__ == "__main__":
    main()
