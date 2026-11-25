<div align="center">

# 🥥 Coconut Capitalist

### An idle-adventure economy game for the Mac (and the browser)

Mine deep, chop trees, reel in giant fish, grow crops, find pets and build a coconut empire.

![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Preact](https://img.shields.io/badge/client-Preact%20%2B%20Phaser-673AB8)
![SQLite](https://img.shields.io/badge/SQLite-SQLAlchemy-003B57?logo=sqlite&logoColor=white)
![Status](https://img.shields.io/badge/status-rebuilding%20as%20an%20app-E6B34A)

</div>

---

## ✨ What is it?

Coconut Capitalist started as a Discord bot and is being rebuilt as a real game: a Mac app (the same build runs in a browser) where every
skill is a small real-time scene you play with the keyboard. The economy, items, tools, crafting and progression carry over; the way each
skill plays is being redesigned one at a time. (A Discord companion for progress and AFK comes back later.)

## 🎮 Skills

| | Skill | In the app |
|---|---|---|
| 🎣 | **Fishing** | Charge a cast (farther reaches rarer fish), hook the splash, then fight it: reel against the tension and steer its runs. |
| ⛏️ | **Mining** | A push-your-luck descent with a strike bar; the side-on Delve is next. |
| 🌳 | **Foraging** | Being redesigned: read the grain, chop to the rhythm. |
| 🌱 | **Farming** | Being redesigned: a small farm you walk, water and harvest. |

Around them: tools you smith from dropped parts and upgrade, mastery trees, scrolls and enchants, crafting, pets, shipments, quests and a
world of seven areas.

## 🚀 Run it

```bash
./play            # the Mac app (dev mode, live edits)
./play browser    # the same in your browser
```

Setup, architecture and the database: **[docs/DEVELOPING.md](docs/DEVELOPING.md)**. How the systems work: **[docs/DESIGN.md](docs/DESIGN.md)**.

## 🧰 Built with

- **Python 3.12**: the rules (`cococap/services/`) and a FastAPI game server (`cococap/api/`)
- **SQLite** through SQLAlchemy and Alembic, with atomic updates for every player action
- **TOML game data**: every balance number lives in `configs/`, validated at startup
- **Vite + TypeScript + Preact**, **Phaser** for scenes, **Tauri** for the Mac app (`app/`)

## 🙏 Credits

- Game design, code and pixel art: [@kazido](https://github.com/kazido)
- Many item icons are recoloured and reframed from the free
  [Raven Fantasy Icons](https://clockworkraven.itch.io/raven-fantasy-icons) by **Clockwork Raven Studios**.
  Thank you for the beautiful art! Extra icons are hand-drawn to match.

<div align="center">

🥥 _Plant a coconut, build an empire._ 🥥

</div>
