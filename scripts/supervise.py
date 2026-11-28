#!/usr/bin/env python3
"""Watch the whole live chain during a stream and report what happens.

    nohup scripts/supervise.py --cat INFANTIL >> supervisor.log 2>&1 &

Every POLL seconds it checks, independently of the updater:
  - the updater process is alive (restarts it if not) and its log is moving;
  - every score in the official files is on the live site within LAG seconds;
  - the live data.json matches what the updater last built;
  - the YouTube broadcast state (live / waiting / ended).
It also replays the overlay's rules on the live data, so it reports each new
score of the country and each table the overlay should be showing.

One line per event, starting with a tag: CHI (new or changed score), TABLE
(the overlay should show a table now), STREAM, ALERT (needs a look), FIXED
(repaired by itself), OK (alert cleared), INFO.
"""
import argparse
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

HOME = os.path.expanduser("~")
UPDATER = os.path.join(HOME, "devel/misc/sudamericano-gam-2026-updater")
PIDFILE = "/tmp/sudamericano-gam-2026-updater.pid"
UPDLOG = os.path.join(HOME, ".claude/projects/-Volumes-data-cloud-thibaultsaunier-com-Documents-tasks/logs/sudamericano-updater.log")
LIVE = "https://thiblahute.github.io/sudamericano-gam-2026/"
OFFICIAL = ("https://consugi.consugisoft.com/media/resultados/consugi/Artistica/152/resultados/"
            "{sub}/{cat}/resultados/I/{ap}/MASCULINO.json")
STREAM = "https://www.youtube.com/watch?v=UsHUbLgA-9g"
APS = ["SUELO", "ARZONES", "ANILLAS", "SALTO", "PARALELAS", "BARRA"]
POLL = 15
LAG = 120          # seconds an official score may take to reach the live site
STREAM_EVERY = 60
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def emit(tag, msg):
    print(f"{datetime.now().strftime('%H:%M:%S')} {tag} {msg}", flush=True)


def get(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "results-supervisor", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, b"", e.headers
    except Exception:
        return None, b"", {}


def num(x):
    try:
        return round(float(str(x).replace(",", ".")), 3)
    except (TypeError, ValueError):
        return None


class Supervisor:
    def __init__(self, a):
        self.a = a
        self.nivel = re.compile(r"(^|[^A-Z])" + a.cat.upper() + r"($|[^A-Z])")
        self.cache = {}            # url -> (last-modified, rows)
        self.missing_since = {}    # (ap, name, nota) -> first time seen missing on the live site
        self.alerted = set()
        self.firmas = None         # (ap, gymnast) -> signature, country's scores
        self.listos = None
        self.terminado = None
        self.nivel_firma = None    # all scores of the level, to see when it goes quiet
        self.nivel_cambio = time.time()
        self.pais_hecho = None     # level signature when the country finished
        self.final_hecho = False
        self.last_chi = {}         # ap -> time of the last country score on it
        self.version_diff_since = None
        self.stream = None
        self.stream_at = 0
        self.restarts = []
        self.updlog_pos = os.path.getsize(UPDLOG) if os.path.exists(UPDLOG) else 0
        self.overlay_v = None
        self.fallos = 0
        self.historia = []         # (version, change time) of the updater's data

    def alert(self, key, msg):
        if key not in self.alerted:
            self.alerted.add(key)
            emit("ALERT", msg)

    def clear(self, key, msg):
        if key in self.alerted:
            self.alerted.discard(key)
            emit("OK", msg)

    # --- updater -------------------------------------------------------
    def updater(self):
        alive = False
        try:
            pid = int(open(PIDFILE).read().strip())
            os.kill(pid, 0)
            alive = True
        except (OSError, ValueError):
            pass
        if not alive:
            self.restarts = [t for t in self.restarts if time.time() - t < 600]
            if len(self.restarts) >= 2:
                self.alert("updater-dead", "updater keeps dying, not restarting it again; look at the log")
                return
            self.restarts.append(time.time())
            with open(UPDLOG, "a") as out:
                subprocess.Popen(["nohup", "scripts/run_updater.sh"], cwd=UPDATER, stdout=out,
                                 stderr=subprocess.STDOUT, start_new_session=True)
            emit("FIXED", "updater was not running, restarted it")
            return
        self.clear("updater-dead", "updater running again")
        age = time.time() - os.path.getmtime(UPDLOG)
        if age > 720:
            self.alert("updater-silent", f"updater log silent for {int(age / 60)} min")
        else:
            self.clear("updater-silent", "updater log moving again")
        # new log lines that mean trouble
        try:
            with open(UPDLOG) as f:
                f.seek(self.updlog_pos)
                lines = f.read().splitlines()
                self.updlog_pos = f.tell()
        except OSError:
            lines = []
        for line in lines:
            if re.search(r"failed|unreachable|rejected|Traceback|Error|behind", line):
                emit("INFO", "updater: " + line.strip())
            if "update.py failed" in line:
                self.fallos += 1
                if self.fallos >= 3:
                    self.alert("updater-failing", f"updater failed {self.fallos} times in a row: {line.strip()}")
            elif re.search(r"pushed|results changed|heartbeat", line):
                self.fallos = 0
                self.clear("updater-failing", "updater working again")

    # --- official files vs live site ----------------------------------
    def official(self):
        rows = {}
        for sub in self.a.subs:
            for ap in APS:
                url = OFFICIAL.format(sub=sub, cat=urllib.request.quote(self.a.cat), ap=ap)
                lm, cached = self.cache.get(url, (None, []))
                st, body, h = get(url, {"If-Modified-Since": lm} if lm else None)
                if st == 200:
                    try:
                        q = json.loads(body)["query"][0]
                        cached = [(ap, (r.get("participante") or "").strip(), num(r.get("nota_final")))
                                  for r in q.get("list") or []]
                        self.cache[url] = (h.get("Last-Modified"), cached)
                    except (ValueError, KeyError, IndexError, TypeError):
                        self.alert("official-format", f"official file not understood: {url}")
                elif st not in (304, 404):
                    continue  # unreachable this time: keep what we had
                for ap_, n, nota in cached:
                    if nota is not None:
                        rows[(ap_, n, nota)] = True
        return rows

    def live(self):
        st, body, _ = get(f"{LIVE}data.json?t={int(time.time())}", {"Cache-Control": "no-cache"})
        if st != 200:
            self.alert("live-down", f"live data.json returned {st}")
            return None
        self.clear("live-down", "live site answering again")
        try:
            return json.loads(body)
        except ValueError:
            self.alert("live-bad", "live data.json is not valid JSON")
            return None

    def compare(self, oficial, d):
        cats = [c for c in d["categorias"] if c["genero"] == "M" and self.nivel.search(c["id"].upper())]
        en_vivo = set()
        for c in cats:
            for ap in APS:
                for s in c["eventos"].get(ap, [])[:1]:
                    for r in s["filas"]:
                        if r.get("nota") is not None:
                            en_vivo.add((ap, r["n"], round(r["nota"], 3)))
        now = time.time()
        faltan = [k for k in oficial if k not in en_vivo]
        for k in list(self.missing_since):
            if k not in faltan:
                del self.missing_since[k]
        for k in faltan:
            self.missing_since.setdefault(k, now)
        viejos = [k for k, t in self.missing_since.items() if now - t > LAG]
        if viejos:
            self.alert("lag", f"{len(viejos)} official scores not on the live site after {LAG}s, e.g. {viejos[:3]}")
        else:
            self.clear("lag", "live site caught up with the official scores")
        return cats

    def versions(self, d):
        """How long ago the oldest change that is not on the live site yet was
        made by the updater (busy moments keep the live one deploy behind,
        quiet ones make timestamps far apart: neither is a delay)."""
        try:
            mine = json.load(open(os.path.join(UPDATER, "data.json")))
        except (OSError, ValueError):
            return
        t = lambda x: datetime.strptime(x, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp() if x else 0
        if not self.historia or self.historia[-1][0] != mine.get("version"):
            self.historia.append((mine.get("version"), t(mine.get("cambio"))))
            self.historia = self.historia[-200:]
        vistos = [v for v, _ in self.historia]
        if d.get("version") == vistos[-1]:
            atraso = 0
        elif d.get("version") in vistos:
            atraso = time.time() - self.historia[vistos.index(d.get("version")) + 1][1]
        else:
            atraso = time.time() - self.historia[0][1]
        if atraso > 150:
            self.alert("version", f"live site missing changes made {int(atraso)}s ago")
        else:
            self.clear("version", "live site up to date again")

    # --- the overlay's rules, replayed ---------------------------------
    def overlay_rules(self, cats):
        firmas, con_nota, hechos, gimnastas = {}, {ap: set() for ap in APS}, {ap: set() for ap in APS}, set()
        for c in cats:
            for ap in c["aparatos"]:
                for s in c["eventos"].get(ap, [])[:1]:
                    for r in s["filas"]:
                        gid = r.get("b") or r["n"]
                        if r.get("nota") is not None or r.get("x"):
                            hechos[ap].add(gid)
                            gimnastas.add(gid)
                        if r.get("pais") == self.a.pais and r.get("nota") is not None:
                            con_nota[ap].add(gid)
                            pend = r.get("e") == 0 and (r.get("d") or 0) > 0
                            firmas[(ap, gid)] = (r["n"], r["nota"], r.get("d"), r.get("e"), r.get("p"), pend)
        listos = {ap for ap in APS if len(con_nota[ap]) >= self.a.chi}
        notas = [r["nota"] for c in cats for ap in c["aparatos"] for s in c["eventos"].get(ap, [])[:1]
                 for r in s["filas"] if r.get("nota") is not None]
        firma = f"{len(notas)}|{sum(notas):.3f}"
        if firma != self.nivel_firma:
            self.nivel_firma, self.nivel_cambio = firma, time.time()
        terminado = bool(gimnastas) and all(len(hechos[ap]) >= len(gimnastas) for ap in APS)
        if self.firmas is None:
            emit("INFO", f"baseline: {len(firmas)} {self.a.pais} scores, complete apparatus {sorted(listos) or 'none'}")
        else:
            for k, f in firmas.items():
                old = self.firmas.get(k)
                if old and old[:4] == f[:4]:
                    continue
                ap = k[0]
                self.last_chi[ap] = time.time()
                n, nota, dd, e, p, pend = f
                emit("CHI", f"{n} {ap} {nota:.3f} (D {dd} E {'pend.' if pend else e}, rank {p}) "
                     f"{'corrected' if old else 'new'}, {len(con_nota[ap])}/{self.a.chi} on {ap}")
            nuevos = listos - self.listos
            if len(nuevos) == 1:
                ap = next(iter(nuevos))
                emit("TABLE", f"{ap} table due now (after the banner)")
                if listos >= set(APS):
                    emit("TABLE", f"{self.a.pais} done: after the {ap} table, recap of the other apparatus, then General, then Equipos")
                    self.pais_hecho = firma
            elif len(nuevos) > 1:
                emit("INFO", f"several apparatus completed at once {sorted(nuevos)}: overlay shows no table (bulk)")
            quieto = (self.pais_hecho and self.pais_hecho != firma and time.time() - self.nivel_cambio >= 300)
            if not self.final_hecho and ((terminado and not self.terminado) or quieto):
                self.final_hecho = True
                why = "every gymnast done" if terminado else "no new score for 5 min after the country finished"
                emit("TABLE", f"{why}: final General then Equipos due")
            # the country moved to another apparatus without completing this one
            for ap in APS:
                if ap in listos or not con_nota[ap]:
                    continue
                otros = [o for o in APS if o != ap and self.last_chi.get(o, 0) > self.last_chi.get(ap, 0) + 60]
                if otros and time.time() - self.last_chi.get(ap, 0) > 180:
                    self.alert(f"short-{ap}", f"{self.a.pais} has only {len(con_nota[ap])} scores on {ap} and moved "
                               f"on to {otros[0]}: no automatic {ap} table")
        self.firmas, self.listos, self.terminado = firmas, listos, terminado

    # --- stream ----------------------------------------------------------
    def ultimo_segmento(self, fmt):
        """Time of the newest segment in one quality of the broadcast, or the
        yt-dlp output when there is no playlist."""
        try:
            p = subprocess.run(["yt-dlp", "--no-warnings", "--socket-timeout", "20", "-f", fmt, "-g", STREAM],
                               capture_output=True, text=True, timeout=60)
            out = (p.stdout + p.stderr).strip()
        except (subprocess.TimeoutExpired, OSError) as e:
            return None, str(e)
        url = next((l for l in out.splitlines() if l.startswith("http")), None)
        if not url:
            return None, out
        st, body, _ = get(url)
        # The time is stamped only every few segments: newest = last stamp plus
        # the durations of the segments that follow it.
        fin = None
        for line in (body.decode(errors="replace").splitlines() if st == 200 else []):
            if line.startswith("#EXT-X-PROGRAM-DATE-TIME:"):
                fin = datetime.fromisoformat(line.split(":", 1)[1].strip().replace("Z", "+00:00")).timestamp()
            elif line.startswith("#EXTINF:") and fin is not None:
                fin += float(line[8:].split(",")[0] or 0)
        if fin is None:
            return None, "playlist unreadable"
        return fin, out

    def stream_state(self):
        """live / waiting / ended, and whether video is still arriving. YouTube
        sometimes stops updating 720p/480p while 360p goes on: the stream is
        frozen only when the low quality stops too."""
        if time.time() - self.stream_at < STREAM_EVERY:
            return
        self.stream_at = time.time()
        bajo, out = self.ultimo_segmento("230/229/269")
        hora = lambda t: datetime.fromtimestamp(t).strftime("%H:%M:%S")
        if bajo:
            if time.time() - bajo < 45:
                alto, _ = self.ultimo_segmento("232/231")
                st = "live, video arriving"
                if alto and bajo - alto > 60:
                    st += f" (720p stuck since {hora(alto)}, lower qualities fine)"
            else:
                st = f"live but NO new video since {hora(bajo)}"
        elif "will begin" in out or "is_upcoming" in out:
            st = "waiting (not live)"
        elif "post_live" in out or "was_live" in out or "has ended" in out:
            st = "ended"
        else:
            st = "unknown"
        if st != self.stream and not (st.startswith("unknown") and self.stream):
            emit("STREAM", st)
            self.stream = st

    def overlay_version(self):
        st, body, _ = get(f"{LIVE}overlay-version.txt?t={int(time.time())}")
        if st == 200:
            v = body.decode().strip()
            if self.overlay_v and v != self.overlay_v:
                emit("INFO", f"overlay version {v} live (PRISM reloads it within a minute)")
            self.overlay_v = v

    def cycle(self):
        self.updater()
        oficial = self.official()
        d = self.live()
        if d:
            cats = self.compare(oficial, d)
            self.versions(d)
            self.overlay_rules(cats)
        self.stream_state()
        self.overlay_version()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cat", default="INFANTIL", help="official category name of the men's level")
    ap.add_argument("--subs", default="1,2", help="subdivisions to watch")
    ap.add_argument("--pais", default="CHI")
    ap.add_argument("--chi", type=int, default=5, help="country scores that complete an apparatus")
    ap.add_argument("--until", default="2026-11-29T01:00:00Z", help="stop time, UTC")
    a = ap.parse_args()
    a.subs = [int(s) for s in a.subs.split(",")]
    stop = datetime.strptime(a.until, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    s = Supervisor(a)
    emit("INFO", f"supervisor started (pid {os.getpid()}), {a.cat} subs {a.subs}, until {a.until}")
    while time.time() < stop:
        t = time.time()
        try:
            s.cycle()
        except Exception as e:  # keep watching whatever happens
            s.alert(f"crash-{type(e).__name__}", f"supervisor error: {e!r}")
        time.sleep(max(1, POLL - (time.time() - t)))
    emit("INFO", "supervisor stopped (end time)")


if __name__ == "__main__":
    sys.exit(main())
