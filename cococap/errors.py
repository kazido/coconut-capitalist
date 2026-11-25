"""Player-facing errors: the message is written for the player and shown to them as-is (the API answers 400 with it)."""


class GameRuleError(Exception):
    """A game rule was broken (not enough bits, wrong tool, on cooldown ...). Anything else is treated as a bug."""


class CustomError(GameRuleError):
    """A player-facing error with an optional title and footer (parties use it)."""

    def __init__(self, message, title=None, footer=None):
        super().__init__(message)
        self.title = title
        self.footer = footer
