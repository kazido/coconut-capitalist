import discord

from cococap import emojis, mastery_art
from cococap.registry import get_registry
from cococap.services import mastery
from cococap.services.mastery import MasteryError
from cococap.ui import Page, Screen
from cococap.ui.components import bits, button, gallery, row, select, sep, text



class MasteryScreen(Screen):
    """A skill's Mastery tree: spend points on the nodes of the playstyle you like. One path per page: a picture of its
    upgrades (cococap/mastery_art.py), a short line each, and the full text of one (the next, or any picked from the dropdown)."""

    id = "mastery"
    label = "Mastery"
    emoji = emojis.Lazy("ui_star", "🌟")
    description = "Spend mastery points on how you play a skill"
    links = ("mining", "fish", "farm", "forage")

    def __init__(self, nav):
        super().__init__(nav)
        self.skill = "mining"
        self.path = 0  # which path (branch) of the tree is showing: one page per path, picked from a dropdown
        self.focus: str | None = None  # the upgrade whose full text is shown (None = the next one to take)

    async def build(self) -> Page:
        reg = get_registry()
        tree = mastery.tree_for(self.skill, reg)
        owned, level, free = await mastery.status(self.user, self.skill, reg)
        body = [*self.note_block(),
                text(f"### {emojis.skill(self.skill, '🌟')} {self.skill.title()} Mastery  ·  lv {level}\n"
                     f"**{free}** point(s) free  ·  {mastery.points_spent(owned, reg)} spent  ·  1 point per {reg.mastery.points_every_levels} levels\n"
                     "-# You cannot take every branch: choose how you play.")]
        self.path = min(self.path, len(tree.branches) - 1)
        options = [discord.SelectOption(label=b.name[:100], value=str(n), emoji=b.emoji or None, default=n == self.path, description=b.description[:100])
                   for n, b in enumerate(tree.branches)]
        body.append(row(select("Pick a path", options, self._pick_path)))
        take = []
        branch = tree.branches[self.path]
        states = mastery.branch_state(branch, owned, level, free)
        next_state = next((st for st in states if not st.owned), None)
        ids = [st.node.id for st in states]
        if self.focus not in ids:  # read the next upgrade by default (the capstone once the path is done)
            self.focus = next_state.node.id if next_state else ids[-1]
        art = [mastery_art.OWNED if st.owned else mastery_art.LOCKED if st is not next_state
               else mastery_art.READY if st.available else mastery_art.NEXT for st in states]
        files = [("path.png", mastery_art.render_path(art))]
        # One short line per upgrade (name, cost, level); the full text only for the one being read (the dropdown picks it).
        lines = [f"### {branch.emoji} {branch.name}\n-# {branch.description}"]
        for st in states:
            node = st.node
            why = f"  *({st.reason})*" if st is next_state and st.reason else ""
            here = "  ◀" if node.id == self.focus else ""
            lines.append(f"{self._mark(st)} **{node.name}** · {node.cost}pt · lv{node.level}{why}{here}")
        focus = next(st for st in states if st.node.id == self.focus)
        cap = "Capstone · " if focus.node.id == ids[-1] else ""
        detail = focus.node.description.removeprefix("CAPSTONE: ")
        body += [gallery("attachment://path.png"), text("\n".join(lines)), text(f"> **{focus.node.name}** · {cap}lv{focus.node.level} · {focus.node.cost}pt\n> {detail}")]
        body.append(row(select("Read an upgrade...", [
            discord.SelectOption(label=st.node.name[:100], value=st.node.id, default=st.node.id == self.focus,
                                 description=f"{st.node.cost}pt · lv{st.node.level} · {st.node.description}"[:100],
                                 emoji=self._mark(st))
            for st in states], self._read)))
        if next_state is not None:
            take.append(button(f"{branch.name}: {next_state.node.name}"[:80], emoji=branch.emoji, style=discord.ButtonStyle.success,
                               disabled=not next_state.available, on_click=self._take(next_state.node.id)))
        body += [sep(), *([row(*take)] if take else [])]
        body.append(row(*(button(skill.title(), emoji=emojis.skill(skill) or None, style=discord.ButtonStyle.primary if skill == self.skill else discord.ButtonStyle.secondary,
                                 on_click=self._switch(skill)) for skill in [t.skill for t in reg.mastery.trees]),
                        button(f"Respec ({bits(reg.mastery.respec_bits)} bits)", emoji=emojis.icon("again", "♻️"), disabled=not owned, on_click=self._respec)))
        return Page("Mastery", body, accent=0xD4A017, files=files)

    @staticmethod
    def _mark(st) -> str:
        return emojis.icon("check", "✅") if st.owned else emojis.icon("unlock", "🔓") if st.available else emojis.icon("lock", "🔒")

    async def _read(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.focus = values[0]
        await self.refresh(interaction)

    def _take(self, node_id: str):
        async def go(interaction: discord.Interaction) -> None:
            try:
                node = await mastery.buy(self.user, self.skill, node_id)
            except MasteryError as error:
                return await self.refresh(interaction, str(error))
            await self.refresh(interaction, f"{emojis.icon('star', '🌟')} You took **{node.name}**!")

        return go

    async def _pick_path(self, interaction: discord.Interaction, values: list[str]) -> None:
        self.path, self.focus = int(values[0]), None
        await self.refresh(interaction)

    def _switch(self, skill: str):
        async def go(interaction: discord.Interaction) -> None:
            self.skill, self.path, self.focus = skill, 0, None
            await self.refresh(interaction)

        return go

    async def _respec(self, interaction: discord.Interaction) -> None:
        try:
            given = await mastery.respec(self.user, self.skill)
        except MasteryError as error:
            return await self.refresh(interaction, str(error))
        await self.refresh(interaction, f"{emojis.icon('again', '♻️')} Your tree is cleared: {given} point(s) back.")
