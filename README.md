# NBA Finals Tracker — deploy guide

A personal, always-on live tracker for the 2026 NBA Finals (Knicks vs Spurs).
Live scores, news, rosters, and headshots are relayed from ESPN through a tiny
serverless function so the browser never hits a CORS wall.

## Files

```
index.html          The tracker (logos embedded; talks to /api/proxy)
api/proxy.py         Serverless relay: /api/proxy?feed=score|news|roster
requirements.txt     Empty — tells Vercel to build the Python runtime
serve.py             Optional: run the same thing locally for testing
```

Keep `api/proxy.py` inside an `api/` folder — Vercel turns every file in `/api`
into a serverless endpoint, so it becomes `https://<your-site>/api/proxy`.

## Deploy to Vercel (free Hobby tier)

1. Put these files in a folder and push them to a **GitHub** repo (private is fine).
   The structure must be:
   ```
   your-repo/
     index.html
     requirements.txt
     api/proxy.py
   ```
2. Go to vercel.com, sign in with GitHub, click **Add New → Project**, and import
   the repo. Framework preset: **Other**. Leave build/output settings empty.
3. Click **Deploy**. In ~30s you get a URL like `https://your-repo.vercel.app`.

That's it. Open the URL — it works the same as the local version.

### Updating it later
Edit a file, commit, and `git push`. Vercel rebuilds and redeploys automatically.
No server to restart, nothing to keep awake.

## Run locally first (optional)
```
python3 serve.py
```
then open http://localhost:8000 . `serve.py` understands the same
`/api/proxy?feed=...` paths, so local and hosted behave identically.

## Notes
- Personal / educational use. Relies on ESPN's unofficial endpoints and on logos
  and headshots owned by their respective owners. Keep it private and low-traffic.
- If a player shows initials instead of a photo, ESPN likely lists the name a bit
  differently than the built-in roster — the name match just missed for that one.
- ESPN's unofficial API can change without notice; if a feed stops, that's usually why.
