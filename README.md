<div align="center">

<!-- Animated Hero Banner -->
<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=32&pause=1400&color=00FF87&center=true&vCenter=true&width=620&lines=Pitchside;Live+Football+Scores+Widget;Pinned+Desktop+HUD+for+Linux" alt="Pitchside Typing Banner" />

<p><strong>A lightweight, pinned GTK desktop widget for live football scores on Linux.</strong></p>

<!-- Badges -->
<p>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/GTK-3%20%2F%204-4A90D9?style=for-the-badge&logo=gnome&logoColor=white" alt="GTK" />
  <img src="https://img.shields.io/badge/Linux-Cinnamon%20%7C%20X11-FCC624?style=for-the-badge&logo=linux&logoColor=black" alt="Linux" />
  <img src="https://img.shields.io/github/stars/BeamingSubjection990/pitchside-conky?style=for-the-badge&color=00ff87" alt="GitHub Stars" />
  <img src="https://img.shields.io/github/v/release/BeamingSubjection990/pitchside-conky?style=for-the-badge&color=00b4d8" alt="Release" />
</p>

<p>
  <a href="#quick-install">Quick Install</a> &bull;
  <a href="#features">Features</a> &bull;
  <a href="#architecture">Architecture</a> &bull;
  <a href="#configuration">Configuration</a> &bull;
  <a href="#uninstall">Uninstall</a>
</p>

</div>

---

## Preview

<!-- Drop your screenshot in assets/preview.png and uncomment the line below -->
<!-- <p align="center"><img src="assets/preview.png" alt="Pitchside Desktop Widget Preview" width="380" /></p> -->

> *Save a screenshot of Pitchside to `assets/preview.png` and uncomment the line above to showcase it here.*

---

## Features

- **Pinned Desktop HUD** - Borderless GTK3 widget with no title bar or taskbar clutter, locked below your top panel.
- **Collapsible League Headers** - Click any league header to expand or collapse fixtures while staying anchored inside your monitor workarea.
- **Live-on-Minimize Ticker** - Automatically surfaces live match scores when collapsed.
- **Lock / Unlock Position** - Right-click menu lets you toggle dragging, lock coordinates, or jump back to setup.
- **Guided Setup Wizard (`setup_wizard.py`)** - GTK4 onboarding UI to pick leagues, favorite team(s), and 24-hour clock format.
- **Full Desktop Integration** - Adds a Start Menu entry with right-click **Pitchside Setup** and **Uninstall Pitchside** actions, plus login autostart.
- **Smart Caching & Concurrency** - Fetches match data asynchronously with TTL caching so the UI stays fast and lightweight.

---

## Quick Install

1. **Clone the repository:**
   ```bash
   git clone https://github.com/BeamingSubjection990/pitchside-conky.git
   cd pitchside-conky
   ```

2. **Run the Setup Wizard:**
   ```bash
   python3 setup_wizard.py
   ```

3. **Choose your preferences & install:**
   - Check the leagues you want to follow (Premier League, Champions League, La Liga, etc.)
   - Pick your favorite team(s) to highlight
   - Click **Install Pitchside**

The wizard writes your config to `~/.config/pitchside-conky/config.json`, adds **Pitchside** to your app menu, enables login autostart, and launches the widget immediately.

---

## Requirements

- **OS:** Linux (tested on Manjaro Cinnamon & Linux Mint Cinnamon)
- **Display Server:** X11 (recommended for desktop pinning and workarea clamping)
- **Python:** 3.10+
- **Dependencies:** PyGObject (`python-gobject`), GTK3 & GTK4 bindings

---

## Architecture

```text
pitchside-conky/
  pitchside_app.py   # Pinned GTK3 desktop widget (UI, workarea clamping, lock/unlock)
  setup_wizard.py    # GTK4 guided installer (league/team picker, autostart, menu entry)
  football.py        # Concurrent API fetcher, TTL caching, and config loader
  config.json        # Default league, team, and theme configuration
  flatpak/           # Flatpak manifest for optional sandboxed packaging
  cinnamon-desklet/  # Legacy Cinnamon desklet version
```

---

## Configuration

All user settings persist in `~/.config/pitchside-conky/config.json` and always take priority over the repository default `config.json`.

Change leagues, favorite teams, or time format anytime by right-clicking **Pitchside** in your app menu -> **Pitchside Setup**, or running `python3 setup_wizard.py`.

---

## Uninstall

Run `python3 setup_wizard.py` and use the **Uninstall** option (or right-click **Pitchside** in your app menu and select **Uninstall Pitchside**). To remove everything manually, run:

```bash
pkill -f pitchside_app.py 2>/dev/null || true
rm -rf ~/.config/pitchside-conky ~/.cache/pitchside-conky
rm -f ~/.config/autostart/pitchside*.desktop
rm -f ~/.local/share/applications/pitchside.desktop
update-desktop-database ~/.local/share/applications 2>/dev/null || true
```

---

<div align="center">
  Built with Python & GTK by <a href="https://github.com/BeamingSubjection990">Thamira Weediyage (BeamingSubjection990)</a>
</div>
