Status: BUILT 2026-11-22 (steps 1-5; step 1 on master, 2-5 on a worktree branch, not merged). Docs (changelog, notice, STATUS) done; DESIGN.md section and deleting this plan remain for the merge. Builds on `weapon-types.md` (12 types) and `weapon-elements.md` (element effects). 

# The Forge, nits, and element imbuing

## Owner's decisions (2026-11-22)
- **The Forge** is its own location, unlocked at the **Rust Belt**. Only the Forge can make the specialty weapon types. The Smithing page keeps
  the basics: the 4 tools and one basic weapon per class (Sword, Bow, Staff, Shield). Battle Axe, Daggers, Crossbow, Sling, Wand, Orb, Mace and Board
  and Gauntlets are made **only at the Forge**, and you have to be standing in the Rust Belt to use it.
- **Nits:** forging a weapon also costs a few **nits**, a small currency-like material. There is **one kind**, and **every skill drops it**
  (mining, fishing, foraging, farming and combat).
- **Imbuing:** to put an element on a weapon, a part has to be imbued. A **Wizard in the Twilight Desert** imbues a weapon part in exchange for
  the matching **Spirit of an element**. He can only imbue **one part** of a weapon. His **brother, met later in the Aerial Glades**, imbues the
  other part. So players meet elements early (one per weapon), but Resonances and special pairs (both parts) start in the Aerial Glades.
- **Element spirits replace the skill spirits.** The 4 spirits we have today (Fields, Sea, Forest, Mines) become 6: **Spirit of Fire, Frost, Light,
  Shadow, Earth, Storm.** **Any skill can drop any of the six**, at random.
- **"Holy" is renamed "Light"** everywhere in `weapon-elements.md` (Radiant stays the Light Resonance; Eclipse is still Light + Shadow).

## Design
**Which part each wizard imbues.** To keep "one part each" simple and impossible to get around, the Twilight Desert wizard imbues **Cores** only
and his brother imbues **Bindings** only. Imbuing is done on loose parts (before forging), as the owner asked. A part holds one element; imbuing it
again replaces the old one (the old spirit is lost). Tool parts (base, trim, accent) cannot be imbued.

**Data**
- `configs/forge.toml` (new): the Forge's area, which kinds are Forge-only, the nit cost of a weapon (by the parts' tiers, e.g. the sum of a per-tier
  table: T1 2 ... T8 40, TODO(balance)), and the two wizards (`[[imbuer]]` id, name, area, part type it imbues, dialogue lines, a bits fee per tier).
- `configs/areas.toml`: a `[[gate]] feature = "forge"` at `rust_belt`, gates for the two wizards (`twilight_desert`, `aerial_glades`), and a spot
  for each on the Map page (like the merchant).
- `configs/items.toml`: `material_nit` (one stackable item, low rarity), and the 6 `spirit_of_<element>` items (rarity 5).
- `configs/drops.toml` (or the shared drop roll): nits drop from every skill action and won fight, a few at a time; each action has the old
  spirit chance (about 1 in 1,100) of a spirit, and the element is picked at random from the 6.
- A weapon part stores its element in `rolled` (`{"tier": 5, "element": "fire"}`): no new column, no migration for parts. A forged weapon copies
  each part's element into its `parts` dict, so combat reads it from the weapon.

**Rules (`cococap/services/forge.py`, no discord)**
- `forge_weapon(user, kind, core_id, binding_id, picks, rng)`: refuses unless you are at the Forge and the kind is Forge-only; takes the nits, then
  builds the weapon exactly as `smithing.smith_weapon` does. `smithing.smith_weapon` refuses Forge-only kinds and also charges nits for the basic weapons
  (owner: forging any weapon costs nits).
- `imbue(user, imbuer_id, part_id, element)`: you must be in that wizard's area, the part must be the type he imbues, you pay one spirit of that element
  (plus the bits fee).
- `weapon_elements(weapon) -> list[str]`: the elements on its parts, for combat.

**Combat (`services/combat.py`)**: element riders from `weapon-elements.md` on every hit, each a chance per hit (TODO(balance) ~25%): Frost chill,
Fire burn, Storm chain, Light heal, Shadow execute threshold, Earth defense ignore + small stun. Resonances (the same element on both parts) and the 3
special pairs (Firefrost, Eclipse, Maelstrom) are built in the same phase. Players simply can't reach them before the Aerial Glades.

**Screens**
- **Forge** (a new screen, opened from its Map spot in the Rust Belt): pick a class, then a specialty type (the same two dropdowns the Smithing page
  uses now), then Core, Binding and traits, then a preview showing the nit cost and the elements, then Forge. It reuses `SmithingPane`'s steps.
- **Smithing page**: the class dropdown only lists the basic weapon of each class, plus a line pointing to the Forge.
- **Wizard** (a dialogue character, like the merchant): his lines, then a pane that lists your Cores (or Bindings for the brother), lets you pick an
  element you have a spirit for, and imbues the part. The Parts tab and the part dropdowns show a part's element emoji.

**Old spirits.** Removing `spirit_of_the_fields/sea/forest/mines` changes item ids, so that step lands on master **first and alone** (the `remove-item`
skill): a migration converts each old spirit a player holds into one random element spirit, the drop tables are switched to the new roll, and their emoji are
retired. Back up `data/cococap.db` first.

## What was built (2026-11-22)
- **Nits**: `material_nit` (placeholder emoji, category material, not starred). `[extras]` in `configs/smithing.toml` (`nit`, `nit_min`/`nit_max` = 1-3 per action or won fight) via `smithing.roll_extras`; `nit_cost` = nits per PART tier (2, 6, 15, 40, 100, 250, 600, 1500), a weapon pays for both parts. Tools cost none. Taken only after every check passes.
- **The Forge**: `configs/forge.toml` (name, line, forge-only kinds, elements, imbuers), `ForgeRules` in the registry, `[[gate]] forge` at the Rust Belt, `services/forge.py` (`where_text`, `forge_weapon`), `ForgeScreen` (a `SmithingPane` subclass; class -> specialty type), a Map row only while you stand in the Rust Belt. `smithing.smith_weapon` refuses Forge kinds; `smithing.build_weapon` is the shared builder. The Smithing page lists the 4 tools + the 4 basic weapons directly and points to the Forge.
- **Imbuing**: gates `dune_wizard` (Twilight Desert, cores) and `glade_wizard` (Aerial Glades, bindings); `forge.imbue` (his part type only, his area only, one `spirit_of_<element>` + a bits fee by part tier in `forge.toml`); the element sits in the part's `rolled` dict and is copied into a weapon's `parts` dict (`smithing._flag`: salvage and swap_part keep it); `ImbueScreen` (opened from Map rows, with a first-time dialogue and the placeholder portrait); part labels show the element emoji.
- **Combat**: `[weapon_elements]` in `configs/combat.toml`, `services/weapon_elements.py`; `build_player` reads `forge.weapon_elements(weapon)`.
- **Tests**: nits are off by default in tests (autouse fixture; marker `nits` turns them on); the open test world also lets the Forge and wizards work anywhere.

## Steps (each a commit)
1. DONE (migration 0017; owner: spirits can no longer be given to pets, carried ones keep their bonus; the fishing chest no longer holds a spirit). Spirits: 6 element spirit items + the random-element drop roll in every skill and in combat; remove the 4 old spirits with a converting migration
   (master first, alone).
2. Nits: `material_nit` + drops from every skill and fight; nit cost on weapon forging (the basics on the Smithing page too).
3. The Forge: `forge.toml`, the gate and Map spot at the Rust Belt, `services/forge.py`, the Forge screen; specialty kinds become Forge-only.
4. Imbuing: the element on parts, the two wizards (gates, Map spots, dialogue, imbue pane), and part labels showing elements.
5. Combat: single-element riders, Resonances, the special pairs (`weapon-elements.md`, Holy -> Light).
6. Docs: DESIGN.md sections, STATUS line, changelog + notice (spirits changed, the Forge opened), delete this plan.

## Art needed (`make-emoji`, owner approves)
6 element spirit emoji, a nit emoji, the 6 element emoji + 3 special-pair emoji (`weapon-elements.md`), a Forge location icon, and portraits for the
two wizards.

## Open (owner)
- Built with proposals confirmed as written: Tempest (each chain runs twice), Firefrost (consumed in a blast over every foe, once per application), Eclipse (grows each turn you act, capped). Radiant's ally heal and Tectonic's "heavy skill" (power >= 2.0) are my reading: check them.
- Not built: element resistances/weaknesses on enemies; Resonance bonus text on the Class page.
- Names for the two wizards (placeholder: "the Dune Wizard" and his brother "the Glade Wizard").
- Nit amounts (drop size and the cost per tier) and the wizards' bits fee: guesses until a balance pass.
- From `weapon-elements.md`: Tempest and the Firefrost / Eclipse proposals.

## Tests
Specialty kinds refused outside the Forge and on the Smithing page; nits taken (and refused when short); a wizard imbues only his part type, only
in his area, only with the matching spirit; a weapon carries its parts' elements; each rider and Resonance does its thing (mutation-check one); the
spirit migration converts every old stack; the Forge and wizard screens stay within Discord limits.
