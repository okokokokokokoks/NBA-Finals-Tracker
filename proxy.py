"""
Vercel serverless function: relays ESPN feeds so the browser never has to make a
cross-origin (CORS-blocked) request. Reachable at /api/proxy?feed=score|news|roster

This is the hosted equivalent of serve.py's /api routes. No dependencies (stdlib only).
"""

from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import urllib.request
import json

FEEDS = {
    "score": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
    "news":  "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/news",
}

# ESPN team IDs: Knicks = 18, Spurs = 24
ROSTER_TEAMS = {
    "NYK": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/18/roster",
    "SAS": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/24/roster",
}


def espn_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (NBA-Finals-Tracker)"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read()


def build_rosters():
    players = []
    for team, url in ROSTER_TEAMS.items():
        try:
            data = json.loads(espn_get(url))
        except Exception:
            continue  # one team failing shouldn't kill the other
        for grp in data.get("athletes", []):
            items = grp.get("items") if isinstance(grp, dict) and "items" in grp else [grp]
            for a in items:
                if not isinstance(a, dict):
                    continue
                name = a.get("fullName") or a.get("displayName")
                if not name:
                    continue
                hs = a.get("headshot")
                photo = hs.get("href", "") if isinstance(hs, dict) else ""
                if not photo and a.get("id"):
                    photo = f"https://a.espncdn.com/i/headshots/nba/players/full/{a['id']}.png"
                pos = ""
                p = a.get("position")
                if isinstance(p, dict):
                    pos = p.get("abbreviation") or p.get("name", "")
                players.append({
                    "team": team,
                    "name": name,
                    "jersey": a.get("jersey", ""),
                    "pos": pos,
                    "photo": photo,
                })
    return {"players": players}


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)
        feed = (qs.get("feed", ["score"])[0]) or "score"
        try:
            if feed == "roster":
                body = json.dumps(build_rosters()).encode()
            elif feed in FEEDS:
                body = espn_get(FEEDS[feed])
            else:
                self._send(400, json.dumps({"error": "unknown feed"}).encode())
                return
            self._send(200, body)
        except Exception as e:
            self._send(502, json.dumps({"error": str(e)}).encode())

    def _send(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
