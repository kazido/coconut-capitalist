import re

import discord

from cococap import emojis, map_runtime
from cococap.registry import get_registry
from cococap.services import areas, farming, forge, market, quests
from cococap.services.stats import SKILL_PAGE_ICONS
from cococap.screens.shop import BlackMarketPane, MerchantPane
from cococap.ui import Page, Screen
from cococap.ui.dialogue import DialogueScreen, has_seen, talk
from cococap.ui.tabs import TabsScreen
from cococap.ui.components import button, gallery, row, section, section_art, select, sep, text

# skill -> the screen that plays it
SKILL_SCREENS = {"fishing": "fish", "combat": "combat", "mining": "mining", "farming": "farm", "foraging": "forage"}


# what the player is doing when a quest item can turn up (the Quests page tells them)
FIND_VERBS = {"fishing": "fish", "mining": "mine", "foraging": "fell trees", "farming": "harvest"}


class _MapPane(Screen):
    """What the three Map tabs share: opening another screen."""

    def _opener(self, screen_id: str, **state):
        async def go(interaction: discord.Interaction) -> None:
            await self.go(interaction, screen_id, **state)

        return go


class WorldPane(_MapPane):
    """The Map tab: where you are, what skills this area has, today's bonus spot, the Ship and a dropdown to sail
    (docs/plans/map-world.md). The shops and people standing here are on the Shops tab, the story on the Quests tab."""

    label = "Map"
    emoji = emojis.icon("ship", "🚢")  # (no map icon yet: ART TODO ui_map)

    async def build(self) -> Page:
        reg = get_registry()
        st = await areas.state(self.user, reg)
        here = reg.areas.areas[st.current]
        built = reg.areas.ship_tiers[st.tier - 1] if st.tier else None
        ship_name = f"{built.emoji} {built.name}" if built else "none yet"
        ship_art = emojis.image_url("ship", re.sub(r"[^a-z0-9]+", "_", built.name.lower()).strip("_")) if built else None
        head = f"### {here.emoji} {here.name}\n-# {here.description}"
        body = [*self.note_block(), gallery("attachment://map.png"), section_art(head, ship_art), sep()]  # (the ship's picture sits beside where you are)
        body += await self._skill_rows(st.current)
        if ready := [s for s in await quests.status(self.user, None, reg) if s.state == quests.READY]:
            more = f" (+{len(ready) - 1} more)" if len(ready) > 1 else ""
            body.append(text(f"-# {emojis.icon('quest', '📜')} Quest ready: **{ready[0].quest.title}**{more}, see Quests"))
        body.append(sep())
        body.append(section(f"### {emojis.icon('ship', '🚢')} Ship\n{ship_name}", accessory=button("Open", on_click=self._opener("ship"))))
        if options := self._sail_options(st, reg):
            body.append(row(select("Sail to...", options, self._sail)))
        return Page("Map", body, accent=0x2E86C1, files=[("map.png", map_runtime.render_map(st.current, st.highest))])

    async def _skill_rows(self, area_index: int) -> list:
        """One row per place you can work here (the zone's own name and icon, the skill small underneath), with an Open button that
        goes straight to that place. A skill that is still shut, or a place your level has not reached, is hidden (owner): the
        level-up or arrival that opens it says so."""
        reg = get_registry()
        here = reg.areas.areas[area_index]
        bonus = areas.rotating_location(reg)
        out = []
        for name in (s for s in SKILL_SCREENS if s in here.skills):
            icon = emojis.skill(name, SKILL_PAGE_ICONS[name])
            for loc in await areas.open_location_list(self.user, name, reg):
                today = f"  ·  {emojis.icon('sparkle', '✨')} today's bonus spot" if bonus is not None and bonus.id == loc.id and bonus.skill == name else ""
                out.append(section(f"### {loc.emoji} {loc.name}\n-# {icon} {name.title()}{today}",
                                   accessory=button("Open", style=discord.ButtonStyle.primary, on_click=self._go_to(name, loc))))
        return out

    def _go_to(self, skill: str, loc):
        """Open the skill's own page with this place already chosen (the same choice its own dropdown would make)."""
        async def go(interaction: discord.Interaction) -> None:
            if skill == "farming":
                await farming.set_zone(self.user, loc.n)
            else:
                await self.user.set_zone(skill, str(loc.n) if skill == "foraging" else loc.id)  # (foraging saves the forest's number)
            await self.go(interaction, SKILL_SCREENS[skill])

        return go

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


class ShopsPane(_MapPane):
    """The Shops tab: every shop and person standing in this area (the merchant, the Forge, the wizards, the rotating merchants)."""

    label = "Shops"
    emoji = emojis.Lazy("ui_shop", "🛒")

    async def build(self) -> Page:
        reg = get_registry()
        st = await areas.state(self.user, reg)
        here = reg.areas.areas[st.current]
        body = [*self.note_block(), text(f"### {here.emoji} {here.name}\n-# Who is selling and working here"), sep()]
        found = []
        if here.shop and await areas.is_open(self.user, "shop", reg):  # (the area merchant; hidden until the shop opens)
            said = f"\n*\"{here.merchant_line}\"*" if here.merchant_line else ""
            found.append(section(f"### {emojis.icon('sell', '🛒')} Merchant{said}", accessory=button("Open", on_click=self._opener("shop"))))
        found += await self._places(reg)
        found += await self._events(reg)
        body += found or [text("No shops here.")]
        return Page("Shops", body, accent=0x2E86C1)

    async def _places(self, reg) -> list:
        """Fixed places that stand in this area: the Forge (and the wizards who imbue weapon parts). Shown only where you can use them."""
        out = []
        if await forge.stands_here(self.user, forge.FEATURE, reg):
            cfg = forge.config(reg)
            said = f"\n*\"{cfg.line}\"*" if cfg.line else ""
            icon = emojis.ui("forge", "🔥")  # ART TODO: ui_forge
            out.append(section(f"### {icon} {cfg.name}{said}", accessory=button("Open", on_click=self._opener("forge"))))
        for who in forge.config(reg).imbuers:
            if await forge.stands_here(self.user, who.id, reg):
                said = f"\n*\"{who.line}\"*" if who.line else ""
                out.append(section(f"### {emojis.ui('element_light', '✨')} {who.name}{said}", accessory=button("Open", on_click=self._imbuer_greeter(who.id))))
        return out

    def _imbuer_greeter(self, imbuer_id: str):
        """Talk to the wizard first (his dialogue in forge.toml, the first time only), then open his imbuing page."""
        async def go(interaction: discord.Interaction) -> None:
            who = forge.imbuer(imbuer_id)
            then = self._opener("imbue", imbuer=imbuer_id)
            if not who.dialogue:
                await then(interaction)
                return
            await talk(self, interaction, DialogueScreen(self.nav, who.name, who.id, list(who.dialogue), then, once=f"imbuer:{who.id}"))

        return go

    async def _events(self, reg) -> list:
        """Rotating events: the Travelling Merchant (a different reached area each day) and the Black Market get a row where they
        stand (the merchant a line saying where it is today when it is elsewhere)."""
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


def _progress(s: quests.QuestStatus) -> str:
    unit = f" {s.quest.goal.unit}" if s.quest.goal.unit else ""
    return f"{s.progress:,}/{s.target:,}{unit} (~{s.quest.minutes} min)"


def _reward_text(s: quests.QuestStatus) -> str:
    reg = get_registry()
    parts = [emojis.bits(s.reward_bits)]
    parts += [f"{reg.item(i).emoji} {q}x {reg.item(i).name}" for i, q in s.quest.reward.items.items()]
    if s.quest.reward.part:
        parts.append("a part")
    return ", ".join(parts)


class QuestsPane(_MapPane):
    """The Quests tab: this area's story (finished steps folded to one line) and side quests, with progress, the reward and Claim.
    A dropdown looks at any other area you have reached; a finished quest can be claimed from anywhere."""

    label = "Quests"
    emoji = emojis.icon("quest", "📜")

    def __init__(self, nav):
        super().__init__(nav)
        self.area: str | None = None  # the area being looked at; None = where you are

    async def build(self) -> Page:
        reg = get_registry()
        st = await areas.state(self.user, reg)
        if self.area is None:
            self.area = reg.areas.areas[st.current].id
        here = reg.areas.areas[reg.areas.area_index(self.area)]
        rows = await quests.status(self.user, here.id, reg)
        companion = reg.quests.companion
        body = [*self.note_block(), text(f"### {here.emoji} {here.name}\n-# {companion.emoji} {companion.name} and the locals have jobs for you. The story is optional.")]
        story = [s for s in rows if s.quest.chain == "story"]
        side = [s for s in rows if s.quest.chain == "side"]
        if story:
            body += [sep(), text("### Story")]
            done = [s for s in story if s.state == quests.CLAIMED]
            if done:
                body.append(text("-# " + "  ·  ".join(f"{emojis.icon('check', '✅')} {s.quest.title}" for s in done)))
            live = [s for s in story if s.state in (quests.ACTIVE, quests.READY)]
            for s in live:
                body.append(await self._section(s, talk_button=True))
            if locked := [s for s in story if s.state == quests.LOCKED]:
                more = f"{len(locked)} more, next: " if len(locked) > 1 else ""
                body.append(text(f"-# 🔒 {more}{locked[0].unlocked_by}"))
        if side:
            body += [sep(), text("### Side quests")]
            for s in side:
                if s.state == quests.CLAIMED:
                    body.append(text(f"-# {emojis.icon('check', '✅')} {s.quest.title}"))
                elif s.state == quests.LOCKED:
                    body.append(text(f"-# 🔒 {s.quest.title}: {s.unlocked_by}"))
                else:
                    body.append(await self._section(s, talk_button=True))
        if not story and not side:
            body.append(text("No quests here."))
        if options := await self._area_options(st, reg):
            body.append(row(select("Look at another area...", options, self._look)))
        return Page("Quests", body, accent=0x2E86C1)

    async def _section(self, s: quests.QuestStatus, talk_button: bool):
        reg = get_registry()
        line = f"### {s.quest.title}\n{s.quest.text}\n-# {_progress(s)}  ·  Reward: {_reward_text(s)}"
        if find := s.quest.find:
            item = reg.item(find.item)
            line += f"\n-# {item.emoji} Quest item: it turns up while you {FIND_VERBS[find.skill]} in {reg.areas.areas[reg.areas.area_index(s.quest.area)].name}"
        if s.state == quests.READY:
            return section(line, accessory=button("Claim", style=discord.ButtonStyle.success, on_click=self._claim(s.quest.id)))
        if talk_button and s.quest.intro:
            fresh = not await has_seen(self.user.id, f"quest:{s.quest.id}")
            who = self._speaker(s.quest, reg)[0]
            return section(line + (f"\n-# {who} has something to say" if fresh else ""),
                           accessory=button("Talk", style=discord.ButtonStyle.primary if fresh else discord.ButtonStyle.secondary,
                                            on_click=self._talk(s.quest.id)))
        return text(line)

    async def _area_options(self, st, reg) -> list[discord.SelectOption]:
        options = []
        for area in reg.areas.areas[: st.highest + 1]:
            todo = [s for s in await quests.status(self.user, area.id, reg) if s.state in (quests.ACTIVE, quests.READY)]
            ready = sum(s.state == quests.READY for s in todo)
            note = f"{len(todo)} open" + (f", {ready} ready" if ready else "")
            options.append(discord.SelectOption(label=area.name, value=area.id, emoji=area.emoji, description=note, default=area.id == self.area))
        return options if len(options) > 1 else []

    async def _look(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.area = values[0]
        await self.refresh(interaction)

    @staticmethod
    def _speaker(quest, reg) -> tuple[str, str]:
        """(name, portrait id) of whoever tells this quest."""
        companion = reg.quests.companion
        if quest.speaker == "companion":
            return companion.name, companion.portrait
        return quest.speaker, re.sub(r"[^a-z0-9]+", "_", quest.speaker.lower()).strip("_")

    def _back(self, note: str | None = None):
        """Where a quest dialogue ends: the Quests tab again, on the same area, with the claim note if there is one."""
        async def go(interaction: discord.Interaction) -> None:
            state = {"tab": "quests", "area": self.area}
            if note:
                state["note"] = note
            await self.go(interaction, "map", **state)

        return go

    def _talk(self, quest_id: str):
        async def go(interaction: discord.Interaction) -> None:
            reg = get_registry()
            quest = reg.quests.quest(quest_id)
            name, portrait_id = self._speaker(quest, reg)
            await talk(self, interaction, DialogueScreen(self.nav, name, portrait_id, list(quest.intro), self._back(), once=f"quest:{quest_id}", italic=False))

        return go

    def _claim(self, quest_id: str):
        async def go(interaction: discord.Interaction) -> None:
            reg = get_registry()
            done = await quests.claim(self.user, quest_id, reg)
            quest = done.quest
            note = f"{emojis.icon('check', '✅')} **{quest.title}** done: {_reward_text(done)}" + (f"\n{done.part_line}" if done.part_line else "")
            if not quest.outro:
                await self.refresh(interaction, note)
                return
            name, portrait_id = self._speaker(quest, reg)
            await talk(self, interaction, DialogueScreen(self.nav, name, portrait_id, list(quest.outro), self._back(note), italic=False))

        return go


class MapScreen(TabsScreen):
    """The map is the main menu (docs/plans/map-world.md): the Map tab (where you are, skills, ship, sailing), the Shops tab (the
    merchants and people standing here) and the Quests tab (the story and side quests, docs/plans/game-review.md)."""

    id = "map"
    label = "Map"
    emoji = emojis.icon("ship", "🚢")  # (no map icon yet: ART TODO ui_map)
    description = "Where you are, who is here, your quests and where to sail"
    links = ("ship", "shop", "forge", "imbue", *SKILL_SCREENS.values())
    panes = {"map": WorldPane, "shops": ShopsPane, "quests": QuestsPane}
    tab_placeholder = "Map, shops or quests"
    tab_buttons = True  # three tabs you flip between all the time: buttons, not a dropdown
