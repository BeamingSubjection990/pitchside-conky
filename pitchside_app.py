#!/usr/bin/env python3
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

import football

CACHE_DIR = Path.home() / ".cache" / "pitchside-conky"
LOGO_DIR = CACHE_DIR / "logos"
STATE_PATH = CACHE_DIR / "state.json"

CSS = b"""
window, .pitchside-root {
    background-color: rgba(13, 17, 23, 0.88);
    color: #e6edf3;
    font-family: "DejaVu Sans", sans-serif;
    border-radius: 16px;
}
.team-logo {
    background-color: rgba(255, 255, 255, 0.32);
    border-radius: 999px;
    padding: 3px;
}
.pitchside-section {
    background-color: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    padding: 10px 12px;
}
.pitchside-header-title {
    color: #00ff87;
    font-weight: bold;
    font-size: 13px;
}
.pitchside-header-badge {
    color: #8b949e;
    font-family: monospace;
    font-size: 11px;
}
.pitchside-card {
    background-color: rgba(255, 255, 255, 0.04);
    border-radius: 8px;
    padding: 5px 6px;
    border-left: 3px solid transparent;
}
.pitchside-card:hover {
    background-color: rgba(255, 255, 255, 0.09);
}
.pitchside-card-fav {
    background-color: rgba(255, 209, 102, 0.10);
    border-left: 3px solid #ffd166;
}
.pitchside-team {
    color: #f0f6fc;
    font-family: monospace;
    font-weight: bold;
    font-size: 12px;
}
.pitchside-score {
    color: #e6edf3;
    font-family: monospace;
    font-weight: bold;
    font-size: 12px;
}
.pitchside-score-live {
    color: #ff5555;
    font-family: monospace;
    font-weight: bold;
    font-size: 12px;
}
.pitchside-vs {
    color: #6e7681;
    font-size: 11px;
}
.pitchside-pill-ft {
    color: #8b949e;
    background-color: rgba(255, 255, 255, 0.07);
    border-radius: 5px;
    padding: 2px 6px;
    font-family: monospace;
    font-size: 10px;
}
.pitchside-pill-up {
    color: #a5d6ff;
    background-color: rgba(56, 139, 253, 0.16);
    border-radius: 5px;
    padding: 2px 6px;
    font-family: monospace;
    font-size: 10px;
}
.pitchside-pill-live {
    color: #ff5555;
    background-color: rgba(255, 85, 85, 0.22);
    border-radius: 5px;
    padding: 2px 6px;
    font-family: monospace;
    font-weight: bold;
    font-size: 10px;
}
.pitchside-live-dot {
    background-color: #ff5555;
    border-radius: 99px;
    min-width: 7px;
    min-height: 7px;
}
button.pitchside-btn {
    background-image: none;
    background-color: rgba(255, 255, 255, 0.06);
    color: #c9d1d9;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 6px;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: bold;
    min-height: 22px;
}
button.pitchside-btn:hover {
    background-color: #00ff87;
    color: #0d1117;
    border-color: #00ff87;
}
button.pitchside-hdr-btn {
    background-image: none;
    background-color: transparent;
    border: none;
    box-shadow: none;
    padding: 2px 4px;
    border-radius: 8px;
}
button.pitchside-hdr-btn:hover {
    background-color: rgba(255, 255, 255, 0.06);
}
.pitchside-chevron {
    color: #8b949e;
    font-size: 11px;
    font-family: monospace;
}
.pitchside-mini-live {
    background-color: rgba(255, 85, 85, 0.10);
    border: 1px solid rgba(255, 85, 85, 0.25);
    border-radius: 7px;
    padding: 4px 8px;
}
.pitchside-mini-live-fav {
    background-color: rgba(255, 209, 102, 0.12);
    border: 1px solid rgba(255, 209, 102, 0.35);
    border-left: 3px solid #ffd166;
}
.pitchside-muted {
    color: #6e7681;
    font-size: 11px;
}
"""


def download_logo(url, name_hint):
    if not url:
        return None
    LOGO_DIR.mkdir(parents=True, exist_ok=True)
    safe = "".join(c for c in name_hint if c.isalnum() or c in "_-")
    if not safe:
        safe = hashlib.md5(url.encode("utf-8")).hexdigest()[:10]
    path = LOGO_DIR / f"{safe}.png"
    if path.exists() and path.stat().st_size > 200:
        return str(path)
    try:
        req = Request(url, headers={"User-Agent": "Pitchside/1.0"})
        with urlopen(req, timeout=6) as resp:
            data = resp.read()
        if len(data) > 200:
            path.write_bytes(data)
            return str(path)
    except Exception:
        pass
    return None


class PitchsideWidget(Gtk.Window):
    def __init__(self):
        super().__init__(title="Pitchside")

        # --- Pin to Desktop Behavior (Cross-Distro X11) ---
        self.set_decorated(False)                      # No title bar / close button
        self.set_skip_taskbar_hint(True)               # Hidden from taskbar
        self.set_skip_pager_hint(True)                 # Hidden from Alt+Tab / pager
        self.set_keep_below(True)                      # Always behind normal windows
        self.stick()                                   # Visible on all workspaces
        # Using keep_below + stick + skip_taskbar instead of DESKTOP so clicks/scrolls work on Cinnamon

        # Enable RGBA transparency for rounded corners
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual and screen.is_composited():
            self.set_visual(visual)
        self.set_app_paintable(True)

        self.state = self._read_state()
        self.locked = bool(self.state.get("locked", True))
        self.show_live_collapsed = bool(self.state.get("show_live_collapsed", True))

        # Restore saved position or default to top-right corner of primary monitor
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        wa = monitor.get_workarea()
        self.workarea = wa
        self.set_resizable(False)
        self.set_default_size(-1, -1)
        pos = self.state.get("position")
        if isinstance(pos, dict) and "x" in pos and "y" in pos:
            x = int(pos["x"])
            y = max(wa.y + 8, int(pos["y"]))
        else:
            x = wa.x + wa.width - 310 - 24
            y = wa.y + 12
        self.anchor_pos = (x, y)
        self.move(x, y)

        # Load CSS
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        # Allow dragging with Alt + Left-click (or right-click quit menu)
        self.connect("button-press-event", self._on_button_press)
        self.connect("configure-event", self._on_configure)
        self.connect("destroy", Gtk.main_quit)

        self.cfg = football.load_config()
        self.mem_cache = {}
        self.league_widgets = {}
        self.live_dots = []
        self.pulse_high = True
        self.pool = ThreadPoolExecutor(max_workers=6)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.get_style_context().add_class("pitchside-root")
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)

        leagues = [l for l in self.cfg.get("leagues", []) if l.get("enabled", False)]
        for idx, league in enumerate(leagues):
            code = league["code"]
            default_expanded = idx < 2
            ls = self.state.get("leagues", {}).get(code, {})
            is_expanded = bool(ls.get("expanded", default_expanded))

            sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            sec.get_style_context().add_class("pitchside-section")

            # Clickable header (logo + badge + chevron)
            hdr_btn = Gtk.Button()
            hdr_btn.get_style_context().add_class("pitchside-hdr-btn")
            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

            logo_holder = Gtk.Box()
            title = Gtk.Label(label=league["name"])
            title.get_style_context().add_class("pitchside-header-title")
            logo_holder.pack_start(title, False, False, 0)

            badge = Gtk.Label(label="Loading…")
            badge.get_style_context().add_class("pitchside-header-badge")

            chevron = Gtk.Label(label="▾" if is_expanded else "▸")
            chevron.get_style_context().add_class("pitchside-chevron")

            hdr.pack_start(logo_holder, False, False, 0)
            hdr.pack_start(badge, False, False, 0)
            hdr.pack_end(chevron, False, False, 0)
            hdr_btn.add(hdr)
            hdr_btn.set_can_focus(False)
            hdr_btn.connect("clicked", self._on_toggle_league, code)
            sec.pack_start(hdr_btn, False, False, 0)

            mini_live = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            mini_live.get_style_context().add_class("pitchside-mini-live")
            mini_live.set_no_show_all(True)
            sec.pack_start(mini_live, False, False, 0)

            # Collapsible body (match list + nav buttons)
            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            body.set_no_show_all(True)

            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_height(185)
            scroll.set_max_content_height(200)
            scroll.set_propagate_natural_width(True)
            scroll.set_propagate_natural_height(True)

            list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            loading = Gtk.Label(label=f"Loading {league['name']}…")
            loading.get_style_context().add_class("pitchside-muted")
            list_box.pack_start(loading, False, False, 0)
            scroll.add(list_box)
            scroll.show_all()
            body.pack_start(scroll, False, False, 0)

            btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            for label, cmd in (("◀ Prev", "prev"), ("Today", "today"), ("Next ▶", "next")):
                b = Gtk.Button(label=label)
                b.get_style_context().add_class("pitchside-btn")
                b.connect("clicked", self._on_nav, code, cmd)
                btns.pack_start(b, False, False, 0)
            btns.show_all()
            body.pack_start(btns, False, False, 0)

            if is_expanded:
                body.show()
            sec.pack_start(body, False, False, 0)

            root.pack_start(sec, False, False, 0)
            self.league_widgets[code] = {
                "league": league,
                "logo_holder": logo_holder,
                "badge": badge,
                "list_box": list_box,
                "body": body,
                "chevron": chevron,
                "expanded": is_expanded,
                "mini_live": mini_live,
                "last_matches": [],
            }

        outer = Gtk.ScrolledWindow()
        outer.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer.set_propagate_natural_width(True)
        outer.set_propagate_natural_height(True)
        outer.set_max_content_height(max(240, self.workarea.height - 28))
        outer.add(root)
        self.add(outer)
        self.show_all()
        self._refresh_all(force=False)

        GLib.timeout_add_seconds(90, self._on_auto_refresh)
        GLib.timeout_add(700, self._on_pulse)

    def _toggle_mini_live(self, _item=None):
        self.show_live_collapsed = not self.show_live_collapsed
        self.state["show_live_collapsed"] = self.show_live_collapsed
        self._save_state()
        for code in self.league_widgets:
            self._update_mini_live(code)

    def _update_mini_live(self, code):
        w = self.league_widgets[code]
        box = w["mini_live"]
        for child in box.get_children():
            box.remove(child)

        if w["expanded"] or not self.show_live_collapsed:
            box.hide()
            return

        matches = w.get("last_matches", [])
        live_matches = [m for m in matches if m.get("state") == "in"]
        if not live_matches:
            box.hide()
            return

        # Priority: favorite team live first, otherwise first live match
        pick = next((m for m in live_matches if m.get("is_fav")), live_matches[0])
        ctx = box.get_style_context()
        if pick.get("is_fav"):
            ctx.add_class("pitchside-mini-live-fav")
        else:
            ctx.remove_class("pitchside-mini-live-fav")

        dot = Gtk.DrawingArea()
        dot.set_size_request(7, 7)
        dot.get_style_context().add_class("pitchside-live-dot")
        self.live_dots.append(dot)

        time_lbl = Gtk.Label(label=pick.get("detail", "LIVE"))
        time_lbl.get_style_context().add_class("pitchside-pill-live")

        score_lbl = Gtk.Label(
            label=f"{pick['home']}  {pick['home_score']} - {pick['away_score']}  {pick['away']}"
        )
        score_lbl.get_style_context().add_class("pitchside-score-live")

        box.pack_start(dot, False, False, 0)
        box.pack_start(time_lbl, False, False, 0)
        box.pack_start(score_lbl, True, False, 0)
        box.show_all()
        box.show()

    def _toggle_lock(self, _item=None):
        self.locked = not self.locked
        self.state["locked"] = self.locked
        x, y = self.get_position()
        self.state["position"] = {"x": x, "y": y}
        self._save_state()

    def _on_configure(self, _widget, event):
        if not self.locked:
            x = int(event.x)
            y = max(self.workarea.y + 8, int(event.y))
            self.anchor_pos = (x, y)
            self.state["position"] = {"x": x, "y": y}
            self._save_state()
        return False

    def _on_button_press(self, widget, event):
        if event.button == 3:
            menu = Gtk.Menu()
            lock_label = "Unlock to Move" if self.locked else "Lock Position"
            lock_item = Gtk.MenuItem(label=lock_label)
            lock_item.connect("activate", self._toggle_lock)
            menu.append(lock_item)

            live_label = "Hide Live When Minimized" if self.show_live_collapsed else "Show Live When Minimized"
            live_item = Gtk.MenuItem(label=live_label)
            live_item.connect("activate", self._toggle_mini_live)
            menu.append(live_item)

            refresh_item = Gtk.MenuItem(label="Refresh Now")
            refresh_item.connect("activate", lambda _: self._refresh_all(force=True))
            menu.append(refresh_item)

            quit_item = Gtk.MenuItem(label="Quit Pitchside Widget")
            quit_item.connect("activate", lambda _: Gtk.main_quit())
            menu.append(quit_item)

            menu.show_all()
            menu.popup_at_pointer(event)
            return True
        if event.button == 1 and not self.locked:
            self.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
            return True
        return False

    def _read_state(self):
        if STATE_PATH.exists():
            try:
                s = json.loads(STATE_PATH.read_text(encoding="utf-8"))
                if "leagues" not in s:
                    s["leagues"] = {}
                return s
            except Exception:
                pass
        return {"leagues": {}}

    def _save_state(self):
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(json.dumps(self.state), encoding="utf-8")

    def _on_toggle_league(self, _btn, code):
        w = self.league_widgets[code]
        w["expanded"] = not w["expanded"]
        if w["expanded"]:
            w["body"].show()
            w["chevron"].set_label("▾")
        else:
            w["body"].hide()
            w["chevron"].set_label("▸")
        self._update_mini_live(code)
        ls = self.state.setdefault("leagues", {}).setdefault(code, {"offset": 0})
        ls["expanded"] = w["expanded"]
        self._save_state()
        # Keep the top-left corner anchored below the panel after resizing
        GLib.idle_add(lambda: (self.move(self.anchor_pos[0], max(self.workarea.y + 8, self.anchor_pos[1])), False)[1])

    def _on_nav(self, _btn, code, cmd):
        ls = self.state.setdefault("leagues", {}).setdefault(code, {"offset": 0, "expanded": True})
        if cmd == "prev":
            ls["offset"] = int(ls.get("offset", 0)) - 1
        elif cmd == "next":
            ls["offset"] = int(ls.get("offset", 0)) + 1
        elif cmd == "today":
            ls["offset"] = 0
        ls["expanded"] = True
        self._save_state()
        self._refresh_league(code, force=False)

    def _on_auto_refresh(self):
        self._refresh_all(force=True)
        return True

    def _on_pulse(self):
        self.pulse_high = not self.pulse_high
        op = 1.0 if self.pulse_high else 0.25
        alive = []
        for dot in self.live_dots:
            if dot.get_parent() is not None:
                dot.set_opacity(op)
                alive.append(dot)
        self.live_dots = alive
        return True

    def _refresh_all(self, force=False):
        for code in self.league_widgets:
            self._refresh_league(code, force=force)

    def _refresh_league(self, code, force=False):
        ls = self.state.get("leagues", {}).get(code, {"offset": 0, "expanded": True})
        offset = int(ls.get("offset", 0))
        key = f"{code}:{offset}"
        max_age = 90 if offset == 0 else 3600

        cached = self.mem_cache.get(key)
        if not force and cached and (time.time() - cached["ts"]) < max_age:
            self._render_league(code, cached["data"])
            return

        league = self.league_widgets[code]["league"]
        state_copy = {"leagues": {code: {"offset": offset, "expanded": True}}}

        def worker():
            data = football.render_league_json(league, self.cfg, state_copy)
            self.mem_cache[key] = {"data": data, "ts": time.time()}
            GLib.idle_add(self._render_league, code, data)

        threading.Thread(target=worker, daemon=True).start()

    def _attach_logo(self, box, url, hint, size=18):
        if not url:
            return
        def job():
            local = download_logo(url, hint)
            if local:
                def apply():
                    if box.get_parent() is None:
                        return False
                    try:
                        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(local, size, size, True)
                        img = Gtk.Image.new_from_pixbuf(pb)
                        for child in box.get_children():
                            box.remove(child)
                        box.pack_start(img, False, False, 0)
                        box.show_all()
                    except Exception:
                        pass
                    return False
                GLib.idle_add(apply)
        self.pool.submit(job)

    def _render_league(self, code, data):
        w = self.league_widgets[code]
        badge = w["badge"]
        list_box = w["list_box"]

        count = len(data.get("matches", []))
        suffix = f" · {count}" if count else ""
        badge.set_label(f"{data.get('label', '')}{suffix}")

        if data.get("league_logo"):
            self._attach_logo(w["logo_holder"], data["league_logo"], f"league_{code}", size=26)

        for child in list_box.get_children():
            list_box.remove(child)

        if data.get("error"):
            err = Gtk.Label(label=data["error"])
            err.get_style_context().add_class("pitchside-muted")
            list_box.pack_start(err, False, False, 0)
            list_box.show_all()
            return False

        matches = data.get("matches", [])
        w["last_matches"] = matches
        self._update_mini_live(code)
        if not matches:
            empty = Gtk.Label(label="No matches found.")
            empty.get_style_context().add_class("pitchside-muted")
            list_box.pack_start(empty, False, False, 0)
            list_box.show_all()
            return False

        for m in matches:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            card.get_style_context().add_class("pitchside-card")
            if m.get("is_fav"):
                card.get_style_context().add_class("pitchside-card-fav")

            # Status pill
            if m["state"] == "in":
                pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
                pill.get_style_context().add_class("pitchside-pill-live")
                pill.set_size_request(86, -1)
                dot = Gtk.DrawingArea()
                dot.set_size_request(7, 7)
                dot.get_style_context().add_class("pitchside-live-dot")
                self.live_dots.append(dot)
                pill.pack_start(dot, False, False, 0)
                pill.pack_start(Gtk.Label(label=m["detail"]), False, False, 0)
                card.pack_start(pill, False, False, 0)
            elif m["state"] == "post":
                lbl = Gtk.Label(label=f"FT · {m['date']}")
                lbl.get_style_context().add_class("pitchside-pill-ft")
                lbl.set_size_request(86, -1)
                card.pack_start(lbl, False, False, 0)
            else:
                lbl = Gtk.Label(label=m["time"])
                lbl.get_style_context().add_class("pitchside-pill-up")
                lbl.set_size_request(86, -1)
                card.pack_start(lbl, False, False, 0)

            # Home logo + name
            h_logo = Gtk.Box()
            h_logo.get_style_context().add_class("team-logo")
            h_logo.set_size_request(18, 18)
            self._attach_logo(h_logo, m.get("home_logo", ""), m["home"], size=18)
            card.pack_start(h_logo, False, False, 0)

            h_lbl = Gtk.Label(label=m["home"])
            h_lbl.get_style_context().add_class("pitchside-team")
            h_lbl.set_size_request(34, -1)
            h_lbl.set_xalign(1.0)
            card.pack_start(h_lbl, False, False, 0)

            # Score / vs
            if m["state"] == "pre":
                mid = Gtk.Label(label="vs")
                mid.get_style_context().add_class("pitchside-vs")
            else:
                mid = Gtk.Label(label=f"{m['home_score']} - {m['away_score']}")
                cls = "pitchside-score-live" if m["state"] == "in" else "pitchside-score"
                mid.get_style_context().add_class(cls)
            mid.set_size_request(38, -1)
            card.pack_start(mid, False, False, 0)

            # Away name + logo
            a_lbl = Gtk.Label(label=m["away"])
            a_lbl.get_style_context().add_class("pitchside-team")
            a_lbl.set_size_request(34, -1)
            a_lbl.set_xalign(0.0)
            card.pack_start(a_lbl, False, False, 0)

            a_logo = Gtk.Box()
            a_logo.get_style_context().add_class("team-logo")
            a_logo.set_size_request(18, 18)
            self._attach_logo(a_logo, m.get("away_logo", ""), m["away"], size=18)
            card.pack_start(a_logo, False, False, 0)

            list_box.pack_start(card, False, False, 0)

        list_box.show_all()
        return False


if __name__ == "__main__":
    PitchsideWidget()
    Gtk.main()
