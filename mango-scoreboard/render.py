"""Render a living-room scoreboard from the public Sleeper API."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
from pathlib import Path
from urllib.request import urlopen
from unicodedata import category
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont, ImageOps

LEAGUE = "1392346581944012800"
API = "https://api.sleeper.app/v1"
CENTRAL = ZoneInfo("America/Chicago")
OUT = Path("mango-scoreboard/scoreboard.png")
CREAM = "#fff0df"
MUTED = "#e0c6e1"
GOLD = "#fbd490"
ROSE = "#f6abd0"
TEAL = "#9be1d9"
ART = Path(__file__).with_name("christmas-art.jpg")

def fetch(path):
    with urlopen(f"{API}/{path}", timeout=40) as response:
        return json.load(response)

def load():
    root = f"league/{LEAGUE}"
    with ThreadPoolExecutor(max_workers=9) as pool:
        state, league, users, rosters = pool.map(fetch, ("state/nfl", root, f"{root}/users", f"{root}/rosters"))
        week = min(18, max(1, int(state.get("week") or 1)))
        weeks = range(max(1, week - 1), min(18, week + 1) + 1)
        match_paths = [f"{root}/matchups/{week}"]
        move_paths = [f"{root}/transactions/{n}" for n in weeks]
        results = list(pool.map(fetch, match_paths + move_paths + ["players/nfl"]))
    return week, league, users, rosters, {week: results[0]}, results[1:-1], results[-1]

@lru_cache
def font(size, bold=False, serif=False):
    family = "DejaVuSerif" if serif else "DejaVuSans"
    name = f"{family}{'-Bold' if bold else ''}.ttf"
    return ImageFont.truetype(name, size)

def render(data, now, demo=False):
    week, league, users, rosters, matches, transactions, players = data
    user_by_id = {u["user_id"]: u for u in users}
    def team(r):
        user = user_by_id.get(r.get("owner_id"), {})
        label = (user.get("metadata") or {}).get("team_name") or user.get("display_name") or ""
        plain = "".join(c for c in label if category(c) not in {"So", "Cf"} and c not in "\ufe0e\ufe0f").strip()
        return plain or f"Team {r['roster_id']}"
    names = {r["roster_id"]: team(r) for r in rosters}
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
    with Image.open(ART) as art:
        img = ImageOps.fit(art.convert("RGB"), (1920, 1080), method=Image.Resampling.LANCZOS)
    img = Image.blend(img, Image.new("RGB", img.size, "#190f25"), 0.32)
    d = ImageDraw.Draw(img, "RGBA")

    def diamond(x, y, radius, fill):
        d.polygon(((x, y-radius), (x+radius, y), (x, y+radius), (x-radius, y)), fill=fill)

    def text(x, y, s, size, color=CREAM, bold=False, width=None, anchor="lt", minimum=None, serif=False):
        f = font(size, bold, serif)
        s = str(s).replace("\n", " ")
        if minimum and width:
            while size > minimum and d.textlength(s, font=f) > width:
                size -= 1
                f = font(size, bold, serif)
        if width and d.textlength(s, font=f) > width:
            while s and d.textlength(s + "…", font=f) > width:
                s = s[:-1]
            s = s.rstrip() + "…"
        d.text((x, y), s, font=f, fill=color, anchor=anchor)
    def panel(rect, fill, accent):
        left, top, right, bottom = rect
        d.rounded_rectangle((left+5, top+7, right+5, bottom+7), 27, fill=(12, 6, 20, 155))
        d.rounded_rectangle(rect, 27, fill=fill, outline=accent, width=2)
        d.rounded_rectangle((left+8, top+8, right-8, bottom-8), 20, outline=(255, 223, 182, 45))
        for x, y in ((left+15, top+15), (right-15, top+15),
                     (left+15, bottom-15), (right-15, bottom-15)):
            diamond(x, y, 4, accent)

    panel((72, 34, 1848, 191), (34, 17, 40, 219), GOLD)
    text(106, 61, "B O L Z   F A M I L Y", 22, GOLD, True)
    text(106, 100, "Fantasy Football", 64, CREAM, True, serif=True)
    d.line((784, 114, 1284, 114), fill=(253, 206, 134, 110), width=2)
    for x, y, radius, shade in [(989, 114, 6, ROSE), (1034, 114, 11, GOLD), (1079, 114, 6, TEAL)]:
        diamond(x, y, radius, shade)
    d.rounded_rectangle((1408, 57, 1814, 109), radius=24, fill="#244a50", outline=TEAL, width=1)
    text(1611, 72, f"{league.get('season', '')}    /    WEEK {week}", 25, TEAL, True, anchor="mt")
    timestamp = now.astimezone(CENTRAL).strftime("Updated %b %d, %I:%M %p CT").replace(" 0", " ")
    text(1811, 128, timestamp, 23, CREAM, anchor="rt")
    if demo:
        text(1811, 156, "LAYOUT SAMPLE", 19, GOLD, True, anchor="rt")

    panel((72, 215, 922, 1004), (41, 19, 49, 242), "#eea9cc")
    panel((946, 215, 1848, 738), (12, 40, 47, 240), "#8cddd3")
    panel((946, 758, 1848, 1004), (54, 23, 37, 240), "#edbd80")
    text(104, 247, "Standings", 44, ROSE, True, serif=True)
    d.line((104, 308, 890, 308), fill=(246, 171, 208, 135), width=1)
    text(104, 322, "RK", 24, MUTED, True)
    text(175, 322, "TEAM", 24, MUTED, True)
    text(750, 322, "W–L–T", 24, MUTED, True, anchor="rt")
    text(888, 322, "PF", 24, MUTED, True, anchor="rt")
    order = sorted(rosters, key=standing, reverse=True)
    row = min(67, 620 // max(1, len(order)))
    size = max(16, min(34, row - 12))
    for rank, r in enumerate(order, 1):
        y = 360 + (rank - 1) * row
        if rank % 2 == 0:
            d.rounded_rectangle((92, y, 902, y + row - 3), radius=8, fill=(129, 69, 128, 74))
        baseline = y + max(3, (row-size)//2)
        s = r["settings"]
        text(104, baseline, rank, size, GOLD)
        text(175, baseline, names[r["roster_id"]], size, width=447)
        text(750, baseline, "–".join(str(s.get(k, 0)) for k in ("wins", "losses", "ties")), size, anchor="rt")
        text(888, baseline, f"{points(r):,.1f}", size, anchor="rt")

    text(978, 247, "Matchups", 44, TEAL, True, serif=True)
    d.line((978, 308, 1818, 308), fill=(155, 225, 217, 140), width=1)
    groups = {}
    for entry in matches.get(week) or []:
        matchup_id = entry.get("matchup_id")
        if matchup_id is not None:
            groups.setdefault(matchup_id, []).append(entry["roster_id"])
    pairings = [group for _, group in sorted(groups.items()) if len(group) == 2]
    byes = [group[0] for group in groups.values() if len(group) == 1]
    lines = len(pairings) + bool(byes)
    gap = min(56, 390 // max(1, lines))
    matchup_size = max(16, min(28, gap - 10))
    for i, (left, right) in enumerate(pairings):
        y = 322 + i * gap
        d.rounded_rectangle((973, y, 1370, y + gap - 5), radius=12, fill=(144, 54, 108, 113))
        d.rounded_rectangle((1424, y, 1821, y + gap - 5), radius=12, fill=(31, 118, 113, 113))
        diamond(1397, y + (gap-5)//2, 20, "#5d403d")
        baseline = y + (gap - matchup_size) // 2
        text(1355, baseline, names.get(left, f"Team {left}"), matchup_size, width=361, anchor="rt", minimum=22)
        text(1397, y + (gap-5-17)//2, "v", min(matchup_size, 21), GOLD, True, anchor="mt")
        text(1439, baseline, names.get(right, f"Team {right}"), matchup_size, width=360, minimum=22)
    if byes:
        text(978, 326 + len(pairings) * gap, "Bye · " + ", ".join(names.get(r, f"Team {r}") for r in byes),
             matchup_size, MUTED, width=820)
    if not lines:
        text(978, 337, "No matchups posted for this week", 29, MUTED)

    text(978, 780, "Recent moves", 36, GOLD, True, serif=True)
    cutoff = (now - timedelta(days=7)).timestamp() * 1000
    unique = {t["transaction_id"]: t for batch in transactions for t in batch if t.get("status") == "complete" and t.get("status_updated", 0) >= cutoff}
    moves = sorted(unique.values(), key=lambda t: t["status_updated"], reverse=True)[:3]
    if not moves:
        text(978, 846, "No completed moves in the last seven days", 26, MUTED, width=830)
    for i, move in enumerate(moves):
        y = 831 + 53*i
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
        diamond(980, y + 8, 4, GOLD)
        text(994, y, headline, 21, ROSE, True, width=740)
        text(1818, y, day, 20, MUTED, anchor="rt")
        text(994, y+23, desc, 22, CREAM, width=818)
    text(1848, 1033, "League data from Sleeper", 21, CREAM, anchor="rt")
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
    img.quantize(colors=256, method=Image.Quantize.MEDIANCUT).save(tmp, "PNG", optimize=True)
    tmp.replace(opts.output)

if __name__ == "__main__":
    main()
