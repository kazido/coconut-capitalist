"""Talking to a character (an NPC, a shopkeeper): one page per line, the character's portrait beside it, and Continue.
Continue shows the next line, and after the last one runs `then` (usually: open the shop). Any character screen opens with
this first: build a DialogueScreen and hand it to `talk`.

A dialogue with a `once` key plays only the first time: once a player has clicked through it, `talk` skips straight to
`then`. Use a key that names what makes it new, e.g. "merchant:<area id>" to greet the player once per area."""

import io
from functools import lru_cache
from pathlib import Path

import discord

from cococap import emojis
from cococap.services import community
from cococap.ui.components import button, row, section, thumb
from cococap.ui.nav import Handler, Page, Screen

_SEEN_DEFAULT = {"seen": []}


def _seen_key(user_id: int) -> str:
    return f"dialogue_seen:{user_id}"


async def has_seen(user_id: int, once: str) -> bool:
    return once in (await community.read(_seen_key(user_id), _SEEN_DEFAULT))["seen"]


async def mark_seen(user_id: int, once: str) -> None:
    def add(data: dict) -> None:
        if once not in data["seen"]:
            data["seen"].append(once)

    await community.update(_seen_key(user_id), _SEEN_DEFAULT, add)


_PORTRAITS = Path(__file__).resolve().parent.parent / "assets" / "portraits"


@lru_cache(maxsize=None)
def portrait(name: str) -> bytes:
    """PNG bytes of a character's portrait: assets/portraits/<name>.png (drawn by art/gen/portraits.py from art/portraits.toml),
    else a pixel-art placeholder for a character not drawn yet."""
    path = _PORTRAITS / f"{name}.png"
    return path.read_bytes() if path.exists() else _placeholder()


def _placeholder() -> bytes:
    """A 16x16 hooded traveller for a character with no portrait yet, scaled up nearest-neighbour."""
    from PIL import Image

    rows = [  # . clear, H hood, h hood shade, S skin, E eye, C cloak, B buckle/beard
        "................",
        "......HHHH......",
        ".....HHHHHH.....",
        "....HHhhhhHH....",
        "....HhSSSShH....",
        "....HhSESEhH....",
        "....HhSSSShH....",
        "....HHhBBhHH....",
        "...CCCCBBCCCC...",
        "..CCCCCCCCCCCC..",
        "..CCCCCBBCCCCC..",
        "..CCCCCCCCCCCC..",
        "..CC.CCCCCC.CC..",
        "..SS.CCCCCC.SS..",
        ".....CC..CC.....",
        ".....hh..hh.....",
    ]
    colours = {"H": (120, 60, 40), "h": (80, 40, 28), "S": (236, 188, 140), "E": (30, 20, 20),
               "C": (46, 110, 140), "B": (220, 180, 60)}
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y, line in enumerate(rows):
        for x, ch in enumerate(line):
            if ch in colours:
                img.putpixel((x, y), (*colours[ch], 255))
    out = io.BytesIO()
    img.resize((128, 128), Image.NEAREST).save(out, "PNG")
    return out.getvalue()


class DialogueScreen(Screen):
    """A character says `lines` one at a time; Continue after the last line runs `then`."""

    id = "dialogue"

    def __init__(self, nav, name: str, portrait_id: str, lines: list[str], then: Handler, emoji: str | None = None,
                 once: str | None = None, italic: bool = True):
        super().__init__(nav)
        self.name, self.portrait_id, self.lines, self.then, self.emoji = name, portrait_id, lines or ["..."], then, emoji
        self.once = once  # play only the first time (see the module doc)
        self.italic = italic  # shopkeepers speak in italics; quest givers speak plainly
        self.label = name
        self.at = 0

    async def build(self) -> Page:
        line = self.lines[self.at]
        said = section(f"### {self.name}\n" + (f"*\"{line}\"*" if self.italic else f"\"{line}\""), accessory=thumb("attachment://portrait.png"))
        cont = button("Continue", emoji=emojis.icon("next", "➡️"), style=discord.ButtonStyle.primary, on_click=self._continue)
        body = [said, row(cont)]
        return Page(self.name, body, accent=discord.Colour.gold().value, files=[("portrait.png", portrait(self.portrait_id))])

    async def _continue(self, interaction: discord.Interaction) -> None:
        if self.at + 1 < len(self.lines):
            self.at += 1
            await self.refresh(interaction)
        else:
            if self.once:  # (marked at the end, so leaving halfway through shows it again next time)
                await mark_seen(self.user.id, self.once)
            await self.then(interaction)


async def talk(screen: Screen, interaction: discord.Interaction, dialogue: DialogueScreen) -> None:
    """Show `dialogue` in place of `screen` (Back still goes where it went from `screen`); a once-only dialogue the player has
    already seen goes straight to its `then`."""
    if dialogue.once and await has_seen(screen.user.id, dialogue.once):
        await dialogue.then(interaction)
        return
    screen.nav.screen = dialogue
    await screen.nav.refresh(interaction)
