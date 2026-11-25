"""Tile combat (docs/plans/tile-combat.md, slice 1): one battle on a small grid, owned entirely by the server.

Units stand on tiles and face one of four ways. Turns come from the speed meter (the same meter as configs/combat.toml). On your
turn you may walk up to your move stat, then use ONE skill, which ends the turn. A skill hits the tiles of its pattern (offsets
from you, rotated to your facing); a skill with `move` first dashes you forward. Foes walk into reach and attack; only a CHARGED
skill is shown in advance (its tiles are listed in the state for one foe turn). Crits and blocks open a press: the client plays a
short timing bar and reports a quality 0..1, the server decides what it is worth (skill-check rule: the client mints no damage).

Slice 1 uses the plain numbers of `combat.toml`: power, hits, cooldown, always_crit and attack/defense/speed buffs and debuffs.
Class resources (cost/gain) and the other rider effects are not used in tile fights yet. Win/lose pays through `combat.settle`.
"""

import random
from collections import deque
from dataclasses import dataclass, field

from cococap.registry import Registry, get_registry
from cococap.services import combat
from cococap.services.combat import ActiveEffect, CombatError, Unit
from cococap.user import User

FACINGS = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1)}
SELF_BUFFS = {"attack_up", "defense_up", "speed_up", "empower"}
DEBUFFS = {"attack_down", "defense_down", "speed_down", "chill"}
DOTS = {"burn", "bleed"}  # damage each turn of the bearer; the stored value is the damage per turn, fixed when it is applied
SELF_COOLDOWN = 3  # a skill that costs class resource in the bot has no cooldown there; here it recharges this long instead

Tile = tuple[int, int]


def skill_pattern(skill) -> list[Tile]:
    """The offsets (forward, side) a skill hits: its own pattern, else nothing for self skills and the tile in front."""
    if skill.pattern is not None:
        return [tuple(p) for p in skill.pattern]
    if skill.target in ("self", "ally", "all_allies") or skill.power <= 0:
        return []
    return [(1, 0)]


def rotate(pos: Tile, facing: str, pattern: list[Tile]) -> list[Tile]:
    """Pattern offsets as board tiles for a unit at `pos` looking `facing` (forward = the facing, side = a quarter turn clockwise)."""
    fx, fy = FACINGS[facing]
    sx, sy = -fy, fx
    return [(pos[0] + a * fx + b * sx, pos[1] + a * fy + b * sy) for a, b in pattern]


def facing_toward(src: Tile, dst: Tile) -> str:
    dx, dy = dst[0] - src[0], dst[1] - src[1]
    if abs(dx) >= abs(dy):
        return "right" if dx > 0 else "left"
    return "down" if dy > 0 else "up"


def cooldown_of(skill) -> int:
    return skill.cooldown or (SELF_COOLDOWN if skill.cost else 0)


@dataclass
class Press:
    """A timing press the client must report before the fight goes on."""

    kind: str  # "crit" (adds crit damage) or "block" (cuts a charged hit)
    hits: list[tuple[str, int]] = field(default_factory=list)  # crit: (target id, extra damage at a perfect press)
    damage: int = 0  # block: the hit's damage with no block
    source: str = ""  # block: the foe that charged it


@dataclass
class Charge:
    skill_id: str
    tiles: list[Tile]
    facing: str
    target: Tile | None = None


class TacticalBattle:
    def __init__(self, rules, units: list[Unit], rng: random.Random | None = None, zone: str = ""):
        self.rules = rules
        self.units = units
        self.rng = rng or random.Random()
        self.zone = zone
        self.w, self.h = rules.board_width, rules.board_height
        self.pos: dict[str, Tile] = {}
        self.facing: dict[str, str] = {}
        self.charges: dict[str, Charge] = {}
        self.actor_id: str | None = None  # the player whose turn it is (None while foes act)
        self.pending: Press | None = None
        self.outcome: str | None = None
        self.turns = 0
        self.events: list[dict] = []
        self.settled = False
        self.summary: dict | None = None
        self._place()
        self._run()

    # --- lookups -----------------------------------------------------------------------------
    @property
    def player(self) -> Unit:
        return next(u for u in self.units if u.side == "player")

    def unit(self, uid: str) -> Unit:
        return next(u for u in self.units if u.id == uid)

    def living(self, side: str | None = None) -> list[Unit]:
        return [u for u in self.units if u.alive and (side is None or u.side == side)]

    def unit_at(self, tile: Tile) -> Unit | None:
        return next((u for u in self.living() if self.pos[u.id] == tile), None)

    def inside(self, tile: Tile) -> bool:
        return 0 <= tile[0] < self.w and 0 <= tile[1] < self.h

    @property
    def xp_earned(self) -> int:  # (what combat.settle reads)
        return sum(u.xp for u in self.units if u.side == "enemy") if self.outcome == "win" else 0

    @property
    def kills(self) -> int:
        return sum(1 for u in self.units if u.side == "enemy" and not u.alive)

    def _place(self) -> None:
        player = self.player
        self.pos[player.id] = (1, self.h // 2)
        self.facing[player.id] = "right"
        foes = [u for u in self.units if u.side == "enemy"]
        n = len(foes)
        rows = [self.h // 2] if n == 1 else [1, self.h - 2] if n == 2 else [1, self.h // 2, self.h - 2]
        for i, foe in enumerate(foes):
            self.pos[foe.id] = (self.w - 2 - (i % 2 if n > 1 else 0), rows[i] if n <= 3 else i % self.h)
            self.facing[foe.id] = "left"

    # --- movement ----------------------------------------------------------------------------
    def reachable(self, unit: Unit, steps: int) -> dict[Tile, int]:
        """Tiles the unit can walk to (orthogonal steps through free tiles) mapped to their distance; its own tile is 0."""
        start = self.pos[unit.id]
        dist = {start: 0}
        queue = deque([start])
        while queue:
            cur = queue.popleft()
            if dist[cur] >= steps:
                continue
            for dx, dy in FACINGS.values():
                nxt = (cur[0] + dx, cur[1] + dy)
                if nxt in dist or not self.inside(nxt) or self.unit_at(nxt):
                    continue
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
        return dist

    def _dash(self, unit: Unit, facing: str, steps: int) -> None:
        dx, dy = FACINGS[facing]
        x, y = self.pos[unit.id]
        for _ in range(steps):
            nxt = (x + dx, y + dy)
            if not self.inside(nxt) or self.unit_at(nxt):
                break
            x, y = nxt
        if (x, y) != self.pos[unit.id]:
            self.events.append({"t": "move", "unit": unit.id, "to": [x, y]})
        self.pos[unit.id] = (x, y)

    # --- turn order --------------------------------------------------------------------------
    def turn_order(self, count: int = 8) -> list[Unit]:
        """The next units to act from the current meters and speeds (later speed effects are ignored)."""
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

    def _next_actor(self) -> Unit:
        living = self.living()
        full = self.rules.meter_full
        dt = min(max(0.0, (full - u.meter) / u.eff_speed) for u in living)
        for u in living:
            u.meter += dt * u.eff_speed
        order = {u.id: i for i, u in enumerate(self.units)}
        actor = max((u for u in living if u.meter >= full - 1e-9), key=lambda u: (u.meter, -order[u.id]))
        actor.meter = 0.0
        return actor

    def _run(self) -> None:
        """Let foes act until it is the player's turn, a press is waiting, or the fight is over."""
        while self.outcome is None and self.pending is None and self.actor_id is None:
            if self.turns >= self.rules.max_rounds:
                self.outcome = "loss"
                break
            actor = self._next_actor()
            self.turns += 1
            for sid in list(actor.cooldowns):
                actor.cooldowns[sid] = max(0, actor.cooldowns[sid] - 1)
            if actor.side == "player":
                self.actor_id = actor.id
                return
            self._foe_turn(actor)
            self._end_turn(actor)

    def _end_turn(self, unit: Unit) -> None:
        for e in [e for e in unit.effects if e.kind in DOTS]:
            if unit.alive:
                self._deal(unit, max(1, round(e.value)))
        for e in unit.effects:
            if e.fresh:
                e.fresh = False
            else:
                e.turns -= 1
        unit.effects = [e for e in unit.effects if e.turns > 0]

    def _check_end(self) -> None:
        if not self.player.alive:
            self.outcome = "loss"
        elif not self.living("enemy"):
            self.outcome = "win"

    # --- damage ------------------------------------------------------------------------------
    def _damage(self, actor: Unit, target: Unit, power: float, crit: bool = False) -> int:
        raw = actor.eff_attack * power * self.rules.defense_scale / (self.rules.defense_scale + target.eff_defense)
        return max(1, round(raw))

    def _deal(self, target: Unit, amount: int, crit: bool = False) -> None:
        absorbed = min(target.shield, amount)
        target.shield -= absorbed
        target.hp = max(0, target.hp - (amount - absorbed))
        x, y = self.pos[target.id]
        self.events.append({"t": "hit", "unit": target.id, "amount": amount, "hp": target.hp, "crit": crit, "x": x, "y": y})  # hp = what is left, so a client never has to subtract
        if not target.alive:
            self.events.append({"t": "down", "unit": target.id})
        self._check_end()

    # --- the player's turn -------------------------------------------------------------------
    def aim(self, actor: Unit, skill, facing: str, target: Tile | None) -> list[Tile]:
        """The board tiles this skill would hit from where `actor` stands now (raises if a targeted skill's tile is out of range)."""
        pos = self.pos[actor.id]
        if skill.shape == "ray":
            dx, dy = FACINGS[facing]
            tiles: list[Tile] = []
            for i in range(1, skill.range + 1):
                tile = (pos[0] + i * dx, pos[1] + i * dy)
                if not self.inside(tile):
                    break
                tiles.append(tile)
                if not skill.through and self.unit_at(tile):
                    break  # a plain shot stops at the first unit
            return tiles
        if skill.shape == "target":
            if target is None:
                raise CombatError("Pick a tile to aim at.")
            if not self.inside(target) or not 1 <= abs(target[0] - pos[0]) + abs(target[1] - pos[1]) <= skill.range:
                raise CombatError("That tile is out of range.")
            return [t for t in ((target[0] + a, target[1] + b) for a, b in (skill.area or [(0, 0)])) if self.inside(t)]
        return [t for t in rotate(pos, facing, skill_pattern(skill)) if self.inside(t)]

    def act(self, skill_id: str | None, move: Tile | None = None, facing: str | None = None, target: Tile | None = None) -> None:
        """The player's turn: optionally walk to `move`, then use `skill_id` toward `facing` (or at the `target` tile for targeted skills);
        None = just end the turn."""
        self.events = []
        if self.outcome:
            raise CombatError("The fight is over.")
        if self.pending is not None:
            raise CombatError("Finish the timing press first.")
        if self.actor_id is None:
            raise CombatError("It is not your turn.")
        player = self.player
        if facing is not None and facing not in FACINGS:
            raise CombatError("Face up, down, left or right.")
        target = tuple(target) if target is not None else None
        skill = None
        if skill_id is not None:
            if skill_id not in player.skills:
                raise CombatError("You don't have that skill.")
            skill = self.rules.skills[skill_id]
            if not player.ready(skill_id):
                raise CombatError(f"{skill.name} is still recharging.")
        dest = tuple(move) if move is not None else self.pos[player.id]
        if dest != self.pos[player.id] and dest not in self.reachable(player, self.rules.player.move):
            raise CombatError("You can't walk there.")
        if skill is not None and skill.shape == "target":  # check the aim from where you will stand, before anything changes
            here = self.pos[player.id]
            self.pos[player.id] = dest
            try:
                self.aim(player, skill, facing or self.facing[player.id], target)
            finally:
                self.pos[player.id] = here
        if dest != self.pos[player.id]:
            self.pos[player.id] = dest
            self.events.append({"t": "move", "unit": player.id, "to": list(dest)})
        if skill is not None and skill.shape == "target":
            facing = facing_toward(dest, target)
        if facing is not None:
            self.facing[player.id] = facing
        self.actor_id = None
        due = self.charges.pop(player.id, None)
        if due is not None:  # your own charged skill (Meteor) from last turn lands now, before this turn's action
            self._fire(player, self.rules.skills[due.skill_id], due.tiles, due.target, press=False)
        if skill is not None and self.outcome is None:
            self._use(player, skill, target)
            player.cooldowns[skill.id] = cooldown_of(skill)
        if self.outcome is None:
            self._end_turn(player)
        if self.pending is None and self.outcome is None:
            self._run()

    def _use(self, actor: Unit, skill, target: Tile | None = None) -> None:
        facing = self.facing[actor.id]
        self.events.append({"t": "skill", "unit": actor.id, "skill": skill.id})
        if skill.move:
            self._dash(actor, facing, skill.move)
        tiles = self.aim(actor, skill, facing, target)
        if skill.charged and actor.side == "player":  # shown on the board for a turn, lands at the start of your next one
            self.charges[actor.id] = Charge(skill.id, tiles, facing, target)
            self.events.append({"t": "charge", "unit": actor.id, "tiles": [list(t) for t in tiles]})
            return
        self._fire(actor, skill, tiles, target)

    def _fire(self, actor: Unit, skill, tiles: list[Tile], target: Tile | None, press: bool = True) -> None:
        self.events.append({"t": "swing", "unit": actor.id, "skill": skill.id, "tiles": [list(t) for t in tiles]})
        for e in skill.effects:
            if e.kind in SELF_BUFFS and (e.on == "self" or skill.target == "self"):
                actor.effects.append(ActiveEffect(e.kind, e.turns, e.value, fresh=True))
        if skill.power <= 0:
            return
        foe_side = "enemy" if actor.side == "player" else "player"
        targets = [u for u in self.living(foe_side) if self.pos[u.id] in tiles]
        if skill.chain and targets:  # jump from the hit foe to the nearest others, each a little weaker
            last, seen = targets[0], {targets[0].id}
            for _ in range(skill.chain):
                rest = [u for u in self.living(foe_side) if u.id not in seen]
                if not rest:
                    break
                last = min(rest, key=lambda u: abs(self.pos[u.id][0] - self.pos[last.id][0]) + abs(self.pos[u.id][1] - self.pos[last.id][1]))
                seen.add(last.id)
                targets.append(last)
        mult = 1.0
        boost = next((e for e in actor.effects if e.kind == "empower"), None)
        if boost is not None:  # the next damaging skill hits harder, once
            mult = boost.value
            actor.effects.remove(boost)
        crit_hits: list[tuple[str, int]] = []
        for i, victim in enumerate(targets):
            link = self.rules.elements.chain if skill.chain and i > 0 else 1.0
            for _ in range(skill.hits):
                if not victim.alive:
                    break
                power = skill.power * mult * link
                if skill.close_mult < 1 and abs(self.pos[actor.id][0] - self.pos[victim.id][0]) + abs(self.pos[actor.id][1] - self.pos[victim.id][1]) == 1:
                    power *= skill.close_mult  # bows are weak up close
                damage = self._damage(actor, victim, power)
                crit = skill.always_crit or self.rng.random() * 100 < self.rules.crit_chance + actor.crit_bonus
                if crit and actor.side == "player":
                    extra = round(damage * (self.rules.crit_damage + actor.crit_dmg_bonus - 1))
                    crit_hits.append((victim.id, extra))
                elif crit:
                    damage = round(damage * self.rules.crit_damage)
                self._deal(victim, damage, crit=crit)
            for e in skill.effects:
                if e.on != "target" or not victim.alive or self.rng.random() * 100 >= e.chance:
                    continue
                if e.kind in DEBUFFS:
                    victim.effects.append(ActiveEffect(e.kind, e.turns, e.value))
                elif e.kind in DOTS:
                    victim.effects.append(ActiveEffect(e.kind, e.turns, max(1, round(actor.eff_attack * e.value))))
        if crit_hits and press:
            self.pending = Press("crit", hits=crit_hits)
        else:  # a delayed blast has no press: its crits count in full
            for uid, extra in crit_hits:
                if self.unit(uid).alive:
                    self._deal(self.unit(uid), max(1, extra), crit=True)

    # --- foes --------------------------------------------------------------------------------
    def _foe_turn(self, foe: Unit) -> None:
        player = self.player
        charge = self.charges.pop(foe.id, None)
        if charge is not None:
            self.facing[foe.id] = charge.facing
            skill = self.rules.skills[charge.skill_id]
            self.events.append({"t": "skill", "unit": foe.id, "skill": skill.id})
            self.events.append({"t": "swing", "unit": foe.id, "skill": skill.id, "tiles": [list(t) for t in charge.tiles]})
            if self.pos[player.id] in charge.tiles:
                damage = self._damage(foe, player, skill.power)
                self.pending = Press("block", damage=damage, source=foe.id)
            return
        skills = [self.rules.skills[s] for s in foe.skills if foe.ready(s)] or [self.rules.skills[foe.skills[-1]]]
        walk = self.reachable(foe, self.rules.enemy_move)
        goal = self.pos[player.id]
        for skill in skills:
            best = None  # (distance walked, tile, facing)
            for tile, dist in walk.items():
                for face in FACINGS:
                    if goal in rotate(tile, face, skill_pattern(skill)) and (best is None or dist < best[0]):
                        best = (dist, tile, face)
            if best is None:
                continue
            _, tile, face = best
            if tile != self.pos[foe.id]:
                self.events.append({"t": "move", "unit": foe.id, "to": list(tile)})
            self.pos[foe.id] = tile
            self.facing[foe.id] = face
            foe.cooldowns[skill.id] = cooldown_of(skill)
            if skill.charged:
                tiles = [t for t in rotate(tile, face, skill_pattern(skill)) if self.inside(t)]
                self.charges[foe.id] = Charge(skill.id, tiles, face)
                self.events.append({"t": "charge", "unit": foe.id, "tiles": [list(t) for t in tiles]})
            else:
                self._use(foe, skill)
            return
        # nobody in reach: walk toward the player (closest tile, fewest steps), stepping out of a charged blast if one is coming
        danger = {t for uid, c in self.charges.items() if self.unit(uid).side == "player" for t in c.tiles}
        walk = {t: d for t, d in walk.items() if t not in danger} or walk
        tile = min(walk, key=lambda t: (abs(t[0] - goal[0]) + abs(t[1] - goal[1]), walk[t]))
        if tile != self.pos[foe.id]:
            self.events.append({"t": "move", "unit": foe.id, "to": list(tile)})
        self.pos[foe.id] = tile
        self.facing[foe.id] = facing_toward(tile, goal)

    # --- presses -----------------------------------------------------------------------------
    def press(self, quality: float) -> None:
        """Resolve the waiting timing press. `quality` 0..1 is all the client reports; its worth is decided here."""
        self.events = []
        if self.pending is None:
            raise CombatError("There is no press to play.")
        q = min(1.0, max(0.0, float(quality)))
        press, self.pending = self.pending, None
        if press.kind == "crit":
            scale = q if q >= self.rules.crit_press_min else 0.0
            for uid, extra in press.hits:
                target = self.unit(uid)
                if target.alive and extra and scale:
                    self._deal(target, max(1, round(extra * scale)), crit=True)
            self.events.append({"t": "press", "kind": "crit", "quality": q})
        else:
            damage = max(1, round(press.damage * (1 - self.rules.block_cut * q)))
            self.events.append({"t": "press", "kind": "block", "quality": q})
            self._deal(self.player, damage)
        if self.outcome is None:
            self._run()

    def forfeit(self) -> None:
        if self.outcome is None:
            self.outcome = "loss"
            self.pending = None


# --- starting and paying a fight ----------------------------------------------------------------
async def start(user: User, zone_id: str, registry: Registry | None = None, rng: random.Random | None = None) -> TacticalBattle:
    """Walk into an open combat zone and fight whatever turns up on the board. A loss costs nothing."""
    from cococap.services import areas

    reg = registry or get_registry()
    if zone_id not in {loc.id for loc in await areas.open_location_list(user, "combat", reg)}:
        raise CombatError("That zone is not open to you yet.")
    rng = rng or random.Random()
    player = await combat.build_player(user, reg)
    foes = [combat.enemy_unit(reg.enemies[eid], f"e{i + 1}") for i, eid in enumerate(combat.roll_foes(zone_id, reg, rng))]
    return TacticalBattle(reg.combat, [player, *foes], rng, zone_id)


async def settle(user: User, battle: TacticalBattle, registry: Registry | None = None, rng: random.Random | None = None):
    """Pay a finished fight once (xp, drops, kills via `combat.settle`); a loss pays nothing."""
    if battle.settled or battle.outcome is None:
        return battle.summary
    battle.settled = True
    paid = await combat.settle(user, battle, registry, rng)  # (reads units, outcome, xp_earned, kills)
    battle.summary = {"outcome": battle.outcome, "xp": paid.xp, "kills": paid.kills, "items": dict(paid.items), "bits": paid.bits,
                      "part": paid.part_line}
    return battle.summary
