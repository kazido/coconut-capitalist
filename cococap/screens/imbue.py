"""A wizard who imbues weapon parts (plan: docs/plans/forge-imbuing.md): pick one of your loose parts of his type, pick an element you
hold a spirit of, Imbue. Opened from the Map after his dialogue. Rules live in services/forge.py."""

import discord

from cococap import emojis
from cococap.registry import get_registry
from cococap.services import forge, smithing
from cococap.ui import Page, Screen
from cococap.ui.components import button, row, select, sep, text


class ImbueScreen(Screen):
    """One wizard's imbuing page. `imbuer` (his id) is set by the Map when it opens this screen."""

    id = "imbue"
    label = "Imbuing"
    emoji = emojis.Lazy("ui_element_light", "✨")  # ART TODO: a wizard icon
    description = "Imbue a weapon part with an element"
    links = ("map",)
    imbuer: str | None = None

    def __init__(self, nav):
        super().__init__(nav)
        self.part_id: int | None = None
        self.element: str | None = None

    async def build(self) -> Page:
        reg = get_registry()
        cfg = forge.config(reg)
        who = forge.imbuer(self.imbuer or cfg.imbuers[0].id, reg)
        body = [*self.note_block(), text(f"### {who.name}\n-# Imbues your **{who.part}** parts. One spirit and a fee of bits per part; "
                                         "imbuing again replaces the old element.")]
        if (problem := await forge.imbuer_where_text(self.user, who.id, reg)) is not None:
            body.append(text(f"-# {problem}"))
            return Page(who.name, body, accent=0x8E44AD)
        mine = [i for i in await self.user.instances() if i.template_id == f"part_{who.part}"]
        if self.part_id not in {i.id for i in mine}:
            self.part_id = None
        if not mine:
            body.append(text(f"-# You have no {who.part} parts. They drop from skill actions and fights."))
            return Page(who.name, body, accent=0x8E44AD)
        picked = next((i for i in mine if i.id == self.part_id), None)
        # (a dropdown shows 25 at most: the picked part's page, so a long list stays reachable by picking again)
        shown = mine[:25] if picked is None or picked in mine[:25] else [*mine[:24], picked]
        body.append(row(select(f"Pick a {who.part}...", [
            discord.SelectOption(
                label=f"{smithing.part_label(who.part, int(i.rolled.get('tier', 1)), element=smithing.element_of(i), plain=True)}"
                      f" {smithing.trait_icons(i.traits, reg.smithing, plain=True)}"[:100],
                value=str(i.id), default=i.id == self.part_id,
                emoji=emojis.for_id("item", f"part_{who.part}_t{int(i.rolled.get('tier', 1))}", reg.item(i.template_id).emoji) or None)
            for i in shown
        ], self._pick_part)))
        held = {e.id: await self.user.item_quantity(forge.spirit_of(e.id)) for e in cfg.elements}
        body.append(row(select("Pick an element...", [
            discord.SelectOption(label=f"{e.name} (you have {held[e.id]})", value=e.id, default=e.id == self.element,
                                 description=f"Costs one {reg.item(forge.spirit_of(e.id)).name}", emoji=e.glyph)
            for e in cfg.elements
        ], self._pick_element)))
        fee = who.fee[int(picked.rolled.get("tier", 1)) - 1] if picked else None
        cost = f"one spirit and {emojis.bits(fee)}" if fee is not None else "one spirit and a fee of bits (by the part's tier)"
        body += [sep(), text(f"Cost: {cost}"),
                 row(button("Imbue", emoji=emojis.icon("craft", "✨"), style=discord.ButtonStyle.success, on_click=self._imbue))]
        return Page(who.name, body, accent=0x8E44AD)

    async def _pick_part(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.part_id = int(values[0])
        await self.refresh(interaction)

    async def _pick_element(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.element = values[0]
        await self.refresh(interaction)

    async def _imbue(self, interaction: discord.Interaction) -> None:
        if self.part_id is None or self.element is None:
            await self.refresh(interaction, "Pick a part and an element first.")
            return
        reg = get_registry()
        part = await forge.imbue(self.user, self.imbuer or forge.config(reg).imbuers[0].id, self.part_id, self.element, reg)
        el = forge.config(reg).element(self.element)
        await self.refresh(interaction, f"{smithing.element_icon(el.id)} Imbued: **{smithing.part_label(part.template_id.removeprefix('part_'), int(part.rolled.get('tier', 1)), element=el.id)}**.")
