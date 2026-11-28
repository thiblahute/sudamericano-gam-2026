# Resultados GAM, Sudamericano Infanto Juvenil 2026

https://thiblahute.github.io/sudamericano-gam-2026/

Results (girls and boys, every category published) of the South American youth championship (Santa Cruz de la
Sierra, Bolivia, 26 to 29 November 2026), mirrored from the official
[CONSUGISOFT results](https://consugi.consugisoft.com/Artistica/152), built
for phones.

How it stays live:

- `scripts/run_updater.sh` runs on a local machine, from a dedicated clone
  (it resets that clone to `origin/main` every cycle, so never edit there), and calls
  `scripts/update.py` every 10 s. That polls the official JSON files
  (conditional requests) and rewrites `data.json` only when a score changed,
  or every 10 min as a heartbeat.
- Each `data.json` commit is pushed and deployed by `.github/workflows/pages.yml`.
- The page re-reads `data.json` every 10 s and highlights rows that changed.
  If the heartbeat is older than 12 min it says the data may be stale.

Stream overlay (`overlay.html`, used as a web layer in the streaming app):

- `?cat=infantil` shows a "coming soon" card in the competition's graphics
  until the category's first score, then a 30 s banner for each new score
  of a Chilean gymnast (men by default, `?gen=f` for women).
- By itself, once the 5th Chilean score of an apparatus is in (`?chi=5`), it
  shows that apparatus' full table after the score's banner; after the last
  apparatus it adds a recap of the other apparatus, then the all-around and
  team tables as they stand. `control.py stop` also cancels the queued ones. When the
  level is over (every gymnast done, or 5 min without a new score after the
  Chileans finished and others scored since) it shows those two again, final.
  A level split over subdivisions is counted and shown as one.
- `scripts/control.py anillas` (or `general`, `equipos`, `stop`) shows a
  full-screen, paged table of every score of that event, once; commands
  expire after 3 minutes.
- The overlay reloads itself when a new version is deployed
  (`overlay-version.txt`), so the app never keeps an old copy.
- `preview.html` shows each overlay state (coming soon card, score banner,
  tables) over a picture or the phone camera, in landscape or portrait.

Supervision during a stream: `scripts/supervise.py --cat INFANTIL` (nohup)
checks every 15 s that the updater runs (restarts it if not), that every
official score reaches the live site within 2 min, and the YouTube broadcast
state; it prints one tagged line per event (CHI, TABLE, STREAM, ALERT, FIXED).
