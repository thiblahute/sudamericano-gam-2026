#!/usr/bin/env python3
"""Refresh data.json from the official CONSUGISOFT results.

The official site (https://consugi.consugisoft.com/Artistica/152) is a React
app that reads static JSON files, one per subdivision, category, concurso,
apparatus and gender. This script polls those files with conditional
requests, rebuilds data.json, and rewrites it only when the results changed,
or every HEARTBEAT seconds so the page can tell the updater is still alive.

Exit status: 0 data.json rewritten, 3 nothing new, 1 error.
"""
import email.utils
import hashlib
import json
import os
import sys
import ssl
import time
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# SGAM_COMP / SGAM_OUT let the same script build another competition
# (the 2025 archive site was built this way).
OUT = os.environ.get("SGAM_OUT") or ROOT
DATA = os.path.join(OUT, "data.json")
STATE = os.path.join(OUT, ".cache", "state.json")

COMP = int(os.environ.get("SGAM_COMP", "152"))
SITE = "https://consugi.consugisoft.com"
FILES = f"{SITE}/media/resultados/consugi"
CONCURSOS = ["I", "II", "III", "IV"]
# Gender code -> (path segment, apparatus in Olympic order)
GENEROS = {
    "M": ("MASCULINO", ["SUELO", "ARZONES", "ANILLAS", "SALTO", "PARALELAS", "BARRA"]),
    "F": ("FEMENINO", ["SALTO", "ASIMETRICAS", "VIGA", "SUELO"]),
}
CATEGORIAS = ["PREINFANTIL", "INFANTIL", "JUVENIL", "JUNIOR", "MAYOR",
              "PREINFANTIL GAM", "INFANTIL GAM", "JUVENIL GAM", "JUNIOR GAM", "MAYOR GAM",
              "PREINFANTIL GAF", "INFANTIL GAF", "JUVENIL GAF", "JUNIOR GAF", "MAYOR GAF"]
NIVEL = ["PREINFANTIL", "INFANTIL", "JUVENIL", "JUNIOR", "MAYOR"]  # JUNIOR is the official name of juvenil
SUBDIVISIONES = [1, 2, 3, 4, 5, 6]
DISCOVERY_EVERY = 600  # seconds between scans for new categories/subdivisions
HEARTBEAT = 600        # rewrite data.json at least this often

# The official server sends an incomplete certificate chain, so verification
# fails for every client; the data is public and read-only.
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
HEADERS = {"User-Agent": "Mozilla/5.0 (results mirror)"}


def log(msg):
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def url_for(sub, cat, gen, conc, ap):
    return (f"{FILES}/Artistica/{COMP}/resultados/{sub}/{quote(cat)}"
            f"/resultados/{conc}/{ap}/{GENEROS[gen][0]}.json")


def official_url(sub, cat, gen, conc, ap):
    return (f"{SITE}/Artistica/{COMP}?subdivision={sub}&categoria={quote(cat)}"
            f"&ver=resultados&concurso={conc}&modalidad={ap}&genero={GENEROS[gen][0]}")


def group_urls(sub, cat, gen):
    return [(conc, ap, url_for(sub, cat, gen, conc, ap))
            for conc in CONCURSOS for ap in GENEROS[gen][1]]


def fetch(url, cached=None):
    """Conditional GET. Returns (entry or None, reachable)."""
    req = urllib.request.Request(url, headers=HEADERS)
    if cached and cached.get("lm"):
        req.add_header("If-Modified-Since", cached["lm"])
    try:
        with urllib.request.urlopen(req, context=CTX, timeout=15) as r:
            return {"lm": r.headers.get("Last-Modified"),
                    "body": r.read().decode("utf-8")}, True
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return cached, True
        if e.code == 404:
            return None, True
        return cached, False
    except Exception:
        return cached, False


def num(x):
    if x is None or (isinstance(x, str) and x.strip() in ("", "None")):
        return None
    try:
        return round(float(x), 3)
    except (TypeError, ValueError):
        return None


def rank(x):
    return int(x) if isinstance(x, int) or (isinstance(x, str) and x.isdigit()) else None


# Some files give the country as a full name instead of its code.
IOC = {
    "ARGENTINA": "ARG", "BOLIVIA": "BOL", "BRASIL": "BRA", "BRAZIL": "BRA", "CHILE": "CHI",
    "COLOMBIA": "COL", "ECUADOR": "ECU", "PARAGUAY": "PAR", "PERU": "PER", "URUGUAY": "URU",
    "VENEZUELA": "VEN", "PANAMA": "PAN", "COSTA RICA": "CRC", "GUATEMALA": "GUA", "MEXICO": "MEX",
    "REPUBLICA DOMINICANA": "DOM", "PUERTO RICO": "PUR", "CUBA": "CUB", "GUYANA": "GUY",
    "SURINAM": "SUR", "SURINAME": "SUR", "EL SALVADOR": "ESA", "HONDURAS": "HON", "NICARAGUA": "NCA",
}


def plain(s):
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().upper().strip()


def pais(r, paises):
    full = r.get("equipo__nombre") or r.get("equipo") or ""
    code = r.get("equipo__siglas")
    name = full
    if " - " in full:
        code_part, name = full.split(" - ", 1)
        code = code or code_part
    code = (code or name[:3]).strip().upper()
    if len(code) > 3:
        code = IOC.get(plain(code)) or IOC.get(plain(name)) or code[:3]
    nice = name.strip()
    if nice and " - " not in nice and (code not in paises or (paises[code].isupper() and not nice.isupper())):
        paises[code] = nice
    return code


def cell(s):
    """All-around cells read 'D\\nNota\\nE\\nPen\\nBonus\\nRank'."""
    if not isinstance(s, str):
        return None
    d, nota, e, pen, bon, rk = (s.split("\n") + [""] * 6)[:6]
    if num(nota) is None:
        return None
    return {"nota": num(nota), "d": num(d), "e": num(e),
            "pen": num(pen) or None, "bon": num(bon) or None, "p": rank(rk.strip())}


def varios(v):
    """Two-vault rankings put both vaults in one field: "12.567\n11.967"."""
    if isinstance(v, str) and "\n" in v.strip():
        partes = [num(x) for x in v.split("\n") if x.strip()]
        return partes if partes and None not in partes else None
    return None


def apparatus_rows(rows, paises):
    out = []
    for r in rows:
        p = r.get("puestoSalto") if r.get("puestoSalto") is not None else r.get("puesto")
        fila = {
            "p": rank(p), "n": (r.get("participante") or "").strip(),
            "b": r.get("numero_gimnasta"), "pais": pais(r, paises),
            "nota": num(r.get("nota_final")), "d": num(r.get("dificultad")),
            "e": num(r.get("ejecución_final")), "pen": num(r.get("neutrales")) or None,
            "bon": num(r.get("bonus")) or None, "x": r.get("didnt") or None,
            "q": (r.get("q") or "").strip() or None,  # official: Q finalist, R1/R2 reserve
        }
        saltos = varios(r.get("nota_final"))
        if saltos:
            # vault final / its qualification: ranked on the average of the vaults
            fila["saltos"] = [{"nota": n, "d": d, "e": e} for n, d, e in
                              zip(saltos, varios(r.get("dificultad")) or [None] * len(saltos),
                                  varios(r.get("ejecución_final")) or [None] * len(saltos))]
            fila["nota"] = round(sum(saltos) / len(saltos) + 1e-9, 3)
            fila["d"] = fila["e"] = None
            # here "puesto" is the rank on the average ("puestoSalto" is the 1st vault's)
            if r.get("puesto") is not None:
                fila["p"] = rank(r.get("puesto"))
        out.append(fila)
    return out


def general_rows(rows, paises, aps):
    out = []
    for r in rows:
        ap = {a: c for a in aps if (c := cell(r.get(a)))}
        out.append({
            "p": rank(r.get("puestoAll")), "n": (r.get("participante") or "").strip(),
            "b": r.get("numero_gimnasta"), "pais": pais(r, paises),
            "total": num(r.get("total_general")), "ap": ap,
        })
    return out


def team_rows(rows, paises, aps):
    teams = {}
    for r in rows:
        code = pais(r, paises)
        t = teams.setdefault(code, {
            "p": rank(r.get("puestoTeam")), "pais": code,
            "total": num(r.get("total_equipo")),
            "ap": {a: num(v) for a, v in (r.get("notas_aparatos_equipo") or {}).items()
                   if a in aps and num(v)},
            "g": {},
        })
        name = (r.get("participante") or "").strip()
        g = t["g"].setdefault(name, {"n": name, "b": r.get("numero_gimnasta"), "ap": {}})
        if r.get("aparato") in aps:
            g["ap"][r["aparato"]] = {"nota": num(r.get("nota_final")),
                                     "cuenta": not r.get("tachar")}
    out = []
    for t in teams.values():
        t["g"] = sorted(t["g"].values(), key=lambda g: (g["b"] or 0, g["n"]))
        out.append(t)
    out.sort(key=lambda t: (t["p"] is None, t["p"] or 0, -(t["total"] or 0)))
    return out


def section(q, conc, paises, aps):
    mod = q.get("modalidad") or ""
    rows = q.get("list") or []
    base = {"concurso": conc, "modalidad": mod,
            "fase": (q.get("phase") or "").split("*")[0]}
    if mod.startswith("ALL AROUND"):
        return {**base, "evento": "general", "tipo": "general",
                "filas": general_rows(rows, paises, aps)}
    if mod.startswith("TEAM"):
        return {**base, "evento": "equipos", "tipo": "equipos",
                "filas": team_rows(rows, paises, aps)}
    ev = "SALTO" if "SALTO" in mod else mod
    if ev not in aps:
        return None
    return {**base, "evento": ev, "tipo": "aparato", "filas": apparatus_rows(rows, paises)}


def competition_rank(rows, value):
    """Official rule: equal totals share a place, the next one is skipped."""
    rows.sort(key=lambda r: (-(value(r) or 0), r.get("b") or 0, r.get("pais") or ""))
    for i, r in enumerate(rows):
        v = value(r)
        r["p"] = None if not v else (rows[i - 1]["p"] if i and value(rows[i - 1]) == v else i + 1)


def refresh_rankings(eventos, when, aps):
    """The official all-around and team files are separate copies that the
    server regenerates only now and then, so they can lag minutes behind the
    apparatus results. For every apparatus whose results file is newer than
    the copy, take the scores from it and recompute totals and places with
    the official rules (all-around = sum of apparatus scores; team = best K
    per apparatus, K read from the official copy). Recomputing everything
    reproduced the official rankings exactly for both genders on 2026-11-27."""
    ci = {}
    for ap in aps:
        secs = [s for s in eventos[ap] if s["concurso"] == "I" and s["modalidad"] in (ap, "PRIMER SALTO")]
        if secs:
            ci[ap] = (when[id(secs[0])], {r["b"]: r for r in secs[0]["filas"] if r["nota"] is not None})

    for sec in eventos["general"]:
        newer = sorted(ap for ap, (lm, _) in ci.items() if lm > when[id(sec)])
        if not newer:
            continue
        rows = {r["b"]: r for r in sec["filas"]}
        for ap in newer:
            for b, r in ci[ap][1].items():
                g = rows.setdefault(b, {"p": None, "n": r["n"], "b": b, "pais": r["pais"], "total": None, "ap": {}})
                g["ap"][ap] = {"nota": r["nota"], "d": r["d"], "e": r["e"], "pen": r["pen"],
                               "bon": r["bon"], "p": r["p"]}
        for g in rows.values():
            g["total"] = round(sum(c["nota"] for c in g["ap"].values() if c["nota"] is not None), 3)
        sec["filas"] = list(rows.values())
        competition_rank(sec["filas"], lambda r: r["total"])
        sec["adelantado"] = newer

    for sec in eventos["equipos"]:
        newer = sorted(ap for ap, (lm, _) in ci.items() if lm > when[id(sec)])
        if not newer:
            continue
        cuentan = [sum(1 for g in t["g"] if g["ap"].get(ap, {}).get("cuenta"))
                   for t in sec["filas"] for ap in aps]
        k = max(cuentan + [0]) or 4
        for t in sec["filas"]:
            for ap in newer:
                # on equal scores keep the official choice of which one counts
                prev = {g["b"]: g["ap"].get(ap, {}).get("cuenta", False) for g in t["g"]}
                for g in t["g"]:
                    r = ci[ap][1].get(g["b"])
                    if r:
                        g["ap"][ap] = {"nota": r["nota"], "cuenta": True}
                notas = sorted(((g["ap"][ap]["nota"], prev[g["b"]], g["b"]) for g in t["g"]
                                if ap in g["ap"] and g["ap"][ap]["nota"] is not None), reverse=True)
                top = {b for _, _, b in notas[:k]}
                for g in t["g"]:
                    if ap in g["ap"]:
                        g["ap"][ap]["cuenta"] = g["b"] in top
                if notas:
                    t["ap"][ap] = round(sum(v for v, _, _ in notas[:k]), 3)
            t["total"] = round(sum(t["ap"].values()), 3)
        competition_rank(sec["filas"], lambda t: t["total"])
        sec["adelantado"] = newer


def e_tipo(eventos, aps):
    """'deduccion' when Nota = D - E (the boys' program here), 'nota' when
    Nota = D + E (FIG style, the girls' program)."""
    menos = mas = 0
    for ap in aps:
        for sec in eventos[ap]:
            for r in sec["filas"]:
                if None in (r["d"], r["e"], r["nota"]):
                    continue
                pen = r["pen"] or 0
                if abs(r["d"] - r["e"] - pen - r["nota"]) < 0.0015:
                    menos += 1
                elif abs(r["d"] + r["e"] - pen - r["nota"]) < 0.0015:
                    mas += 1
    return "deduccion" if menos > mas else "nota"


def discover(state):
    cats = list(dict.fromkeys(CATEGORIAS + state.get("cats_vistas", [])))
    subs = sorted(set(SUBDIVISIONES) | set(state.get("subs_vistas", [])))
    probes = [(s, c, g) for s in subs for c in cats for g in GENEROS]
    with ThreadPoolExecutor(16) as ex:
        got = list(ex.map(lambda p: fetch(url_for(p[0], p[1], p[2], "I", "SUELO")), probes))
    if not any(ok for _, ok in got):
        return False
    cats_vistas, subs_vistas = set(state.get("cats_vistas", [])), set(state.get("subs_vistas", []))
    for entry, _ in got:
        if entry:
            try:
                f = json.loads(entry["body"]).get("filtros") or {}
            except ValueError:
                continue
            cats_vistas |= set(f.get("categorias") or [])
            subs_vistas |= {s for s in f.get("subdivisiones") or [] if isinstance(s, int)}
    state["cats_vistas"], state["subs_vistas"] = sorted(cats_vistas), sorted(subs_vistas)
    state["grupos"] = [[s, c, g] for (s, c, g), (entry, _) in zip(probes, got) if entry]
    state["descubierto"] = time.time()
    comp, _ = fetch(f"{FILES}/global/{COMP}/getCompetence.json")
    if comp:
        try:
            state["competencia"] = json.loads(comp["body"])["competence"]
        except (ValueError, KeyError):
            pass
    return True


def has_data(state, sub, cat, gen):
    # Real groups have apparatus results (concurso I); the server also keeps
    # stale all-around/team copies under other paths, which are ignored.
    for conc, _, u in group_urls(sub, cat, gen):
        if conc != "I":
            continue
        entry = state["files"].get(u)
        if entry and '"list": [{' in entry["body"].replace('"list":[{', '"list": [{'):
            return True
    return False


def nivel(cat):
    base = cat.replace("GAM", "").replace("GAF", "").strip()
    return NIVEL.index(base) if base in NIVEL else len(NIVEL)


def fila_id(r):
    return r.get("b") or r.get("n") or r.get("pais")


def merge_sections(sec, other):
    """Add the rows of another subdivision's copy of the same results.

    CONSUGISOFT copies a level's files into its other subdivisions: a copy
    with the same gymnasts adds nothing (the newest file is used). Rows of
    gymnasts the newest file lacks (a level really split in two) are added
    and the places computed again."""
    if not other or not other["filas"]:
        return sec
    ids = {fila_id(r) for r in sec["filas"]}
    extra = [r for r in other["filas"] if fila_id(r) not in ids]
    if extra:
        sec["filas"] = sec["filas"] + extra
        competition_rank(sec["filas"], (lambda r: r.get("nota")) if sec["tipo"] == "aparato"
                         else (lambda r: r.get("total")))
    return sec


def build(state):
    paises = {}
    categorias = []
    # One category per level and gender, whatever subdivisions hold its files.
    niveles = {}
    for sub, cat, gen in state["grupos"]:
        if has_data(state, sub, cat, gen):
            niveles.setdefault((cat, gen), []).append(sub)
    for (cat, gen), subs in niveles.items():
        aps = GENEROS[gen][1]
        cands = {}  # (concurso, modalidad) -> [(last-modified, query, file apparatus, sub)]
        for sub in subs:
            for conc, ap, u in group_urls(sub, cat, gen):
                entry = state["files"].get(u)
                if not entry:
                    continue
                try:
                    doc = json.loads(entry["body"])
                except ValueError:
                    continue
                try:
                    lm = email.utils.parsedate_to_datetime(entry.get("lm")).timestamp()
                except (TypeError, ValueError):
                    lm = 0
                for q in doc.get("query") or []:
                    if q.get("list"):
                        cands.setdefault((conc, q.get("modalidad")), []).append((lm, q, ap, sub))
        eventos = {e: [] for e in ["general", "equipos"] + aps}
        when = {}
        for (conc, _), lst in sorted(cands.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
            # The same ranking (all-around, team) is published in every
            # apparatus file, regenerated at different times: keep the newest
            # per subdivision, then the newest subdivision first.
            por_sub = {}
            for item in sorted(lst, key=lambda x: -x[0]):
                por_sub.setdefault(item[3], item)
            partes = sorted(por_sub.values(), key=lambda x: -x[0])
            lm, q, ap, sub = partes[0]
            sec = section(q, conc, paises, aps)
            if not sec or not sec["filas"]:
                continue
            for _, q2, _, _ in partes[1:]:
                sec = merge_sections(sec, section(q2, conc, paises, aps))
            sec["oficial"] = official_url(sub, cat, gen, conc, ap)
            when[id(sec)] = lm
            eventos[sec.pop("evento")].append(sec)
        if not any(eventos[ap] for ap in aps):
            continue
        refresh_rankings(eventos, when, aps)
        for secs in eventos.values():
            secs.sort(key=lambda x: -CONCURSOS.index(x["concurso"]))
        categorias.append({"id": cat, "subdivision": min(subs), "genero": gen, "aparatos": aps,
                           "e": e_tipo(eventos, aps), "eventos": eventos})
    categorias.sort(key=lambda c: (c["genero"] != "M", nivel(c["id"]), c["subdivision"]))
    comp = state.get("competencia") or {}
    return {
        "competencia": {
            "nombre": comp.get("nombre_de_la_competencia", "SUDAMERICANO INFANTO JUVENIL GAM GAF"),
            "lugar": (comp.get("lugar") or "Santa Cruz de la Sierra - Bolivia").split("*")[-1],
            "inicio": comp.get("inicio", "2026-11-26"),
            "fin": comp.get("fin", "2026-11-29"),
            "oficial": f"{SITE}/Artistica/{COMP}",
        },
        "categorias": categorias,
        "paises": paises,
    }


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json(path, obj, **kw):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, ensure_ascii=False, **kw)
    os.replace(tmp, path)


def main():
    state = load_json(STATE) or {}
    state.setdefault("files", {})
    fresh_scan = not state.get("grupos") or time.time() - state.get("descubierto", 0) > DISCOVERY_EVERY
    if fresh_scan:
        if not discover(state):
            log("official site unreachable")
            return 1
    # Between scans, poll every file of the groups that have results, and the
    # apparatus results (concurso I) of the others, so the first scores of a
    # category that starts later still show up within one cycle.
    urls = [u for g in state["grupos"] for conc, _, u in group_urls(*g)
            if fresh_scan or conc == "I" or has_data(state, *g)]
    with ThreadPoolExecutor(16) as ex:
        got = list(ex.map(lambda u: fetch(u, state["files"].get(u)), urls))
    if not any(ok for _, ok in got):
        log("official site unreachable")
        return 1
    for u, (entry, _) in zip(urls, got):
        if entry:  # a 404 or a failure keeps the last good copy
            state["files"][u] = entry
    write_json(STATE, state)

    payload = build(state)
    body = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    version = hashlib.sha1(body.encode()).hexdigest()[:12]
    old = load_json(DATA) or {}
    same = old.get("version") == version
    if same:
        try:
            age = time.time() - datetime.strptime(
                old["comprobado"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        except (KeyError, ValueError):
            age = HEARTBEAT
        if age < HEARTBEAT:
            return 3
    now = now_iso()
    write_json(DATA, {"version": version, "cambio": old["cambio"] if same else now,
                      "comprobado": now, **payload},
               sort_keys=True, separators=(",", ":"))
    log("heartbeat" if same else f"results changed ({version})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
