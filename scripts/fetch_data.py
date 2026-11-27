#!/usr/bin/env python3
"""Fetch all published result JSONs for CONSUGISOFT competition 152
(SUDAMERICANO INFANTO JUVENIL GAM GAF, Santa Cruz de la Sierra, 2026-11-26..29).

The SPA at https://consugi.consugisoft.com/Artistica/152 serves its data as
static JSON files under:
  /media/resultados/consugi/Artistica/152/resultados/{subdivision}/{categoria}/resultados/{concurso}/{modalidad}/{genero}.json

Usage: python3 fetch_data.py            # refresh data/raw and data/manifest.json
"""
import itertools
import json
import os
import ssl
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(HERE, "data", "raw")

COMP = 152
BASE = f"https://consugi.consugisoft.com/media/resultados/consugi/Artistica/{COMP}/resultados"
SUBDIVISIONS = {
    2: ["PREINFANTIL GAM", "INFANTIL GAM", "JUVENIL GAM"],
}
CONCURSOS = ["I", "II", "III", "IV"]
MODALIDADES = ["ANILLAS", "ARZONES", "BARRA", "PARALELAS", "SALTO", "SUELO", "ASIMETRICAS", "VIGA"]
GENEROS = ["MASCULINO"]

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def fetch_one(job):
    sub, cat, conc, mod, gen = job
    url = f"{BASE}/{sub}/{quote(cat)}/resultados/{conc}/{mod}/{gen}.json"
    try:
        with urllib.request.urlopen(url, context=CTX, timeout=20) as r:
            body = r.read()
    except Exception:
        return None
    if b'"query"' not in body:
        return None
    name = f"sub{sub}_{cat.replace(' ', '_')}_{conc}_{mod}_{gen}.json"
    with open(os.path.join(RAW, name), "wb") as f:
        f.write(body)
    return {
        "subdivision": sub, "categoria": cat, "concurso": conc,
        "modalidad": mod, "genero": gen, "file": f"data/raw/{name}",
    }


def main():
    os.makedirs(RAW, exist_ok=True)
    datadir = os.path.join(HERE, "data")
    with urllib.request.urlopen(
            f"https://consugi.consugisoft.com/media/resultados/consugi/global/{COMP}/getCompetence.json",
            context=CTX, timeout=20) as r:
        with open(os.path.join(datadir, "getCompetence.json"), "wb") as f:
            f.write(r.read())
    jobs = [(sub, cat, conc, mod, gen)
            for sub, cats in SUBDIVISIONS.items()
            for cat, conc, mod, gen in itertools.product(cats, CONCURSOS, MODALIDADES, GENEROS)]
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(fetch_one, jobs))
    manifest = [r for r in results if r]
    with open(os.path.join(datadir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(f"{len(manifest)} result files fetched into data/raw/")


if __name__ == "__main__":
    main()
