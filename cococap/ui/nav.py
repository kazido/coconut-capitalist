"""One message, many screens.

``/play`` opens a single message (a Components V2 ``LayoutView``). Every screen is a small class that
returns a ``Page`` (title + body components); the ``Navigator`` wraps it in a panel, adds the
Home / Back buttons and the "go to..." menu, and swaps the page in place. A screen never has to
think about navigation, so no screen can be a dead end.
"""

import asyncio
import io
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import ClassVar

import discord
from discord import ui

from cococap.errors import CustomError, GameRuleError
from cococap.services import community, dungeon, trade
from cococap.user import InsufficientFunds, User

from .components import button, row, sep, text
from cococap import emojis

log = logging.getLogger(__name__)

BLURPLE = 0x5865F2
TICKER_TASK = "nav-ticker"  # the name of every panel's self-refresh task
TICK_EDIT_TIMEOUT = 2.0  # seconds a self-refresh may take to reach Discord before it is skipped


_LIVE: dict[int, "Navigator"] = {}  # player id -> their open /play menu (one at a time)
_REPLACE_LOCK = asyncio.Lock()  # serialises the "delete the old menu, remember the new one" step


def _menu_key(user_id: int) -> str:
    return f"menu:{user_id}"


async def poke(user_id: int) -> None:
    """Redraw a player's open menu right now if it is on a live page (Home, Trade, Combat, Dungeon, Fight): so a trade request or a party member's dungeon move shows without them clicking."""
    nav = _LIVE.get(user_id)
    if nav is None or nav.message is None or nav.is_finished() or nav.screen is None or nav.screen.id not in ("home", "trade", "combat", "dungeon", "fight") or nav._lock.locked():
        return
    try:
        async with nav._lock:
            await nav._render()
            await asyncio.wait_for(nav._push(), TICK_EDIT_TIMEOUT)
    except Exception:  # a missed redraw is fine: the next click or tick shows it
        log.debug("could not refresh the menu of %s", user_id, exc_info=True)


def _on_trade_ask(recipient_id: int) -> None:
    try:
        asyncio.get_running_loop().create_task(poke(recipient_id))
    except RuntimeError:  # no event loop (plain tests)
        pass


trade.add_listener(_on_trade_ask)


def _on_dungeon_change(member_id: int) -> None:
    try:
        asyncio.get_running_loop().create_task(poke(member_id))
    except RuntimeError:  # no event loop (plain tests)
        pass


dungeon.add_listener(_on_dungeon_change)


async def stop_all_tickers() -> None:
    """Cancel every panel's self-refresh and wait until each has really finished. Call this before closing the
    database: a refresh cancelled in the middle of a query would otherwise wait forever on a closed connection."""
    tasks = [t for t in asyncio.all_tasks() if t.get_name() == TICKER_TASK]
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


@dataclass
class Page:
    title: str
    body: list[ui.Item]
    accent: int = BLURPLE
    files: list[tuple[str, bytes]] = field(default_factory=list)  # (filename, bytes) pictures the body points at: attachment://<filename>


Handler = Callable[[discord.Interaction], Awaitable[None]]


@dataclass
class Result:
    """What happened when you won or lost something: shown on its own screen, so it is not missed at the top of the
    page you were playing on. A screen sets ``self.result = Result(...)`` and redraws; the hub does the rest."""

    title: str  # "You caught a Cod!"
    lines: list[str] = field(default_factory=list)  # markdown, one block each
    emoji: str = field(default_factory=lambda: emojis.icon("party", "🎉"))
    accent: int = BLURPLE
    again: Handler | None = None  # "do it again": a handler of the screen it came from
    again_label: str = "Again"
    back: Handler | None = None  # what "Continue" does (default: back to the screen it came from)
    back_label: str = "Continue"
    live: Callable[[], tuple[list[str], bool]] | None = None  # (extra lines for now, keep redrawing?): fading numbers...
    actions: list[tuple[str, str, Handler]] = field(default_factory=list)  # extra buttons: (label, emoji, handler of the origin screen)
    again_locked: bool = False  # Again greyed out until a timed event on this screen (the scarab) is dealt with
    rare: list = field(default_factory=list)  # rare finds (popup.sorted_finds): listed on this screen (and shared with its Share button)
    progress: str | None = None  # the "you and your pet" level and bar line, filled in by the navigator


async def report_error(interaction: discord.Interaction, error: Exception, where: str) -> None:
    """Tell the player what went wrong: rule violations verbatim, anything else generically."""
    if isinstance(error, (GameRuleError, CustomError)):
        message = str(error) or "That didn't work."
    elif isinstance(error, InsufficientFunds):
        message = "You don't have enough bits for that."
    else:
        log.error("Error in %s", where, exc_info=error)
        message = "Something went wrong on my end. It has been logged."
    send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
    await send(message, ephemeral=True)


class Screen:
    """Base class for a screen. Subclasses set the class attributes and implement ``build``."""

    id: ClassVar[str] = ""
    label: ClassVar[str] = ""
    emoji: ClassVar[str] = ""
    description: ClassVar[str] = ""
    links: ClassVar[tuple[str, ...]] = ()  # screens this one can open (checked by a test)
    # Redraw the panel by itself every this many seconds while it is showing (for things other players change,
    # like the community tree). None = only redraw when the player clicks.
    refresh_every: float | None = None

    def __init__(self, nav: "Navigator"):
        self.nav = nav
        self.note: str | None = None  # shown once at the top of the next render
        self.result: Result | None = None  # set it to show a win/loss screen at the next redraw

    @property
    def user(self) -> User:
        return self.nav.user

    @property
    def locked(self) -> bool:
        """True while leaving would abandon something (a live game): Home/Back are disabled."""
        return False

    @property
    def hides_nav(self) -> bool:
        """True while the page has its own leave button (a tree, a line in the water, a live mine): the Home/Back row is
        left off entirely instead of shown disabled. It should only be True while ``locked`` is."""
        return False

    async def on_abandon(self) -> None:
        """Called if the hub times out while this screen is showing (settle any live game)."""

    async def build(self) -> Page:
        raise NotImplementedError

    # conveniences for handlers ---------------------------------------------------------------
    async def refresh(self, interaction: discord.Interaction, note: str | None = None) -> None:
        self.note = note
        await self.nav.refresh(interaction)

    async def go(self, interaction: discord.Interaction, screen_id: str, **state) -> None:
        await self.nav.show(interaction, screen_id, **state)

    def note_block(self) -> list[ui.Item]:
        from cococap.services import activity

        found = activity.pop_notices(self.nav.user.id)
        if found:
            self.note = "\n".join(filter(None, [self.note, *found]))
        if not self.note:
            return []
        note, self.note = self.note, None
        return [text(f"> {note}")]


class Navigator(ui.LayoutView):
    """The hub message. Holds the path down from Home (Back = up one level) and swaps screens in place."""

    def __init__(self, owner: discord.abc.User, user: User, screens: dict[str, type[Screen]], *, timeout: float = 300):
        super().__init__(timeout=timeout)
        self.owner, self.user, self.screens = owner, user, screens
        self.stack: list[str] = []
        self.screen: Screen | None = None
        self.message: discord.Message | discord.InteractionMessage | None = None
        self.client: discord.Client | None = None  # set when the hub is opened (to look other players up)
        self._names: dict[int, str] = {}
        self._lock = asyncio.Lock()  # one redraw at a time (a click and the self-refresh must not interleave)
        self._ticker: asyncio.Task | None = None
        self._pending_edit: asyncio.Future | None = None  # a self-refresh edit still on its way to Discord (see _push)
        # The last result page that was built but may never have reached the player (a self-refresh whose edit failed because the message was too
        # old, say). It stays here until an edit succeeds, and the next click shows it first, so what you were paid is never paid without being seen.
        self._unsent: Result | None = None
        self._files: list[tuple[str, bytes]] = []  # the current page's pictures (Page.files)
        # Pictures already on the message, by filename: (hash of the bytes sent, the Discord attachment). An edit that shows the same
        # picture again keeps that attachment instead of uploading it again (re-uploading the map on every click made it slow).
        self._uploaded: dict[str, tuple[int, discord.Attachment]] = {}
        self._levels: dict[str, int] | None = None  # skill levels at the last look, for the level-up notification

    async def name_of(self, user_id: int) -> str:
        """A player's display name, without mentioning (pinging) them."""
        if user_id == self.owner.id:
            return self.owner.display_name
        if user_id not in self._names:
            name = None
            if self.client is not None:
                try:
                    found = self.client.get_user(user_id) or await self.client.fetch_user(user_id)
                    name = found.display_name
                except discord.HTTPException:
                    pass
            self._names[user_id] = name or f"Player {str(user_id)[-4:]}"
        return self._names[user_id]

    # ---- navigation -------------------------------------------------------------------------
    async def open(self, interaction: discord.Interaction, screen_id: str, **state) -> None:
        """Send the hub as a new message, starting on `screen_id`."""
        if screen_id != "home" and "home" in self.screens:
            self.stack = ["home"]  # so Back from a shortcut lands on the home page
        self.client = interaction.client
        await self._enter(screen_id, push=True, **state)
        files = self._attachments()
        await interaction.response.send_message(view=self, **({"files": files} if files else {}))
        self._unsent = None
        self.message = await interaction.original_response()
        self._remember(self.message)
        await self._replace_old_menu(interaction)
        self._restart_ticker()

    async def _replace_old_menu(self, interaction: discord.Interaction) -> None:
        """One menu per player: delete the one they had open before (also across a bot restart: its message id is stored), and remember this one."""
        async with _REPLACE_LOCK:  # two commands typed fast must not both see the same "old" menu and leave each other open
            await self._replace_old_menu_locked(interaction)

    async def _replace_old_menu_locked(self, interaction: discord.Interaction) -> None:
        try:
            old = _LIVE.get(self.owner.id)
            if old is not None and old is not self:
                await old.close_menu()
            stored = await community.read(_menu_key(self.owner.id), {})
            old_id = old.message.id if old is not None and old.message is not None else None
            # The stored menu goes too whenever it is not this one or the one just closed: a menu left over from before a restart,
            # or one that fell out of _LIVE (it has no Navigator any more, so delete its message by id).
            orphan = bool(stored) and stored.get("message") not in (self.message.id, old_id)
            if orphan:
                try:
                    await interaction.client.get_partial_messageable(stored["channel"]).get_partial_message(stored["message"]).delete()
                except discord.HTTPException as error:
                    log.info("stored menu %s of %s not deleted: %s", stored.get("message"), self.owner.id, error)
            log.info("menu %s opened for %s: closed live menu %s, stored menu %s%s", self.message.id, self.owner.id, old_id,
                     stored.get("message"), " (deleted)" if orphan else "")
            _LIVE[self.owner.id] = self
            mine = {"channel": self.message.channel.id, "message": self.message.id}
            await community.update(_menu_key(self.owner.id), {}, lambda data: (data.clear(), data.update(mine)))
        except Exception:  # never break /play over housekeeping
            log.exception("could not replace the old menu")

    async def close_menu(self) -> None:
        """Take this menu away: stop it and delete its message."""
        self.stop()
        if self._ticker is not None:
            self._ticker.cancel()
        if _LIVE.get(self.owner.id) is self:
            del _LIVE[self.owner.id]
        if self.message is not None:
            try:
                await self.message.delete()
            except discord.HTTPException:
                # The message came from an interaction, so .delete() goes through that interaction's webhook token, which Discord
                # expires after 15 minutes: a menu in use longer than that would survive. Delete it with the bot's own token instead.
                if self.client is not None:
                    try:
                        await self.client.get_partial_messageable(self.message.channel.id).get_partial_message(self.message.id).delete()
                    except discord.HTTPException as error:
                        log.info("old menu %s of %s not deleted: %s", self.message.id, self.owner.id, error)

    def _attachments(self) -> list[discord.File | discord.Attachment]:
        """The current page's pictures: the attachment already on the message when it is the same picture, else a fresh
        discord.File (a File is used up once it is sent)."""
        out: list[discord.File | discord.Attachment] = []
        for name, data in self._files:
            kept = self._uploaded.get(name)
            out.append(kept[1] if kept and kept[0] == hash(data) else discord.File(io.BytesIO(data), filename=name))
        return out

    def _remember(self, sent, files: list[tuple[str, bytes]] | None = None) -> None:
        """Note the attachments of the message Discord sent back, so the next edit can keep them (see _uploaded).
        `sent` is a Message, or an interaction callback response holding one; anything else just forgets (next edit uploads)."""
        message = getattr(sent, "resource", sent)
        attachments = getattr(message, "attachments", None)
        if not isinstance(attachments, list):
            self._uploaded = {}
            return
        data = dict(self._files if files is None else files)  # (a background edit passes what it sent: the page may have moved on)
        self._uploaded = {a.filename: (hash(data[a.filename]), a) for a in attachments
                          if isinstance(a, discord.Attachment) and a.filename in data}

    async def _respond(self, interaction: discord.Interaction) -> None:
        """Answer a click by showing the new panel. If Discord won't take the answer any more (the click was
        acknowledged too late, so "this interaction failed"), the game state has already changed, so show the new panel
        by editing the message directly instead of leaving the player staring at a stale one."""
        try:
            self._remember(await interaction.response.edit_message(view=self, attachments=self._attachments()))
            self._unsent = None  # (level-ups are not a popup any more: _render opens the Level up! screen)
        except (discord.NotFound, discord.InteractionResponded) as error:
            log.warning("interaction response failed (%s); editing the message directly", error)
            if self.message is None:
                raise
            try:
                self._remember(await self.message.edit(view=self, attachments=self._attachments()))
                self._unsent = None
            except discord.HTTPException:
                raise error from None

    async def show(self, interaction: discord.Interaction, screen_id: str, *, push: bool = True, **state) -> None:
        async with self._lock:
            await self._enter(screen_id, push=push, **state)
            await self._respond(interaction)
        self._restart_ticker()

    async def refresh(self, interaction: discord.Interaction) -> None:
        async with self._lock:
            await self._render()
            await self._respond(interaction)
        self._restart_ticker()  # a screen can switch its self-refresh on or off as its state changes

    async def update(self, interaction: discord.Interaction) -> None:
        """Redraw again after the first response was used (for animations: keep it to ~1 per second)."""
        async with self._lock:
            await self._render()
            self._remember(await interaction.edit_original_response(view=self, attachments=self._attachments()))
            self._unsent = None

    # ---- self-refresh -------------------------------------------------------------------------------
    async def stop_ticker(self) -> None:
        """Stop this panel's self-refresh and wait for it to finish."""
        task, self._ticker = self._ticker, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _push(self) -> bool:
        """Send the current panel to Discord for a self-refresh. Returns False if an earlier refresh is still in flight (this one is skipped).

        A slow edit must NOT be cancelled: Discord may still apply it, and discord.py only learns the new button ids once the request finishes.
        A cancelled edit leaves the message showing buttons the bot no longer recognises, so every click on them ends in "didn't respond".
        So a slow edit keeps running in the background (the next refresh waits for it) and we only stop waiting for it."""
        if self._pending_edit is not None and not self._pending_edit.done():
            return False
        sent_files = list(self._files)
        task = self._pending_edit = asyncio.ensure_future(self.message.edit(view=self, attachments=self._attachments()))

        def settled(done: asyncio.Future) -> None:
            if not done.cancelled() and done.exception() is None:
                self._unsent = None
                self._remember(done.result(), sent_files)
            elif not done.cancelled() and not isinstance(done.exception(), discord.HTTPException):
                log.error("self-refresh edit failed", exc_info=done.exception())

        task.add_done_callback(settled)
        await asyncio.wait_for(asyncio.shield(task), TICK_EDIT_TIMEOUT)
        return True

    def _restart_ticker(self) -> None:
        """(Re)start the timer that redraws the current screen, if it asks for one."""
        if self._ticker is not None:
            self._ticker.cancel()
            self._ticker = None
        screen = self.screen
        if screen is not None and screen.refresh_every and self.message is not None and not self.is_finished():
            self._ticker = asyncio.create_task(self._tick(screen, screen.refresh_every), name=TICKER_TASK)

    async def _tick(self, screen: Screen, seconds: float) -> None:
        try:
            while self.screen is screen and not self.is_finished():
                await asyncio.sleep(screen.refresh_every or seconds)  # (a screen may speed itself up, e.g. a countdown)
                if self._lock.locked():
                    continue  # the player just clicked: never make their click wait for a redraw
                async with self._lock:
                    if self.screen is not screen:
                        return
                    await self._render()
                    if self.screen is not screen:  # it turned into a result page: that has its own redraw timer
                        self._ticker = None
                        self._restart_ticker()
                        await self._push()
                        return
                    try:
                        # (a slow edit, e.g. waiting out a rate limit, must not hold up the next click)
                        await self._push()
                    except asyncio.TimeoutError:
                        log.warning("self-refresh of %s was too slow; skipping this one", screen.id)
                    if not screen.refresh_every:
                        return  # the screen no longer needs redrawing (e.g. the line is out of the water)
        except (discord.HTTPException, asyncio.CancelledError):
            pass  # the message is gone, or its 15-minute edit window closed: the next click revives the panel
        except Exception:
            log.exception("self-refresh of %s failed", screen.id)

    async def redraw_by_itself(self, change: Callable[[], "Screen | None"]) -> None:
        """Redraw the panel without a click, e.g. when a timer on the page runs out (the scarab's scroll).
        `change` runs under the lock; it returns the screen to draw, or None when there is nothing to redraw."""
        if self.message is None or self.is_finished():
            return
        async with self._lock:
            screen = change()
            if screen is None:
                return
            self.screen = screen
            try:
                await self._render()
                await self._push()
            except (discord.HTTPException, asyncio.TimeoutError):
                pass  # the message is gone or slow: the next click shows the new state anyway
        self._restart_ticker()

    async def back(self, interaction: discord.Interaction) -> None:
        if len(self.stack) > 1:
            self.stack.pop()
        await self.show(interaction, self.stack[-1], push=False)

    async def _enter(self, screen_id: str, *, push: bool, **state) -> None:
        if screen_id not in self.screens:
            raise KeyError(f"unknown screen {screen_id!r}")
        self.screen = self.screens[screen_id](self)
        for key, value in sorted(state.items(), key=lambda item: item[0] != "tab"):  # e.g. open the leaderboard on a chosen category (tab first: a tab host's pane takes the rest)
            setattr(self.screen, key, value)
        if push:
            # The stack is the way DOWN from Home, so Back goes UP one level, not "undo the last click". Opening a screen that is already on the way
            # down (a Back-like link, or hopping between two pages of the same skill) cuts the path back to it instead of piling a second copy on.
            if screen_id in self.stack:
                del self.stack[self.stack.index(screen_id) + 1:]
            else:
                self.stack.append(screen_id)
        await self._render()

    # ---- rendering --------------------------------------------------------------------------
    async def _render(self) -> None:
        screen = self.screen
        await self.user.refresh()  # every render shows current data
        if self._levels is None:  # the first look: levels to compare against, no notification yet
            from .levelup import snapshot

            self._levels = await snapshot(self.user)
        page = await screen.build()
        if screen.result is None and self._unsent is not None and not isinstance(screen, ResultScreen):
            screen.result = self._unsent  # a result the player never got to see (its message could not be edited): show it now
        if screen.result is not None:  # a win or a loss: show what happened on a page of its own first
            result, screen.result = screen.result, None
            self._unsent = result
            from .levelup import progress_line, tag_pet_xp  # local import: levelup needs the finished ui package

            result.lines = await tag_pet_xp(self.user, screen.id, result.lines)
            result.progress = await progress_line(self.user, screen.id)
            screen = self.screen = ResultScreen(self, result, screen)
            page = await screen.build()
        if not isinstance(screen, LevelUpScreen):  # a level went up: its own screen first, then Continue shows this one
            from .levelup import rewards

            gained, pets_up, self._levels = await rewards(self.user, self._levels)
            if gained or pets_up:
                screen = self.screen = LevelUpScreen(self, gained, pets_up, screen)
                page = await screen.build()
        self._files = list(page.files)  # a page without pictures clears the last one on the next edit
        self._swap_items()
        controls = [] if getattr(screen, "hides_nav", False) else [self._controls()]
        header = f"## {screen.emoji} {page.title}".strip()
        self.add_item(
            ui.Container(
                text(header),
                sep(),
                *page.body,
                *([sep(), *controls] if controls else []),
                accent_colour=discord.Colour(page.accent),
            )
        )

    def _swap_items(self) -> None:
        """Drop the old items WITHOUT detaching them from this view.

        `clear_items()` sets every old item's view to None. Until Discord applies the edit, a fast second click
        still carries the old button's id; discord.py then logs "View interaction referencing unknown view" and
        throws the click away. Keeping the old items attached lets that click run (the handlers are tolerant of
        stale clicks), and the new items replace them in the store once the edit is sent.
        """
        self._children.clear()
        self._total_children = 0

    def _controls(self) -> ui.ActionRow:
        locked = self.screen.locked
        return row(
            button("Home", emoji=emojis.icon('home', '🏠'), on_click=self._on_home, disabled=locked or self.screen.id == "home"),
            button("Back", emoji=emojis.icon('prev', '⬅️'), on_click=self.back, disabled=locked or len(self.stack) <= 1),
        )

    async def _on_home(self, interaction: discord.Interaction) -> None:
        self.stack = ["home"]
        await self.show(interaction, "home", push=False)

    # ---- safety -----------------------------------------------------------------------------
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner.id:
            return True
        await interaction.response.send_message("This isn't your menu. Use /play to open your own.", ephemeral=True)
        return False

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: ui.Item) -> None:
        await report_error(interaction, error, self.screen.id if self.screen else "?")

    async def on_timeout(self) -> None:
        if _LIVE.get(self.owner.id) is self:
            del _LIVE[self.owner.id]
        if self._ticker is not None:
            self._ticker.cancel()
        if self.screen is not None:
            try:
                await self.screen.on_abandon()
            except Exception:
                log.exception("on_abandon failed for %s", self.screen.id)
        if self.message is not None:
            try:  # an expired menu is removed rather than left with dead buttons
                await self.message.delete()
                return
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass
            except Exception:
                log.exception("could not delete the expired menu")
        for child in self.walk_children():
            if isinstance(child, (ui.Button, ui.Select)):
                child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self, attachments=self._attachments())
            except discord.HTTPException:
                pass


class LevelUpScreen(Screen):
    """Every level-up gets a page of its own (docs/plans/levelup-rewards.md): each skill that went up with what it paid (bits, stats,
    items, parts, mastery points) and what it opened, plus the active pet. Continue shows the page the click led to."""

    id = "levelup"
    label = "Level up!"

    def __init__(self, nav: "Navigator", gained: list, pet_lines: list[str], origin: Screen):
        super().__init__(nav)
        self.gained, self.pet_lines, self.origin = gained, pet_lines, origin
        self.emoji = emojis.ui("star", "🎉")

    @property
    def locked(self) -> bool:
        return True

    async def on_abandon(self) -> None:
        await self.origin.on_abandon()

    async def build(self) -> Page:
        from .levelup import reward_lines

        body = []
        for reward in self.gained:
            body.append(text("\n".join(await reward_lines(self.user, reward))))
            body.append(sep())
        if self.pet_lines:
            body.append(text("\n".join(self.pet_lines)))
        body.append(row(button("Continue", emoji=emojis.icon("next", "➡️"), style=discord.ButtonStyle.primary, on_click=self._continue),
                        button("Share", emoji=emojis.icon("sparkle", "✨"), on_click=self._share)))
        return Page("Level up!", body, accent=discord.Colour.gold().value)

    async def _continue(self, interaction: discord.Interaction) -> None:
        self.nav.screen = self.origin
        await self.origin.refresh(interaction)

    async def _share(self, interaction: discord.Interaction) -> None:
        """Post the level-ups (one line per skill and the pet) in the channel, with the player's name on it."""
        from .levelup import message

        lines = [message(r.skill, r.old, r.new, (await self.user.skill(r.skill)).xp) for r in self.gained] + self.pet_lines
        embed = discord.Embed(title="Level up!", description="\n".join(lines), colour=discord.Colour.gold())
        embed.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url if interaction.user.display_avatar else None)
        try:
            await interaction.channel.send(embed=embed)
            note = "Shared in this channel."
        except (discord.Forbidden, discord.HTTPException, AttributeError):
            note = "I can't post in this channel."
        await interaction.response.send_message(note, ephemeral=True)


class ResultScreen(Screen):
    """A win or a loss, on a page of its own. "Again" runs the handler of the screen it came from; "Continue" returns to
    that screen. Home/Back are locked so the result is seen, not skipped."""

    id = "result"
    label = "Result"

    def __init__(self, nav: "Navigator", result: Result, origin: Screen):
        super().__init__(nav)
        self.shown = result
        self.origin = origin
        self.emoji = result.emoji
        self._ticking = False

    @property
    def refresh_every(self) -> float | None:  # type: ignore[override]
        return 1.5 if self._ticking else None

    @property
    def locked(self) -> bool:
        return True

    async def on_abandon(self) -> None:
        await self.origin.on_abandon()  # (e.g. a mine you left mid-run still gets settled)

    async def build(self) -> Page:
        r = self.shown
        lines = list(r.lines)
        if r.live is not None:
            extra, self._ticking = r.live()
            lines += extra
        body = [text(line) for line in lines]  # (the panel header already shows the title)
        if r.rare:
            from .popup import rare_lines

            body.append(text(rare_lines(r.rare)))
        if r.progress:
            body.append(text(r.progress))
        buttons = [button(label, emoji=emoji, on_click=self._act(handler)) for label, emoji, handler in r.actions]
        if r.again is not None:
            buttons.append(button(r.again_label, emoji=emojis.icon('again', '🔁'), style=discord.ButtonStyle.primary, on_click=self._again, disabled=r.again_locked))
        buttons.append(button(r.back_label, emoji=emojis.icon('next', '➡️'), on_click=self._back))
        if r.rare:
            buttons.append(button("Share", emoji=emojis.icon('sparkle', '✨'), on_click=self._share))
        body.append(row(*buttons))
        return Page(r.title, body, accent=r.accent)

    async def _share(self, interaction: discord.Interaction) -> None:
        """Post this screen's rare finds in the channel, with the player's name on it (level-ups share from their own screen)."""
        from .popup import rare_lines

        r = self.shown
        embed = discord.Embed(title="A rare find!", description=rare_lines(r.rare), colour=discord.Colour.gold())
        embed.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url if interaction.user.display_avatar else None)
        try:
            await interaction.channel.send(embed=embed)
            note = "Shared in this channel."
        except (discord.Forbidden, discord.HTTPException, AttributeError):
            note = "I can't post in this channel."
        await interaction.response.send_message(note, ephemeral=True)

    def _act(self, handler: Handler):
        async def run(interaction: discord.Interaction) -> None:
            self.nav.screen = self.origin  # an extra choice (like donating): the screen it came from carries it out
            await handler(interaction)

        return run

    async def _again(self, interaction: discord.Interaction) -> None:
        self.nav.screen = self.origin  # back on the screen it came from, then do it again from there
        await self.shown.again(interaction)

    async def _back(self, interaction: discord.Interaction) -> None:
        self.nav.screen = self.origin
        if self.shown.back is not None:
            await self.shown.back(interaction)
        else:
            await self.origin.refresh(interaction)
