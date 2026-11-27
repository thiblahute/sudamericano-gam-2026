# Resultados — Sudamericano Infanto Juvenil GAM GAF 2026

Static results site for the South American youth artistic gymnastics
championship in Santa Cruz de la Sierra, Bolivia (2026-11-26 to 2026-11-29).
Built from the official CONSUGISOFT platform for competition 152:
https://consugi.consugisoft.com/Artistica/152

## Use it

Open `site/index.html` in a browser, or serve it:

```sh
cd site && python3 -m http.server 8742
```

Views: all published classifications (individual all-around, per apparatus,
teams), filtered by category and gender, with gymnast/country search and a
medal table.

## How it works

The CONSUGISOFT app is a React SPA, but its data is plain JSON files under
`/media/resultados/consugi/Artistica/152/resultados/{subdivision}/{categoria}/resultados/{concurso}/{modalidad}/{genero}.json`
(discovery: probe the matrix, since files appear as the live competition
publishes them; the site's own SSL cert is untrusted, hence the `-k`-style
context in the scripts).

- `fetch_data.py` — probes and downloads every published result JSON into
  `data/raw/` plus `data/manifest.json` (run it again to refresh live results)
- `build_site.py` — normalizes all row schemas (all-around, per apparatus,
  vault, teams) into `site/data.js`
- `site/` — static HTML/CSS/JS, no build step, no dependencies

Refresh during the competition:

```sh
python3 fetch_data.py && python3 build_site.py
```
