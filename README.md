# formulas portfolio

A minimalist dark bio page with three tabs:

- **home**: your live Discord status, what you're playing, and your Spotify track with synced lyrics
- **projects**: set in `src/config.ts`
- **portfolio**: past work, added from the admin panel at `/admin`

The frontend is TypeScript. A small Python (Flask) server stores the portfolio and runs the admin login.

```
index.html          page skeleton (title / meta tags live here)
admin.html          admin panel skeleton
src/config.ts       👈 YOUR DISCORD ID, NAME, LINKS, PROJECTS, FOOTER — edit this
src/main.ts         rendering + live progress/lyric ticker
src/lanyard.ts      Lanyard REST + WebSocket client (heartbeat, auto-reconnect)
src/lyrics.ts       lrclib.net lookup + LRC parser
src/icons.ts        brand icons (from simple-icons, tree-shaken)
src/admin.ts        admin panel: log in, add / edit / reorder / delete work
src/portfolio.ts    portfolio types + demo entries
src/demo.ts         fake data shown until you set your ID
server/app.py       Python server: pages, portfolio API, admin login, image uploads
src/styles.css      all styling
scripts/inline.py   inlines the CSS + compiled JS into dist/index.html and dist/admin.html
```

## 1. Join the Lanyard Discord server (required)

Lanyard can only see the presence of accounts that are members of its server.

1. Join **https://discord.gg/lanyard** with the account you want to track.
2. Stay in the server. If you leave, tracking stops.
3. Check that it works by opening `https://api.lanyard.rest/v1/users/YOUR_ID` in a browser. You should see `"success": true` along with your presence data.

**Spotify:** go to Discord → Settings → Connections, connect Spotify, and turn on **Display Spotify as your status**.
**Games / apps:** go to Discord → Settings → Activity Privacy and turn on **Share your detected activities with others**. VS Code needs a Discord Rich Presence extension, such as "Discord Rich Presence" by leonardssh.

## 2. Add your info

Open `src/config.ts`:

- `discordId`: Discord → Settings → Advanced → turn on **Developer Mode**. Then right-click your name and choose **Copy User ID**.
- `displayName` / `handle`: leave these as `null` to use your Discord name and @username.
- `links`: label, URL, and icon (`discord, github, roblox, spotify, x, youtube, twitch, instagram, steam, tiktok, mail, link`).
- `projects`: the cards on the **projects** tab (name, description, optional tags, link and status such as `live` or `wip`).
- `footer`: the small credits at the bottom.

Until `discordId` is a real ID, the page runs in **demo mode** and cycles through example states.

## 3. Build and run

You need Node 18+ and Python 3.

```bash
npm install
pip install -r server/requirements.txt
npm run build                                   # type-checks, bundles → dist/
ADMIN_PASSWORD="something-long" npm start       # http://localhost:5173
```

## 4. Adding portfolio work

Click the small 🔒 at the end of the footer, or go to `/admin`. Log in with your `ADMIN_PASSWORD`. From there you can add work (title, description, year, tags, link, image), edit it, reorder it with ↑ ↓, or delete it.

- Entries are saved in `data/portfolio.json` and images in `uploads/`. **Back up both folders**, because they hold your content.
- Images must be PNG, JPG, GIF or WebP, up to 10 MB.
- Five wrong passwords lock that IP out for 10 minutes. If `ADMIN_PASSWORD` isn't set, the login stays off.

## 5. Hosting

The admin panel needs a host that runs Python, such as Render, Railway, Fly.io or any VPS. GitHub Pages, Vercel and Netlify static hosting won't work. On the host:

- Start command: `gunicorn -w 1 -b 0.0.0.0:$PORT server.app:app` (keep it at one worker)
- Build command: `npm install && npm run build && pip install -r server/requirements.txt`
- Environment variables: `ADMIN_PASSWORD` (required), `SECRET_KEY` (a long random string), and `COOKIE_SECURE=1` on HTTPS
- Give `data/` and `uploads/` a **persistent disk**. On many hosts the files are wiped on every deploy otherwise.

## Notes

- Lyrics are looked up once per track, with an exact match first and a fuzzy search as the fallback. Tracks that only have plain (unsynced) lyrics step through the lines evenly over the song's length. Turn lyrics off with `showLyrics: false`.
- Spotify progress comes from Lanyard's start and end timestamps, so the bar moves smoothly between updates. When you pause, Discord drops the Spotify activity and the card changes state.
