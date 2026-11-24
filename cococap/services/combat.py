"""Turn-based combat in the style of Summoners War. No Discord, no SQL in the engine (only `build_player` and the
reward helpers touch the database).

* Every unit has a SPEED. Its turn meter fills by that much per tick; the first unit to reach `meter_full` acts and its
  meter drops back to 0. Speed, slows and meter pushes are how you win fights, not just damage.
* Skills have COOLDOWNS, never costs: no consumables, no mana. Skill 1 of every kit can always be used.
* Buffs and debuffs (attack, defense, speed, stun, bleed, shields, ...) last a number of the AFFECTED unit's own turns.
* Enemies use the first of their skills that is off cooldown, so their next move is predictable (and a sword may show it).
* Damage is deterministic apart from crits: attack x skill power x scale / (scale + defense).

A `Battle` is driven by `start()` (runs until it is a player's turn) and then `play(skill_id, target_id)` per player turn.
"""

import random
from dataclasses import dataclass, field

from cococap import emojis
from cococap.errors import GameRuleError
from cococap.models.instance import ItemInstance
from cococap.registry import Registry, get_registry
from cococap.registry.models import BUFFS, CombatRules, CombatSkill, Enemy, Phase, ResourceRules, SkillEffect
from cococap.services import equipment, forge, loot, tool_effects, weapon_elements
from cococap.user import User

TIMED = frozenset({"attack_up", "attack_down", "defense_up", "defense_down", "speed_up", "speed_down", "stun", "bleed", "empower", "reveal",
                   "chill", "burn", "taunt", "counter", "reflect", "soulbind"})
DOTS = ("bleed", "burn")  # damage every turn at the start of the unit's turn
STAT_PAIRS = {"attack": ("attack_up", "attack_down"), "defense": ("defense_up", "defense_down"), "speed": ("speed_up", "speed_down")}
_EFFECT_LABEL_PARTS = {  # effect -> (icon name, glyph fallback, label)
    "attack_up": ("up", "⬆️", "Attack"), "attack_down": ("down", "⬇️", "Attack"), "defense_up": ("shield", "🛡️", "Defense"),
    "defense_down": ("heart", "💔", "Defense"), "speed_up": ("bolt", "⚡", "Speed"), "speed_down": ("bug", "🐌", "Slow"),
    "stun": ("sparkle", "💫", "Stun"), "bleed": ("blood", "🩸", "Bleed"), "empower": ("flame", "🔥", "Primed"), "reveal": ("eye", "👁️", "Insight"),
    "chill": ("snow", "❄️", "Chill"), "burn": ("fire", "🔥", "Burn"), "taunt": ("shield", "📢", "Taunt"),
    "counter": ("sword", "⚔️", "Counter"), "reflect": ("mirror", "🪞", "Reflect"), "soulbind": ("heart_green", "💚", "Soulbind"),
}


class _EffectLabels:
    """EFFECT_LABELS[kind] / .get(kind): "<icon> Label", with the icon looked up when read (custom emoji load after import)."""

    def __getitem__(self, kind: str) -> str:
        name, glyph, label = _EFFECT_LABEL_PARTS[kind]
        return f"{emojis.icon(name, glyph)} {label}"

    def get(self, kind: str, default=None):
        return self[kind] if kind in _EFFECT_LABEL_PARTS else default


EFFECT_LABELS = _EffectLabels()
_NO_RESOURCE = ResourceRules()  # bare hands and enemies: nothing fills


class CombatError(GameRuleError):
    """The player tried something the rules do not allow; the message is safe to show."""


@dataclass
class ActiveEffect:
    kind: str
    turns: int
    value: float  # a fraction for stat changes, damage per turn for bleed, a multiplier for empower
    fresh: bool = False  # applied by the unit to itself during its own turn: it must not lose a turn right away
    explodes: bool = False  # an Inferno burn: it explodes when it ends or its bearer dies (services/weapon_elements.py)

    @property
    def is_buff(self) -> bool:
        return self.kind in BUFFS


@dataclass
class Unit:
    id: str
    name: str
    side: str  # "player" or "enemy"
    max_hp: int
    attack: int
    defense: int
    speed: int
    skills: list[str]
    hp: int = 0
    shield: int = 0
    emoji: str = field(default_factory=lambda: emojis.icon("people", "🧑"))
    immune: frozenset[str] = frozenset()
    xp: int = 0
    meter: float = 0.0
    cooldowns: dict[str, int] = field(default_factory=dict)  # skill id -> own turns until it can be used again
    effects: list[ActiveEffect] = field(default_factory=list)
    next_skill: str | None = None  # enemies only: what they will do on their next turn
    enemy_id: str | None = None  # which kind of enemy this is (the Bestiary counts kills by it)
    boss: bool = False
    drops: str | None = None  # enemies: the drop table a kill rolls
    drop_chance: int = 0
    telegraph: bool = False  # bosses: the player can always see next_skill
    phases: list[Phase] = field(default_factory=list)  # bosses: changes of behaviour as hp drops
    phase: int = 0  # how many phases have already started
    resource_kind: str | None = None  # players: the class resource (rage, focus, mana, guard); None = bare hands / enemies
    resource: int = 0
    resource_max: int = 0
    hurt: bool = False  # a foe's hit landed since this unit's last turn (focus only builds while unhurt)
    # Weapon traits (players; smithed weapons, configs/smithing.toml [[weapon_trait]]). All 0 for enemies and bare hands.
    crit_bonus: float = 0.0  # added crit chance, in percent points
    crit_dmg_bonus: float = 0.0  # added to the crit damage multiplier
    extra_turn: float = 0.0  # Violent: chance to act again at once after using a skill (already capped)
    thorns: float = 0.0  # share of damage taken that is hurled back at the attacker
    leech: float = 0.0  # share of damage dealt that heals the attacker
    regen: float = 0.0  # share of max hp regained at the start of each own turn
    combo: int = 0  # gauntlets: stacks built by hits, spent by the slam skills
    ramp_step: float = 0.0  # crossbow Ratchet: each skill used adds this to ramp_bonus (0 = not ramping) ...
    ramp_cap: float = 0.0
    ramp_bonus: float = 0.0  # ... which multiplies every damaging skill, until the fight ends
    used_skill: bool = False  # set by a skill use, read (and cleared) when the turn ends: Violent only rolls after a skill
    bonus_turn: bool = False  # the turn about to be taken is a Violent bonus move: it cannot chain into another
    # Weapon elements (services/weapon_elements.py): on the player, the elements of the weapon's two parts; on the foes, what they build up.
    elements: list[str] = field(default_factory=list)
    execute_pct: float = 0.0  # Shadow: the share of max hp at or under which this unit is executed (builds with every shadow hit)
    shred: float = 0.0  # Tectonic / Maelstrom: extra share of this unit's defense that hits ignore
    eclipse: int = 0  # Eclipse: turns of growing light and shadow so far

    def __post_init__(self):
        if not self.hp:
            self.hp = self.max_hp

    @property
    def alive(self) -> bool:
        return self.hp > 0

    def has(self, kind: str) -> bool:
        return any(e.kind == kind for e in self.effects)

    def _stat(self, base: int, stat: str) -> float:
        up, down = STAT_PAIRS[stat]
        change = sum(e.value for e in self.effects if e.kind == up) - sum(e.value for e in self.effects if e.kind == down)
        if stat == "speed":
            change -= sum(e.value for e in self.effects if e.kind == "chill")
        return base * max(0.1, 1 + change)

    @property
    def eff_attack(self) -> float:
        return self._stat(self.attack, "attack")

    @property
    def eff_defense(self) -> float:
        return self._stat(self.defense, "defense")

    @property
    def eff_speed(self) -> float:
        return self._stat(self.speed, "speed")

    def ready(self, skill_id: str) -> bool:
        return self.cooldowns.get(skill_id, 0) <= 0


def enemy_unit(enemy: Enemy, uid: str) -> Unit:
    return Unit(
        id=uid, name=enemy.name, side="enemy", max_hp=enemy.hp, attack=enemy.attack, defense=enemy.defense,
        speed=enemy.speed, skills=list(enemy.skills), shield=enemy.shield, emoji=enemy.emoji,
        immune=frozenset(enemy.immune), xp=enemy.xp, enemy_id=enemy.id, boss=enemy.boss, drops=enemy.drops, drop_chance=enemy.drop_chance, telegraph=enemy.telegraph, phases=list(enemy.phases),
    )


class Battle:
    """One fight. Player units act when the UI calls `play`; enemies act by themselves."""

    def __init__(self, rules: CombatRules, units: list[Unit], rng: random.Random | None = None, planned: bool = False):
        self.rules = rules
        # planned (solo fights): you choose your move first; nobody acts until `play`, which then runs the enemy turns that come
        # before yours and then yours. Unplanned (party boss): the fight runs on by itself until a player must choose.
        self.planned = planned
        self.units = units
        self.rng = rng or random.Random()
        self.log: list[str] = []
        self.turns = 0  # turns taken so far
        self.heavy_skill = False  # the skill being used is a heavy one (Tectonic stuns on it)
        self.active: Unit | None = None  # whose turn it is (a player, while the fight waits for input)
        self.outcome: str | None = None  # None while fighting, then "win" or "loss"
        self.steps: list[tuple[str, list[str]]] = []  # the last `play` as ("you" | "enemy", log lines) chunks, for the UI to pace out
        self.snaps: list[dict[str, tuple[int, int, int, bool]]] = []  # per step: unit id -> (hp, shield, resource, alive) right after it, so bars move with the log

    # --- lookups -----------------------------------------------------------------------------
    def unit(self, uid: str) -> Unit:
        for u in self.units:
            if u.id == uid:
                return u
        raise CombatError("No such target.")

    def living(self, side: str | None = None) -> list[Unit]:
        return [u for u in self.units if u.alive and (side is None or u.side == side)]

    def skill(self, skill_id: str) -> CombatSkill:
        return self.rules.skills[skill_id]

    def targets_for(self, actor: Unit, skill: CombatSkill) -> list[Unit]:
        """The units this skill can be aimed at (the ones the player may pick from)."""
        foe = "enemy" if actor.side == "player" else "player"
        if skill.target == "enemy":
            return self.living(foe)
        if skill.target == "all_enemies":
            return self.living(foe)
        if skill.target in ("ally", "all_allies"):
            return self.living(actor.side)
        return [actor]

    @property
    def xp_earned(self) -> int:
        return sum(u.xp for u in self.units if u.side == "enemy") if self.outcome == "win" else 0

    @property
    def kills(self) -> int:
        return sum(1 for u in self.units if u.side == "enemy" and not u.alive)

    def turn_order(self, count: int = 6) -> list[Unit]:
        """The next `count` units to act, from the current meters and speeds (effects that change speed later are ignored)."""
        sim = {u.id: u.meter for u in self.living()}
        speeds = {u.id: u.eff_speed for u in self.living()}
        order = {u.id: i for i, u in enumerate(self.units)}
        full = self.rules.meter_full
        out: list[Unit] = []
        while len(out) < count and sim:
            need = {uid: max(0.0, (full - m) / speeds[uid]) for uid, m in sim.items()}
            dt = min(need.values())
            for uid in sim:
                sim[uid] += dt * speeds[uid]
            ready = [uid for uid, m in sim.items() if m >= full - 1e-9]
            actor = max(ready, key=lambda uid: (sim[uid], -order[uid]))
            out.append(self.unit(actor))
            sim[actor] = 0.0
        return out

    # --- driving the fight -----------------------------------------------------------------------
    def start(self) -> None:
        """Plan the enemies' first moves and run until it is the first player's turn."""
        for u in self.living("enemy"):
            u.next_skill = self._choose_skill(u)
        for u in self.living("player"):
            if u.resource_kind:
                u.resource = max(u.resource, min(u.resource_max, self._resource_rules(u).start))
        self.log.append(f"{emojis.icon('sword', '⚔️')} The fight begins!")
        if not self.planned:
            self._advance()

    def play(self, skill_id: str, target_id: str | None = None, actor_id: str | None = None) -> None:
        """The active player unit uses a skill, then the fight runs on to the next player turn (or the end).
        In a party fight pass `actor_id` (the clicking player's unit) so nobody plays another member's turn."""
        actor = self.living("player")[0] if self.planned and self.living("player") else self.active
        if self.outcome or actor is None or actor.side != "player" or (actor_id is not None and actor.id != actor_id):
            raise CombatError("It isn't your turn.")
        if skill_id not in actor.skills:
            raise CombatError("You don't know that skill.")
        skill = self.skill(skill_id)
        if not actor.ready(skill_id):
            raise CombatError(f"{skill.name} is recharging ({actor.cooldowns[skill_id]} more turn(s)).")
        if skill.cost and actor.resource < skill.cost:
            raise CombatError(f"{skill.name} needs {skill.cost} {actor.resource_kind or 'resource'} (you have {actor.resource}).")
        pool = self.targets_for(actor, skill)
        if skill.target in {"enemy", "ally"}:
            target = next((u for u in pool if u.id == target_id), None) or (pool[0] if len(pool) == 1 else None)
            if target is None:
                raise CombatError("Pick a target.")
            chosen = [target]
        else:
            chosen = pool
        self.steps, self.snaps = [], []
        if self.planned:
            self._play_planned(actor, skill, chosen)
            return
        mark = len(self.log)
        self._use(actor, skill, chosen)
        self._end_turn(actor)
        self._step("you", mark)
        self._advance()

    # --- internals -------------------------------------------------------------------------------
    def _play_planned(self, player: Unit, skill: CombatSkill, chosen: list[Unit]) -> None:
        """Play the turns in order up to and including the player's: the enemies faster than you act first, then your planned move.
        Stops right after your turn, so the enemies that follow wait for the next `play`."""
        while not self.outcome:
            if self.turns >= self.rules.max_rounds:
                self.outcome = "loss"
                self.log.append(f"{emojis.icon('timer', '⌛')} The fight dragged on too long. You retreat.")
                break
            actor = self._next_actor()
            self.active = actor
            mark = len(self.log)
            ok = self._start_turn(actor)  # False: died to bleed or was stunned
            if actor.side == "player":
                if ok:
                    # a counter may have killed the chosen target before you got to act: fall back to the next one standing
                    live = [u for u in chosen if u.alive] or self.targets_for(actor, skill)[:1]
                    self._use(actor, skill, live)
                    self._end_turn(actor)
            elif ok:
                self._enemy_turn(actor)
            if len(self.log) > mark:
                self._step("you" if actor.side == "player" else "enemy", mark)
            self._check_end()
            if actor is player:
                break
        self.active = None

    def _step(self, side: str, mark: int) -> None:
        self.steps.append((side, self.log[mark:]))
        self.snaps.append({u.id: (u.hp, u.shield, u.resource, u.alive) for u in self.units})

    def _advance(self) -> None:
        """Run turns until a player must choose, or the fight is over."""
        while not self.outcome:
            self._check_end()
            if self.outcome:
                break
            if self.turns >= self.rules.max_rounds:
                self.outcome = "loss"
                self.log.append(f"{emojis.icon('timer', '⌛')} The fight dragged on too long. You retreat.")
                break
            actor = self._next_actor()
            self.active = actor
            mark = len(self.log)
            ok = self._start_turn(actor)  # False: died to bleed or was stunned
            if ok and actor.side == "player":
                return
            if ok:
                self._enemy_turn(actor)
            if len(self.log) > mark:
                self._step("you" if actor.side == "player" else "enemy", mark)
        self.active = None

    def _next_actor(self) -> Unit:
        full = self.rules.meter_full
        units = self.living()
        ready = [u for u in units if u.meter >= full]
        if not ready:
            dt = min((full - u.meter) / u.eff_speed for u in units)
            for u in units:
                u.meter += dt * u.eff_speed
            ready = [u for u in units if u.meter >= full - 1e-9]
        # most meter first; on a tie the earlier unit in the list (players come first) goes
        return max(ready, key=lambda u: (u.meter, -self.units.index(u)))

    def _start_turn(self, actor: Unit) -> bool:
        """Damage over time and stuns. Returns True if the unit can act."""
        self.turns += 1
        for e in [e for e in actor.effects if e.kind in DOTS]:
            actor.hp = max(0, actor.hp - round(e.value))
            verb = "bleeds" if e.kind == "bleed" else "burns"
            self.log.append(f"{EFFECT_LABELS[e.kind]} {actor.name} {verb} for **{round(e.value)}**.")
            self._check_phase(actor)
        if not actor.alive:
            how = "bled out" if actor.has("bleed") else "burned up"
            self.log.append(f"{emojis.icon('skull', '💀')} {actor.name} {how}.")
            actor.meter = 0
            weapon_elements.explode_burn(self, actor)
            return False
        if actor.regen and actor.hp < actor.max_hp:
            gained = min(actor.max_hp - actor.hp, max(1, round(actor.max_hp * actor.regen)))
            actor.hp += gained
            self.log.append(f"　{emojis.icon('heart_green', '💚')} {actor.name} recovers **{gained}**.")
        if actor.resource_kind:
            res = self._resource_rules(actor)
            self._gain(actor, res.per_turn + (0 if actor.hurt else res.per_unhurt_turn))
        actor.hurt = False
        if actor.has("stun"):
            self.log.append(f"{emojis.icon('sparkle', '💫')} {actor.name} is stunned and loses the turn.")
            self._end_turn(actor)
            return False
        return True

    def _end_turn(self, actor: Unit) -> None:
        actor.meter = 0
        for skill_id in list(actor.cooldowns):
            actor.cooldowns[skill_id] -= 1
            if actor.cooldowns[skill_id] <= 0:
                del actor.cooldowns[skill_id]
        for e in list(actor.effects):
            if e.fresh:
                e.fresh = False
            else:
                e.turns -= 1
                if e.turns <= 0:
                    if e.explodes:
                        weapon_elements.explode_burn(self, actor)
                    actor.effects.remove(e)
        if actor.side == "enemy" and actor.alive:
            actor.next_skill = self._choose_skill(actor)
        self._check_end()
        used, actor.used_skill = actor.used_skill, False
        if used and actor.extra_turn:
            if actor.bonus_turn:  # this was the bonus move: no chain
                actor.bonus_turn = False
            elif not self.outcome and actor.alive and self.rng.random() < actor.extra_turn:
                actor.meter = self.rules.meter_full * 1000.0  # the fullest meter acts next
                actor.bonus_turn = True
                self.log.append(f"　{emojis.icon('bolt', '⚡')} {actor.name} acts again at once!")

    def _choose_skill(self, unit: Unit) -> str:
        return next((s for s in unit.skills if unit.ready(s)), unit.skills[0])

    def _enemy_turn(self, actor: Unit) -> None:
        skill = self.skill(actor.next_skill or self._choose_skill(actor))
        pool = self.targets_for(actor, skill)
        if skill.target == "ally":
            chosen = [min(pool, key=lambda u: u.hp / u.max_hp)]
        elif skill.target == "enemy":
            taunters = [u for u in pool if u.has("taunt")]
            chosen = [min(taunters or pool, key=lambda u: u.hp)]  # a taunt forces the hit, else the weakest gets it
        else:
            chosen = pool
        self._use(actor, skill, chosen)
        self._end_turn(actor)

    def _check_end(self) -> None:
        if self.outcome:
            return
        if not self.living("enemy"):
            self.outcome = "win"
            self.log.append(f"{emojis.icon('record', '🏆')} Victory!")
        elif not self.living("player"):
            self.outcome = "loss"
            self.log.append(f"{emojis.icon('skull', '💀')} You were defeated.")

    # --- skills ----------------------------------------------------------------------------------
    def _resource_rules(self, unit: Unit) -> ResourceRules:
        return self.rules.resources.get(unit.resource_kind or "", _NO_RESOURCE)

    def _gain(self, unit: Unit, amount: int) -> None:
        if unit.resource_kind and amount:
            unit.resource = min(unit.resource_max, unit.resource + amount)

    def _use(self, actor: Unit, skill: CombatSkill, targets: list[Unit]) -> None:
        if skill.cost and actor.resource_kind:
            actor.resource = max(0, actor.resource - skill.cost)
        if skill.cooldown:
            actor.cooldowns[skill.id] = skill.cooldown + 1  # +1: it counts down at the end of this very turn
        names = ", ".join(t.name for t in targets) if targets != [actor] else "itself"
        self.log.append(f"{actor.emoji} **{actor.name}** uses **{skill.name}** on {names}.")
        weapon_elements.on_skill(actor, self.rules.weapon_elements)
        self.heavy_skill = bool(skill.power) and skill.power >= self.rules.weapon_elements.tectonic_heavy_power
        if skill.ramp:  # crossbow Ratchet: from the next skill on, every skill you use adds to a damage bonus
            actor.ramp_step, actor.ramp_cap = skill.ramp, skill.ramp_cap
        elif actor.ramp_step:
            actor.ramp_bonus = min(actor.ramp_cap, actor.ramp_bonus + actor.ramp_step)
        power = skill.power
        if power:
            empower = next((e for e in actor.effects if e.kind == "empower"), None)
            if empower:
                power *= empower.value
                actor.effects.remove(empower)
                self.log.append(f"{emojis.icon('flame', '🔥')} The primed blade bites twice as deep!")
            if actor.ramp_step and actor.ramp_bonus:  # crossbow Ratchet
                power *= 1 + actor.ramp_bonus
                self.log.append(f"　{emojis.icon('up', '⬆️')} Ratchet: +{actor.ramp_bonus:.0%} damage.")
            if skill.combo_bonus and actor.combo:  # gauntlets: spend every stack
                power *= 1 + skill.combo_bonus * actor.combo
                self.log.append(f"　{emojis.icon('boom', '💥')} {actor.combo} combo stack(s) spent: +{skill.combo_bonus * actor.combo:.0%} damage.")
                actor.combo = 0
        dealt = 0
        for target in targets:
            hit_power = self._shatter(skill, target, power)
            if hit_power and skill.execute_below and target.hp < target.max_hp * skill.execute_below:
                hit_power *= skill.execute_mult
                self.log.append(f"　{emojis.icon('skull', '💀')} {target.name} is weakened: x{skill.execute_mult:g} damage!")
            if hit_power and skill.kill_below and not target.boss and target.hp < target.max_hp * skill.kill_below:
                self.log.append(f"　{emojis.icon('skull', '💀')} **{target.name}** is executed!")
                dealt += target.hp
                self._lose_hp(target, target.hp)
                continue
            for _ in range(skill.hits):
                if hit_power and target.alive and actor.alive:
                    dealt += self._hit(actor, target, hit_power, force_crit=skill.always_crit)
                    actor.combo += skill.combo_gain
            if skill.pierce and hit_power and actor.alive:
                line = self.living(target.side)
                behind = line[line.index(target) + 1] if target in line and line.index(target) + 1 < len(line) else None
                if behind is not None:
                    self.log.append(f"　{emojis.icon('next', '→')} The shot pierces through to {behind.name}.")
                    dealt += self._hit(actor, behind, hit_power * skill.pierce)
            if skill.element == "fire" and target.alive:
                self._ignite(target)
            for effect in skill.effects:
                if effect.on == "target" and target.alive:
                    self._apply(effect, actor, target)
        for effect in skill.effects:
            if effect.on == "self" and actor.alive:
                self._apply(effect, actor, actor)
        if skill.element == "storm" and skill.target == "enemy" and power and actor.alive:
            others = [u for u in self.living(targets[0].side) if u not in targets]
            if others:  # deterministic (no rng): the arc jumps to the weakest other foe
                jump = min(others, key=lambda u: u.hp)
                self.log.append(f"　{emojis.icon('bolt', '⚡')} The lightning arcs to {jump.name}!")
                self._hit(actor, jump, power * self.rules.elements.chain)
        if skill.lifesteal and dealt and actor.alive and actor.hp < actor.max_hp:
            healed = min(actor.max_hp - actor.hp, max(1, round(dealt * skill.lifesteal)))
            actor.hp += healed
            self.log.append(f"　{emojis.icon('heart_green', '💚')} {actor.name} siphons **{healed}**.")
        self._gain(actor, skill.gain)
        actor.used_skill = True
        self._check_end()

    # --- elements --------------------------------------------------------------------------------
    def _shatter(self, skill: CombatSkill, target: Unit, power: float) -> float:
        """A fire or storm hit on a chilled target deals extra damage and ends the chill."""
        if power and skill.element in ("fire", "storm") and target.has("chill"):
            target.effects = [e for e in target.effects if e.kind != "chill"]
            self.log.append(f"　{emojis.icon('snow', '❄️')} **Shatter!** The ice on {target.name} breaks.")
            return power * self.rules.elements.shatter
        return power

    def _ignite(self, target: Unit) -> None:
        """A fire hit on a burning target sets off the whole burn at once (the skill's fresh burn then lands)."""
        burn = next((e for e in target.effects if e.kind == "burn"), None)
        if burn is None:
            return
        target.effects.remove(burn)
        amount = round(burn.value * burn.turns)
        self.log.append(f"　{emojis.icon('fire', '🔥')} **Ignite!** {target.name} takes **{amount}**.")
        self._lose_hp(target, amount)

    def _lose_hp(self, unit: Unit, amount: int) -> None:
        unit.hp = max(0, unit.hp - amount)
        if not unit.alive:
            self.log.append(f"　{emojis.icon('skull', '💀')} {unit.name} falls.")
            unit.meter = 0
            weapon_elements.explode_burn(self, unit)
        else:
            self._check_phase(unit)

    def _hit(self, actor: Unit, target: Unit, power: float, reactive: bool = False, force_crit: bool = False, riders: bool = True) -> int:
        """One hit; returns the damage dealt (shield included). `reactive` = a counter-attack: it can't itself be countered or reflected
        (no ping-pong). `force_crit` = it always crits (Sniper Shot).
        `riders` = the weapon's elements react to it (off for the extra hits the elements themselves make, so they cannot chain forever)."""
        defense = target.eff_defense * (1 - weapon_elements.pierce(actor, target, self.rules.weapon_elements))
        raw = actor.eff_attack * power * self.rules.defense_scale / (self.rules.defense_scale + defense)
        crit_chance = self.rules.crit_chance + actor.crit_bonus + actor.resource * self._resource_rules(actor).crit_per_point
        crit = force_crit or self.rng.random() * 100 < crit_chance
        if crit:
            raw *= self.rules.crit_damage + actor.crit_dmg_bonus
        damage = max(1, round(raw))
        absorbed = min(target.shield, damage)
        target.shield -= absorbed
        tag = f" {emojis.icon('boom', '💥')} **CRIT**" if crit else ""
        shield = f" ({absorbed} absorbed)" if absorbed else ""
        self.log.append(f"　{emojis.icon('heart', '❤️') if target.side == 'player' else emojis.icon('next', '→')} {target.name} takes **{damage}**{shield}{tag}.")
        self._lose_hp(target, damage - absorbed)
        if actor.leech and actor.alive and actor.side != target.side and damage - absorbed > 0:
            healed = min(actor.max_hp - actor.hp, max(1, round((damage - absorbed) * actor.leech)))
            if healed > 0:
                actor.hp += healed
                self.log.append(f"　{emojis.icon('heart_green', '💚')} {actor.name} drains **{healed}**.")
        bound = next((e for e in actor.effects if e.kind == "soulbind"), None)
        if bound and actor.side != target.side:  # Soulbind: the unit's allies heal for a share of what it deals
            for ally in self.living(actor.side):
                healed = min(ally.max_hp - ally.hp, max(1, round(damage * bound.value)))
                if healed > 0:
                    ally.hp += healed
                    self.log.append(f"　{emojis.icon('heart_green', '💚')} {ally.name} is healed **{healed}** by the soulbind.")
        if actor.side == target.side:
            return damage
        if riders and actor.elements and not reactive and actor.alive:
            weapon_elements.on_hit(self, actor, target, power, damage - absorbed)
        target.hurt = True
        self._gain(target, self._resource_rules(target).on_hit_taken)
        if reactive or not actor.alive:
            return damage
        reflect = next((e for e in target.effects if e.kind == "reflect"), None)
        if reflect:
            back = max(1, round(damage * reflect.value))
            self.log.append(f"　{emojis.icon('mirror', '🪞')} {target.name} reflects **{back}** back at {actor.name}.")
            self._lose_hp(actor, back)
        if target.thorns and actor.alive:
            back = max(1, round(damage * target.thorns))
            self.log.append(f"　{emojis.icon('mirror', '🪞')} Thorns hurl **{back}** back at {actor.name}.")
            self._lose_hp(actor, back)
        counter = next((e for e in target.effects if e.kind == "counter"), None)
        if counter and target.alive and actor.alive:
            self.log.append(f"　{emojis.icon('sword', '⚔️')} {target.name} counters!")
            self._hit(target, actor, counter.value, reactive=True)
        return damage

    def _check_phase(self, unit: Unit) -> None:
        """A boss whose hp fell below the next phase's mark enters it (a big hit can skip several marks)."""
        while unit.alive and unit.phase < len(unit.phases) and unit.hp / unit.max_hp < unit.phases[unit.phase].below:
            phase = unit.phases[unit.phase]
            unit.phase += 1
            self.log.append(f"{emojis.icon('flame', '🔥')} **{unit.name}**: {phase.message}")
            if phase.skills:
                unit.skills = list(phase.skills)
                unit.cooldowns.clear()
            for buff in phase.buffs:
                self._apply(buff, unit, unit)
            unit.next_skill = self._choose_skill(unit)

    def _apply(self, effect: SkillEffect, caster: Unit, target: Unit) -> None:
        if effect.kind in target.immune:
            self.log.append(f"　{emojis.icon('cross', '🚫')} {target.name} is immune to {EFFECT_LABELS.get(effect.kind, effect.kind)}.")
            return
        if self.rng.random() * 100 >= effect.chance:
            self.log.append(f"　{emojis.icon('cross', '🙅')} {target.name} resisted.")
            return
        kind = effect.kind
        if kind == "heal":
            gained = min(target.max_hp - target.hp, round(target.max_hp * effect.value))
            target.hp += gained
            self.log.append(f"　{emojis.icon('heart_green', '💚')} {target.name} heals **{gained}**.")
        elif kind == "shield":
            amount = round(caster.max_hp * effect.value)
            target.shield += amount
            self.log.append(f"　{emojis.icon('shield', '🔰')} {target.name} gains a **{amount}** shield.")
        elif kind == "cleanse":
            target.effects = [e for e in target.effects if e.kind in BUFFS]
            self.log.append(f"　{emojis.icon('sparkle', '✨')} {target.name} is cleansed of every debuff.")
        elif kind == "restore":
            if target.resource_kind:
                target.resource = min(target.resource_max, target.resource + round(effect.value))
                self.log.append(f"　{emojis.icon('sparkle', '✨')} {target.name} restores **{round(effect.value)}** {target.resource_kind}.")
        elif kind == "meter":
            full = self.rules.meter_full
            target.meter = min(float(full), max(0.0, target.meter + full * effect.value))
            self.log.append(f"　{emojis.icon('next', '⏩') if effect.value > 0 else emojis.icon('prev', '⏪')} {target.name}'s turn meter {'fills' if effect.value > 0 else 'drains'}.")
        else:
            value = round(caster.eff_attack * effect.value) if kind in DOTS else effect.value
            fresh = target is caster and self.active is caster
            existing = next((e for e in target.effects if e.kind == kind), None)
            if existing:  # the same effect again refreshes it rather than stacking
                existing.turns, existing.value, existing.fresh = max(existing.turns, effect.turns), max(existing.value, value), fresh
            else:
                target.effects.append(ActiveEffect(kind, effect.turns, value, fresh))
            self.log.append(f"　{EFFECT_LABELS[kind]} on {target.name} ({effect.turns} turn(s)).")


# --- building a fight ----------------------------------------------------------------------------
def class_for(kind: str | None, registry: Registry | None = None):
    """The combat class a weapon kind makes you (None for bare hands)."""
    reg = registry or get_registry()
    return next((c for c in reg.combat.classes.values() if kind in c.weapons), None)


def unlocked_skills(kind: str, class_level: int, weapon_tier: int, registry: Registry | None = None, named: list[str] | tuple = ()) -> list[str]:
    """The skills of this weapon type's pool that your class level AND the weapon's tier have opened, in slot order. A named weapon
    (configs/named_weapons.toml) adds its own `named` skills from tier 1, after the type's pool."""
    reg = registry or get_registry()
    kit = [k.skill for k in reg.combat.weapons[kind].kit if k.level <= class_level and k.tier <= weapon_tier]
    return kit + [s for s in named if s not in kit]


async def current_named_skills(user: User, registry: Registry | None = None) -> list[str]:
    """The named skills of the weapon in your combat slot ([] for a normal weapon or bare hands)."""
    from cococap.services import named_weapons

    instance = await user.equipped_instance("combat")
    return named_weapons.named_skills(instance, registry) if instance is not None else []


async def current_weapon(user: User, registry: Registry | None = None) -> tuple[str | None, int]:
    """(kind, tier) of the weapon in your combat slot; (None, 1) for bare hands."""
    from cococap.services import smithing  # (smithing imports equipment, which combat also uses)

    reg = registry or get_registry()
    instance = await user.equipped_instance("combat")
    if instance is None:
        return None, 1
    return reg.item(instance.template_id).tool.kind, smithing.weapon_tier(instance)


UNARMED = "unarmed"


async def current_class(user: User, registry: Registry | None = None) -> tuple[str, int]:
    """(class id, class level) of the weapon you hold now; bare hands are the "unarmed" class."""
    reg = registry or get_registry()
    instance = await user.equipped_instance("combat")
    kind = reg.item(instance.template_id).tool.kind if instance is not None else None
    cls = class_for(kind, reg)
    key = next((cid for cid, c in reg.combat.classes.items() if c is cls), UNARMED)
    return key, User.xp_to_level((await user.skill("combat")).class_xp.get(key, 0))


LOADOUT_SIZE = 4  # fight buttons


async def loadout(user: User, registry: Registry | None = None) -> list[str]:
    """Skills on your fight buttons: your saved picks that the class level has unlocked, else the first unlocked skills of the kit."""
    reg = registry or get_registry()
    key, class_level = await current_class(user, reg)
    kind, tier = await current_weapon(user, reg)
    if key not in reg.combat.classes:
        return list(reg.combat.kits["default"])
    unlocked = unlocked_skills(kind, class_level, tier, reg, await current_named_skills(user, reg))
    saved_all = (await user.skill("combat")).loadout  # saved per weapon type (older saves are under the class id)
    saved = [s for s in (saved_all.get(kind) or saved_all.get(key, [])) if s in unlocked]
    return saved[:LOADOUT_SIZE] or unlocked[:LOADOUT_SIZE]


async def set_loadout(user: User, skill_ids: list[str], registry: Registry | None = None) -> None:
    """Save the skills for your current class (1 to 4, all unlocked)."""
    reg = registry or get_registry()
    key, class_level = await current_class(user, reg)
    kind, tier = await current_weapon(user, reg)
    if key not in reg.combat.classes:
        raise GameRuleError("Bare hands have no loadout to pick.")
    unlocked = set(unlocked_skills(kind, class_level, tier, reg, await current_named_skills(user, reg)))
    picks = list(dict.fromkeys(skill_ids))
    if not 1 <= len(picks) <= LOADOUT_SIZE or not unlocked.issuperset(picks):
        raise GameRuleError(f"Pick 1 to {LOADOUT_SIZE} skills you have unlocked.")
    if all(reg.combat.skills[s].cooldown for s in picks):
        raise GameRuleError("Keep at least one skill with no recharge, or you may have nothing to use.")
    await user.update_skill("combat", lambda s: s.loadout.__setitem__(kind, picks))


async def best_weapons(user: User, registry: Registry | None = None) -> dict[str, ItemInstance]:
    """The strongest weapon (by tool power) the player owns of each class weapon kind."""
    reg = registry or get_registry()
    kinds = set(reg.combat.weapons)
    best: dict[str, tuple[int, ItemInstance]] = {}
    for inst in await user.instances():
        tool = reg.item(inst.template_id).tool
        if tool is None or tool.kind not in kinds:
            continue
        power = equipment.effective_stats(inst, reg).power
        if tool.kind not in best or power > best[tool.kind][0]:
            best[tool.kind] = (power, inst)
    return {k: inst for k, (_, inst) in best.items()}


async def switch_weapon(user: User, kind: str | None, registry: Registry | None = None) -> None:
    """Equip the best weapon you own of this type (None = bare hands); its class follows."""
    reg = registry or get_registry()
    if kind is None:
        await user.equip("combat", None)
        return
    weapon = (await best_weapons(user, reg)).get(kind)
    if weapon is None:
        raise GameRuleError(f"You need a {reg.combat.weapons[kind].name} to fight with one.")
    await user.equip("combat", weapon.id)


async def switch_class(user: User, class_id: str | None, registry: Registry | None = None) -> None:
    """Become a class by equipping the strongest weapon you own of any of its types (None = bare hands)."""
    reg = registry or get_registry()
    if class_id is None:
        await user.equip("combat", None)
        return
    cls = reg.combat.classes[class_id]
    have = await best_weapons(user, reg)
    owned = [have[k] for k in cls.weapons if k in have]
    if not owned:
        raise GameRuleError(f"You need a {' or '.join(reg.combat.weapons[k].name for k in cls.weapons)} to become a {cls.name}.")
    await user.equip("combat", max(owned, key=lambda i: equipment.effective_stats(i, reg).power).id)


async def build_player(user: User, registry: Registry | None = None, uid: str = "p1") -> Unit:
    """Turn a player's combat level and equipped weapon into a fighting unit (its kind picks the class kit)."""
    reg = registry or get_registry()
    rules = reg.combat.player
    level = User.xp_to_level((await user.skill("combat")).xp)
    instance = await user.equipped_instance("combat")
    kind = reg.item(instance.template_id).tool.kind if instance is not None else None
    cls = class_for(kind, reg)
    skills = await loadout(user, reg) if cls else list(reg.combat.kits["default"])
    eff = equipment.effective_stats(instance, reg) if cls else None
    w = tool_effects.power_stats(kind, eff.power, reg) if cls else {}
    t = dict(eff.stats) if eff else {}  # the weapon's trait stats (fractions)
    from cococap.services import levels  # (combat levels add small stats too, weapon or not)

    for stat, amount in levels.level_stats("combat", level, reg).items():
        t[stat] = t.get(stat, 0.0) + amount
    violent_cap = reg.smithing.violent_cap if reg.smithing else 1.0
    return Unit(
        id=uid,
        name=user.name,
        side="player",
        max_hp=round((rules.base_hp + rules.hp_per_level * level + round(w.get("hp", 0))) * (1 + t.get("max_hp_pct", 0))),
        attack=rules.base_attack + round(w.get("attack", 0)) + rules.attack_per_level * level,
        defense=round((rules.base_defense + rules.defense_per_level * level + w.get("defense", 0)) * (1 + t.get("defense_pct", 0))),
        speed=round((rules.speed + round(w.get("speed", 0))) * (1 + t.get("speed_pct", 0))),
        skills=skills,
        resource_kind=cls.resource if cls else None,
        resource_max=cls.resource_max if cls else 0,
        crit_bonus=t.get("crit_chance", 0) * 100,
        crit_dmg_bonus=t.get("crit_damage", 0),
        extra_turn=min(t.get("extra_turn", 0), violent_cap),
        thorns=t.get("thorns", 0),
        leech=t.get("leech", 0),
        regen=t.get("regen", 0),
        elements=forge.weapon_elements(instance) if cls else [],
    )


def battle_with(player: Unit, enemy_ids: list[str], registry: Registry | None = None, rng: random.Random | None = None,
                planned: bool = False) -> Battle:
    """Start a battle against these enemies (ids from enemies.toml, in order) at full hp."""
    reg = registry or get_registry()
    foes = [enemy_unit(reg.enemies[eid], f"e{i + 1}") for i, eid in enumerate(enemy_ids)]
    battle = Battle(reg.combat, [player, *foes], rng, planned)
    battle.start()
    return battle


def new_battle(player: Unit, encounter_id: str, registry: Registry | None = None, rng: random.Random | None = None,
               planned: bool = False) -> Battle:
    reg = registry or get_registry()
    encounter = next((e for e in reg.combat.encounters if e.id == encounter_id), None)
    if encounter is None:
        raise CombatError("That fight doesn't exist.")
    return battle_with(player, encounter.enemies, reg, rng, planned)


def roll_foes(zone_id: str, registry: Registry | None = None, rng: random.Random | None = None) -> list[str]:
    """Who you meet in a zone: the mini-boss alone when its roll hits, else 1..max_foes picks from the pool."""
    reg = registry or get_registry()
    rng = rng or random.Random()
    zone = reg.combat.zones.get(zone_id)
    if zone is None:
        raise CombatError("That zone doesn't exist.")
    if zone.rare and rng.randint(1, 100) <= zone.rare_chance:
        return [zone.rare]
    count = rng.choices(range(1, zone.max_foes + 1), weights=reg.combat.foe_weights[: zone.max_foes])[0]
    return [rng.choice(zone.enemies) for _ in range(count)]


async def explore(user: User, zone_id: str, registry: Registry | None = None, rng: random.Random | None = None) -> Battle:
    """Walk into an open combat zone and fight whatever turns up. A loss costs nothing."""
    from cococap.services import areas

    reg = registry or get_registry()
    if zone_id not in {loc.id for loc in await areas.open_location_list(user, "combat", reg)}:
        raise CombatError("That zone is not open to you yet.")
    rng = rng or random.Random()
    return battle_with(await build_player(user, reg), roll_foes(zone_id, reg, rng), reg, rng, planned=True)


@dataclass
class Settlement:
    """What a finished fight paid."""

    xp: int = 0
    kills: int = 0
    items: dict[str, int] = field(default_factory=dict)
    bits: int = 0
    bosses: int = 0
    slain: dict[str, int] = field(default_factory=dict)  # enemy id -> kills, for the Bestiary
    part_line: str | None = None  # a weapon part this win dropped (smithing.part_line)


async def start_fight(user: User, encounter_id: str, registry: Registry | None = None, rng: random.Random | None = None) -> Battle:
    """Check the level and the key (a key is spent when you walk in, win or lose), then start the fight."""
    reg = registry or get_registry()
    encounter = next((e for e in reg.combat.encounters if e.id == encounter_id), None)
    if encounter is None:
        raise CombatError("That fight doesn't exist.")
    level = User.xp_to_level((await user.skill("combat")).xp)
    if level < encounter.min_level:
        raise CombatError(f"You need combat level {encounter.min_level} for that.")
    player = await build_player(user, reg)
    if encounter.key:
        key = reg.item(encounter.key)
        try:
            await user.remove_item(encounter.key, 1)
        except ValueError:
            raise CombatError(f"You need a {key.name} to go in. The monsters of the graveyard drop them.") from None
    return new_battle(player, encounter_id, reg, rng, planned=True)


async def settle(user: User, battle: Battle, registry: Registry | None = None, rng: random.Random | None = None) -> Settlement:
    """Pay out a finished fight: combat xp, drops from every monster that fell, and the monsters-slain count.
    Nothing is paid for a loss."""
    reg = registry or get_registry()
    rng = rng or random.Random()
    result = Settlement(xp=battle.xp_earned, kills=battle.kills)
    if battle.outcome != "win":
        return result
    await user.inc_stat("fights_won")  # quests
    from cococap.services import named_weapons, smithing  # (imported here: smithing imports the equipment module, which the engine also uses)

    named_lines: list[str] = []
    for unit in battle.units:
        if unit.side == "enemy" and not unit.alive:
            if unit.enemy_id:
                result.slain[unit.enemy_id] = result.slain.get(unit.enemy_id, 0) + 1
                named_lines += await named_weapons.roll_drops(user, unit.enemy_id, rng, reg)  # rare named parts (1 in odds per kill)
            result.bosses += unit.boss
            drop = loot.roll_kill(unit.drops, unit.drop_chance, reg, rng)
            if drop is None:
                continue
            result.bits += drop.bits
            if drop.item_id:
                result.items[drop.item_id] = result.items.get(drop.item_id, 0) + drop.quantity
    if part := await smithing.maybe_drop_weapon_part(user, rng, reg):
        result.part_line = smithing.part_line(part, reg)
    if named_lines:
        result.part_line = "\n".join([result.part_line, *named_lines] if result.part_line else named_lines)
    for item_id, n in smithing.roll_extras(rng, reg).items():  # element spirits drop from fights too
        result.items[item_id] = result.items.get(item_id, 0) + n
    class_key = (await current_class(user, reg))[0]
    if result.xp:
        await user.add_xp("combat", result.xp)
        await user.update_skill("combat", lambda s: s.class_xp.__setitem__(class_key, s.class_xp.get(class_key, 0) + result.xp))
    for item_id, quantity in result.items.items():
        await user.add_item(item_id, quantity)
    if result.bits:
        await user.credit("purse", result.bits)
    if result.kills:
        def record(skill) -> None:
            skill.stats.monsters_slain += result.kills
            skill.stats.bosses_slain += result.bosses
            for enemy_id, count in result.slain.items():
                skill.kills[enemy_id] = skill.kills.get(enemy_id, 0) + count

        await user.update_skill("combat", record)
    return result
