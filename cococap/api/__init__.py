"""The app's web API: a second front-end on the same game, next to the Discord screens.

Routes only call `cococap.services` (the rules live there, never here), the same way `cococap/screens/` does. The server runs
inside the bot's process (see `server.py`) so live state such as mining runs and the SQLite file are shared by both front-ends.
Plan: docs/plans/standalone-app.md.
"""

from cococap.api.app import create_app

__all__ = ["create_app"]
