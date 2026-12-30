const Desklet = imports.ui.desklet;
const St = imports.gi.St;
const GLib = imports.gi.GLib;
const Gio = imports.gi.Gio;
const Clutter = imports.gi.Clutter;
const Mainloop = imports.mainloop;
const ByteArray = imports.byteArray;

const HOME = GLib.get_home_dir();
const CONFIG_PATH = HOME + "/.config/pitchside-conky/config.json";
const SCRIPT_PATH = HOME + "/.config/pitchside-conky/football.py";
const CACHE_DIR = HOME + "/.cache/pitchside-conky";
const STATE_PATH = CACHE_DIR + "/state.json";
const LOGO_DIR = CACHE_DIR + "/logos";

function PitchsideDesklet(metadata, desklet_id) {
    this._init(metadata, desklet_id);
}

PitchsideDesklet.prototype = {
    __proto__: Desklet.Desklet.prototype,

    _init: function(metadata, desklet_id) {
        Desklet.Desklet.prototype._init.call(this, metadata, desklet_id);
        this.setHeader("Pitchside");
        GLib.mkdir_with_parents(LOGO_DIR, 0o755);

        this._container = new St.BoxLayout({
            vertical: true,
            style_class: "pitchside-container"
        });

        this._leagueHeaders = {};
        this._leagueBoxes = {};
        this._cancellables = {};
        this._memCache = {};
        this._liveDots = [];
        this._pulseHigh = true;
        this._state = this._readState();

        let leagues = this._loadEnabledLeagues();
        for (let i = 0; i < leagues.length; i++) {
            let league = leagues[i];
            let section = new St.BoxLayout({
                vertical: true,
                style_class: "pitchside-section"
            });

            // Pinned header row (stays visible while scrolling)
            let headerRow = new St.BoxLayout({
                vertical: false,
                style_class: "pitchside-header-row"
            });
            let leagueIcon = new St.Bin({ style_class: "pitchside-league-logo" });
            leagueIcon.set_child(new St.Label({
                text: league.name,
                style_class: "pitchside-header-title"
            }));
            headerRow.add_child(leagueIcon);
            if (!this._leagueIcons) this._leagueIcons = {};
            this._leagueIcons[league.code] = leagueIcon;
            let badge = new St.Label({
                text: "  Loading…",
                style_class: "pitchside-header-badge"
            });
            headerRow.add_child(badge);
            this._leagueHeaders[league.code] = badge;

            // Scrollable 5-match viewport
            let scrollView = new St.ScrollView({
                style_class: "pitchside-scroll",
                hscrollbar_policy: St.PolicyType.NEVER,
                vscrollbar_policy: St.PolicyType.AUTOMATIC,
                overlay_scrollbars: true
            });

            let listBox = new St.BoxLayout({
                vertical: true,
                style_class: "pitchside-match-list"
            });
            listBox.add_child(new St.Label({
                text: "Loading " + league.name + "…",
                style_class: "pitchside-muted"
            }));
            scrollView.add_actor(listBox);

            // Button row (Prev / Today / Next)
            let btnRow = new St.BoxLayout({
                vertical: false,
                style_class: "pitchside-btn-row"
            });
            btnRow.add_child(this._makeButton("◀ Prev", league.code, "prev"));
            btnRow.add_child(this._makeButton("Today", league.code, "today"));
            btnRow.add_child(this._makeButton("Next ▶", league.code, "next"));

            section.add_child(headerRow);
            section.add_child(scrollView);
            section.add_child(btnRow);
            this._container.add_child(section);

            this._leagueBoxes[league.code] = listBox;
            this._cancellables[league.code] = null;
        }

        this.setContent(this._container);
        this._refreshAll(false);

        this._timeout = Mainloop.timeout_add_seconds(90, () => {
            this._refreshAll(true);
            return true;
        });

        this._pulseTimeout = Mainloop.timeout_add(700, () => {
            this._pulseHigh = !this._pulseHigh;
            let targetOpacity = this._pulseHigh ? 255 : 70;
            for (let i = 0; i < this._liveDots.length; i++) {
                this._liveDots[i].ease({
                    opacity: targetOpacity,
                    duration: 600,
                    mode: Clutter.AnimationMode.EASE_IN_OUT_QUAD
                });
            }
            return true;
        });
    },

    _loadEnabledLeagues: function() {
        try {
            let [ok, contents] = GLib.file_get_contents(CONFIG_PATH);
            if (ok) {
                let cfg = JSON.parse(ByteArray.toString(contents));
                return (cfg.leagues || []).filter(l => l.enabled);
            }
        } catch (e) {}
        return [
            { name: "PREMIER LEAGUE", code: "eng.1", enabled: true },
            { name: "CHAMPIONS LEAGUE", code: "uefa.champions", enabled: true }
        ];
    },

    _readState: function() {
        try {
            if (GLib.file_test(STATE_PATH, GLib.FileTest.EXISTS)) {
                let [ok, contents] = GLib.file_get_contents(STATE_PATH);
                if (ok) {
                    let s = JSON.parse(ByteArray.toString(contents));
                    if (!s.leagues) s.leagues = {};
                    return s;
                }
            }
        } catch (e) {}
        return { leagues: {} };
    },

    _updateState: function(code, cmd) {
        if (!this._state.leagues) this._state.leagues = {};
        let ls = this._state.leagues[code] || { offset: 0, expanded: true };

        if (cmd === "prev") ls.offset = (parseInt(ls.offset, 10) || 0) - 1;
        else if (cmd === "next") ls.offset = (parseInt(ls.offset, 10) || 0) + 1;
        else if (cmd === "today") ls.offset = 0;
        ls.expanded = true;

        this._state.leagues[code] = ls;
        try {
            GLib.mkdir_with_parents(GLib.path_get_dirname(STATE_PATH), 0o755);
            GLib.file_set_contents(STATE_PATH, JSON.stringify(this._state));
        } catch (e) {}
    },

    _makeButton: function(label, code, cmd) {
        let btn = new St.Button({
            label: label,
            style_class: "pitchside-btn",
            reactive: true,
            can_focus: true,
            track_hover: true
        });
        btn.connect("clicked", () => {
            this._updateState(code, cmd);
            this._refreshLeague(code, false);
        });
        return btn;
    },

    _makeLogo: function(url, teamAbbr) {
        let iconBox = new St.Bin({ style_class: "pitchside-logo-box" });
        if (!url) return iconBox;

        let safeName = teamAbbr.replace(/[^a-zA-Z0-9_-]/g, "") + ".png";
        let localPath = LOGO_DIR + "/" + safeName;

        let applyLocal = () => {
            try {
                let file = Gio.File.new_for_path(localPath);
                let gicon = new Gio.FileIcon({ file: file });
                iconBox.set_child(new St.Icon({
                    gicon: gicon,
                    icon_size: 16
                }));
            } catch (e) {}
        };

        let hasValidFile = () => {
            try {
                let f = Gio.File.new_for_path(localPath);
                if (!f.query_exists(null)) return false;
                let info = f.query_info("standard::size", Gio.FileQueryInfoFlags.NONE, null);
                return info.get_size() > 200;
            } catch (e) { return false; }
        };

        if (hasValidFile()) {
            applyLocal();
        } else {
            try {
                let proc = Gio.Subprocess.new(
                    ["curl", "-fsSL", "--max-time", "8", "-o", localPath, url],
                    Gio.SubprocessFlags.NONE
                );
                proc.wait_async(null, (p, res) => {
                    try {
                        p.wait_finish(res);
                        if (hasValidFile()) {
                            applyLocal();
                        }
                    } catch (e) {}
                });
            } catch (e) {}
        }
        return iconBox;
    },

    _renderLeagueData: function(code, data) {
        let box = this._leagueBoxes[code];
        let badge = this._leagueHeaders[code];
        if (!box) return;

        if (badge) {
            let count = (data.matches && data.matches.length) ? ` · ${data.matches.length}` : "";
            badge.set_text("  " + data.label + count);
        }
        if (this._leagueIcons && this._leagueIcons[code] && data.league_logo) {
            let lPath = LOGO_DIR + "/league_" + code.replace(/[^a-zA-Z0-9_-]/g, "") + ".png";
            let setLeagueIcon = () => {
                try {
                    let f = Gio.File.new_for_path(lPath);
                    let gicon = new Gio.FileIcon({ file: f });
                    this._leagueIcons[code].set_child(new St.Icon({
                        gicon: gicon,
                        icon_size: 24
                    }));
                } catch (e) {}
            };
            let fCheck = Gio.File.new_for_path(lPath);
            if (fCheck.query_exists(null)) {
                setLeagueIcon();
            } else {
                try {
                    let proc = Gio.Subprocess.new(
                        ["curl", "-fsSL", "--max-time", "8", "-o", lPath, data.league_logo],
                        Gio.SubprocessFlags.NONE
                    );
                    proc.wait_async(null, (p, res) => {
                        try {
                            p.wait_finish(res);
                            if (Gio.File.new_for_path(lPath).query_exists(null)) setLeagueIcon();
                        } catch (e) {}
                    });
                } catch (e) {}
            }
        }

        box.destroy_all_children();
        this._liveDots = this._liveDots.filter(d => d.get_parent() !== null);

        if (data.error) {
            box.add_child(new St.Label({ text: "  " + data.error, style_class: "pitchside-muted" }));
            return;
        }
        if (!data.matches || data.matches.length === 0) {
            box.add_child(new St.Label({ text: "  No matches found.", style_class: "pitchside-muted" }));
            return;
        }

        for (let i = 0; i < data.matches.length; i++) {
            let m = data.matches[i];
            let cardClass = "pitchside-card" + (m.is_fav ? " pitchside-card-fav" : "");
            let card = new St.BoxLayout({
                vertical: false,
                style_class: cardClass,
                reactive: true,
                track_hover: true
            });

            if (m.state === "in") {
                let liveBox = new St.BoxLayout({ style_class: "pitchside-pill-live" });
                let dot = new St.Widget({ style_class: "pitchside-live-dot" });
                this._liveDots.push(dot);
                liveBox.add_child(dot);
                liveBox.add_child(new St.Label({ text: m.detail, style_class: "pitchside-pill-live-text" }));
                card.add_child(liveBox);
            } else if (m.state === "post") {
                card.add_child(new St.Label({ text: "FT · " + m.date, style_class: "pitchside-pill-ft" }));
            } else {
                card.add_child(new St.Label({ text: m.time, style_class: "pitchside-pill-up" }));
            }

            card.add_child(this._makeLogo(m.home_logo, m.home));
            card.add_child(new St.Label({ text: m.home, style_class: "pitchside-team-home" }));

            let midText = (m.state === "pre") ? "vs" : (m.home_score + " - " + m.away_score);
            let midClass = (m.state === "in") ? "pitchside-score-live" : (m.state === "pre" ? "pitchside-vs" : "pitchside-score");
            card.add_child(new St.Label({ text: midText, style_class: midClass }));

            card.add_child(new St.Label({ text: m.away, style_class: "pitchside-team-away" }));
            card.add_child(this._makeLogo(m.away_logo, m.away));

            box.add_child(card);
        }
    },

    _cacheKey: function(code) {
        let ls = (this._state.leagues && this._state.leagues[code]) || { offset: 0 };
        return code + ":" + (ls.offset || 0);
    },

    _refreshLeague: function(code, forceRefresh) {
        let box = this._leagueBoxes[code];
        if (!box) return;

        let key = this._cacheKey(code);
        let ls = (this._state.leagues && this._state.leagues[code]) || { offset: 0 };
        let maxAgeMs = (ls.offset || 0) === 0 ? 90 * 1000 : 3600 * 1000;
        let cached = this._memCache[key];

        if (!forceRefresh && cached && (Date.now() - cached.ts) < maxAgeMs) {
            this._renderLeagueData(code, cached.data);
            return;
        }

        if (this._cancellables[code]) {
            this._cancellables[code].cancel();
        }
        let cancellable = new Gio.Cancellable();
        this._cancellables[code] = cancellable;

        try {
            let proc = Gio.Subprocess.new(
                ["python3", SCRIPT_PATH, "--league", code, "--json"],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
            );

            proc.communicate_utf8_async(null, cancellable, (p, res) => {
                try {
                    let [ok, stdout] = p.communicate_utf8_finish(res);
                    if (ok && stdout && stdout.trim().length > 0) {
                        let arr = JSON.parse(stdout);
                        if (arr && arr.length > 0) {
                            this._memCache[key] = { data: arr[0], ts: Date.now() };
                            this._renderLeagueData(code, arr[0]);
                        }
                    }
                } catch (e) {
                } finally {
                    if (this._cancellables[code] === cancellable) {
                        this._cancellables[code] = null;
                    }
                }
            });
        } catch (e) {}
    },

    _refreshAll: function(forceRefresh) {
        for (let code in this._leagueBoxes) {
            this._refreshLeague(code, forceRefresh);
        }
    },

    on_desklet_removed: function() {
        if (this._timeout) Mainloop.source_remove(this._timeout);
        if (this._pulseTimeout) Mainloop.source_remove(this._pulseTimeout);
        for (let code in this._cancellables) {
            if (this._cancellables[code]) this._cancellables[code].cancel();
        }
    }
};

function main(metadata, desklet_id) {
    return new PitchsideDesklet(metadata, desklet_id);
}
