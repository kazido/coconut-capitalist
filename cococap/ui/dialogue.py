"""Talking to a character (an NPC, a shopkeeper): one page per line, the character's portrait beside it, and Continue.
Continue shows the next line, and after the last one runs `then` (usually: open the shop). Any character screen opens with
this first: build a DialogueScreen and hand it to `talk`."""

import io
from functools import lru_cache
from pathlib import Path

import discord

from cococap import emojis
from cococap.ui.components import button, row, section, thumb
from cococap.ui.nav import Handler, Page, Screen

_PORTRAITS = Path(__file__).resolve().parent.parent / "assets" / "portraits"


@lru_cache(maxsize=None)
def portrait(name: str) -> bytes:
    """PNG bytes of a character's portrait: assets/portraits/<name>.png when the art exists, else a pixel-art placeholder."""
    path = _PORTRAITS / f"{name}.png"
    return path.read_bytes() if path.exists() else _placeholder()


def _placeholder() -> bytes:
    """A 16x16 hooded traveller (ART TODO: a real portrait per character), scaled up nearest-neighbour."""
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

    def __init__(self, nav, name: str, portrait_id: str, lines: list[str], then: Handler, emoji: str | None = None):
        super().__init__(nav)
        self.name, self.portrait_id, self.lines, self.then, self.emoji = name, portrait_id, lines or ["..."], then, emoji
        self.label = name
        self.at = 0

    async def build(self) -> Page:
        said = section(f"### {self.name}\n*\"{self.lines[self.at]}\"*", accessory=thumb("attachment://portrait.png"))
        cont = button("Continue", emoji=emojis.icon("next", "➡️"), style=discord.ButtonStyle.primary, on_click=self._continue)
        body = [said, row(cont)]
        return Page(self.name, body, accent=discord.Colour.gold().value, files=[("portrait.png", portrait(self.portrait_id))])

    async def _continue(self, interaction: discord.Interaction) -> None:
        if self.at + 1 < len(self.lines):
            self.at += 1
            await self.refresh(interaction)
        else:
            await self.then(interaction)


async def talk(screen: Screen, interaction: discord.Interaction, dialogue: DialogueScreen) -> None:
    """Show `dialogue` in place of `screen` (Back still goes where it went from `screen`)."""
    screen.nav.screen = dialogue
    await screen.nav.refresh(interaction)
