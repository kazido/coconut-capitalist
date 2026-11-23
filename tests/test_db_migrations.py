import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from cococap.db import Database, close_database, init_database
from cococap.db.migrate import upgrade_sync
from cococap.db.tables import Base
from cococap.user import User


def test_migrations_produce_exactly_the_model_schema(tmp_path):
    """If someone edits tables.py without adding a migration, this fails."""
    path = tmp_path / "m.db"
    upgrade_sync(f"sqlite:///{path}")
    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f"tables.py differs from migrations: {diff}"


def test_migrating_twice_is_a_noop(tmp_path):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    upgrade_sync(url)
    upgrade_sync(url)


async def test_bot_startup_path_uses_migrations_and_enforces_constraints(tmp_path):
    db = await init_database(Database.from_path(tmp_path / "prod.db"), migrate=True)
    try:
        user = await User.get(1)
        await user.add_item("fish_cod", 2)
        assert await user.items() == {"fish_cod": 2}
        async with db.session() as session:
            with pytest.raises(IntegrityError):  # CHECK constraints exist in the migrated schema too
                await session.execute(text("UPDATE users SET purse = -5"))
    finally:
        await close_database()


async def test_wal_mode_and_foreign_keys_are_on(db):
    async with db.session() as session:
        assert (await session.execute(text("PRAGMA journal_mode"))).scalar() == "wal"
        assert (await session.execute(text("PRAGMA foreign_keys"))).scalar() == 1


def test_the_material_cull_refunds_the_removed_items_at_their_sell_price(tmp_path):
    """Migration 0008: whoever held a removed material gets its sell price per item in bits, and the stack is deleted."""
    import sqlite3

    from cococap.db.migrate import upgrade_sync

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0007")
    con = sqlite3.connect(tmp_path / "old.db")
    # every required column gets a filler (the old schema has no database defaults), then the purse
    cols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(users)") if r[3] and r[4] is None]
    for uid, purse in ((1, 1000), (2, 5)):
        values = {name: (uid if name == "discord_id" else purse if name == "purse" else "x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in cols}
        con.execute(f"INSERT INTO users ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.executemany(
        "INSERT INTO user_items (user_id, item_id, quantity) VALUES (?, ?, ?)",
        [(1, "pine_resin", 3), (1, "golden_pollen", 2), (1, "material_hardwood", 7), (2, "material_copper_ore", 4)],
    )
    con.commit()
    con.close()
    upgrade_sync(url)
    con = sqlite3.connect(tmp_path / "old.db")
    purses = dict(con.execute("SELECT discord_id, purse FROM users"))
    items = set(con.execute("SELECT user_id, item_id FROM user_items"))
    assert purses == {1: 1000 + 3 * 3500 + 2 * 50000, 2: 5}
    assert items == {(1, "material_hardwood"), (2, "material_copper_ore")}


def test_prefixed_ids_migration_renames_every_stored_id_and_back(tmp_path):
    """Migration 0009: inventory, tool templates, skill/pethouse JSON and starter stats all get the new ids; downgrade restores them."""
    import json
    import sqlite3

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0008")
    con = sqlite3.connect(tmp_path / "old.db")
    cols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(users)") if r[3] and r[4] is None]
    values = {name: (1 if name == "discord_id" else "x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in cols}
    values["pethouse"] = json.dumps({"active": "dog", "pets": {"dog": {"stars": 1}, "cat": {"stars": 2}}})
    con.execute(f"INSERT INTO users ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.executemany("INSERT INTO user_items (user_id, item_id, quantity) VALUES (1, ?, ?)", [("cod", 2), ("copper_ore", 3), ("scroll_double_strike", 1)])
    con.execute("INSERT INTO item_instances (owner_id, template_id, rolled, enchants) VALUES (1, 'rookiepickaxe', '{}', '{}')")
    con.execute("INSERT INTO user_skills (user_id, skill, xp, data) VALUES (1, 'farming', 0, ?)", [json.dumps({"seeds": {"apple_seed": 4}, "plots": [{"crop": "apple"}]})])
    con.execute("INSERT INTO user_stats (user_id, name, value) VALUES (1, 'starter_claimed_starter_rod', 1), (1, 'hl_wins', 5)")
    con.commit()
    con.close()

    upgrade_sync(url)
    con = sqlite3.connect(tmp_path / "old.db")
    assert dict(con.execute("SELECT item_id, quantity FROM user_items")) == {"fish_cod": 2, "material_copper_ore": 3, "scroll_double_strike": 1}
    assert con.execute("SELECT template_id FROM item_instances").fetchone() == ("tool_pickaxe_rookie",)
    assert json.loads(con.execute("SELECT data FROM user_skills").fetchone()[0]) == {"seeds": {"seed_apple": 4}, "plots": [{"crop": "crop_apple"}]}
    house = json.loads(con.execute("SELECT pethouse FROM users").fetchone()[0])
    assert house == {"active": "cinder", "pets": {"cinder": {"stars": 1}, "drizzle": {"stars": 2}}}
    assert dict(con.execute("SELECT name, value FROM user_stats")) == {"starter_claimed_tool_rod_starter": 1, "hl_wins": 5}
    con.close()

    from alembic import command

    from cococap.db.migrate import _config

    command.downgrade(_config(url), "0008")
    con = sqlite3.connect(tmp_path / "old.db")
    assert dict(con.execute("SELECT item_id, quantity FROM user_items")) == {"cod": 2, "copper_ore": 3, "scroll_double_strike": 1}
    assert json.loads(con.execute("SELECT pethouse FROM users").fetchone()[0])["active"] == "dog"


def test_cutting_the_zone_materials_swaps_them_for_a_few_original_ones(tmp_path):
    """Migration 0010: each distinct zone material held (any star) becomes 2 plant fiber + 2 compost; the stacks are deleted."""
    import sqlite3

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0009")
    con = sqlite3.connect(tmp_path / "old.db")
    cols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(users)") if r[3] and r[4] is None]
    for uid in (1, 2):
        values = {name: (uid if name == "discord_id" else "x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in cols}
        con.execute(f"INSERT INTO users ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.executemany(
        "INSERT INTO user_items (user_id, item_id, quantity) VALUES (?, ?, ?)",
        [(1, "material_slime_goo", 50), (1, "material_slime_goo_s2", 3), (1, "material_pale_bloom", 9), (1, "material_compost", 10), (2, "material_copper_ore", 4)],
    )
    con.commit()
    con.close()
    upgrade_sync(url)
    con = sqlite3.connect(tmp_path / "old.db")
    items = {(u, i): q for u, i, q in con.execute("SELECT user_id, item_id, quantity FROM user_items")}
    assert items == {(1, "material_plant_fiber"): 4, (1, "material_compost"): 14, (2, "material_copper_ore"): 4}


def test_retiring_the_stat_scrolls_pays_them_out_and_strips_their_enchants(tmp_path):
    """Migration 0013: held scrolls (any star) pay their sell price in bits and the stacks go; retired enchants leave tools."""
    import json
    import sqlite3

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0012")
    con = sqlite3.connect(tmp_path / "old.db")
    cols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(users)") if r[3] and r[4] is None]
    for uid in (1, 2):
        values = {name: (uid if name == "discord_id" else 1000 if name == "purse" else "x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in cols}
        con.execute(f"INSERT INTO users ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    icols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(item_instances)") if r[3] and r[4] is None and not r[5]]
    for enchants in ('{"keen": 2, "soloist": 1}', '{"lure": 1}'):
        values = {name: ("x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in icols}
        values["enchants"] = enchants
        con.execute(f"INSERT INTO item_instances ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.executemany(
        "INSERT INTO user_items (user_id, item_id, quantity) VALUES (?, ?, ?)",
        [(1, "scroll_keen", 3), (1, "scroll_bounty_s2", 2), (1, "scroll_lure", 1), (2, "material_copper_ore", 4)],
    )
    con.commit()
    con.close()
    upgrade_sync(url, "0013")
    con = sqlite3.connect(tmp_path / "old.db")
    purses = dict(con.execute("SELECT discord_id, purse FROM users"))
    items = {(u, i): q for u, i, q in con.execute("SELECT user_id, item_id, quantity FROM user_items")}
    enchants = [json.loads(e) for (e,) in con.execute("SELECT enchants FROM item_instances ORDER BY id")]
    assert purses == {1: 1000 + 5 * 400000, 2: 1000}
    assert items == {(1, "scroll_lure"): 1, (2, "material_copper_ore"): 4}
    assert enchants == [{"soloist": 1}, {"lure": 1}]


def test_retiring_five_more_scrolls_pays_them_out_and_strips_their_enchants(tmp_path):
    """Migration 0014: held Lure, Seasoning, Iron Frame, Deepcall and Gleaner scrolls (any star) pay bits; their enchants leave tools."""
    import json
    import sqlite3

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0013")
    con = sqlite3.connect(tmp_path / "old.db")
    cols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(users)") if r[3] and r[4] is None]
    for uid in (1, 2):
        values = {name: (uid if name == "discord_id" else 1000 if name == "purse" else "x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in cols}
        con.execute(f"INSERT INTO users ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    icols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(item_instances)") if r[3] and r[4] is None and not r[5]]
    for enchants in ('{"lure": 1, "soloist": 1}', '{"double_hook": 2}'):
        values = {name: ("x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in icols}
        values["enchants"] = enchants
        con.execute(f"INSERT INTO item_instances ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.executemany(
        "INSERT INTO user_items (user_id, item_id, quantity) VALUES (?, ?, ?)",
        [(1, "scroll_lure", 1), (1, "scroll_seasoned_s2", 2), (1, "scroll_double_hook", 1), (2, "material_copper_ore", 4)],
    )
    con.commit()
    con.close()
    upgrade_sync(url)
    con = sqlite3.connect(tmp_path / "old.db")
    purses = dict(con.execute("SELECT discord_id, purse FROM users"))
    items = {(u, i): q for u, i, q in con.execute("SELECT user_id, item_id, quantity FROM user_items")}
    enchants = [json.loads(e) for (e,) in con.execute("SELECT enchants FROM item_instances ORDER BY id")]
    assert purses == {1: 1000 + 3 * 400000, 2: 1000}
    assert items == {(1, "scroll_double_hook"): 1, (2, "material_copper_ore"): 4}
    assert enchants == [{"soloist": 1}, {"double_hook": 2}]


def test_star_tiers_migration_moves_each_starred_stack_down_one_tier(tmp_path):
    """Migration 0011: plain stays plain; _s2 becomes _s1 and _s3 becomes _s2 (the old 2-/3-star stacks lose one star)."""
    import sqlite3

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0010")
    con = sqlite3.connect(tmp_path / "old.db")
    cols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(users)") if r[3] and r[4] is None]
    values = {name: (1 if name == "discord_id" else "x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in cols}
    con.execute(f"INSERT INTO users ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.executemany(
        "INSERT INTO user_items (user_id, item_id, quantity) VALUES (?, ?, ?)",
        [(1, "material_iron_ore", 5), (1, "material_iron_ore_s2", 3), (1, "material_iron_ore_s3", 2)],
    )
    con.commit()
    con.close()
    upgrade_sync(url)
    con = sqlite3.connect(tmp_path / "old.db")
    items = dict(con.execute("SELECT item_id, quantity FROM user_items"))
    assert items == {"material_iron_ore": 5, "material_iron_ore_s1": 3, "material_iron_ore_s2": 2}


def test_upgrade_backs_up_an_existing_database_first(tmp_path):
    url = f"sqlite:///{tmp_path / 'live.db'}"
    upgrade_sync(url, "0001")  # brand-new file: nothing to lose, no backup
    assert not (tmp_path / "backups").exists()
    upgrade_sync(url)  # an existing, out-of-date file is copied before it changes
    assert len(list((tmp_path / "backups").glob("live.pre-migrate-*.db"))) == 1
    upgrade_sync(url)  # already current: no second copy
    assert len(list((tmp_path / "backups").glob("live.pre-migrate-*.db"))) == 1


def test_reroll_part_traits_migration_redraws_traits_and_keeps_tier(tmp_path):
    """Migration 0015: every unsmithed part gets fresh distinct traits (count by tier); tier and restricted stay."""
    import json
    import sqlite3

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0014")
    con = sqlite3.connect(tmp_path / "old.db")
    icols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(item_instances)") if r[3] and r[4] is None and not r[5]]
    for template, rolled in (("part_base", '{"tier": 6, "restricted": 1}'), ("part_trim", '{"tier": 1}'), ("tool_pickaxe_starter", "{}")):
        values = {name: ("x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in icols}
        values.update(template_id=template, rolled=rolled, traits='["power_core"]', parts="null")  # (the app stores JSON null as the text 'null')
        con.execute(f"INSERT INTO item_instances ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.commit()
    con.close()
    upgrade_sync(url)
    con = sqlite3.connect(tmp_path / "old.db")
    rows = [(json.loads(t), json.loads(r)) for t, r in con.execute("SELECT traits, rolled FROM item_instances ORDER BY id")]
    assert len(rows[0][0]) == 3 and len(set(rows[0][0])) == 3 and rows[0][1] == {"tier": 6, "restricted": 1}
    assert len(rows[1][0]) == 1
    assert rows[2][0] == ["power_core"]  # not a part: untouched


def test_rename_map_spots_migration_swaps_saved_location_ids(tmp_path):
    """Migration 0016: the 28 map spots renamed for their new area keep players' saved places, pots and stats."""
    import json
    import sqlite3

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0015")
    con = sqlite3.connect(tmp_path / "old.db")
    ucols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(users)") if r[3] and r[4] is None and not r[5]]
    values = {name: ("x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in ucols}
    values.update(discord_id=7, settings=json.dumps({"zones": {"mining": "slimy_burrow", "fishing": "pond", "combat": "storm_garden"}}))
    con.execute(f"INSERT INTO users ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.execute("INSERT INTO user_skills (user_id, skill, xp, data) VALUES (7, 'fishing', 0, ?)",
                [json.dumps({"pots": [{"water": "grand_harbor"}, {"water": "pond"}]})])
    con.execute("INSERT INTO community_state (key, data) VALUES ('k', ?)", [json.dumps({"zone": "canal_alleys", "storm_garden": 2})])
    con.execute("INSERT INTO user_stats (user_id, name, value) VALUES (7, 'kills_storm_garden', 3), (7, 'kills_shadow_garden', 1), (7, 'grand_harbor_x', 5)")
    con.commit()
    con.close()
    upgrade_sync(url)
    con = sqlite3.connect(tmp_path / "old.db")
    zones = json.loads(con.execute("SELECT settings FROM users WHERE discord_id = 7").fetchone()[0])["zones"]
    assert zones == {"mining": "scrap_shaft", "fishing": "pond", "combat": "shadow_garden"}
    pots = json.loads(con.execute("SELECT data FROM user_skills WHERE user_id = 7").fetchone()[0])["pots"]
    assert [p["water"] for p in pots] == ["crown_harbor", "pond"]
    assert json.loads(con.execute("SELECT data FROM community_state WHERE key = 'k'").fetchone()[0]) == {"zone": "gale_cliffs", "shadow_garden": 2}
    stats = dict(con.execute("SELECT name, value FROM user_stats WHERE user_id = 7").fetchall())
    assert stats == {"kills_shadow_garden": 4, "crown_harbor_x": 5}  # summed into the existing row, renamed as a whole token


def test_the_skill_spirits_become_one_random_element_spirit_each(tmp_path):
    """Migration 0017: every old skill spirit (any star) becomes ONE element spirit; nothing else is touched."""
    import sqlite3

    from cococap.registry import get_registry

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0016")
    con = sqlite3.connect(tmp_path / "old.db")
    cols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(users)") if r[3] and r[4] is None]
    for uid in (1, 2):
        values = {name: (uid if name == "discord_id" else "x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in cols}
        con.execute(f"INSERT INTO users ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.executemany(
        "INSERT INTO user_items (user_id, item_id, quantity) VALUES (?, ?, ?)",
        [(1, "spirit_of_the_sea", 3), (1, "spirit_of_the_mines_s2", 1), (1, "spirit_of_fire", 2), (2, "material_copper_ore", 4)],
    )
    con.commit()
    con.close()
    upgrade_sync(url)
    con = sqlite3.connect(tmp_path / "old.db")
    items = {(u, i): q for u, i, q in con.execute("SELECT user_id, item_id, quantity FROM user_items")}
    elements = set(get_registry().smithing.extras.spirits)
    assert not [i for _, i in items if i.startswith("spirit_of_the")]
    assert sum(q for (u, i), q in items.items() if u == 1 and i in elements) == 3 + 1 + 2  # one each, plus the fire spirit already held
    assert all(i in elements for (u, i) in items if u == 1)
    assert items[(2, "material_copper_ore")] == 4


def test_familiar_orbs_are_refunded_in_bits_at_their_shop_price(tmp_path):
    """Migration 0018: each orb a player held becomes its shop price in bits; the stacks are deleted and nothing else is touched."""
    import sqlite3

    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_sync(url, "0017")
    con = sqlite3.connect(tmp_path / "old.db")
    cols = [(r[1], r[2]) for r in con.execute("PRAGMA table_info(users)") if r[3] and r[4] is None]
    for uid in (1, 2):
        values = {name: (uid if name == "discord_id" else "x" if "CHAR" in kind.upper() or kind.upper() == "TEXT" else 0) for name, kind in cols}
        con.execute(f"INSERT INTO users ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))
    con.executemany(
        "INSERT INTO user_items (user_id, item_id, quantity) VALUES (?, ?, ?)",
        [(1, "key_orb_lesser", 2), (1, "key_orb_familiar", 1), (1, "key_orb_greater", 1), (2, "material_copper_ore", 4)],
    )
    con.commit()
    con.close()
    upgrade_sync(url)
    con = sqlite3.connect(tmp_path / "old.db")
    assert con.execute("SELECT purse FROM users WHERE discord_id = 1").fetchone()[0] == 2 * 150_000 + 1_500_000 + 15_000_000
    assert con.execute("SELECT purse FROM users WHERE discord_id = 2").fetchone()[0] == 0
    items = {(u, i): q for u, i, q in con.execute("SELECT user_id, item_id, quantity FROM user_items")}
    assert items == {(2, "material_copper_ore"): 4}
