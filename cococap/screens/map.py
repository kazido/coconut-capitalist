import re

import discord

from cococap import emojis, map_runtime
from cococap.registry import get_registry
from cococap.services import areas, market
from cococap.services.stats import SKILL_PAGE_ICONS
from cococap.screens.shop import BlackMarketPane, MerchantPane
from cococap.ui import Page, Screen
from cococap.ui.dialogue import DialogueScreen, talk
from cococap.ui.components import button, gallery, row, section, section_art, select, sep, text

# skill -> the screen that plays it
SKILL_SCREENS = {"fishing": "fish", "combat": "combat", "mining": "mining", "farming": "farm", "foraging": "forage"}


class MapScreen(Screen):
    """The map is the main menu (docs/plans/map-world.md): where you are, what this area holds (its skill spots, today's bonus
    spot, its merchant), a dropdown to sail, and the Ship for upgrades, fuel and overdrive. A skill is played from the areas
    that have it, so a row only shows here when this area has that skill."""

    id = "map"
    label = "Map"
    emoji = emojis.icon("ship", "🚢")  # (no map icon yet: ART TODO ui_map)
    description = "Where you are, what is here, and where to sail"
    links = ("ship", "shop", *SKILL_SCREENS.values())

    async def build(self) -> Page:
        reg = get_registry()
        st = await areas.state(self.user, reg)
        here = reg.areas.areas[st.current]
        built = reg.areas.ship_tiers[st.tier - 1] if st.tier else None
        lines = [f"### {here.emoji} {here.name}", f"-# {here.description}"]
        body = [*self.note_block(), gallery("attachment://map.png"), text("\n".join(lines)), sep()]
        body += await self._skill_rows(st.current)
        body.append(sep())
        ship_name = f"{built.emoji} {built.name}" if built else "none yet"
        ship_art = emojis.image_url("ship", re.sub(r"[^a-z0-9]+", "_", built.name.lower()).strip("_")) if built else None
        body.append(section_art(f"### {emojis.icon('ship', '🚢')} Ship\n{ship_name}", ship_art,
                                fallback=button("Open", on_click=self._opener("ship"))))
        if ship_art:  # (a picture takes the accessory slot, so the button goes under it)
            body.append(row(button("Open Ship", emoji=emojis.icon("ship", "🚢"), on_click=self._opener("ship"))))
        if (bonus := areas.rotating_location(reg)) is not None and bonus.area == here.id:
            body.append(text(f"-# {emojis.icon('sparkle', '✨')} Today's bonus spot: {bonus.emoji} **{bonus.name}** ({bonus.skill})"))
        if here.shop and await areas.is_open(self.user, "shop", reg):  # (hidden until the shop opens: the level-up/arrival says when)
            said = f"\n*\"{here.merchant_line}\"*" if here.merchant_line else ""
            body.append(section(f"### {emojis.icon('sell', '🛒')} Merchant{said}", accessory=button("Open", on_click=self._opener("shop"))))
        body += await self._part_shop_rows()
        if options := self._sail_options(st, reg):
            body.append(row(select("Sail to...", options, self._sail)))
        return Page("Map", body, accent=0x2E86C1, files=[("map.png", map_runtime.render_map(st.current, st.highest))])

    async def _skill_rows(self, area_index: int) -> list:
        """One row per OPEN skill this area has, with an Open button. A skill that is still shut is hidden (owner): the
        level-up or arrival that opens it says so."""
        reg = get_registry()
        here = reg.areas.areas[area_index]
        names = [s for s in SKILL_SCREENS if s in here.skills]
        out = []
        for name in names:
            if not await areas.is_open(self.user, name, reg):
                continue
            icon = emojis.skill(name, SKILL_PAGE_ICONS[name])
            out.append(section(f"### {icon} {name.title()}", accessory=button("Open", style=discord.ButtonStyle.primary,
                                                      on_click=self._opener(SKILL_SCREENS[name]))))
        return out

    async def _part_shop_rows(self) -> list:
        """The Travelling Merchant (a different reached area each day) and the Black Market: a row where they stand, and for the
        merchant a line saying where it is today when it is elsewhere."""
        reg = get_registry()
        out = []
        for shop, icon in (("merchant", MerchantPane.emoji), ("black_market", BlackMarketPane.emoji)):
            if not await market.unlocked(self.user, shop, reg):
                continue
            name = market.config(shop, reg).name
            if await market.is_here(self.user, shop, reg):
                said = market.config(shop, reg).line
                out.append(section(f"### {icon} {name}" + (f"\n*\"{said}\"*" if said else ""),
                                   accessory=button("Open", on_click=self._greeter(shop))))
            elif shop == "merchant":
                out.append(text(f"-# {icon} {await market.where_text(self.user, shop, reg)}"))
        return out

    @staticmethod
    def _sail_options(st, reg) -> list[discord.SelectOption]:
        """Any area you have reached is free; the next new one burns fuel and needs the matching ship tier."""
        options = []
        for i, area in enumerate(reg.areas.areas[: min(st.highest + 2, len(reg.areas.areas))]):
            if i == st.current:
                continue
            note = "free" if i <= st.highest else ("burns fuel" if st.tier >= i else f"needs ship tier {i}")
            options.append(discord.SelectOption(label=area.name, value=area.id, emoji=area.emoji, description=note))
        return options

    async def _sail(self, interaction: discord.Interaction, values: list[str]) -> None:
        before = (await areas.state(self.user)).highest
        area = await areas.travel(self.user, values[0])
        first = (await areas.state(self.user)).highest > before
        note = f"{area.emoji} You sail to **{area.name}**." + (f"\n*{area.arrival_text}*" if first and area.arrival_text else "")
        await self.refresh(interaction, note)

    def _greeter(self, shop: str):
        """Talk to the shopkeeper first (their dialogue in market.toml), then open their tab."""
        async def go(interaction: discord.Interaction) -> None:
            cfg = market.config(shop, get_registry())
            if not cfg.dialogue:
                await self.go(interaction, "shop", tab=shop)
                return
            then = self._opener("shop", tab=shop)
            once = f"{shop}:{(await areas.state(self.user)).current}" if cfg.dialogue_once else None
            await talk(self, interaction, DialogueScreen(self.nav, cfg.name, shop, list(cfg.dialogue), then, once=once))

        return go

    def _opener(self, screen_id: str, **state):
        async def go(interaction: discord.Interaction) -> None:
            await self.go(interaction, screen_id, **state)

        return go
