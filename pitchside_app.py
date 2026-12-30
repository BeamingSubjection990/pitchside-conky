#!/usr/bin/env python3
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk

import football

CACHE_DIR = Path.home() / ".cache" / "pitchside-conky"
LOGO_DIR = CACHE_DIR / "logos"
STATE_PATH = CACHE_DIR / "state.json"

CSS = b"""
window, .pitchside-root {
    background-color: #0d1117;
    color: #e6edf3;
    font-family: "DejaVu Sans", sans-serif;
}
.pitchside-section {
    background-color: rgba(255, 255, 255, 0.025);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 14px;
    padding: 12px 14px;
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
    padding: 6px 10px;
    border-left: 3px solid transparent;
}
.pitchside-card:hover {
    background-color: rgba(255, 255, 255, 0.08);
}
.pitchside-card-fav {
    background-color: rgba(255, 209, 102, 0.09);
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
    font-size: 13px;
}
.pitchside-score-live {
    color: #ff5555;
    font-family: monospace;
    font-weight: bold;
    font-size: 13px;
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
    background-color: rgba(255, 85, 85, 0.2);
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
    padding: 3px 10px;
    font-size: 11px;
    font-weight: bold;
    min-height: 24px;
}
button.pitchside-btn:hover {
    background-color: #00ff87;
    color: #0d1117;
    border-color: #00ff87;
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


class PitchsideWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Pitchside")
        self.set_default_size(440, 620)

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        self.cfg = football.load_config()
        self.state = self._read_state()
        self.mem_cache = {}
        self.league_widgets = {}
        self.live_dots = []
        self.pulse_high = True
        self.pool = ThreadPoolExecutor(max_workers=6)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.add_css_class("pitchside-root")
        root.set_margin_top(14)
        root.set_margin_bottom(14)
        root.set_margin_start(14)
        root.set_margin_end(14)

        leagues = [l for l in self.cfg.get("leagues", []) if l.get("enabled", False)]
        for league in leagues:
            code = league["code"]
            sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            sec.add_css_class("pitchside-section")

            # Header
            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            logo_holder = Gtk.Box()
            logo_holder.append(Gtk.Label(label=league["name"], css_classes=["pitchside-header-title"]))
            badge = Gtk.Label(label="Loading…", css_classes=["pitchside-header-badge"])
            badge.set_valign(Gtk.Align.CENTER)
            hdr.append(logo_holder)
            hdr.append(badge)
            sec.append(hdr)

            # Scrollable match list
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_height(215)
            scroll.set_max_content_height(230)
            scroll.set_propagate_natural_height(True)

            list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            list_box.append(Gtk.Label(label=f"Loading {league['name']}…", css_classes=["pitchside-muted"]))
            scroll.set_child(list_box)
            sec.append(scroll)

            # Buttons
            btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            for label, cmd in (("◀ Prev", "prev"), ("Today", "today"), ("Next ▶", "next")):
                b = Gtk.Button(label=label, css_classes=["pitchside-btn"])
                b.connect("clicked", self._on_nav, code, cmd)
                btns.append(b)
            sec.append(btns)

            root.append(sec)
            self.league_widgets[code] = {
                "league": league,
                "logo_holder": logo_holder,
                "badge": badge,
                "list_box": list_box,
            }

        self.set_child(root)
        self._refresh_all(force=False)

        GLib.timeout_add_seconds(90, self._on_auto_refresh)
        GLib.timeout_add(700, self._on_pulse)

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
                    child = box.get_first_child()
                    while child:
                        nxt = child.get_next_sibling()
                        box.remove(child)
                        child = nxt
                    pic = Gtk.Picture.new_for_filename(local)
                    pic.set_size_request(size, size)
                    pic.set_can_shrink(True)
                    box.append(pic)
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
            self._attach_logo(w["logo_holder"], data["league_logo"], f"league_{code}", size=24)

        child = list_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            list_box.remove(child)
            child = nxt

        if data.get("error"):
            list_box.append(Gtk.Label(label=data["error"], css_classes=["pitchside-muted"]))
            return False

        matches = data.get("matches", [])
        if not matches:
            list_box.append(Gtk.Label(label="No matches found.", css_classes=["pitchside-muted"]))
            return False

        for m in matches:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            card.add_css_class("pitchside-card")
            if m.get("is_fav"):
                card.add_css_class("pitchside-card-fav")

            # Status pill
            if m["state"] == "in":
                pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
                pill.add_css_class("pitchside-pill-live")
                pill.set_size_request(100, -1)
                dot = Gtk.Box()
                dot.add_css_class("pitchside-live-dot")
                dot.set_valign(Gtk.Align.CENTER)
                self.live_dots.append(dot)
                pill.append(dot)
                pill.append(Gtk.Label(label=m["detail"]))
                card.append(pill)
            elif m["state"] == "post":
                lbl = Gtk.Label(label=f"FT · {m['date']}", css_classes=["pitchside-pill-ft"])
                lbl.set_size_request(100, -1)
                card.append(lbl)
            else:
                lbl = Gtk.Label(label=m["time"], css_classes=["pitchside-pill-up"])
                lbl.set_size_request(100, -1)
                card.append(lbl)

            # Home logo + name
            h_logo = Gtk.Box()
            h_logo.set_size_request(18, 18)
            h_logo.set_valign(Gtk.Align.CENTER)
            self._attach_logo(h_logo, m.get("home_logo", ""), m["home"], size=18)
            card.append(h_logo)

            h_lbl = Gtk.Label(label=m["home"], css_classes=["pitchside-team"])
            h_lbl.set_size_request(40, -1)
            h_lbl.set_xalign(1.0)
            card.append(h_lbl)

            # Score / vs
            if m["state"] == "pre":
                mid = Gtk.Label(label="vs", css_classes=["pitchside-vs"])
            else:
                cls = "pitchside-score-live" if m["state"] == "in" else "pitchside-score"
                mid = Gtk.Label(label=f"{m['home_score']} - {m['away_score']}", css_classes=[cls])
            mid.set_size_request(46, -1)
            card.append(mid)

            # Away name + logo
            a_lbl = Gtk.Label(label=m["away"], css_classes=["pitchside-team"])
            a_lbl.set_size_request(40, -1)
            a_lbl.set_xalign(0.0)
            card.append(a_lbl)

            a_logo = Gtk.Box()
            a_logo.set_size_request(18, 18)
            a_logo.set_valign(Gtk.Align.CENTER)
            self._attach_logo(a_logo, m.get("away_logo", ""), m["away"], size=18)
            card.append(a_logo)

            list_box.append(card)
        return False


class PitchsideApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="com.pitchside.App", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.props.active_window or PitchsideWindow(self)
        win.present()


if __name__ == "__main__":
    app = PitchsideApp()
    raise SystemExit(app.run())
