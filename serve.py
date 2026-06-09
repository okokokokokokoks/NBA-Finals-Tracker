#!/usr/bin/env python3
"""
Local relay for the NBA Finals tracker.

Why this exists: ESPN's public endpoints don't send the CORS headers a browser
needs, so a page opened straight from disk can't fetch them. This tiny server
fetches ESPN *server-side* (no CORS in server-to-server requests) and serves both
the HTML page and the live data from the same origin -- so the page just works.

Usage:
    python3 serve.py
Then open:
    http://localhost:8000

No external packages required (standard library only). Ctrl+C to stop.
"""

import http.server
import socketserver
import urllib.request
import json
import os
import sys

PORT = 8000
HERE = os.path.dirname(os.path.abspath(__file__))
HTML_FILE = os.path.join(HERE, "index.html")
if not os.path.exists(HTML_FILE):
    HTML_FILE = os.path.join(HERE, "nba-finals-tracker.html")

ENDPOINTS = {
    "/api/score": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
    "/api/news":  "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/news",
}

# ESPN team IDs: Knicks = 18, Spurs = 24
ROSTER_TEAMS = {
    "NYK": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/18/roster",
    "SAS": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/24/roster",
}


def _espn_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (NBA-Finals-Tracker)"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def build_rosters():
    """Fetch both rosters server-side and return a flat list of players with
    name, jersey, position and official ESPN headshot URL."""
    players = []
    for team, url in ROSTER_TEAMS.items():
        data = _espn_get(url)
        groups = data.get("athletes", [])
        for grp in groups:
            # roster can be grouped by position (grp has 'items') or flat
            items = grp.get("items") if isinstance(grp, dict) and "items" in grp else [grp]
            for a in items:
                if not isinstance(a, dict):
                    continue
                name = a.get("fullName") or a.get("displayName")
                if not name:
                    continue
                headshot = ""
                hs = a.get("headshot")
                if isinstance(hs, dict):
                    headshot = hs.get("href", "")
                if not headshot and a.get("id"):
                    headshot = f"https://a.espncdn.com/i/headshots/nba/players/full/{a['id']}.png"
                pos = ""
                p = a.get("position")
                if isinstance(p, dict):
                    pos = p.get("abbreviation") or p.get("name", "")
                players.append({
                    "team": team,
                    "name": name,
                    "jersey": a.get("jersey", ""),
                    "pos": pos,
                    "photo": headshot,
                })
    return {"players": players}


class Handler(http.server.BaseHTTPRequestHandler):
    # Errors raised when the browser cancels a request mid-response (normal with
    # fast auto-refresh). We swallow these so the console stays clean.
    _DROP = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)

    def _send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except self._DROP:
            pass  # client went away; nothing to do

    def do_GET(self):
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(self.path)
        path = parsed.path

        # Unified endpoint matching the Vercel function: /api/proxy?feed=score|news|roster
        if path == "/api/proxy":
            feed = (parse_qs(parsed.query).get("feed", ["score"])[0]) or "score"
            try:
                if feed == "roster":
                    self._send(200, json.dumps(build_rosters()), "application/json")
                elif feed in ("score", "news"):
                    url = ENDPOINTS["/api/" + feed]
                    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (NBA-Finals-Tracker)"})
                    with urllib.request.urlopen(req, timeout=10) as r:
                        self._send(200, r.read(), "application/json")
                else:
                    self._send(400, json.dumps({"error": "unknown feed"}), "application/json")
            except Exception as e:
                self._send(502, json.dumps({"error": str(e)}), "application/json")
            return

        # Live data proxied from ESPN (server-side fetch = no CORS problem)
        if path in ENDPOINTS:
            try:
                req = urllib.request.Request(
                    ENDPOINTS[path],
                    headers={"User-Agent": "Mozilla/5.0 (NBA-Finals-Tracker)"},
                )
                with urllib.request.urlopen(req, timeout=10) as r:
                    self._send(200, r.read(), "application/json")
            except Exception as e:
                self._send(502, json.dumps({"error": str(e)}), "application/json")
            return

        # Merged rosters with headshots
        if path == "/api/roster":
            try:
                self._send(200, json.dumps(build_rosters()), "application/json")
            except Exception as e:
                self._send(502, json.dumps({"error": str(e)}), "application/json")
            return

        # Serve the tracker page
        if path in ("/", "/index.html", "/nba-finals-tracker.html"):
            try:
                with open(HTML_FILE, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            except FileNotFoundError:
                self._send(500, "index.html not found next to serve.py", "text/plain")
            return

        self._send(404, "Not found", "text/plain")

    def log_message(self, *args):
        pass  # keep the console quiet

    def handle_one_request(self):
        # Swallow connection drops so a cancelled refresh doesn't dump a traceback.
        try:
            super().handle_one_request()
        except Handler._DROP:
            self.close_connection = True


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        import sys as _sys
        if isinstance(_sys.exc_info()[1], Handler._DROP):
            return  # ignore the normal "browser cancelled" errors
        super().handle_error(request, client_address)


def main():
    if not os.path.exists(HTML_FILE):
        print("WARNING: nba-finals-tracker.html is not in this folder.")
        print("Put serve.py next to it, then run again.\n")
    try:
        with Server(("", PORT), Handler) as httpd:
            print(f"NBA Finals tracker running -> http://localhost:{PORT}")
            print("Live scores & news are relayed from ESPN. Press Ctrl+C to stop.")
            httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    except OSError as e:
        print(f"Could not start on port {PORT}: {e}")
        print("Another program may be using it. Edit PORT at the top of serve.py and retry.")
        sys.exit(1)


if __name__ == "__main__":
    main()
