import random
import time

import discord

from cococap import emojis
from cococap.constants import Rarities
from cococap.registry import get_registry
from cococap.services import areas, pet_score, pets, shop
from cococap.ui import Page, PromptModal, Result, Screen
from cococap.ui.tabs import TabsScreen
from cococap.ui.components import bits, button, row, select, sep, text, xp_bar
from cococap.user import User

def stars_text(n: int) -> str:
    return emojis.stars(n)


def skill_line(pet) -> str:
    """The one skill a pet looks after, as "Global 🌐" or "Mining ⛏️"."""
    return f"{pet.skill.title()} {pets.skill_emoji(pet)}"


class PetScreen(Screen):
    """Looking after your pets: who they are, who is active, feeding and Spirits."""

    label = "Pets"
    emoji = emojis.Lazy("ui_pets", "🐾")
    description = "Your pets: look at them, feed them, pick who helps you"

    def __init__(self, nav):
        super().__init__(nav)
        self.details = False  # the per-skill score breakdown is showing
        self.focus: str | None = None  # the pet you are looking at and looking after (the active one until you pick another)

    def focus_id(self, house) -> str | None:
        if self.focus in house.pets:
            return self.focus
        return house.active if house.active in house.pets else next(iter(sorted(house.pets)), None)

    @staticmethod
    def _option_text(pet, owned, active: bool, reg) -> str:
        """A dropdown line: level, skill and what the pet does (plain words only: dropdown text cannot show custom emoji; Discord caps it at 100 characters)."""
        abilities = " · ".join(line.split(" (max level")[0] for line in pets.describe(pet, owned, reg))
        line = ("active · " if active else "") + f"Lv {pets.pet_level(owned.xp, pet.rarity, reg)} · {pet.skill.title()} · {abilities}"
        return line if len(line) <= 100 else line[:99] + "…"

    async def build(self) -> Page:
        reg = get_registry()
        rules = reg.economy.pets
        if (problem := await areas.gate_problem(self.user, "pet_house", reg)) is not None:
            return Page("Pets", [*self.note_block(), text(f"{emojis.icon('lock', '🔒')} {problem}")], accent=0x27AE60)
        house = self.user.pethouse
        owned_items = await self.user.items()
        if house.pets and (banked := await pets.bank_idle_haul(self.user)):  # the idle haul banks itself when the page opens
            self.note = f"{emojis.icon('sparkle', '✨')} {banked}" + (f"\n{self.note}" if self.note else "")
            house = self.user.pethouse
        body = [*self.note_block()]

        if not house.pets:
            body.append(text("No pets yet. Pets are found in the wild while you play: keep fishing, mining, foraging and farming and one may turn up. Every pet gives a bonus."))
            return Page("Pets", body, accent=0x27AE60)

        focus = self.focus_id(house)
        pet = reg.pets[focus]
        mine = house.pets[focus]
        level = pets.pet_level(mine.xp, pet.rarity, reg)
        low, high = pets.level_xp(level, pet.rarity, reg), pets.level_xp(level + 1, pet.rarity, reg)
        bar = xp_bar((mine.xp - low) / (high - low) if level < rules.max_level and high > low else 1.0)
        body.append(text(
            f"### {pet.emoji} {pet.name}  {stars_text(mine.stars)}  ·  Lv {level}" + (f"  ·  {emojis.icon('check', '✅')} active" if focus == house.active else "")
            + f"\n-# {pets.max_buffs(pet)} (max level)"
            + f"\n{bar}  " + (f"{mine.xp - low:,}/{high - low:,} xp" if level < rules.max_level else "max level")
            + "\n" + "\n".join(f"{emojis.icon('next', '▸')} {line}" for line in pets.describe(pet, mine, reg))
            + f"\n{skill_line(pet)}"))
        found = f"-# {len(house.pets)} of {len(reg.pets)} pets found"
        body.append(text(found))
        body.append(row(select("Look at a pet...", [
            discord.SelectOption(label=f"{reg.pets[i].name} {'⭐' * p.stars}", value=i, emoji=reg.pets[i].emoji, default=i == focus,  # (unicode stars: custom emoji do not render in dropdown text)
                                 description=self._option_text(reg.pets[i], p, i == house.active, reg))
            for i, p in sorted(house.pets.items())][:25], self._switch)))
        if focus == house.active:
            await self._sidekick_block(body, pet, mine, house, owned_items, reg)
        body.append(sep())
        foods = [(reg.item(i), q) for i, q in owned_items.items() if q > 0 and (it := reg.find_item(i)) and pets.food_xp(it, reg) > 0]
        foods.sort(key=lambda e: (pets.food_skill(e[0]) or "", pets.food_xp(e[0], reg)))
        if foods:
            body.append(row(select(f"Feed {pet.name}...", [
                discord.SelectOption(label=f"{c.name} ×{q:,}", value=c.id, emoji=c.emoji, description=self._food_note(c, pet, reg))
                for c, q in foods][:25], self._feed)))
        else:
            body.append(text(f"-# {emojis.icon('food', '🍽️')} Pets level on the food your skills drop (Acorn Mix from trees, Fish Flakes from fishing, "
                             "Stone Biscuits from the mine, Harvest Mash from harvests) or Pet Biscuits from the shop. Food of a pet's own skill is worth more. Crops fuel its idle work."))
        return Page("Pets", body, accent=0x27AE60)

    async def _sidekick_block(self, body: list, pet, mine, house, owned_items: dict, reg) -> None:
        """The active pet's mini-you: score, sidekick bonus from the pets resting, the fuel tank, and Details / Fuel."""
        rules = reg.pet_score
        others = [(reg.pets[k], o) for k, o in house.pets.items() if k != house.active]
        side = pet_score.sidekick_bonus(others, reg)
        score = pet_score.score(pet, mine, registry=reg)
        kinds = len(house.fuel_kinds)
        cap = pets.tank_cap_seconds(reg, kinds)
        plural = "s" if kinds != 1 else ""
        now = time.time()
        fuel = house.fuel_seconds
        working = max(0.0, min(fuel, now - house.last_collect)) if house.last_collect else 0.0  # idle time waiting to be collected
        hourly = pet_score.haul_xp_per_hour(score, side, registry=reg)
        breakdown = pet_score.total(pet, reg)
        nxt = emojis.icon("next", "▸")
        lines = [
            "**Sidekick work** (idle while you are away)",
            f"{nxt} Score **{breakdown.total}/1000**  ·  skills {breakdown.skills_total}, mastery {breakdown.mastery}, gear {breakdown.gear}, ability {breakdown.ability}",
            f"{nxt} Sidekicks: **+{side:.0%}** from your resting pets (max +{rules.sidekick_cap:.0%})",
            f"{nxt} Tank {xp_bar(fuel / cap if cap else 0)} {fuel / 3600:.1f}/{cap / 3600:.0f} h  ·  {kinds} crop kind{plural} (+{rules.tank_hours_per_kind:g}h each, max {rules.tank_max_kinds})  ·  hauls about {hourly:,.0f} xp/h",
            f"-# {working / 3600:.1f} h of work is banked when you next open this page" if working > 0 else "-# Fill the tank with crops: it only works while it has fuel.",
        ]
        body.append(text("\n".join(lines)))
        crops = [(reg.item(i), q) for i, q in owned_items.items() if q > 0 and (it := reg.find_item(i)) and it.crop is not None and it.sell_price > 0]
        crops.sort(key=lambda e: e[0].sell_price)
        body.append(row(button("Hide details" if self.details else "Details", on_click=self._toggle_details)))
        if self.details:
            body.append(text("\n".join(f"{name.title()} {xp_bar(pts / pet_score.MAX_SKILL)} {pts}/{pet_score.MAX_SKILL}" for name, pts in breakdown.skills.items())))
        if crops:
            body.append(row(select("Fuel the tank with crops...", [
                discord.SelectOption(label=f"{c.name} ×{q:,}", value=c.id, emoji=c.emoji, description=f"{c.sell_price * rules.fuel_minutes_per_value:.1f} min of fuel each")
                for c, q in crops][:25], self._fuel)))

    async def _toggle_details(self, interaction: discord.Interaction) -> None:
        self.details = not self.details
        await self.refresh(interaction)

    async def _fuel(self, interaction: discord.Interaction, values: list[str]) -> None:
        crop_id = values[0]
        reg = get_registry()
        have = await self.user.item_quantity(crop_id)

        async def submitted(modal_interaction: discord.Interaction, raw: str) -> None:
            try:
                quantity = have if raw.strip().lower() in ("all", "") else int(raw.replace(",", ""))
            except ValueError:
                raise pets.PetError("Enter a whole number, or 'all'.") from None
            added = await pets.fuel(self.user, crop_id, quantity)
            await self.refresh(modal_interaction, f"{reg.item(crop_id).emoji} Fuel added: **{added / 3600:.1f} h** of work.")

        await interaction.response.send_modal(PromptModal(f"Fuel with {reg.item(crop_id).name}", f"How many? (you have {have:,})", submitted, default=str(have), max_length=9))

    @staticmethod
    def _food_note(food, pet, reg) -> str:
        """What one of this food is worth to THIS pet: the hint shown while you pick what to feed."""
        base, boost = pets.food_xp(food, reg), pets.food_multiplier(pet, food, reg)
        skill = pets.food_skill(food)  # a dropdown description cannot show custom emoji: plain words only
        return f"{base:,} xp each" + (f" (x{boost:g} {skill})" if boost != 1 and skill else f" (x{boost:g})" if boost != 1 else "")

    async def _switch(self, interaction: discord.Interaction, values: list[str]) -> None:
        """Picking a pet in the menu looks at it AND makes it your active pet."""
        self.focus = values[0]
        house = self.user.pethouse
        if house.active != values[0]:
            pet = await pets.set_active(self.user, values[0])
            await self.refresh(interaction, f"{pet.emoji} **{pet.name}** is your active pet now.")
            return
        await self.refresh(interaction)

    async def _feed(self, interaction: discord.Interaction, values: list[str]) -> None:
        crop_id = values[0]
        reg = get_registry()
        have = await self.user.item_quantity(crop_id)
        pet_id = self.focus_id(self.user.pethouse)

        async def submitted(modal_interaction: discord.Interaction, raw: str) -> None:
            try:
                quantity = have if raw.strip().lower() in ("all", "") else int(raw.replace(",", ""))
            except ValueError:
                raise pets.PetError("Enter a whole number, or 'all'.") from None
            fed = await pets.feed(self.user, crop_id, quantity, pet_id=pet_id)
            note = f"{emojis.icon('apple', '🍎')} {fed.pet.name} ate {fed.quantity:,} {reg.item(crop_id).display}  ·  +{fed.xp:,} pet xp" + (f" (x{fed.multiplier:g})" if fed.multiplier != 1 else "")
            if reg.item(crop_id).pet_food is not None:
                note += f"\n+{reg.pet_score.food_buff_bonus:.0%} pet xp for {reg.pet_score.food_buff_minutes:g} min"
            if fed.level_after > fed.level_before:
                note += f"\n{emojis.icon('party', '🎉')} **{fed.pet.name} reached level {fed.level_after}!**"
            await self.refresh(modal_interaction, note)

        await interaction.response.send_modal(PromptModal(
            f"Feed {reg.item(crop_id).name}", f"How many? (you have {have:,})", submitted, default=str(have), max_length=9,
            description=self._food_note(reg.item(crop_id), reg.pets[pet_id], reg)))


class PetDealerScreen(Screen):
    """The Pet Dealer (Star Kingdom): pets for bits, at a premium."""

    label = "Pet Dealer"
    emoji = emojis.Lazy("ui_pets", "🐾")
    description = "Buy the rarer pets for bits"

    async def build(self) -> Page:
        reg = get_registry()
        if (problem := await areas.gate_problem(self.user, "pet_dealer", reg)) is not None:
            return Page("Pet Dealer", [*self.note_block(), text(f"{emojis.icon('lock', '🔒')} {problem}")], accent=0x27AE60)
        house = self.user.pethouse
        offers = pets.dealer_offers(reg)
        lines = []
        for pet, price in offers:
            mine = house.pets.get(pet.id)
            lines.append(f"{pet.emoji} **{pet.name}**  ·  {skill_line(pet)}  ·  {bits(price)} bits" + (f"  ·  you have {stars_text(mine.stars)}" if mine else ""))
        body = [*self.note_block(), text(f"### {self.emoji} Pet Dealer\nRare pets, at a premium. A pet you already own gains a star.\n" + "\n".join(lines)),
                row(select("Buy a pet...", [discord.SelectOption(label=f"{p.name} ({bits(price)} bits)", value=p.id, emoji=p.emoji or None,
                                                                  description=f"{p.skill.title()} · {pets.max_buffs(p)}"[:100]) for p, price in offers[:25]], self._buy))]
        return Page("Pet Dealer", body, accent=0x27AE60)

    async def _buy(self, interaction: discord.Interaction, values: list[str]) -> None:
        found = await pets.buy_from_dealer(self.user, values[0])
        pet = found.pet
        await self.refresh(interaction, f"{pet.emoji} Bought **{pet.name}**: " + ("it joins your collection." if found.is_new else "now " + "⭐" * found.stars + "." if not found.maxed else "you had every star, so it became xp."))


class PetsScreen(TabsScreen):
    """Pets: looking after them. (New pets are found in the wild while you play a skill, or bought from the dealer in Star Kingdom.)"""

    id = "pets"
    label = "Pets"
    emoji = emojis.Lazy("ui_pets", "🐾")
    description = "Your pets: look at them, feed them, pick who helps you"
    panes = {"pets": PetScreen, "dealer": PetDealerScreen}
