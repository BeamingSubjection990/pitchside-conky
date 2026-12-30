# Pitchside

A lightweight, pinned GTK3 desktop widget for live football scores, featuring collapsible league headers, a live-on-minimize ticker, lock/unlock positioning, and persistent league/favorite team selection.

## Quick Install

1. Clone the repository:
   git clone <YOUR_REPO_URL>
   cd pitchside-conky

2. Run the setup wizard:
   python3 setup_wizard.py

3. Pick your leagues and favorite team(s), then click **Install Pitchside**.

The wizard automatically configures `~/.config/pitchside-conky/config.json`, adds **Pitchside** to your application menu (with right-click **Pitchside Setup** and **Uninstall Pitchside** actions), sets up login autostart, and launches the widget immediately.

## Requirements
- Linux desktop environment (tested on Cinnamon)
- Python 3 with PyGObject (GTK3 / GTK4 bindings)
