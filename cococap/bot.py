import os
import time

import discord
from logging import getLogger

from discord.ext import commands, tasks
from pydis_core import BotBase, StartupError

from cococap import emojis, exts, glyphs
from cococap.api import server as api_server
from cococap.constants import DATABASE_PATH, DISABLED_EXTENSIONS
from cococap.db import Database, close_database, init_database
from cococap.services import activity, fishing
from cococap.ui.nav import stop_all_tickers
from utils import logs

log = getLogger("bot")

__all__ = ["Bot", "StartupError"]

STOPPED_AT_FILE = os.path.join(os.path.dirname(DATABASE_PATH), "stopped_at.txt")  # when the bot last shut down cleanly


class Bot(BotBase):
    async def setup_hook(self) -> None:
        # Logging first so everything below (including pydis_core) is captured.
        logs.setup()
        await super().setup_hook()

        # Database: a single SQLite file; Alembic creates/updates the tables at startup.
        try:
            await init_database(Database.from_path(DATABASE_PATH), migrate=True)
        except Exception as e:
            raise StartupError(e) from e
        log.info("Using database %s", DATABASE_PATH)

        # The bot's own (application) emojis, looked up by name everywhere else.
        await emojis.refresh(self)
        glyphs.install()  # plain unicode emoji in any message become our own icons on the way out

        await self._resume_timers()
        self.idle_sweep.start()

        # Load our own extensions using function from discord.py's own bot
        await self.load_extensions(exts)

        # The app's web API shares this process (and so the database and live runs); off unless API_ENABLED=1.
        self._api = None
        if api_server.enabled():
            server = api_server.build_server()
            self._api = (server, api_server.start(server))

    async def _resume_timers(self) -> None:
        """A restart must not use up a live fishing hallucination's window: push it back by the time the bot was down."""
        try:
            with open(STOPPED_AT_FILE) as f:
                stopped_at = float(f.read())
            log.info("Paused %s hallucination timers for the restart", await fishing.pause_treasure(stopped_at, time.time()))
            os.remove(STOPPED_AT_FILE)
        except FileNotFoundError:
            pass
        except Exception:  # noqa: BLE001 - never block startup
            log.exception("Could not resume timers")

    async def on_interaction(self, interaction: discord.Interaction) -> None:
        """Every command and button press says the player is around (see services/activity)."""
        try:
            await activity.touch(interaction.user.id)
        except Exception:  # noqa: BLE001 - tracking activity must never break a command
            log.exception("Could not record activity")

    @tasks.loop(minutes=10)
    async def idle_sweep(self) -> None:
        """Take players who have gone quiet out of their parties."""
        try:
            for k in await activity.sweep():
                log.info("Removed idle user %s from party %s%s", k.user_id, k.party_id, " (disbanded)" if k.disbanded else "")
        except Exception:  # noqa: BLE001
            log.exception("Idle party sweep failed")

    async def load_extension(self, name: str, *, package: str | None = None) -> None:
        if name in DISABLED_EXTENSIONS:
            log.info("Skipping disabled extension %s (not yet ported)", name)
            return
        try:
            await super().load_extension(name, package=package)
        except commands.NoEntryPointError:
            # Helper modules that live under exts/ (helpers under exts/) have no setup().
            log.info("%s has no setup(); treating it as a helper module, not an extension", name)

    async def close(self) -> None:
        self.idle_sweep.cancel()
        if getattr(self, "_api", None):
            await api_server.stop(*self._api)  # before the database closes, so no request is mid-query
        await stop_all_tickers()  # panels refreshing themselves must stop before the database goes away
        try:
            with open(STOPPED_AT_FILE, "w") as f:
                f.write(str(time.time()))
        except OSError:
            log.exception("Could not record the shutdown time")
        await super().close()
        await close_database()
