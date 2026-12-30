import sys
#!/usr/bin/env python3
import json
import shutil
import subprocess
import threading
from pathlib import Path
from urllib.request import Request, urlopen

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk

REPO_DIR = Path(__file__).resolve().parent
CONFIG_DIR = Path.home() / ".config" / "pitchside-conky"
DESKLET_SRC = REPO_DIR / "cinnamon-desklet" / "pitchside@thamira"
DESKLET_DST = Path.home() / ".local" / "share" / "cinnamon" / "desklets" / "pitchside@thamira"

AVAILABLE_LEAGUES = [
    ("Premier League", "eng.1", True),
    ("UEFA Champions League", "uefa.champions", True),
    ("La Liga", "esp.1", False),
    ("Bundesliga", "ger.1", False),
    ("Serie A", "ita.1", False),
    ("Ligue 1", "fra.1", False),
    ("Copa Libertadores", "conmebol.libertadores", False),
]

CSS = b"""
window, .wiz-root {
    background-color: #0d1117;
    color: #e6edf3;
    font-family: "DejaVu Sans", sans-serif;
}
.wiz-title {
    color: #00ff87;
    font-size: 18px;
    font-weight: bold;
}
.wiz-sub {
    color: #8b949e;
    font-size: 12px;
}
.wiz-section {
    background-color: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    padding: 8px 12px;
}
.wiz-label {
    color: #f0f6fc;
    font-weight: bold;
    font-size: 12px;
}
entry.wiz-search {
    background-color: rgba(255, 255, 255, 0.06);
    color: #f0f6fc;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 11px;
}
togglebutton.team-chip {
    background-image: none;
    background-color: rgba(255, 255, 255, 0.05);
    color: #c9d1d9;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 14px;
    padding: 3px 10px;
    font-size: 11px;
    min-height: 24px;
}
togglebutton.team-chip:hover {
    background-color: rgba(255, 255, 255, 0.12);
}
togglebutton.team-chip:checked {
    background-color: rgba(255, 209, 102, 0.2);
    color: #ffd166;
    border-color: #ffd166;
    font-weight: bold;
}
button.wiz-install {
    background-image: none;
    background-color: #00ff87;
    color: #0d1117;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: bold;
    font-size: 13px;
}
button.wiz-install:hover {
    background-color: #2eff9c;
}
button.wiz-uninstall {
    background-image: none;
    background-color: rgba(255, 85, 85, 0.14);
    color: #ff6b6b;
    border: 1px solid rgba(255, 85, 85, 0.35);
    border-radius: 8px;
    padding: 6px 16px;
    font-weight: bold;
    font-size: 12px;
}
button.wiz-uninstall:hover {
    background-color: #ff5555;
    color: #0d1117;
}
.wiz-status {
    color: #a5d6ff;
    font-size: 11px;
}
"""


def fetch_league_teams(code):
    """Return list of (abbr, short_name) for a league code from ESPN."""
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/teams"
    try:
        req = Request(url, headers={"User-Agent": "Pitchside/1.0"})
        with urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        teams = []
        for s in data.get("sports", []):
            for lg in s.get("leagues", []):
                for entry in lg.get("teams", []):
                    t = entry.get("team", {})
                    abbr = t.get("abbreviation", "").upper()
                    name = t.get("shortDisplayName") or t.get("displayName") or abbr
                    if abbr:
                        teams.append((abbr, name))
        return teams
    except Exception:
        return []


class SetupWizard(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Pitchside Installer")
        self.set_default_size(460, 540)

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        self.teams_cache = {}          # code -> [(abbr, name), ...]
        self.selected_favs = {"LIV"}   # pre-selected default
        self.chip_buttons = {}         # abbr -> ToggleButton

        # Pre-load existing favorites from config.json if present
        cfg_path = REPO_DIR / "config.json"
        if cfg_path.exists():
            try:
                old_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                if "favorite_teams" in old_cfg:
                    self.selected_favs = {t.upper() for t in old_cfg["favorite_teams"]}
            except Exception:
                pass

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.add_css_class("wiz-root")
        root.set_margin_top(10)
        root.set_margin_bottom(10)
        root.set_margin_start(16)
        root.set_margin_end(16)

        root.append(Gtk.Label(label="Pitchside Setup", xalign=0, css_classes=["wiz-title"]))
        root.append(Gtk.Label(label="Click to pick your leagues and favorite clubs.", xalign=0, css_classes=["wiz-sub"]))

        # 1. Leagues
        l_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        l_box.add_css_class("wiz-section")
        l_box.append(Gtk.Label(label="1. Select Leagues", xalign=0, css_classes=["wiz-label"]))
        self.league_checks = []
        for name, code, default in AVAILABLE_LEAGUES:
            chk = Gtk.CheckButton(label=f"{name}  ({code})")
            chk.set_active(default)
            chk.connect("toggled", lambda _c: self.refresh_teams())
            self.league_checks.append((name, code, chk))
            l_box.append(chk)
        root.append(l_box)

        # 2. Favorite teams (click-and-pick flowbox)
        t_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        t_box.add_css_class("wiz-section")
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hdr.append(Gtk.Label(label="2. Pick Favorite Team(s)", xalign=0, hexpand=True, css_classes=["wiz-label"]))
        self.fav_count_lbl = Gtk.Label(label="", css_classes=["wiz-sub"])
        hdr.append(self.fav_count_lbl)
        t_box.append(hdr)

        self.search_entry = Gtk.SearchEntry(placeholder_text="Filter clubs…")
        self.search_entry.add_css_class("wiz-search")
        self.search_entry.connect("search-changed", self._apply_filter)
        t_box.append(self.search_entry)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(105)
        scroll.set_max_content_height(125)

        self.flow = Gtk.FlowBox()
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_column_spacing(6)
        self.flow.set_row_spacing(6)
        self.flow.set_valign(Gtk.Align.START)
        scroll.set_child(self.flow)
        t_box.append(scroll)

        self.use_24h_chk = Gtk.CheckButton(label="Use 24-hour time format")
        self.use_24h_chk.set_active(True)
        t_box.append(self.use_24h_chk)
        root.append(t_box)

        # 3. Install targets
        i_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        i_box.add_css_class("wiz-section")
        i_box.append(Gtk.Label(label="3. Install Target", xalign=0, css_classes=["wiz-label"]))
        self.desklet_chk = Gtk.CheckButton(label="Cinnamon Desklet (pitchside@thamira)")
        self.desklet_chk.set_active(True)
        self.conky_chk = Gtk.CheckButton(label="Conky Desktop Config (~/.config/pitchside-conky)")
        self.conky_chk.set_active(False)
        i_box.append(self.desklet_chk)
        i_box.append(self.conky_chk)
        root.append(i_box)

        self.install_btn = Gtk.Button(label="Install Pitchside", css_classes=["wiz-install"])
        self.install_btn.connect("clicked", self.on_install)
        root.append(self.install_btn)

        self.uninstall_btn = Gtk.Button(label="Uninstall Pitchside", css_classes=["wiz-uninstall"])
        self.uninstall_btn.connect("clicked", self.on_uninstall)
        root.append(self.uninstall_btn)

        self.status_lbl = Gtk.Label(label="", xalign=0, wrap=True, css_classes=["wiz-status"])
        root.append(self.status_lbl)

        outer_scroll = Gtk.ScrolledWindow()
        outer_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer_scroll.set_child(root)
        self.set_child(outer_scroll)
        self._update_fav_count()
        self.refresh_teams()

    def _update_fav_count(self):
        n = len(self.selected_favs)
        self.fav_count_lbl.set_label(f"{n} selected" if n else "None selected")

    def refresh_teams(self):
        enabled = [code for _, code, chk in self.league_checks if chk.get_active()]
        missing = [c for c in enabled if c not in self.teams_cache]

        if not missing:
            self._rebuild_chips(enabled)
            return

        self.fav_count_lbl.set_label("Loading clubs…")

        def worker():
            for c in missing:
                self.teams_cache[c] = fetch_league_teams(c)
            GLib.idle_add(self._rebuild_chips, enabled)

        threading.Thread(target=worker, daemon=True).start()

    def _rebuild_chips(self, enabled_codes):
        child = self.flow.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.flow.remove(child)
            child = nxt
        self.chip_buttons.clear()

        seen = {}
        for code in enabled_codes:
            for abbr, name in self.teams_cache.get(code, []):
                if abbr not in seen:
                    seen[abbr] = name

        if not seen:
            self.flow.append(Gtk.Label(label="Select a league (or check internet connection).", css_classes=["wiz-sub"]))
            self._update_fav_count()
            return False

        for abbr, name in sorted(seen.items(), key=lambda x: x[1]):
            btn = Gtk.ToggleButton(label=f"{name} ({abbr})")
            btn.add_css_class("team-chip")
            btn.set_active(abbr in self.selected_favs)
            btn.connect("toggled", self._on_chip_toggled, abbr)
            self.chip_buttons[abbr] = btn
            self.flow.append(btn)

        self._apply_filter(self.search_entry)
        self._update_fav_count()
        return False

    def _on_chip_toggled(self, btn, abbr):
        if btn.get_active():
            self.selected_favs.add(abbr)
        else:
            self.selected_favs.discard(abbr)
        self._update_fav_count()

    def _apply_filter(self, entry):
        query = entry.get_text().strip().lower()
        child = self.flow.get_first_child()
        while child:
            btn = child.get_child()
            if isinstance(btn, Gtk.ToggleButton):
                child.set_visible(not query or query in btn.get_label().lower())
            child = child.get_next_sibling()

    def on_install(self, _btn):
        selected = [
            {"name": name.upper(), "code": code, "enabled": chk.get_active()}
            for name, code, chk in self.league_checks
        ]
        if not any(l["enabled"] for l in selected):
            self.status_lbl.set_label("Please select at least one league.")
            return

        cfg_path = REPO_DIR / "config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}

        cfg["leagues"] = selected
        cfg["favorite_teams"] = sorted(self.selected_favs)
        cfg["time_format_24h"] = self.use_24h_chk.get_active()
        cfg.setdefault("max_matches_per_league", 5)
        cfg.setdefault("use_full_names", False)
        cfg.setdefault("show_finished", True)
        cfg.setdefault("cache_ttl_seconds", 90)

        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        (CONFIG_DIR / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")

        for fname in ("football.py", "pitchside_app.py"):
            src = REPO_DIR / fname
            if src.exists():
                shutil.copy2(src, CONFIG_DIR / fname)

        # Autostart the pinned GTK3 desktop widget on login
        autostart_dir = Path.home() / ".config" / "autostart"
        autostart_dir.mkdir(parents=True, exist_ok=True)
        (autostart_dir / "pitchside.desktop").write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Pitchside Widget\n"
            f"Exec=python3 {CONFIG_DIR / 'pitchside_app.py'}\n"
            "Terminal=false\n"
            "Hidden=false\n"
            "X-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
        )

        # Add Start Menu / App List entry with right-click Settings & Uninstall
        apps_dir = Path.home() / ".local" / "share" / "applications"
        apps_dir.mkdir(parents=True, exist_ok=True)
        (apps_dir / "pitchside.desktop").write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Pitchside\n"
            "Comment=Live football scores desktop widget\n"
            f"Exec=python3 {CONFIG_DIR / 'pitchside_app.py'}\n"
            "Icon=applications-games\n"
            "Terminal=false\n"
            "Categories=Utility;Sports;\n"
            "Actions=Settings;Uninstall;\n"
            "\n"
            "[Desktop Action Settings]\n"
            "Name=Pitchside Setup\n"
            f"Exec=python3 {REPO_DIR / 'setup_wizard.py'}\n"
            "\n"
            "[Desktop Action Uninstall]\n"
            "Name=Uninstall Pitchside\n"
            "Exec=sh -c \"pkill -f pitchside_app.py; rm -rf ~/.config/pitchside-conky ~/.cache/pitchside-conky ~/.config/autostart/pitchside*.desktop ~/.local/share/applications/pitchside.desktop; update-desktop-database ~/.local/share/applications 2>/dev/null || true\"\n",
            encoding="utf-8",
        )
        subprocess.run(
            ["update-desktop-database", str(apps_dir)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Launch the widget immediately (wait for old instance to close first)
        subprocess.run(["pkill", "-f", "pitchside_app.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.Popen(
            ["python3", str(CONFIG_DIR / "pitchside_app.py")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        msgs = [f"Saved config ({len(self.selected_favs)} favorite team(s)) to ~/.config/pitchside-conky/config.json"]

        # Keep the wizard's saved config.json intact (don't let install.sh overwrite it)
        if self.conky_chk.get_active() and (REPO_DIR / "install.sh").exists():
            user_cfg = CONFIG_DIR / "config.json"
            saved_cfg = user_cfg.read_text(encoding="utf-8") if user_cfg.exists() else None
            subprocess.run([str(REPO_DIR / "install.sh")], check=False)
            if saved_cfg is not None:
                user_cfg.write_text(saved_cfg, encoding="utf-8")
            msgs.append("Installed Conky files.")

        if self.desklet_chk.get_active():
            if DESKLET_SRC.exists():
                DESKLET_DST.parent.mkdir(parents=True, exist_ok=True)
                if DESKLET_DST.exists():
                    shutil.rmtree(DESKLET_DST)
                shutil.copytree(DESKLET_SRC, DESKLET_DST)
                msgs.append("Installed Cinnamon Desklet! Press Alt+F2 → r → Enter to reload Cinnamon.")
            else:
                msgs.append("Desklet source folder not found.")

        # Enable login autostart for the GTK3 widget
        app_script = REPO_DIR / "pitchside_app.py"
        if app_script.exists():
            autostart_file = Path.home() / ".config" / "autostart" / "pitchside.desktop"
            autostart_file.parent.mkdir(parents=True, exist_ok=True)
            autostart_file.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Pitchside\n"
                "Comment=Live football scores desktop widget\n"
                f"Exec={sys.executable} {app_script}\n"
                "Terminal=false\n"
                "X-GNOME-Autostart-enabled=true\n"
                "X-GNOME-Autostart-Delay=3\n",
                encoding="utf-8",
            )
            msgs.append("Enabled login autostart (~/.config/autostart/pitchside.desktop).")

        self.status_lbl.set_label("\n".join(msgs))


    def on_uninstall(self, _btn):
        removed = []

        # Flatpak
        res = subprocess.run(
            ["flatpak", "uninstall", "-y", "--user", "com.pitchside.App"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if res.returncode == 0:
            removed.append("Flatpak app (com.pitchside.App)")

        # Cinnamon Desklet
        if DESKLET_DST.exists():
            shutil.rmtree(DESKLET_DST, ignore_errors=True)
            removed.append("Cinnamon Desklet")

        # Config, cache, autostart
        for path, label in [
            (CONFIG_DIR, "config (~/.config/pitchside-conky)"),
            (Path.home() / ".cache" / "pitchside-conky", "cache (~/.cache/pitchside-conky)"),
            (Path.home() / ".config" / "autostart" / "pitchside-conky.desktop", "conky autostart"),
            (Path.home() / ".config" / "autostart" / "pitchside.desktop", "widget autostart"),
            (Path.home() / ".local" / "share" / "applications" / "pitchside.desktop", "app menu entry"),
        ]:
            if path.exists():
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    path.unlink(missing_ok=True)
                removed.append(label)

        subprocess.run(["pkill", "-f", "pitchside-conky"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        if removed:
            self.status_lbl.set_label(
                "Removed: " + ", ".join(removed) + ".\nPress Alt+F2 → r → Enter to reload Cinnamon."
            )
        else:
            self.status_lbl.set_label("Nothing installed was found to remove.")


class WizardApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="com.pitchside.Setup", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.props.active_window or SetupWizard(self)
        win.present()


if __name__ == "__main__":
    raise SystemExit(WizardApp().run())
