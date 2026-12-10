"""Render a living-room scoreboard from the public Sleeper API."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

LEAGUE = "1392346581944012800"
API = "https://api.sleeper.app/v1"
CENTRAL = ZoneInfo("America/Chicago")
OUT = Path("mango-scoreboard/scoreboard.png")
CREAM = "#fff4dd"
MUTED = "#bdd0c5"
GOLD = "#f0c573"
GREEN = "#18372f"

def fetch(path):
    with urlopen(f"{API}/{path}", timeout=40) as response:
        return json.load(response)

def load():
    root = f"league/{LEAGUE}"
    with ThreadPoolExecutor(max_workers=9) as pool:
        state, league, users, rosters = pool.map(fetch, ("state/nfl", root, f"{root}/users", f"{root}/rosters"))
        week = min(18, max(1, int(state.get("week") or 1)))
        weeks = range(max(1, week - 1), min(18, week + 1) + 1)
        match_paths = [f"{root}/matchups/{n}" for n in weeks]
        move_paths = [f"{root}/transactions/{n}" for n in weeks]
        results = list(pool.map(fetch, match_paths + move_paths + ["players/nfl"]))
    return week, league, users, rosters, dict(zip(weeks, results)), results[len(weeks):-1], results[-1]

@lru_cache
def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(name, size)

def render(data, now, demo=False):
    week, league, users, rosters, matches, transactions, players = data
    user_by_id = {u["user_id"]: u for u in users}
    def team(r):
        user = user_by_id.get(r.get("owner_id"), {})
        return (user.get("metadata") or {}).get("team_name") or user.get("display_name") or f"Team {r['roster_id']}"
    names = {r["roster_id"]: team(r) for r in rosters}
    mine = next((r for r, name in names.items() if name.casefold().strip() == "#1 unc"), None)
    def points(r):
        s = r["settings"]
        return s.get("fpts", 0) + s.get("fpts_decimal", 0) / 100
    def standing(r):
        s = r["settings"]
        games = sum(s.get(k, 0) for k in ("wins", "losses", "ties"))
        pct = (s.get("wins", 0) + s.get("ties", 0) / 2) / max(games, 1)
        return pct, points(r)
    def player(pid):
        p = players.get(str(pid), {})
        return p.get("full_name") or " ".join(filter(None, (p.get("first_name"), p.get("last_name")))) or str(pid)
    img = Image.new("RGB", (1920, 1080), "#10231e")
    d = ImageDraw.Draw(img)
    def text(x, y, s, size, color=CREAM, bold=False, width=None, anchor="lt"):
        f = font(size, bold)
        s = str(s).replace("\n", " ")
        if width and d.textlength(s, font=f) > width:
            while s and d.textlength(s + "…", font=f) > width:
                s = s[:-1]
            s = s.rstrip() + "…"
        d.text((x, y), s, font=f, fill=color, anchor=anchor)
    def panel(rect):
        d.rounded_rectangle(rect, radius=24, fill=GREEN, outline="#36564b", width=2)
    d.rectangle((0, 0, 1920, 10), fill=GOLD)
    text(76, 54, "BOLZ FAMILY", 31, GOLD, True)
    text(73, 105, "Fantasy football", 68, CREAM, True)
    text(1840, 62, f"{league.get('season', '')}  /  WEEK {week}", 30, MUTED, True, anchor="rt")
    text(1840, 123, now.astimezone(CENTRAL).strftime("Updated %b %d, %I:%M %p CT").replace(" 0", " "), 27, MUTED, anchor="rt")
    if demo:
        text(1840, 166, "LAYOUT SAMPLE", 24, GOLD, True, anchor="rt")
    panel((72, 220, 1024, 1004))
    panel((1050, 220, 1848, 526))
    panel((1050, 552, 1848, 1004))
    text(104, 252, "Standings", 42, CREAM, True)
    text(104, 324, "RK", 24, MUTED, True)
    text(182, 324, "TEAM", 24, MUTED, True)
    text(822, 324, "W–L–T", 24, MUTED, True, anchor="rt")
    text(990, 324, "PF", 24, MUTED, True, anchor="rt")
    order = sorted(rosters, key=standing, reverse=True)
    row = min(67, 620 // max(1, len(order)))
    size = max(16, min(34, row - 12))
    for rank, r in enumerate(order, 1):
        y = 360 + (rank - 1) * row
        rid = r["roster_id"]
        color = GOLD if rid == mine else CREAM
        if rid == mine:
            d.rounded_rectangle((92, y, 1004, y + row - 3), radius=10, fill="#315449")
        elif rank % 2 == 0:
            d.rectangle((92, y, 1004, y + row - 3), fill="#204238")
        baseline = y + max(3, (row-size)//2)
        s = r["settings"]
        text(104, baseline, rank, size, color)
        text(182, baseline, names[rid], size, color, rid == mine, width=480)
        text(822, baseline, "–".join(str(s.get(k, 0)) for k in ("wins", "losses", "ties")), size, color, anchor="rt")
        text(990, baseline, f"{points(r):,.1f}", size, color, anchor="rt")
    text(1084, 252, "Matchup", 42, CREAM, True)
    def pair(n):
        entries = matches.get(n) or []
        side = next((m for m in entries if m["roster_id"] == mine), None)
        if side is None or side.get("matchup_id") is None:
            return None
        other = next((m for m in entries if m["roster_id"] != mine and m.get("matchup_id") == side["matchup_id"]), None)
        return (side, other) if other else None
    previous, current = pair(week - 1), pair(week)
    if previous:
        own, other = previous
        a, b = (side.get("custom_points") if side.get("custom_points") is not None else side.get("points", 0) for side in (own, other))
        result = "Win" if a > b else ("Loss" if a < b else "Tie")
        text(1084, 327, f"Week {week-1}  ·  {result}  {a:.2f}–{b:.2f}", 34, GOLD, True)
        text(1084, 380, f"vs. {names.get(other['roster_id'], 'Opponent')}", 29, MUTED, width=720)
    if current:
        text(1084, 451 if previous else 327, f"Week {week}  ·  vs. {names.get(current[1]['roster_id'], 'Opponent')}", 32, CREAM, True, width=720)
    elif not previous:
        text(1084, 332, "No matchup posted for #1 Unc", 30, MUTED)
    else:
        text(1084, 451, f"Week {week}  ·  No matchup posted", 30, MUTED)
    text(1084, 583, "Recent moves", 42, CREAM, True)
    cutoff = (now - timedelta(days=7)).timestamp() * 1000
    unique = {t["transaction_id"]: t for batch in transactions for t in batch if t.get("status") == "complete" and t.get("status_updated", 0) >= cutoff}
    moves = sorted(unique.values(), key=lambda t: t["status_updated"], reverse=True)[:3]
    if not moves:
        text(1084, 676, "No completed moves in the last seven days", 29, MUTED, width=720)
    for i, move in enumerate(moves):
        y = 654 + 107*i
        added = [player(p) for p in (move.get("adds") or {})]
        dropped = [player(p) for p in (move.get("drops") or {})]
        teams = [names.get(r, f"Team {r}") for r in move.get("roster_ids", [])]
        day = datetime.fromtimestamp(move["status_updated"]/1000, CENTRAL).strftime("%a")
        kind = move.get("type")
        if kind == "trade":
            headline = "Trade  ·  " + " / ".join(teams)
            picks = len(move.get("draft_picks") or [])
            desc = ", ".join(added + ([f"{picks} draft pick{'s' if picks != 1 else ''}"] if picks else [])) or "Trade completed"
        else:
            headline = ("Waiver" if kind == "waiver" else "Roster move") + "  ·  " + ", ".join(teams)
            desc = "  /  ".join(filter(None, ("Added " + ", ".join(added) if added else "", "Dropped " + ", ".join(dropped) if dropped else ""))) or "Transaction completed"
        text(1084, y, headline, 28, GOLD, True, width=625)
        text(1814, y, day, 24, MUTED, anchor="rt")
        text(1084, y+42, desc, 27, CREAM, width=725)
        if i < len(moves)-1:
            d.line((1084, y+87, 1814, y+87), fill="#486358", width=2)
    return img

def main():
    args = argparse.ArgumentParser()
    args.add_argument("--fixture", type=Path)
    args.add_argument("--output", type=Path, default=OUT)
    opts = args.parse_args()
    now = datetime.now(timezone.utc)
    if opts.fixture:
        data = json.loads(opts.fixture.read_text())
        data[4] = {int(k): v for k, v in data[4].items()}
    else:
        data = load()
        if not data[3]:
            raise ValueError("Sleeper returned no rosters")
    img = render(data, now, bool(opts.fixture))
    opts.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = opts.output.with_suffix(".tmp")
    img.save(tmp, "PNG", optimize=True)
    tmp.replace(opts.output)

if __name__ == "__main__":
    main()
