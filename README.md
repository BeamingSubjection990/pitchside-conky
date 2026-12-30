# Pitchside

A lightweight, customizable football scores & fixtures widget for Linux — featuring **both** a **Conky** desktop overlay and an interactive **Cinnamon Desklet** with club crests, league logos, matchday navigation, and a pulsing LIVE indicator.

No API key required (uses ESPN's public soccer endpoints + Core v2 `calendar/ondays` for accurate matchday grouping across seasons).

## Features
- **Premier League & UEFA Champions League** out of the box (add any league via `config.json`)
- **Interactive Cinnamon Desklet** (`cinnamon-desklet/pitchside@thamira`)
  - Scrollable match list with pinned league headers & logos
  - Independent **◀ Prev / Today / Next ▶** matchday navigation per league
  - Low-res cached club crests (`48×48`) for fast loading
  - Smooth pulsing **LIVE** dot & color-coded status pills (`FT`, `LIVE`, upcoming)
  - Favorite team highlighting (gold accent bar)
  - Non-blocking async updates (`Gio.Subprocess`) + in-memory caching
- **Conky Overlay** (`themes/dark.conf`) for any Linux desktop environment
- **CLI Control** (`pitchside-ctl`) for keyboard shortcuts or scripting

## Quick Start

### Dependencies (Manjaro / Arch)
```bash
sudo pacman -S conky python-requests curl
```

### Install
```bash
./install.sh
```

For the **Cinnamon Desklet**, copy it to your local desklets folder:
```bash
mkdir -p ~/.local/share/cinnamon/desklets
cp -r cinnamon-desklet/pitchside@thamira ~/.local/share/cinnamon/desklets/
```

Then right-click your desktop → **Desklets** → enable **Pitchside Football** (press `Alt + F2`, type `r`, `Enter` to reload Cinnamon if needed).

### Autostart (Conky mode)
```bash
./install.sh --autostart
conky -d -c ~/.config/pitchside-conky/conky.conf
```

## Customization
Edit `config.json` to change enabled leagues (`eng.1`, `uefa.champions`, `esp.1`, etc.), `favorite_teams`, `time_format_24h`, `use_full_names`, `show_finished`, and `colors`. Re-run `./install.sh` after editing.

## License
MIT
