#!/usr/bin/env python3
"""Build site/data.js from data/raw/*.json.

Normalizes the CONSUGISOFT result files into one compact dataset the static
site loads. Run after fetch_data.py (or re-run it to refresh live results).

Handles the three row schemas found in competition 152:
  - all-around / general standings (puestoAll, total_general, apparatus cells)
  - vault results (puestoSalto, nota_final, dificultad, ejecucion_final)
  - team standings (puestoTeam, notas_aparatos_equipo)

Usage: python3 build_site.py
"""
import datetime
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "data", "raw")

CONCURSO_ORDEN = {"I": 1, "II": 2, "III": 3, "IV": 4}

PAISES = {
    "ARG": ("🇦🇷", "Argentina"), "BOL": ("🇧🇴", "Bolivia"), "BRA": ("🇧🇷", "Brasil"),
    "CHI": ("🇨🇱", "Chile"), "COL": ("🇨🇴", "Colombia"), "ECU": ("🇪🇨", "Ecuador"),
    "PAR": ("🇵🇾", "Paraguay"), "PER": ("🇵🇪", "Perú"), "URU": ("🇺🇾", "Uruguay"),
    "VEN": ("🇻🇪", "Venezuela"), "GUY": ("🇬🇾", "Guyana"), "SUR": ("🇸🇷", "Surinam"),
    "PAN": ("🇵🇦", "Panamá"), "CRC": ("🇨🇷", "Costa Rica"), "GUA": ("🇬🇹", "Guatemala"),
}


def siglas_de(equipo):
    if " - " in equipo:
        return equipo.split(" - ")[0]
    return equipo


def parse_apparatus_cell(cell):
    """Cells look like 'D\\nnota\\nextra\\n\\n\\nrank\\n' (extra = bonus M / ejecución F)."""
    if not isinstance(cell, str) or not cell.strip():
        return None
    vals = [l.strip() for l in cell.split("\n") if l.strip()]
    if len(vals) < 2:
        return None
    def num(s):
        try:
            return float(s)
        except ValueError:
            return None
    d, nota = num(vals[0]), num(vals[1])
    extra = num(vals[2]) if len(vals) >= 3 else None
    rank = vals[-1]
    if nota is None:
        return None
    return {"d": d, "nota": nota, "extra": extra, "puesto": int(rank) if rank.isdigit() else None}


def parse_general(q):
    filas, aparatos = [], set()
    for row in q["list"]:
        celdas = {k: parse_apparatus_cell(v) for k, v in row.items()
                  if k not in ("puestoAll", "participante", "equipo__bandera", "total_general",
                               "numero_gimnasta", "bonus", "puesto", "equipo") and isinstance(v, str)}
        celdas = {k: v for k, v in celdas.items() if v}
        aparatos.update(celdas)
        total = row.get("total_general")
        filas.append({
            "puesto": row.get("puestoAll"),
            "nombre": row.get("participante", ""),
            "bib": row.get("numero_gimnasta"),
            "equipo": row.get("equipo", ""),
            "siglas": siglas_de(row.get("equipo", "")),
            "total": float(total) if total not in (None, "") else None,
            "aparatos": celdas,
        })
    return filas, sorted(aparatos), False


def parse_vault(q):
    filas = []
    for row in q["list"]:
        nota = row.get("nota_final")
        filas.append({
            "puesto": row.get("puestoSalto"),
            "nombre": row.get("participante", ""),
            "bib": row.get("numero_gimnasta"),
            "equipo": row.get("equipo__nombre", ""),
            "siglas": row.get("equipo__siglas", siglas_de(row.get("equipo__nombre", ""))),
            "total": float(nota) if nota not in (None, "") else None,
            "aparatos": {
                "SALTO": {
                    "d": row.get("dificultad"),
                    "nota": float(nota) if nota not in (None, "") else None,
                    "extra": row.get("ejecución_final"),
                    "puesto": row.get("puestoSalto"),
                },
            },
        })
    return filas, ["SALTO"], False


def parse_team(q):
    equipos = {}
    for row in q["list"]:
        eq = row.get("equipo__nombre") or row.get("equipo", "")
        t = equipos.setdefault(eq, {"puesto": row.get("puestoTeam"), "gimnastas": [], "aparatos": {}})
        for ap, v in (row.get("notas_aparatos_equipo") or {}).items():
            if v:
                t["aparatos"][ap] = float(v)
        if row.get("participante"):
            t["gimnastas"].append({
                "nombre": row["participante"],
                "bib": row.get("numero_gimnasta"),
                "nota": row.get("nota_final"),
            })
    aparatos = sorted({ap for t in equipos.values() for ap in t["aparatos"]})
    filas = []
    for eq, t in equipos.items():
        filas.append({
            "puesto": t["puesto"],
            "nombre": eq.split(" - ")[-1] if " - " in eq else eq,
            "bib": None,
            "equipo": eq,
            "siglas": siglas_de(eq),
            "total": round(sum(t["aparatos"].values()), 3),
            "aparatos": {ap: {"d": None, "nota": v, "extra": None, "puesto": None}
                         for ap, v in t["aparatos"].items()},
            "gimnastas": sorted(t["gimnastas"], key=lambda g: -(g["nota"] or 0)),
        })
    filas.sort(key=lambda f: (f["puesto"] is None, f["puesto"] or 0))
    return filas, aparatos, True


def parse_apparatus(q):
    """Per-apparatus qualification results (puesto, nota_final, dificultad...)."""
    aparato = str(q.get("modalidad") or "SALTO").upper()
    filas = []
    for row in q["list"]:
        nota = float(row.get("nota_final")) if row.get("nota_final") not in (None, "") else None
        filas.append({
            "puesto": row.get("puesto"),
            "nombre": row.get("participante", ""),
            "bib": row.get("numero_gimnasta"),
            "equipo": row.get("equipo__nombre") or row.get("equipo", ""),
            "siglas": row.get("equipo__siglas") or siglas_de(row.get("equipo__nombre") or row.get("equipo", "")),
            "total": nota,
            "aparatos": {
                aparato: {
                    "d": float(row["dificultad"]) if row.get("dificultad") not in (None, "") else None,
                    "nota": nota,
                    "extra": float(row["ejecución_final"]) if row.get("ejecución_final") not in (None, "") else None,
                    "puesto": row.get("puesto"),
                },
            },
        })
    return filas, [aparato], False


def parse_query(q):
    rows = q["list"]
    if rows and "puestoTeam" in rows[0]:
        filas, aparatos, team = parse_team(q)
    elif rows and "puestoSalto" in rows[0]:
        filas, aparatos, team = parse_vault(q)
    elif rows and "puestoAll" in rows[0]:
        filas, aparatos, team = parse_general(q)
    elif rows and "nota_final" in rows[0]:
        filas, aparatos, team = parse_apparatus(q)
    else:
        return None
    genero_txt = (q.get("genero") or "").split("*")
    return {
        "modalidad": q.get("modalidad", ""),
        "genero": genero_txt[0] if genero_txt else "",
        "titulo": genero_txt[-1] if genero_txt else "",
        "fase": (q.get("phase") or "").split("*")[0],
        "filas": filas,
        "aparatos": aparatos,
        "team": team,
    }


def main():
    manifest = json.load(open(os.path.join(HERE, "data", "manifest.json")))
    sets = []
    for entry in manifest:
        if entry["genero"] != "MASCULINO" or entry["subdivision"] != 2:
            continue  # this site covers men only
        path = os.path.join(HERE, entry["file"])
        if not os.path.exists(path):
            continue
        try:
            doc = json.load(open(path))
        except Exception as e:
            print(f"  ! skip {entry['file']}: {e}")
            continue
        for q in doc.get("query", []):
            try:
                s = parse_query(q)
            except Exception as e:
                print(f"  ! skip {entry['file']} ({q.get('modalidad')}): {e}")
                continue
            if not s or not s["filas"]:
                continue
            s["subdivision"] = entry["subdivision"]
            s["categoria"] = entry["categoria"]
            s["concurso"] = entry["concurso"]
            sets.append(s)

    # collapse snapshots: keep the most complete set per
    # (subdivision, categoria, concurso, modalidad)
    mejor = {}
    for s in sets:
        key = (s["subdivision"], s["categoria"], s["concurso"], s["modalidad"])
        if key not in mejor or len(s["filas"]) > len(mejor[key]["filas"]):
            mejor[key] = s
    uniq = list(mejor.values())
    uniq.sort(key=lambda s: (s["subdivision"] or 0, s["categoria"] or "", s["concurso"], s["modalidad"]))

    # medallero by country (top-3 of every published FINAL ranking)
    medallero = {}
    for s in uniq:
        if s["fase"] != "Final":
            continue
        for f in s["filas"]:
            if f["puesto"] in (1, 2, 3) and f["siglas"]:
                m = medallero.setdefault(f["siglas"], {"pais": f["equipo"], "siglas": f["siglas"], "oro": 0, "plata": 0, "bronce": 0})
                m["oro" if f["puesto"] == 1 else "plata" if f["puesto"] == 2 else "bronce"] += 1

    competencia = json.load(open(os.path.join(HERE, "data", "getCompetence.json")))["competence"]
    data = {
        "competencia": {
            "nombre": competencia["nombre_de_la_competencia"],
            "lugar": competencia["lugar"].split("*")[-1] if "*" in competencia["lugar"] else competencia["lugar"],
            "inicio": competencia["inicio"],
            "fin": competencia["fin"],
            "modalidad": competencia["modalidad"],
        },
        "sets": uniq,
        "medallero": sorted(medallero.values(), key=lambda m: (-m["oro"], -m["plata"], -m["bronce"])),
        "paises": PAISES,
        "actualizado": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    out = os.path.join(HERE, "site")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "data.js"), "w") as f:
        f.write("window.SITE_DATA = ")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    print(f"{len(uniq)} result sets, {len(medallero)} countries -> site/data.js")


if __name__ == "__main__":
    main()
