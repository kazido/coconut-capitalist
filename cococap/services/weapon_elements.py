"""What a weapon's imbued elements do in a fight (plan: docs/plans/weapon-elements.md). Rules only (no Discord).

A weapon holds up to two elements (one per part, set by the wizards: services/forge.py). They apply on EVERY hit the weapon makes, as a chance
per hit (frost chill, fire burn, storm chain, light heal, earth stun), or always (shadow builds an execute threshold, earth ignores defense).
The same element twice is a Resonance; fire+frost, light+shadow and storm+earth are named special pairs; any other pair just has both riders.
All numbers: configs/combat.toml [weapon_elements].

The engine (`combat.Battle._hit`) calls `on_hit` after every damaging hit and `pierce` while working out its damage; the helpers here
drive the engine's own `_apply`, `_hit` and `_lose_hp`, so the combat log stays the one place a fight is told.
"""

from collections import Counter

from cococap.registry.models import SkillEffect, WeaponElementRules

PAIRS = {frozenset(("fire", "frost")): "firefrost", frozenset(("light", "shadow")): "eclipse", frozenset(("storm", "earth")): "maelstrom"}


def bonus_name(elements: list[str], rules: WeaponElementRules) -> str | None:
    """The Resonance or special pair these two elements make ("Glacial", "Firefrost", ...), or None."""
    if len(elements) != 2:
        return None
    return rules.names.get("+".join(sorted(elements)))


def _resonant(unit, element: str) -> bool:
    return Counter(unit.elements)[element] >= 2


def _chance(unit, element: str, rules: WeaponElementRules) -> float:
    return rules.chance_double if _resonant(unit, element) else rules.chance


def _pair(unit) -> str | None:
    return PAIRS.get(frozenset(unit.elements)) if len(set(unit.elements)) == 2 else None


def pierce(actor, target, rules: WeaponElementRules) -> float:
    """The share of the foe's defense this hit ignores (earth; Tectonic stacks more every hit up to a cap)."""
    if "earth" not in actor.elements:
        return 0.0
    stacking = _resonant(actor, "earth") or _pair(actor) == "maelstrom"
    share = rules.earth_pierce + (target.shred if stacking else 0.0)
    return min(share, rules.tectonic_pierce_cap if stacking else rules.earth_pierce)


def on_skill(actor, rules: WeaponElementRules) -> None:
    """Eclipse (light + shadow): every turn you use a skill raises its bonus a step, up to the cap."""
    if _pair(actor) == "eclipse":
        actor.eclipse = min(rules.eclipse_cap, actor.eclipse + 1)


def _effect(kind: str, turns: int, value: float = 0) -> SkillEffect:
    return SkillEffect(kind=kind, chance=100, turns=turns, value=value)


def on_hit(battle, actor, target, power: float, damage: int, chain: bool = False) -> None:
    """Every element rider of one hit that landed on `target`. `chain` = this hit is itself a storm chain (no storm of its own)."""
    rules = battle.rules.weapon_elements
    rng = battle.rng
    heavy = battle.heavy_skill
    pair = _pair(actor)
    eclipse = 1 + rules.eclipse_step * actor.eclipse if pair == "eclipse" else 1.0

    # shadow: builds up with every hit (no chance), and executes a foe at or under the threshold (never a boss)
    if "shadow" in actor.elements and target.alive:
        umbral = _resonant(actor, "shadow")
        step = (rules.umbral_step if umbral else rules.shadow_step) * eclipse
        cap = rules.umbral_cap if umbral else rules.shadow_cap
        target.execute_pct = min(cap * eclipse, target.execute_pct + step)
        outright = umbral and rng.random() < rules.umbral_instakill
        if not target.boss and (outright or (target.hp <= target.max_hp * target.execute_pct)):
            battle.log.append(f"　{_icon('shadow')} **{target.name}** is consumed by the shadow!")
            battle._lose_hp(target, target.hp)
            return

    # frost: chill (a doubled frost on an already chilled foe may freeze it solid)
    if "frost" in actor.elements and target.alive and rng.random() < _chance(actor, "frost", rules):
        was_chilled = target.has("chill")
        battle._apply(_effect("chill", rules.chill_turns, rules.chill_value), actor, target)
        if was_chilled and _resonant(actor, "frost") and rng.random() < rules.glacial_freeze:
            battle.log.append(f"　{_icon('frost')} **{target.name}** freezes solid!")
            battle._apply(_effect("stun", 1), actor, target)

    # fire: burn (an Inferno burn explodes when it ends or its foe dies)
    if "fire" in actor.elements and target.alive and rng.random() < _chance(actor, "fire", rules):
        battle._apply(_effect("burn", rules.burn_turns, rules.burn_value), actor, target)
        burn = next((e for e in target.effects if e.kind == "burn"), None)
        if burn is not None and _resonant(actor, "fire"):
            burn.explodes = True

    # earth: a small chance to stun; Tectonic stacks its defense shred and always stuns on a heavy skill
    if "earth" in actor.elements and target.alive:
        if _resonant(actor, "earth"):
            target.shred = min(rules.tectonic_pierce_cap, target.shred + rules.tectonic_pierce_step)
        stun = rng.random() < rules.earth_stun or (_resonant(actor, "earth") and heavy and not chain)
        if stun:
            battle._apply(_effect("stun", 1), actor, target)

    # firefrost: a foe both chilled and burning is consumed in a blast over the whole field
    if pair == "firefrost" and target.alive and target.has("chill") and target.has("burn"):
        target.effects = [e for e in target.effects if e.kind not in ("chill", "burn")]
        battle.log.append(f"　{_icon('fire')} **Firefrost!** {target.name} bursts in a blast of ice and flame.")
        for foe in battle.living(target.side):
            battle._hit(actor, foe, rules.firefrost_power, reactive=True, riders=False)
            if foe.alive:
                battle._apply(_effect("speed_down", rules.firefrost_turns, rules.firefrost_slow), actor, foe)
                battle._apply(_effect("burn", rules.burn_turns, rules.burn_value), actor, foe)

    # storm: a chance to chain smaller hits (Tempest repeats it; Maelstrom reaches every foe and each link may stun and shred)
    if "storm" in actor.elements and not chain and rng.random() < _chance(actor, "storm", rules):
        for _ in range(rules.tempest_repeat if _resonant(actor, "storm") else 1):
            if not actor.alive:
                break
            others = [u for u in battle.living(target.side) if u is not target]
            if pair == "maelstrom":
                links = sorted(others, key=lambda u: u.hp)
            else:
                links = sorted(others, key=lambda u: u.hp)[: rules.chain_targets] or ([target] * rules.chain_targets if target.alive else [])
            for link in links:
                if not link.alive:
                    continue
                battle.log.append(f"　{_icon('storm')} The lightning arcs to {link.name}!")
                battle._hit(actor, link, power * rules.chain_mult, reactive=True, riders=False)
                if pair == "maelstrom" and link.alive:
                    link.shred = min(rules.tectonic_pierce_cap, link.shred + rules.tectonic_pierce_step)
                    if rng.random() < rules.maelstrom_stun:
                        battle._apply(_effect("stun", 1), actor, link)

    # light: a chance to heal yourself (Radiant doubles it and heals your lowest ally; Eclipse grows it)
    if "light" in actor.elements and actor.alive and rng.random() < _chance(actor, "light", rules):
        radiant = _resonant(actor, "light")
        amount = actor.max_hp * rules.light_heal * eclipse * (rules.radiant_heal_mult if radiant else 1)
        _heal(battle, actor, actor, amount)
        if radiant:
            allies = [u for u in battle.living(actor.side) if u is not actor and u.hp < u.max_hp]
            if allies:
                _heal(battle, actor, min(allies, key=lambda u: u.hp / u.max_hp), amount * rules.radiant_ally)


def _heal(battle, actor, who, amount: float) -> None:
    gained = min(who.max_hp - who.hp, max(1, round(amount)))
    if gained > 0:
        who.hp += gained
        battle.log.append(f"　{_icon('light')} {who.name} is healed **{gained}** by the light.")


def explode_burn(battle, unit) -> None:
    """Inferno: a burn that ends or whose foe dies explodes for the damage it had left, hitting the other foes on that side."""
    rules = battle.rules.weapon_elements
    for e in [e for e in unit.effects if e.kind == "burn" and e.explodes]:
        e.explodes = False
        amount = round(e.value * max(e.turns, 1) * rules.inferno_mult)
        others = [u for u in battle.living(unit.side) if u is not unit]
        if amount <= 0 or not others:
            continue
        battle.log.append(f"　{_icon('fire')} **Inferno!** The flames around {unit.name} explode for **{amount}**.")
        for other in others:
            battle._lose_hp(other, amount)


_GLYPHS = {"fire": "🔥", "frost": "❄️", "storm": "⚡", "light": "✨", "shadow": "🌑", "earth": "🪨"}


def _icon(element: str) -> str:
    from cococap.services import smithing

    return smithing.element_icon(element) if element in _GLYPHS else ""
