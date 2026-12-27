# Sheldon Dsouza — Portfolio

A personal portfolio built with **Flask, HTML, custom CSS, and vanilla JavaScript**.

The site uses the existing Flask app and endpoints, with a space-inspired desktop workspace and an interactive application browser.

## Experience

- **Interactive cosmos:** a dense, responsive starfield with twinkling stars, a pointer-tracking black hole and gravitational-lensing-inspired star distortion.
- **Glass app workspace:** a responsive navigation rail and app-style content window for the profile, projects, social links, CV and lab demos.
- **English / German:** switch between English and German content from the system bar.
- **Quick open:** press `Ctrl+K` or `Cmd+K` to jump to portfolio sections.
- **Suction transitions:** app windows collapse into the selected navigation icon when closing or switching views, then expand back out when opened. Reduced-motion preferences are respected.
- **OS-style close:** close the active window to reveal the unobstructed starfield wallpaper; use the left dock or Quick Open to launch another view.
- **Application browser:** Tools and Games use fixed Explorer-style split panes with independently scrollable lists and details. Tools launches local utilities and hosted apps; Games Explorer includes Space Shooter, SpatialMaps, asciibar, and emojify, with previews and click-to-launch child windows.
- **Berlin weather:** current conditions and temperature appear beside the system clock, refreshed every 15 minutes using Open-Meteo. The small attribution link keeps the provider credit available without a text label.
- **Reduced motion:** background movement and UI transitions respect `prefers-reduced-motion`.
- **Responsive layout:** desktop workspace becomes a compact navigation dock on smaller screens.

## Run locally

```bash
pip install -r requirements.txt
python app.py
```

Then open **http://127.0.0.1:5000**.

## Main structure

```
portfolio/
├── app.py
├── database.py
├── routes/
│   ├── portfolio.py
│   └── shootergame.py
├── templates/
│   └── index.html
└── static/
    ├── css/style.css
    ├── js/main.js
    ├── images/
    └── resume/Sheldon_DSouza_CV.pdf
```

## Existing routes

- `/resume` — downloadable CV PDF.
- `/api/asciibar` — render comma-separated numbers as terminal bars.
- `/api/emojify` — replace supported emoji shortcodes.
- `/api/contact` — contact form endpoint.

## Contact form configuration

The contact route uses Resend. Configure these server-side environment variables before relying on contact form delivery:

- `RESEND_API_KEY`
- `CONTACT_RECEIVER_EMAIL`

Never add API keys to frontend JavaScript or commit secrets to the repository.

## Leaderboard storage and Vercel deployment

The portfolio does not connect to a database at startup. The Space Shooter
leaderboard initializes its table only when needed. The existing leaderboard
API routes and response fields are unchanged.

- **Local development / Render:** without `DATABASE_URL`, the app uses the
  existing `score.db` in the project root (or the optional `SQLITE_DB_PATH`
  environment variable). No database server is required.
- **Vercel:** configure a persistent PostgreSQL database, such as a Neon
  project, and its pooled connection string in `DATABASE_URL`. Do not use
  SQLite or Vercel's temporary filesystem for persistent scores.
- If the database is unavailable, the portfolio, CV and unrelated APIs
  continue to work. Leaderboard routes return HTTP 503 rather than silently
  discarding scores or preventing the app from starting.

### Test locally before deployment

Use Python 3.12 (the version pinned for Vercel):

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python app.py
```

Open http://127.0.0.1:5000 and check the home page, CV download, language
switching and Tools/Games views. For the local leaderboard, open
http://127.0.0.1:5000/api/leaderboard. Example score submission:

```bash
curl -X POST http://127.0.0.1:5000/api/save_score \
  -H "Content-Type: application/json" \
  -d '{"username":"Local test","score":100}'
```

Use the returned `score_id` to test `POST /api/save_comment` with
`{"score_id":1,"comment":"Local test"}` (replace 1 with the returned ID).
Refresh the leaderboard after restarting Flask to verify persistence.
The embedded hosted Angular game still targets Render until cutover, so use
these local API calls to test the local database.

The optional PostgreSQL integration tests run when `TEST_DATABASE_URL` is set
to a **dedicated non-production PostgreSQL database** using a direct connection.
They create and drop an isolated test schema. Without this variable, the
PostgreSQL integration tests are skipped.

### Vercel preview and cutover (after local approval)

1. Import the repository in Vercel with the Flask framework preset and the
   repository root as the project root. `app.py` is the native Flask entrypoint.
   The included `vercel.json` keeps the Jinja templates and existing static
   files in the function bundle. No UI or asset URLs need to change.
2. Connect a PostgreSQL database (e.g. Neon) and set `DATABASE_URL`. Use a
   separate database or branch for Preview so test scores cannot affect
   production. Keep Vercel's system environment variables exposed (so the
   app can recognize Vercel even when `DATABASE_URL` is missing).
3. Copy `RESEND_API_KEY` and `CONTACT_RECEIVER_EMAIL` from the existing Render
   configuration to Vercel's server-side environment variables. Never commit
   these values or the database URL.
4. Test the preview URL: homepage, CV, static assets, language switch,
   demos, contact delivery and the score/comment APIs. The optional
   PostgreSQL migration below must happen before accepting new production
   scores if old scores are to be preserved.
5. The separate `Space_shooter_ng` Angular repository currently targets the
   Render portfolio origin. Update its API base URL to the new Vercel
   production URL and redeploy that game **only after** the new API is
   verified. The embedded Space Shooter and SpatialMaps hosts are separate
   projects and are not moved by this change.
6. Keep Render running until the production site, game API and contact form
   are verified. Back up any existing score data before retiring Render.

### Optional: preserve scores from Render

If existing leaderboard history matters, obtain a consistent backup of the
live SQLite database from Render before cutover. Pause score submissions for
the final backup so no writes are lost; use SQLite's backup API for a
consistent snapshot. Copy the backup to a local machine; do not commit it.

Set `DATABASE_URL` to the **empty target production PostgreSQL database**
(use the provider's direct connection for this one-time administration task).
Then, from the repository root:

```bash
python -m scripts.migrate_sqlite /path/to/score-backup.db
```

The script reads the backup without modifying it, copies IDs, usernames,
scores, comments and timestamps in a transaction, and resets the PostgreSQL
identity sequence. It refuses to overwrite a populated target scores table.
Verify the leaderboard and a new score submission before switching the game
to the new API. If there are no old scores to preserve, skip the script;
the app creates its empty table on demand.
