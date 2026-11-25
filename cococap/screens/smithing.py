"""Smithing panes: build a tool from two parts (or a weapon from a core and a binding) (Smithing tab) and manage your parts and salvage (Parts tab).

Both are tabs of the Tools page (screens/tools.py), not registered screens. Rules live in services/smithing.py.
"""

import random

import discord

from cococap import emojis
from cococap.registry import get_registry
from cococap.services import equipment, forge, named_weapons, smithing
from cococap.services.equipment import TOOL_FOR_SKILL
from cococap.services.inventory import instance_label, kind_name
from cococap.ui import Page, Screen
from cococap.screens.craft import WorkbenchPane
from cococap.screens.combat import weapon_emoji
from cococap.ui.components import button, row, section_art, select, sep, text, xp_bar
from cococap.ui.tabs import TabsScreen
from cococap.user import User


def _slot_of(inst) -> str:
    return inst.template_id.removeprefix("part_")


def _tier(inst) -> int:
    return int(inst.rolled.get("tier", 1))


def _part_emoji(slot: str, inst) -> str | None:
    """The part's own emoji (per tier, else the generic part one) for dropdown options."""
    return emojis.for_id("item", f"part_{slot}_t{_tier(inst)}", get_registry().item(inst.template_id).emoji) or None


def _thumb(slot: str, inst) -> str | None:
    return emojis.image_url("item", f"part_{slot}_t{_tier(inst)}")


def _trait_names(inst, rules) -> str:
    """Trait glyphs for select text (custom emoji do not render there); message text uses smithing.trait_icons."""
    return smithing.trait_icons(inst.traits, rules, plain=True)


class SmithingPane(Screen):
    """Pick a tool kind, then a base and a trim part (one trait each), then Smith.

    Steps: 0 = kind, 1..2 = base, trim (one part + trait dropdown each), 4 = preview.
    One step at a time keeps at most two dropdowns on the page.
    """

    label = "Smithing"
    emoji = emojis.Lazy("ui_anvil", "🔨")
    title = "Smithing"
    at_forge = False  # the Forge screen is this same flow limited to the specialty weapon types (services/forge.py)

    def __init__(self, nav):
        super().__init__(nav)
        self.step: int = 0
        self.kind: str | None = None
        self.klass: str | None = None  # a combat class picked on step 0, waiting for its weapon type
        self.chosen: dict[str, int | None] = {slot: None for slot in smithing.ALL_PART_TYPES}
        self.sub = "browse"  # "browse" parts of the slot, then "trait" to pick one of the picked part's traits
        self.idx: dict[str, int] = {slot: 0 for slot in smithing.ALL_PART_TYPES}
        self.picks: dict[int, list[str]] = {}  # part id -> traits taken from it (a tool part gives one, a weapon part up to its tier's limit)

    @property
    def slots(self) -> tuple[str, ...]:
        """The part types the picked kind needs (a weapon: core + binding; a tool: base + trim)."""
        return smithing.slots_for(self.kind) if self.kind else smithing.PART_TYPES

    @property
    def preview_step(self) -> int:
        return len(self.slots) + 1

    async def build(self) -> Page:
        reg = get_registry()
        rules = reg.smithing
        level = await smithing.smithing_level(self.user)
        mine = await self.user.instances()
        parts = {slot: [] for slot in smithing.ALL_PART_TYPES}
        for inst in mine:
            if _slot_of(inst) in parts:
                parts[_slot_of(inst)].append(inst)

        body = [*self.note_block()]
        xp = await smithing.smithing_xp(self.user)
        overflow, needed = User.xp_for_next_level(xp)
        if self.at_forge:
            body.append(text(f"### {self.emoji} {reg.forge.name}\n*\"{reg.forge.line}\"*\n-# Smithing Lv {level}: {xp_bar(overflow / needed if needed else 0, 8)}"))
            if (problem := await forge.where_text(self.user, reg)) is not None:
                body.append(text(f"-# {problem}"))
                return Page(self.title, body, accent=0xB8860B)
        else:
            body.append(text(f"### {emojis.skill('smithing', '⚒️')} Smithing  ·  Lv {level}\n{xp_bar(overflow / needed if needed else 0, 8)}"))
        if not any(parts.values()):
            body.append(text("You have no parts yet. Parts drop from skill actions: mining, fishing, foraging and farming."))
            return Page(self.title, body, accent=0xB8860B)

        # Forget picks whose part was used up.
        for slot in smithing.ALL_PART_TYPES:
            if self.chosen[slot] not in {i.id for i in parts[slot]}:
                self.chosen[slot] = None
        self.picks = {pid: self.picks.get(pid, []) for pid in self.chosen.values() if pid is not None}
        # A preview needs every part of the kind; fall back to the first missing slot.
        if self.step == self.preview_step and not all(self.chosen[s] for s in self.slots):
            self.step = 1 + next(n for n, s in enumerate(self.slots) if self.chosen[s] is None)

        if self.step == 0:
            body.append(text("**What do you want to forge?**" if self.at_forge else "**What do you want to smith?**"))
            body.append(row(select("Pick a class..." if self.at_forge else "Pick a tool or a weapon...", self._first_options(reg), self._pick_first)))
            if not self.at_forge:
                names = ", ".join(reg.combat.weapons[k].name for k in smithing.forge_kinds(reg))
                body.append(text(f"-# Specialty weapons ({names}) are made at the Forge, in {reg.areas.areas[reg.areas.area_index(reg.areas.gate('forge').area)].name}."))
            if self.klass:  # a class: its weapon types in a second dropdown (the weapon type picks the skill pool)
                cls = reg.combat.classes[self.klass]
                kinds = [k for k in cls.weapons if k in self._allowed_kinds(reg)]
                body.append(text(f"**{cls.name} weapons**\n" + "\n".join(
                    f"**{reg.combat.weapons[k].name}**: {reg.combat.weapons[k].description}" for k in kinds)))
                body.append(row(select("Pick a weapon type...", [
                    discord.SelectOption(label=reg.combat.weapons[k].name, value=k, default=k == self.kind,
                                         description=reg.combat.weapons[k].description[:100], emoji=weapon_emoji(k))
                    for k in kinds
                ], self._pick_kind)))
            return Page(self.title, body, accent=0xB8860B)

        if self.step == self.preview_step:
            return await self._preview(body, parts, rules)

        slot = self.slots[self.step - 1]
        summary = " · ".join(f"{s.title()}: {self._summary_of(s, parts, rules)}" for s in self.slots)
        body.append(text(f"-# {summary}"))
        body.append(text(f"**Step {self.step}/{len(self.slots)} · {slot.title()}**"))
        mine_slot = parts[slot]
        if not mine_slot:
            body.append(text(f"-# No {slot} parts at your tier."))
            body.append(row(button("Back", on_click=self._back)))
            return Page(self.title, body, accent=0xB8860B)
        fitting = {t.id for t in rules.traits_for(self.kind)} if self.kind else set()
        idx = self.idx[slot] = min(self.idx[slot], len(mine_slot) - 1)
        part = mine_slot[idx]

        if self.sub == "trait":
            body.append(section_art(f"{smithing.part_label(slot, _tier(part), smithing.is_restricted(part), smithing.element_of(part), named=smithing.named_name(part))}\n"
                                    "Choose the trait this part gives the tool:", _thumb(slot, part)))
            keep = smithing.kept_for(rules, self.kind or "", _tier(part))
            chosen = self.picks.get(part.id, [])
            trait_options = [] if keep > 1 else [discord.SelectOption(label="No trait", value="none", emoji=emojis.icon("cross", "🚫"), default=not chosen)]
            for t in part.traits:
                if t in fitting:
                    tr = rules.trait(t)
                    glyph = smithing.TRAIT_GLYPHS.get(tr.stat, "✨")
                    body.append(text(f"· {smithing.trait_icons([t], rules)} **{tr.name}**: {smithing.trait_effect(t, rules)}"))
                    trait_options.append(discord.SelectOption(
                        label=tr.name[:100], value=t, default=t in chosen,
                        description=smithing.trait_effect(t, rules)[:100],
                        emoji=emojis.ui(f"trait_{tr.stat}", glyph)))
            if keep > 1:
                body.append(text(f"-# This part gives up to {keep} traits."))
                body.append(row(select(f"{slot.title()} traits...", trait_options, self._trait_handler(part.id), min_values=0,
                                       max_values=min(keep, len(trait_options)))))
            else:
                body.append(row(select(f"{slot.title()} trait...", trait_options, self._trait_handler(part.id))))
            body.append(row(button("Back", on_click=self._back)))
            return Page(self.title, body, accent=0xB8860B)

        # Browse: the dropdown and the arrows move through the same list of parts.
        body.append(section_art(f"{smithing.part_label(slot, _tier(part), smithing.is_restricted(part), smithing.element_of(part), named=smithing.named_name(part))} "
                                f"({idx + 1}/{len(mine_slot)})\n{self._trait_lines(part, rules, fitting)}", _thumb(slot, part)))
        start = idx // 25 * 25
        body.append(row(select(f"{slot.title()} part...", [
            discord.SelectOption(label=f"{smithing.part_label(slot, _tier(i), element=smithing.element_of(i), plain=True)} {_trait_names(i, rules)}"[:100],
                                 value=str(n), default=n == idx, emoji=_part_emoji(slot, i))
            for n, i in enumerate(mine_slot) if start <= n < start + 25
        ], self._browse_to)))
        body.append(row(button("◀", on_click=self._step_part(-1)),
                        button("Pick", style=discord.ButtonStyle.primary, on_click=self._pick_part),
                        button("▶", on_click=self._step_part(1)),
                        button("Back", on_click=self._back)))
        return Page(self.title, body, accent=0xB8860B)

    @staticmethod
    def _trait_lines(part, rules, fitting: set) -> str:
        lines = [f"· {smithing.trait_icons([t], rules)} **{rules.trait(t).name}**: {smithing.trait_effect(t, rules)}" + ("" if t in fitting else " *(not for this tool)*")
                 for t in part.traits]
        return "\n".join(lines) or "· no traits"

    def _summary_of(self, slot: str, parts: dict, rules) -> str:
        inst = next((i for i in parts[slot] if i.id == self.chosen[slot]), None)
        if inst is None:
            return "-"
        traits = self.picks.get(inst.id, [])
        return f"T{_tier(inst)}" + (f" {smithing.trait_icons(traits, rules)}" if traits else "")

    async def _nit_line(self, picked: dict, rules) -> str | None:
        """Weapons cost nits: show the price and how many you hold (None for a tool)."""
        if self.kind not in smithing.WEAPON_KINDS:
            return None
        cost = smithing.nit_cost(_tier(i) for i in picked.values())
        have = await smithing.nits_held(self.user)
        icon = get_registry().item(rules.extras.nit).emoji
        return f"{icon} Costs **{cost:,}** nits (you have {have:,})"

    async def _preview(self, body: list, parts: dict, rules) -> Page:
        picked = {slot: next(i for i in parts[slot] if i.id == self.chosen[slot]) for slot in self.slots}
        power = smithing.tool_power({s: {"tier": _tier(i)} for s, i in picked.items()}, rules.grades[0].name, rules)
        body.append(text("**Preview**"))
        for slot in self.slots:
            inst = picked[slot]
            icon = smithing.trait_icons(self.picks.get(inst.id, []), rules)
            body.append(text(f"{smithing.part_label(slot, _tier(inst), smithing.is_restricted(inst), smithing.element_of(inst), named=smithing.named_name(inst))} {icon}"))
        kind = kind_name(self.kind) if self.kind else "-"
        named_ids = [n for i in picked.values() if (n := named_weapons.named_id_of(i))]
        if self.at_forge and named_ids:  # a named part decides what the Forge makes (its kind, its name)
            reg = get_registry()
            if len(named_ids) == 2 and (core := named_weapons.set_core(*named_ids, reg)) is not None:
                body.append(text(f"Makes the set weapon **{core.set_weapon}** (+1 tier on both parts)."))
                kind = kind_name(reg.named_weapons.part(core.id).kind)
            elif len(named_ids) == 1:
                named = reg.named_weapons.part(named_ids[0])
                body.append(text(f"Makes the **{named.weapon}**. A named part decides the kind."))
                kind = kind_name(named.kind)
            else:
                body.append(text("-# Two named parts only make a weapon as a matching set."))
        body.append(text(f"Kind **{kind}** · power **{power:g}** before quality"))
        if nit_line := await self._nit_line(picked, rules):
            body.append(text(nit_line))
        body.append(text("-# Quality is rolled on smithing."))
        body.append(row(button("Back", on_click=self._back),
                        button("Smith", emoji=emojis.icon("craft", "🔨"),
                               style=discord.ButtonStyle.success, on_click=self._smith)))
        return Page(self.title, body, accent=0xB8860B)

    async def _back(self, interaction: discord.Interaction) -> None:
        if self.sub == "trait":
            self.sub = "browse"
        else:
            self.step = max(0, self.step - 1)
        await self.refresh(interaction)

    async def _browse_to(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.idx[self.slots[self.step - 1]] = int(values[0])
        await self.refresh(interaction)

    def _step_part(self, delta: int):
        async def handler(interaction: discord.Interaction) -> None:
            slot = self.slots[self.step - 1]
            count = len([i for i in await self.user.instances() if _slot_of(i) == slot])
            self.idx[slot] = (self.idx[slot] + delta) % max(count, 1)
            await self.refresh(interaction)
        return handler

    async def _pick_part(self, interaction: discord.Interaction) -> None:
        slot = self.slots[self.step - 1]
        part = [i for i in await self.user.instances() if _slot_of(i) == slot][self.idx[slot]]
        old = self.chosen[slot]
        if old is not None and old != part.id:
            self.picks.pop(old, None)  # a new part starts with no trait
        self.chosen[slot] = part.id
        fitting = {t.id for t in get_registry().smithing.traits_for(self.kind)} if self.kind else set()
        if any(t in fitting for t in part.traits):
            self.sub = "trait"
        else:  # nothing to choose: straight to the next step
            self.step += 1
        await self.refresh(interaction)

    def _trait_handler(self, part_id: int):
        async def handler(interaction: discord.Interaction, values: list[str]) -> None:
            self.picks[part_id] = [v for v in values if v != "none"]
            self.sub = "browse"
            self.step += 1
            await self.refresh(interaction)
        return handler

    def _allowed_kinds(self, reg) -> tuple[str, ...]:
        """The weapon types this page makes: the Forge's specialty ones at the Forge, the basic one per class on the Smithing page."""
        return smithing.forge_kinds(reg) if self.at_forge else smithing.basic_kinds(reg)

    def _first_options(self, reg) -> list[discord.SelectOption]:
        """Smithing page: the four tools, then the basic weapons. Forge: the classes (a class opens a second dropdown of its
        specialty weapon types)."""
        allowed = self._allowed_kinds(reg)
        if not self.at_forge:
            options = [discord.SelectOption(label=k.title(), value=k, default=k == self.kind,
                                            emoji=emojis.skill(equipment.skill_for_tool(k) or "", "🔨") or None)
                       for k in smithing.TOOL_KINDS]
            options += [discord.SelectOption(label=reg.combat.weapons[k].name, value=k, default=k == self.kind,
                                             description=reg.combat.weapons[k].description[:100], emoji=weapon_emoji(k))
                        for k in allowed]
            return options
        return [discord.SelectOption(label=f"{c.name} weapon", value=f"class:{cid}", default=cid == self.klass,
                                     description=", ".join(reg.combat.weapons[k].name for k in c.weapons if k in allowed),
                                     emoji=weapon_emoji(next(k for k in c.weapons if k in allowed)))
                for cid, c in reg.combat.classes.items() if any(k in allowed for k in c.weapons)]

    async def _pick_first(self, interaction: discord.Interaction, values: list[str]) -> None:
        if values[0].startswith("class:"):
            self.klass = values[0].removeprefix("class:")
            await self.refresh(interaction)
            return
        self.klass = None
        await self._pick_kind(interaction, values)

    async def _pick_kind(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.kind = values[0]
        self.picks = {}
        self.chosen = {slot: None for slot in smithing.ALL_PART_TYPES}
        self.step, self.sub = 1, "browse"
        await self.refresh(interaction)

    async def _smith(self, interaction: discord.Interaction) -> None:
        reg = get_registry()
        if self.kind is None or not all(self.chosen[s] for s in self.slots):
            await self.refresh(interaction, "Pick a kind and all its parts first.")
            return
        ids = [self.chosen[s] for s in self.slots]
        picks = {pid: self.picks.get(pid, []) for pid in ids}
        if self.at_forge:
            tool = await forge.forge_weapon(self.user, self.kind, *ids, picks, random.Random())
        elif self.kind in smithing.WEAPON_KINDS:
            tool = await smithing.smith_weapon(self.user, self.kind, *ids, picks, random.Random())
        else:
            tool = await smithing.smith(self.user, self.kind, *ids, picks, random.Random())
        self.chosen = {slot: None for slot in smithing.ALL_PART_TYPES}
        self.picks = {}
        self.step, self.sub = 0, "browse"
        power = smithing.tool_power(tool.parts, tool.quality, reg.smithing)
        await self.refresh(interaction, f"{emojis.icon('craft', '🔨')} Smithed a **{instance_label(tool)}**: "
                                        f"{tool.quality} quality, power **{power:g}**.")


class ForgeScreen(SmithingPane):
    """The Forge: a place on the map (Rust Belt) where the specialty weapon types are forged from a core and a binding, for nits.
    The same steps as the Smithing tab, limited to the Forge's kinds and to standing in the Forge's area."""

    id = "forge"
    label = "The Forge"
    emoji = emojis.Lazy("ui_forge", "🔥")  # ART TODO: ui_forge icon
    description = "Forge the specialty weapons"
    links = ("map", "smithing")
    title = "The Forge"
    at_forge = True


class PartsPane(Screen):
    """Your smithing parts, one part type at a time, a trait guide (one trait's text at a time) and salvage for tools smithed by
    someone else. Showing one type and one trait at a time keeps the page short however many parts and traits there are."""

    label = "Parts"
    emoji = emojis.Lazy("ui_bag", "🧩")
    MAX_LINES = 20  # parts listed at once; the rest are counted (a page has a character limit)

    def __init__(self, nav):
        super().__init__(nav)
        self.salvage_id: int | None = None
        self.slot = smithing.ALL_PART_TYPES[0]
        self.trait_id: str | None = None

    @staticmethod
    def _slot_emoji(slot: str):
        return emojis.for_id("item", f"part_{slot}_t1", get_registry().item(f"part_{slot}").emoji) or None

    def _traits(self) -> list:
        """The traits a part of the shown type can carry: tool traits for tool parts, weapon traits for weapon parts."""
        rules = get_registry().smithing
        return list(rules.weapon_trait_pool if smithing.is_weapon_part(self.slot) else rules.trait_pool)

    async def build(self) -> Page:
        rules = get_registry().smithing
        mine = await self.user.instances()
        by_slot = {slot: sorted((i for i in mine if _slot_of(i) == slot), key=lambda i: -_tier(i)) for slot in smithing.ALL_PART_TYPES}
        counts = " · ".join(f"{self._slot_emoji(slot) or '🧩'} {slot.title()} **{len(ps)}**" for slot, ps in by_slot.items())
        body = [*self.note_block(), text(counts)]
        body.append(row(select("Show parts...", [
            discord.SelectOption(label=f"{'Weapon' if smithing.is_weapon_part(slot) else 'Tool'} {slot} parts ({len(ps)})", value=slot,
                                 default=slot == self.slot, emoji=self._slot_emoji(slot))
            for slot, ps in by_slot.items()
        ], self._pick_slot)))

        ps = by_slot[self.slot]
        kind = "Weapon" if smithing.is_weapon_part(self.slot) else "Tool"
        lines = [f"{_part_emoji(self.slot, i) or '🧩'} {smithing.part_label(self.slot, _tier(i), smithing.is_restricted(i), smithing.element_of(i), named=smithing.named_name(i))}"
                 f" · {smithing.trait_names(i.traits, rules)}" for i in ps[:self.MAX_LINES]]
        if len(ps) > self.MAX_LINES:
            lines.append(f"-# ...and {len(ps) - self.MAX_LINES} more")
        body.append(text("\n".join([f"**{kind} {self.slot} parts**", *(lines or ["-# none yet"])])))

        # Trait guide: a dropdown of the traits this kind of part can carry, and the full text of the one picked.
        traits = self._traits()
        if self.trait_id not in {t.id for t in traits}:
            self.trait_id = None
        body.append(sep())
        if self.trait_id:
            t = rules.trait(self.trait_id)
            help_ = smithing.TRAIT_WORDS.get(t.stat, ("", "a bonus to the tool."))[1]
            body.append(text(f"> {smithing.trait_icons([t.id], rules)} **{t.name}**: {smithing.trait_effect(t.id, rules)}, {help_}\n"
                             "> -# The amount depends on the tool's quality."))
        body.append(row(select("What does a trait do?", [
            discord.SelectOption(label=t.name[:100], value=t.id, default=t.id == self.trait_id,
                                 emoji=smithing.trait_icons([t.id], rules, plain=True),
                                 description=smithing.trait_effect(t.id, rules)[:100])
            for t in traits[:25]
        ], self._pick_trait)))

        equipped = {e.id for skill in TOOL_FOR_SKILL if (e := await self.user.equipped_instance(skill))}
        salvageable = [i for i in mine if i.parts and i.smith_id is not None and i.smith_id != self.user.id
                       and i.id not in equipped]
        if salvageable:  # salvage only shows when there is something to salvage (tools smithed by someone else)
            if self.salvage_id not in {i.id for i in salvageable}:
                self.salvage_id = None
            body += [sep(), text("**Salvage** a tool smithed by someone else to get its parts back.")]
            body.append(row(select("Pick a tool to salvage...", [
                discord.SelectOption(label=instance_label(i)[:100], value=str(i.id), default=i.id == self.salvage_id,
                                     emoji=get_registry().item(i.template_id).emoji or None)
                for i in salvageable
            ], self._pick_salvage)))
            body.append(row(button("Salvage", style=discord.ButtonStyle.danger, on_click=self._salvage)))
        return Page("Parts", body, accent=0xB8860B)

    async def _pick_slot(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.slot = values[0]
        await self.refresh(interaction)

    async def _pick_trait(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.trait_id = values[0]
        await self.refresh(interaction)

    async def _pick_salvage(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.salvage_id = int(values[0])
        await self.refresh(interaction)

    async def _salvage(self, interaction: discord.Interaction) -> None:
        if self.salvage_id is None:
            await self.refresh(interaction, "Pick a tool to salvage first.")
            return
        tool = await self.user.instance(self.salvage_id)
        name = instance_label(tool) if tool else "tool"
        parts = await smithing.salvage(self.user, self.salvage_id)
        self.salvage_id = None
        await self.refresh(interaction, f"Salvaged **{name}**: got {len(parts)} parts back.")


class SmithingScreen(TabsScreen):
    """The Smithing skill page: smith tools from parts, craft at the Workbench, manage parts and salvage. Crafting and smithing level it up."""

    id = "smithing"
    label = "Crafting"
    emoji = emojis.Lazy("ui_anvil", "⚒️")
    description = "Smith tools, craft things, salvage parts"
    links = ("tools", "inventory")
    panes = {"smithing": SmithingPane, "workbench": WorkbenchPane, "parts": PartsPane}
