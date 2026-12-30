# Pitchside

A lightweight, customizable football scores & fixtures widget for Linux — available as a **cross-distro Flatpak (GTK4 app)**, an interactive **Cinnamon Desklet**, and a **Conky** desktop overlay.

No API key required. Powered by ESPN's public soccer endpoints and Core v2 `calendar/ondays` for dynamic, season-independent matchday discovery, using only Python's built-in standard library (`urllib.request`).

## Features
- **Zero Python dependencies** — runs with standard library Python 3 (no `pip` packages needed)
- **Premier League & UEFA Champions League** out of the box (add any league via `config.json`)
- **Dynamic matchdays** — automatically groups gameweeks for any league and future season
- **Club crests & league logos** — low-res `48×48` cached thumbnails for fast loading
- **Interactive navigation** — independent **◀ Prev / Today / Next ▶** buttons per league
- **Scrollable match list** — compact 5-match viewport with pinned league headers
- **Live polish** — pulsing **LIVE** indicator dot, color-coded status pills (`FT`, `LIVE`, upcoming), and gold accent bar for favorite teams
- **Fast & non-blocking** — async UI updates with local caching (`~/.cache/pitchside-conky`)

---

## 1. Flatpak (Any Linux Distro — X11 & Wayland)

### Install from Release Bundle
Download `pitchside.flatpak` from the **Releases** page, then run:
```bash
flatpak install --user pitchside.flatpak
flatpak run com.pitchside.App
```

### Build from Source
```bash
# Install flatpak-builder and the GNOME 47 runtime once
flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install flathub org.gnome.Platform//47 org.gnome.Sdk//47

# Build & install
flatpak-builder --user --install --force-clean build-dir flatpak/com.pitchside.App.yml
flatpak run com.pitchside.App
```

---

## 2. Cinnamon Desklet (Linux Mint / Manjaro Cinnamon)

```bash
./install.sh
mkdir -p ~/.local/share/cinnamon/desklets
cp -r cinnamon-desklet/pitchside@thamira ~/.local/share/cinnamon/desklets/
```

Right-click your desktop → **Desklets** → enable **Pitchside Football**.  
*(Press `Alt + F2`, type `r`, and hit `Enter` to reload Cinnamon after updates.)*

---

## 3. Conky Overlay (Any X11 Desktop)

```bash
./install.sh --autostart
conky -d -c ~/.config/pitchside-conky/conky.conf
```

---

## Customization
Edit `config.json` to customize:
- **Leagues**: toggle `enabled` or add codes (`eng.1`, `uefa.champions`, `esp.1`, etc.)
- **`favorite_teams`**: e.g. `["LIV"]` or `["MNC", "LIV"]`
- **Display**: `time_format_24h`, `use_full_names`, `show_finished`, and `colors`

Re-run `./install.sh` (or rebuild the Flatpak) after editing `config.json`.

## License
MIT
