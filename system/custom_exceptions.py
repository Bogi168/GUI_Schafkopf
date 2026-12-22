class GameNotPlayableError(Exception):
    pass


class MoneyDistributionNotPossibleError(Exception):
    pass


class PlayerIsNotInPlayersListError(Exception):
    pass


class MatchAbandonedError(Exception):
    """The player wants a new match right away. A Renderer may raise it from
    any render_* or ask_* call while a match is running."""
