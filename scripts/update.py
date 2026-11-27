#!/usr/bin/env python3
"""Refresh data.json from the official CONSUGISOFT results (men only).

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
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data.json")
STATE = os.path.join(ROOT, ".cache", "state.json")

COMP = 152
SITE = "https://consugi.consugisoft.com"
FILES = f"{SITE}/media/resultados/consugi"
CONCURSOS = ["I", "II", "III", "IV"]
APARATOS = ["SUELO", "ARZONES", "ANILLAS", "SALTO", "PARALELAS", "BARRA"]
CATEGORIAS = ["PREINFANTIL GAM", "INFANTIL GAM", "JUVENIL GAM", "MAYOR GAM",
              "PREINFANTIL", "INFANTIL", "JUVENIL"]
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


def url_for(sub, cat, conc, ap):
    return (f"{FILES}/Artistica/{COMP}/resultados/{sub}/{quote(cat)}"
            f"/resultados/{conc}/{ap}/MASCULINO.json")


def official_url(sub, cat, conc, ap):
    return (f"{SITE}/Artistica/{COMP}?subdivision={sub}&categoria={quote(cat)}"
            f"&ver=resultados&concurso={conc}&modalidad={ap}&genero=MASCULINO")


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


def pais(r, paises):
    full = r.get("equipo__nombre") or r.get("equipo") or ""
    code = r.get("equipo__siglas")
    name = full
    if " - " in full:
        code_part, name = full.split(" - ", 1)
        code = code or code_part
    code = (code or name[:3]).strip().upper()
    if name and " - " not in name:
        paises.setdefault(code, name.strip())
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


def apparatus_rows(rows, paises):
    out = []
    for r in rows:
        p = r.get("puestoSalto") if r.get("puestoSalto") is not None else r.get("puesto")
        out.append({
            "p": rank(p), "n": (r.get("participante") or "").strip(),
            "b": r.get("numero_gimnasta"), "pais": pais(r, paises),
            "nota": num(r.get("nota_final")), "d": num(r.get("dificultad")),
            "e": num(r.get("ejecución_final")), "pen": num(r.get("neutrales")) or None,
            "bon": num(r.get("bonus")) or None, "x": r.get("didnt") or None,
        })
    return out


def general_rows(rows, paises):
    out = []
    for r in rows:
        ap = {a: c for a in APARATOS if (c := cell(r.get(a)))}
        out.append({
            "p": rank(r.get("puestoAll")), "n": (r.get("participante") or "").strip(),
            "b": r.get("numero_gimnasta"), "pais": pais(r, paises),
            "total": num(r.get("total_general")), "ap": ap,
        })
    return out


def team_rows(rows, paises):
    teams = {}
    for r in rows:
        code = pais(r, paises)
        t = teams.setdefault(code, {
            "p": rank(r.get("puestoTeam")), "pais": code,
            "total": num(r.get("total_equipo")),
            "ap": {a: num(v) for a, v in (r.get("notas_aparatos_equipo") or {}).items()
                   if a in APARATOS and num(v)},
            "g": {},
        })
        name = (r.get("participante") or "").strip()
        g = t["g"].setdefault(name, {"n": name, "b": r.get("numero_gimnasta"), "ap": {}})
        if r.get("aparato") in APARATOS:
            g["ap"][r["aparato"]] = {"nota": num(r.get("nota_final")),
                                     "cuenta": not r.get("tachar")}
    out = []
    for t in teams.values():
        t["g"] = sorted(t["g"].values(), key=lambda g: (g["b"] or 0, g["n"]))
        out.append(t)
    out.sort(key=lambda t: (t["p"] is None, t["p"] or 0, -(t["total"] or 0)))
    return out


def section(q, conc, paises):
    mod = q.get("modalidad") or ""
    rows = q.get("list") or []
    base = {"concurso": conc, "modalidad": mod,
            "fase": (q.get("phase") or "").split("*")[0]}
    if mod.startswith("ALL AROUND"):
        return {**base, "evento": "general", "tipo": "general",
                "filas": general_rows(rows, paises)}
    if mod.startswith("TEAM"):
        return {**base, "evento": "equipos", "tipo": "equipos",
                "filas": team_rows(rows, paises)}
    ev = "SALTO" if "SALTO" in mod else mod
    if ev not in APARATOS:
        return None
    return {**base, "evento": ev, "tipo": "aparato", "filas": apparatus_rows(rows, paises)}


def discover(state):
    cats = list(dict.fromkeys(CATEGORIAS + state.get("cats_vistas", [])))
    subs = sorted(set(SUBDIVISIONES) | set(state.get("subs_vistas", [])))
    probes = [(s, c) for s in subs for c in cats]
    with ThreadPoolExecutor(16) as ex:
        got = list(ex.map(lambda p: fetch(url_for(p[0], p[1], "I", "SUELO")), probes))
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
    state["pares"] = [[s, c] for (s, c), (entry, _) in zip(probes, got) if entry]
    state["descubierto"] = time.time()
    comp, _ = fetch(f"{FILES}/global/{COMP}/getCompetence.json")
    if comp:
        try:
            state["competencia"] = json.loads(comp["body"])["competence"]
        except (ValueError, KeyError):
            pass
    return True


def competition_rank(rows, value):
    """Official rule: equal totals share a place, the next one is skipped."""
    rows.sort(key=lambda r: (-(value(r) or 0), r.get("b") or 0, r.get("pais") or ""))
    for i, r in enumerate(rows):
        v = value(r)
        r["p"] = None if not v else (rows[i - 1]["p"] if i and value(rows[i - 1]) == v else i + 1)


def refresh_rankings(eventos, when):
    """The official all-around and team files are separate copies that the
    server regenerates only now and then, so they can lag minutes behind the
    apparatus results. For every apparatus whose results file is newer than
    the copy, take the scores from it and recompute totals and places with
    the official rules (all-around = sum of apparatus scores; team = best 4
    per apparatus). Verified against the official copies on 2026-11-27."""
    ci = {}
    for ap in APARATOS:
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
                   for t in sec["filas"] for ap in APARATOS]
        k = max(cuentan + [0]) or 4
        for t in sec["filas"]:
            for ap in newer:
                for g in t["g"]:
                    r = ci[ap][1].get(g["b"])
                    if r:
                        g["ap"][ap] = {"nota": r["nota"], "cuenta": True}
                notas = sorted(((g["ap"][ap]["nota"], g["b"]) for g in t["g"] if ap in g["ap"]), reverse=True)
                top = {b for _, b in notas[:k]}
                for g in t["g"]:
                    if ap in g["ap"]:
                        g["ap"][ap]["cuenta"] = g["b"] in top
                if notas:
                    t["ap"][ap] = round(sum(v for v, _ in notas[:k]), 3)
            t["total"] = round(sum(t["ap"].values()), 3)
        competition_rank(sec["filas"], lambda t: t["total"])
        sec["adelantado"] = newer


def has_data(state, sub, cat):
    for conc in CONCURSOS:
        for ap in APARATOS:
            entry = state["files"].get(url_for(sub, cat, conc, ap))
            if entry and '"list": [{' in entry["body"].replace('"list":[{', '"list": [{'):
                return True
    return False


def build(state):
    paises = {}
    best = {}  # (sub, cat, conc, modalidad) -> (last-modified, query, file apparatus)
    for sub, cat in state["pares"]:
        for conc in CONCURSOS:
            for ap in APARATOS:
                entry = state["files"].get(url_for(sub, cat, conc, ap))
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
                # The same ranking (all-around, team) is published in every
                # apparatus file, regenerated at different times: keep the newest.
                for q in doc.get("query") or []:
                    if q.get("list"):
                        key = (sub, cat, conc, q.get("modalidad"))
                        if key not in best or lm > best[key][0]:
                            best[key] = (lm, q, ap)
    categorias = []
    for sub, cat in state["pares"]:
        eventos = {e: [] for e in ["general", "equipos"] + APARATOS}
        when = {}
        for (s, c, conc, _), (lm, q, ap) in sorted(best.items(), key=lambda kv: kv[0][2:]):
            if (s, c) != (sub, cat):
                continue
            sec = section(q, conc, paises)
            if sec and sec["filas"]:
                sec["oficial"] = official_url(sub, cat, conc, ap)
                when[id(sec)] = lm
                eventos[sec.pop("evento")].append(sec)
        refresh_rankings(eventos, when)
        if any(eventos.values()):
            for secs in eventos.values():
                secs.sort(key=lambda x: -CONCURSOS.index(x["concurso"]))
            categorias.append({"id": cat, "subdivision": sub, "eventos": eventos})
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
    fresh_scan = not state.get("pares") or time.time() - state.get("descubierto", 0) > DISCOVERY_EVERY
    if fresh_scan:
        if not discover(state):
            log("official site unreachable")
            return 1
    # Between scans, only poll the categories that actually have men's results.
    pares = state["pares"] if fresh_scan else [p for p in state["pares"] if has_data(state, *p)]
    urls = [url_for(s, c, conc, ap) for s, c in (pares or state["pares"])
            for conc in CONCURSOS for ap in APARATOS]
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
