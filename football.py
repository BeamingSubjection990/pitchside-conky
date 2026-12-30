#!/usr/bin/env python3
import argparse
import json
import time
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_DIR / "config.json"
CACHE_DIR = Path.home() / ".cache" / "pitchside-conky"
STATE_PATH = CACHE_DIR / "state.json"


def load_config():
    user_cfg = Path.home() / ".config" / "pitchside-conky" / "config.json"
    path = user_cfg if user_cfg.exists() else CONFIG_PATH
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_state():
    if STATE_PATH.exists():
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"leagues": {}}


def fetch_json(url, cache_file, ttl):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if cache_file.exists() and (time.time() - cache_file.stat().st_mtime) < ttl:
        with open(cache_file, "r", encoding="utf-8") as f:
            return json.load(f)
    try:
        req = Request(url, headers={"User-Agent": "Pitchside/1.0"})
        with urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return data
    except Exception:
        if cache_file.exists():
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return None


def get_matchday_windows(code, base_data, ttl, max_gap_days=2):
    """Dynamically fetch exact match dates from ESPN Core v2 calendar/ondays (works for any league & year)."""
    dates = set()

    # Primary: ESPN Core v2 calendar/ondays (accurate for UCL, domestic leagues, and cups)
    core_url = f"https://sports.core.api.espn.com/v2/sports/soccer/leagues/{code}/calendar/ondays"
    core_data = fetch_json(core_url, CACHE_DIR / f"{code}_ondays.json", max(ttl, 3600))
    if core_data:
        for entry in core_data.get("eventDate", {}).get("dates", []):
            if isinstance(entry, str) and len(entry) >= 10:
                try:
                    dates.add(datetime.strptime(entry[:10], "%Y-%m-%d").date())
                except ValueError:
                    pass

    # Fallback: site v2 scoreboard calendar
    if not dates:
        try:
            calendar = base_data.get("leagues", [{}])[0].get("calendar", [])
            for entry in calendar:
                raw = entry[:10] if isinstance(entry, str) else entry.get("startDate", "")[:10]
                if raw:
                    dates.add(datetime.strptime(raw, "%Y-%m-%d").date())
        except Exception:
            pass

    # Always include dates from base_data events so the current matchday is guaranteed present
    for ev in base_data.get("events", []):
        raw = ev.get("date", "")[:10]
        if raw:
            dates.add(datetime.strptime(raw, "%Y-%m-%d").date())

    if not dates:
        return []

    sorted_dates = sorted(dates)
    windows = []
    start = sorted_dates[0]
    prev = sorted_dates[0]

    for d in sorted_dates[1:]:
        if (d - prev).days <= max_gap_days:
            prev = d
        else:
            windows.append((start, prev))
            start = d
            prev = d
    windows.append((start, prev))
    return windows

def fetch_window_events(base_url, code, start_date, end_date, ttl):
    """Fetch each date in the window in parallel and merge unique events."""
    dates = []
    cur = start_date
    while cur <= end_date:
        dates.append(cur.strftime("%Y%m%d"))
        cur += timedelta(days=1)

    def _get(d_str):
        url = f"{base_url}?dates={d_str}"
        return d_str, fetch_json(url, CACHE_DIR / f"{code}_{d_str}.json", ttl)

    merged = {}
    got_any_response = False

    with ThreadPoolExecutor(max_workers=min(len(dates), 6)) as pool:
        for d_str, data in pool.map(_get, dates):
            if data is not None:
                got_any_response = True
                for ev in data.get("events", []):
                    ev_id = ev.get("id", f"{d_str}_{len(merged)}")
                    merged[ev_id] = ev

    if not got_any_response:
        return None

    events = sorted(merged.values(), key=lambda e: e.get("date", ""))
    return {"events": events}


def fetch_league_matchday(code, ttl, offset):
    base_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard"
    base_data = fetch_json(base_url, CACHE_DIR / f"{code}.json", ttl if offset == 0 else max(ttl, 3600))
    if not base_data:
        return None, "Offline"

    gap = 2 if code == "uefa.champions" else 1
    windows = get_matchday_windows(code, base_data, ttl, max_gap_days=gap)
    if not windows:
        return base_data, "CURRENT"

    events = base_data.get("events", [])
    if events:
        anchor = datetime.strptime(events[0].get("date", "")[:10], "%Y-%m-%d").date()
    else:
        anchor = datetime.now().date()

    # Find the matchday window containing or nearest to the anchor
    idx = 0
    for i, (w_start, w_end) in enumerate(windows):
        if w_start <= anchor <= w_end:
            idx = i
            break
        elif w_start <= anchor:
            idx = i

    target_idx = max(0, min(len(windows) - 1, idx + offset))
    w_start, w_end = windows[target_idx]

    # Cache past/future matchdays for 1 hour; keep current matchday fresh
    win_ttl = ttl if offset == 0 else max(ttl, 3600)
    target_data = fetch_window_events(base_url, code, w_start, w_end, win_ttl)
    if target_data is not None and "leagues" not in target_data:
        target_data["leagues"] = base_data.get("leagues", [])
    if (not target_data or not target_data.get("events")) and offset == 0:
        return base_data, "LATEST"

    s_lbl = w_start.strftime("%d %b")
    e_lbl = w_end.strftime("%d %b")
    date_range = s_lbl if w_start == w_end else f"{s_lbl}–{e_lbl}"
    label = f"CURRENT ({date_range})" if offset == 0 else date_range

    return target_data, label


def c(hex_color, text):
    return f"${{color {hex_color}}}{text}${{color}}"


def format_team(team, use_full):
    if use_full:
        return team.get("shortDisplayName", team.get("name", "TBD"))
    return team.get("abbreviation", team.get("shortDisplayName", "TBD")[:3].upper())


def render_league(league, cfg, state):
    colors = cfg.get("colors", {})
    default_limit = cfg.get("max_matches_per_league", 5)
    favorites = {t.upper() for t in cfg.get("favorite_teams", [])}
    use_full = cfg.get("use_full_names", False)
    use_24h = cfg.get("time_format_24h", True)
    show_finished = cfg.get("show_finished", True)
    ttl = cfg.get("cache_ttl_seconds", 90)
    time_fmt = "%d %b %H:%M" if use_24h else "%d %b %I:%M %p"

    name = league["name"]
    code = league["code"]
    l_state = state.get("leagues", {}).get(code, {"offset": 0, "expanded": False})
    offset = int(l_state.get("offset", 0))
    expanded = bool(l_state.get("expanded", False))

    data, day_label = fetch_league_matchday(code, ttl, offset)
    mode_tag = "ALL" if expanded else f"TOP {default_limit}"

    lines = [
        c(colors.get("header", "#00ff87"), f"▸ {name}") + c(colors.get("muted", "#6e7681"), f"  [{day_label} • {mode_tag}]"),
        c(colors.get("muted", "#6e7681"), "─" * 40)
    ]

    if not data:
        lines.append(c(colors.get("muted", "#6e7681"), "  Offline — no cached data"))
        return "\n".join(lines)

    events = data.get("events", [])
    if not show_finished:
        events = [e for e in events if e["status"]["type"]["state"] != "post"]

    if not events:
        lines.append(c(colors.get("muted", "#6e7681"), "  No matches found for this matchday."))
        return "\n".join(lines)

    total = len(events)
    shown = events if expanded else events[:default_limit]

    for ev in shown:
        date_str = ev.get("date", "")
        dt_local = datetime.fromisoformat(date_str.replace("Z", "+00:00")).astimezone()

        status_info = ev["status"]["type"]
        state_type = status_info["state"]
        detail = status_info["shortDetail"]

        comp = ev["competitions"][0]["competitors"]
        home = comp[0] if comp[0]["homeAway"] == "home" else comp[1]
        away = comp[1] if comp[0]["homeAway"] == "home" else comp[0]

        h_abbr = home["team"].get("abbreviation", "").upper()
        a_abbr = away["team"].get("abbreviation", "").upper()
        is_fav = (h_abbr in favorites) or (a_abbr in favorites)

        h_name = format_team(home["team"], use_full)
        a_name = format_team(away["team"], use_full)
        h_score = home.get("score", "0")
        a_score = away.get("score", "0")

        marker = c(colors.get("favorite", "#ffd166"), "★ ") if is_fav else "  "

        if state_type == "in":
            tag = c(colors.get("live", "#ff5555"), f"[LIVE {detail}]")
            lines.append(f"{marker}{tag} {h_name} {h_score}-{a_score} {a_name}")
        elif state_type == "post":
            text = f"FT  {h_name:>4} {h_score} - {a_score} {a_name:<4}  · {dt_local.strftime('%d %b')}"
            col = colors.get("favorite", "#ffd166") if is_fav else colors.get("finished", "#8b949e")
            lines.append(f"{marker}{c(col, text)}")
        else:
            text = f"{dt_local.strftime(time_fmt)}  {h_name:>4} vs {a_name:<4}"
            col = colors.get("favorite", "#ffd166") if is_fav else colors.get("upcoming", "#e6edf3")
            lines.append(f"{marker}{c(col, text)}")

    if not expanded and total > default_limit:
        lines.append(c(colors.get("muted", "#6e7681"), f"  … +{total - default_limit} more"))
    elif expanded and total > default_limit:
        lines.append(c(colors.get("muted", "#6e7681"), "  ▲ showing all"))

    return "\n".join(lines)



def tiny_logo(url, size=48):
    """Rewrite ESPN 500x500 logo URLs to low-res CDN thumbnails for fast loading."""
    if not url:
        return ""
    if "a.espncdn.com/i/" in url:
        path = url.split("a.espncdn.com", 1)[1]
        return f"https://a.espncdn.com/combiner/i?img={path}&w={size}&h={size}"
    return url


def get_league_logo(base_data):
    """Pick the best league logo (prefer dark-theme logo if available)."""
    try:
        logos = base_data.get("leagues", [{}])[0].get("logos", [])
        if not logos:
            return ""
        for logo in logos:
            rel = logo.get("rel", [])
            if "dark" in rel:
                return tiny_logo(logo.get("href", ""), size=72)
        return tiny_logo(logos[0].get("href", ""), size=72)
    except Exception:
        return ""

def render_league_json(league, cfg, state):
    default_limit = cfg.get("max_matches_per_league", 5)
    favorites = {t.upper() for t in cfg.get("favorite_teams", [])}
    use_full = cfg.get("use_full_names", False)
    use_24h = cfg.get("time_format_24h", True)
    show_finished = cfg.get("show_finished", True)
    ttl = cfg.get("cache_ttl_seconds", 90)
    time_fmt = "%d %b %H:%M" if use_24h else "%d %b %I:%M %p"

    name = league["name"]
    code = league["code"]
    l_state = state.get("leagues", {}).get(code, {"offset": 0, "expanded": False})
    offset = int(l_state.get("offset", 0))
    expanded = bool(l_state.get("expanded", False))

    data, day_label = fetch_league_matchday(code, ttl, offset)
    if not data:
        return {"name": name, "code": code, "label": day_label, "expanded": expanded, "matches": [], "total": 0, "extra": 0, "error": "Offline"}

    events = data.get("events", [])
    if not show_finished:
        events = [e for e in events if e["status"]["type"]["state"] != "post"]

    total = len(events)
    shown = events
    matches = []

    for ev in shown:
        dt_local = datetime.fromisoformat(ev.get("date", "").replace("Z", "+00:00")).astimezone()
        status_info = ev["status"]["type"]
        state_type = status_info["state"]
        detail = status_info["shortDetail"]

        comp = ev["competitions"][0]["competitors"]
        home = comp[0] if comp[0]["homeAway"] == "home" else comp[1]
        away = comp[1] if comp[0]["homeAway"] == "home" else comp[0]

        h_abbr = home["team"].get("abbreviation", "").upper()
        a_abbr = away["team"].get("abbreviation", "").upper()

        matches.append({
            "state": state_type,
            "detail": detail,
            "date": dt_local.strftime("%d %b"),
            "time": dt_local.strftime(time_fmt),
            "home": format_team(home["team"], use_full),
            "away": format_team(away["team"], use_full),
            "home_score": str(home.get("score", "0")),
            "away_score": str(away.get("score", "0")),
            "home_logo": tiny_logo(home["team"].get("logo", ""), 48),
            "away_logo": tiny_logo(away["team"].get("logo", ""), 48),
            "is_fav": (h_abbr in favorites) or (a_abbr in favorites),
        })

    return {
        "name": name,
        "code": code,
        "league_logo": get_league_logo(data),
        "label": day_label,
        "expanded": expanded,
        "total": total,
        "extra": max(0, total - len(shown)),
        "matches": matches,
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--league", help="Render only a single league code (e.g. eng.1)")
    parser.add_argument("--json", action="store_true", help="Output structured JSON for GUI desklets")
    args = parser.parse_args()

    cfg = load_config()
    state = load_state()

    leagues = [l for l in cfg.get("leagues", []) if l.get("enabled", False)]
    if args.league:
        leagues = [l for l in leagues if l["code"] == args.league]

    if args.json:
        print(json.dumps([render_league_json(l, cfg, state) for l in leagues]))
    else:
        blocks = [render_league(l, cfg, state) for l in leagues]
        print("\n\n".join(blocks))


if __name__ == "__main__":
    main()
