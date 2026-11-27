# Resultados — Sudamericano Infanto Juvenil GAM GAF 2026

Static results site for the South American youth artistic gymnastics
championship in Santa Cruz de la Sierra, Bolivia (2026-11-26 to 2026-11-29).
Built from the official CONSUGISOFT platform for competition 152:
https://consugi.consugisoft.com/Artistica/152

## Use it

Open `index.html` in a browser, or serve it:

```sh
python3 -m http.server 8742
```

Published at https://thiblahute.github.io/sudamericano-gam-2026/
(men's results only; GitHub Actions refetches every 5 minutes and the page
itself re-loads the data every 60 seconds, so new scores appear without
reloading).

Views: all published classifications (individual all-around, per apparatus,
teams), filtered by category, with gymnast/country search, sortable columns
and a medal table.

## How it works

The CONSUGISOFT app is a React SPA, but its data is plain JSON files under
`/media/resultados/consugi/Artistica/152/resultados/{subdivision}/{categoria}/resultados/{concurso}/{modalidad}/{genero}.json`
(discovery: probe the matrix, since files appear as the live competition
publishes them; the site's own SSL cert is untrusted, hence the `-k`-style
context in the scripts).

- `scripts/fetch_data.py` — probes and downloads every published result JSON into
  `data/raw/` plus `data/manifest.json` (run it again to refresh live results)
- `scripts/build_site.py` — normalizes all row schemas (all-around, per apparatus,
  vault, teams) into `data.js`
- `index.html`, `style.css`, `app.js`, `data.js` — static site, no build step, no dependencies

Refresh during the competition:

```sh
python3 scripts/fetch_data.py && python3 scripts/build_site.py
```
