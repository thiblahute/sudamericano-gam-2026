/* Resultados, Sudamericano Infanto Juvenil 2026 (gimnasia artística).
   Renders data.json (rebuilt from the official site by scripts/update.py)
   and re-reads it every POLL_MS without reloading the page. */
(() => {
  "use strict";

  const POLL_MS = 10000;
  const STALE_MS = 12 * 60 * 1000; // updater heartbeat is every 10 min

  const NOMBRE = {
    general: "General", equipos: "Equipos", SUELO: "Suelo", ARZONES: "Arzones",
    ANILLAS: "Anillas", SALTO: "Salto", PARALELAS: "Paralelas", BARRA: "Barra",
    ASIMETRICAS: "Asimétricas", VIGA: "Viga",
  };
  const GENERO = { M: "Masculino", F: "Femenino" };
  const ISO2 = {
    ARG: "AR", BOL: "BO", BRA: "BR", CHI: "CL", COL: "CO", ECU: "EC", PAR: "PY",
    PER: "PE", URU: "UY", VEN: "VE", PAN: "PA", CRC: "CR", GUA: "GT", MEX: "MX",
    DOM: "DO", PUR: "PR", CUB: "CU", GUY: "GY", SUR: "SR", ESA: "SV", HON: "HN",
  };
  const RECUERDO = "sudamericano-2026-seleccion";

  const $ = (s) => document.querySelector(s);
  const el = {
    chips: $("#chips"), nav: $("#eventos"), contenido: $("#contenido"),
    buscar: $("#buscar"), generos: $("#generos"), niveles: $("#niveles"),
    estado: $("#estado"), estadoTxt: $("#estado-txt"), lugar: $("#lugar"),
    titulo: $("#titulo"), sub: $("#sub"), oficial: $("#oficial"), leyendaE: $("#leyenda-e"),
    pie: $("#pie-texto"),
  };

  const st = {
    data: null,
    quien: "",            // selected category, e.g. "m-preinfantil" or "f-preinfantil"
    ev: "general",
    q: "",
    orden: {},            // section key -> { col, dir }
    abiertos: new Set(),  // opened team rows
    vista: "",            // what the last render showed (for highlights)
    firmas: new Map(),    // row key -> values, from the last render
    nuevos: new Set(),    // events with changes the user has not opened yet
    error: false,
  };

  /* ---------- helpers ---------- */

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const f3 = (n) => (n == null ? "" : n.toFixed(3));
  const norm = (s) => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const hora = (t) => new Date(t).toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit" });
  const medalla = (p) => (p === 1 ? "oro" : p === 2 ? "plata" : p === 3 ? "bronce" : "");

  function bandera(code) {
    const iso = ISO2[code];
    return iso ? String.fromCodePoint(...[...iso].map((c) => 0x1f1a5 + c.charCodeAt(0))) : "";
  }
  const paisNombre = (code) => (st.data && st.data.paises[code]) || code;

  /* ---------- categories: gender + level ---------- */

  const categorias = () => (st.data ? st.data.categorias : []);
  const nivelDe = (c) => norm(c.id).replace(/\bga[mf]\b/g, "").trim();
  const repetida = (c) => categorias().filter((x) => x.genero === c.genero && nivelDe(x) === nivelDe(c)).length > 1;
  const slug = (c) => `${c.genero.toLowerCase()}-${nivelDe(c).replace(/[^a-z0-9]+/g, "-")}` +
    (repetida(c) ? "-" + c.subdivision : "");
  const etiqueta = (c) => {
    const n = { junior: "juvenil" }[nivelDe(c)] || nivelDe(c); // official JUNIOR = juvenil
    return n.charAt(0).toUpperCase() + n.slice(1) + (repetida(c) ? ` (subdivisión ${c.subdivision})` : "");
  };
  const categoria = () => categorias().find((c) => slug(c) === st.quien) || categorias()[0];
  const eventosDe = (c) => ["general", "equipos", ...(c ? c.aparatos : [])];

  function hashDe(c, ev) {
    return "#" + (c ? slug(c) + "/" : "") + ev.toLowerCase();
  }

  /* URL hash: #f-preinfantil/viga (older links like #suelo still work). */
  function leerHash() {
    const partes = decodeURIComponent(location.hash.slice(1)).toLowerCase().split("/");
    if (partes.length > 1 && categorias().some((c) => slug(c) === partes[0])) st.quien = partes[0];
    if (!categorias().some((c) => slug(c) === st.quien)) {
      const guardado = localStorage.getItem(RECUERDO);
      const c = categorias().find((x) => slug(x) === guardado) || categorias()[0];
      st.quien = c ? slug(c) : "";
    }
    const ev = eventosDe(categoria()).find((e) => e.toLowerCase() === partes[partes.length - 1]);
    st.ev = ev || (eventosDe(categoria()).includes(st.ev) ? st.ev : "general");
    if (st.quien) localStorage.setItem(RECUERDO, st.quien);
  }

  /* ---------- columns and sorting ---------- */

  function columnas(sec, c) {
    const deduce = c.e === "deduccion";
    const p = { id: "p", label: "#", cls: "c-p", val: (r) => r.p, asc: true, title: "Puesto" };
    const n = { id: "n", label: sec.tipo === "equipos" ? "País" : "Gimnasta", cls: "c-n",
      val: (r) => (sec.tipo === "equipos" ? paisNombre(r.pais) : r.n), asc: true };
    if (sec.tipo === "aparato") {
      const cols = [p, n,
        { id: "nota", label: "Nota", cls: "c-nota", val: (r) => r.nota },
        { id: "d", label: "D", cls: "c-x", val: (r) => r.d, title: "Dificultad" },
        { id: "e", label: "E", cls: "c-x", val: (r) => r.e, asc: deduce,
          title: deduce ? "Deducciones de ejecución" : "Nota de ejecución" }];
      if (sec.filas.length && sec.filas.every((r) => r.saltos)) {
        // two-vault ranking: the note is the average, each vault is shown under it
        cols.splice(3, 2);
        cols[2] = { ...cols[2], label: "Promedio", title: "Promedio de los 2 saltos" };
      }
      if (sec.filas.some((r) => r.pen)) cols.push({ id: "pen", label: "Pen.", cls: "c-x", val: (r) => r.pen, asc: true, title: "Penalización" });
      if (sec.filas.some((r) => r.bon)) cols.push({ id: "bon", label: "Bon.", cls: "c-x", val: (r) => r.bon, title: "Bonificación" });
      return cols;
    }
    const aps = c.aparatos.filter((a) => sec.filas.some((r) => r.ap[a] != null));
    const nota = (r, a) => (sec.tipo === "general" ? (r.ap[a] ? r.ap[a].nota : null) : r.ap[a] ?? null);
    return [p, n, { id: "total", label: "Total", cls: "c-total", val: (r) => r.total },
      ...aps.map((a) => ({ id: a, label: NOMBRE[a] || a, cls: "c-ap", ap: a, val: (r) => nota(r, a) }))];
  }

  function ordenar(filas, cols, o) {
    const col = cols.find((c) => c.id === o.col) || cols[0];
    return filas.map((r, i) => [r, i]).sort(([a, ia], [b, ib]) => {
      const va = col.val(a), vb = col.val(b);
      if (va == null || vb == null) return (va == null) - (vb == null) || ia - ib;
      const c = typeof va === "string" ? va.localeCompare(vb, "es") : va - vb;
      return c * o.dir || ia - ib;
    }).map(([r]) => r);
  }

  /* ---------- rendering ---------- */

  function coincide(r, sec) {
    if (!st.q) return true;
    const texto = sec.tipo === "equipos"
      ? [r.pais, paisNombre(r.pais), ...r.g.map((g) => g.n)].join(" ")
      : [r.n, r.b, r.pais, paisNombre(r.pais)].join(" ");
    return norm(texto).includes(st.q);
  }

  const MEDALLA = { 1: "🥇", 2: "🥈", 3: "🥉" };
  function puesto(r, empates, medallas) {
    if (r.p == null) return "";
    const m = medallas && MEDALLA[r.p] ? `<span class="medalla">${MEDALLA[r.p]}</span>` : "";
    return m + r.p + (empates.get(r.p) > 1 ? '<i title="Empate">=</i>' : "");
  }
  // final rankings: apparatus finals (III), all-around (II) and teams (IV)
  const esFinal = (sec) => ["II", "III", "IV"].includes(sec.concurso);

  // The official site sometimes publishes D before the execution panel:
  // E 0.000 then is a missing value, not a perfect routine.
  const pendiente = (r) => r.e === 0 && r.d > 0;

  // Official qualification mark for the apparatus finals: Q finalist, R1/R2 reserve.
  function marcaQ(r) {
    if (!r.q) return "";
    const q = String(r.q);
    const titulo = q.startsWith("Q") ? "Clasificado a la final" : "Reserva para la final";
    return ` <em class="q${q.startsWith("Q") ? "" : " q-r"}" title="${titulo}">${esc(q)}</em>`;
  }

  // Apparatus finals marks of every gymnast of a category, for the all-around
  // table: "APPARATUS|gymnast" -> Q / R1 / R2 (any section of the apparatus).
  let marcasCat = null, marcasMapa = null;
  function marcasDe(c) {
    if (c === marcasCat) return marcasMapa;
    const m = new Map();
    for (const ap of (c ? c.aparatos : [])) {
      // vault: the finals list is the two-vault ranking ("SALTO"), not "PRIMER SALTO"
      const secs = [...(c.eventos[ap] || [])].sort((x, y) => (y.modalidad === ap) - (x.modalidad === ap));
      for (const s of secs) {
        for (const r of s.filas) {
          if (!r.q) continue;
          for (const id of [r.b, r.n]) if (id != null && !m.has(ap + "|" + id)) m.set(ap + "|" + id, r.q);
        }
      }
    }
    marcasCat = c; marcasMapa = m;
    return m;
  }

  function quien(r) {
    return `<b>${esc(r.n)}${marcaQ(r)}</b><span>${bandera(r.pais)} ${esc(r.pais)}${r.b != null ? " · " + r.b : ""}</span>`;
  }

  function filaHTML(r, sec, cols, empates, key, nuevas, aps) {
    let celdas;
    let firma;
    if (sec.tipo === "aparato") {
      firma = [r.p, r.nota, r.d, r.e, r.pen, r.bon, r.x, r.q, JSON.stringify(r.saltos || "")].join("|");
      celdas = cols.map((c) => {
        if (c.id === "p") return `<td class="c-p">${puesto(r, empates, esFinal(sec))}</td>`;
        if (c.id === "n") return `<td class="c-n">${quien(r)}</td>`;
        if (c.id === "nota") {
          const det = r.saltos ? r.saltos.map((x, i) => `<span class="saltos">${i + 1}º ${f3(x.nota)}` +
            (x.d != null ? ` <small>D ${x.d.toFixed(1)}</small>` : "") + "</span>").join("") : "";
          return `<td class="c-nota">${r.x ? esc(r.x) : f3(r.nota)}${det}</td>`;
        }
        if (c.id === "e" && pendiente(r)) return '<td class="c-x" title="Ejecución todavía no publicada">pend.</td>';
        return `<td class="c-x">${f3(c.val(r))}</td>`;
      });
    } else if (sec.tipo === "general") {
      const mq = marcasDe(categoria());
      const qDe = (a) => (r.b != null && mq.get(a + "|" + r.b)) || mq.get(a + "|" + r.n);
      firma = [r.p, r.total, ...aps.map((a) => (r.ap[a] ? r.ap[a].nota : "") + (qDe(a) || ""))].join("|");
      celdas = cols.map((c) => {
        if (c.id === "p") return `<td class="c-p">${puesto(r, empates, esFinal(sec))}</td>`;
        if (c.id === "n") return `<td class="c-n">${quien(r)}</td>`;
        if (c.id === "total") return `<td class="c-total">${f3(r.total)}</td>`;
        const x = r.ap[c.ap];
        if (!x) return '<td class="c-ap"></td>';
        const det = [x.d != null ? "D " + f3(x.d) : "", x.e != null ? "E " + (pendiente(x) ? "pend." : f3(x.e)) : "",
          x.pen ? "Pen. " + f3(x.pen) : ""].filter(Boolean).join(" ");
        return `<td class="c-ap"><b>${f3(x.nota)}${x.p ? `<sup>${x.p}º</sup>` : ""}${marcaQ({ q: qDe(c.ap) })}</b><span>${det}</span></td>`;
      });
    } else {
      firma = [r.p, r.total, ...aps.map((a) => r.ap[a] ?? "")].join("|");
      const abierto = st.abiertos.has(r.pais) || (st.q && r.g.some((g) => norm(g.n).includes(st.q)));
      celdas = cols.map((c) => {
        if (c.id === "p") return `<td class="c-p">${puesto(r, empates, esFinal(sec))}</td>`;
        if (c.id === "n") {
          return `<td class="c-n"><button class="desplegar" data-equipo="${esc(r.pais)}" aria-expanded="${abierto}">` +
            `<b>${bandera(r.pais)} ${esc(paisNombre(r.pais))}</b></button><span>${r.g.length} gimnastas</span></td>`;
        }
        if (c.id === "total") return `<td class="c-total">${f3(r.total)}</td>`;
        return `<td class="c-ap"><b>${f3(r.ap[c.ap])}</b></td>`;
      });
      if (abierto) {
        const sub = r.g.map((g) => `<tr class="gimnasta">` + cols.map((c) => {
          if (c.id === "p") return `<td class="c-p">${g.b ?? ""}</td>`;
          if (c.id === "n") return `<td class="c-n">${esc(g.n)}</td>`;
          if (c.id === "total") {
            const suma = Object.values(g.ap).reduce((s, x) => s + (x.nota || 0), 0);
            return `<td class="c-x">${suma ? f3(suma) : ""}</td>`;
          }
          const x = g.ap[c.ap];
          return x ? `<td class="${x.cuenta ? "" : "no-cuenta"}" title="${x.cuenta ? "" : "No cuenta"}">${f3(x.nota)}</td>` : "<td></td>";
        }).join("") + "</tr>").join("");
        return filaBase(r, celdas, key, firma, nuevas) + sub;
      }
    }
    return filaBase(r, celdas, key, firma, nuevas);
  }

  function filaBase(r, celdas, key, firma, nuevas) {
    nuevas.set(key, firma);
    const cambio = st.vista === vistaActual() && st.firmas.get(key) !== firma;
    const cls = [medalla(r.p), cambio ? "cambio" : ""].filter(Boolean).join(" ");
    return `<tr${cls ? ` class="${cls}"` : ""}>${celdas.join("")}</tr>`;
  }

  function vistaActual() {
    return [st.quien, st.ev, st.q].join("|");
  }

  function textoConcurso(sec) {
    return `Concurso ${sec.concurso}` + (sec.concurso === "III" ? ", final por aparato" : "");
  }

  function seccionHTML(c, sec, i, n, total, nuevas) {
    const key = `${st.quien}|${st.ev}|${i}`;
    const cols = columnas(sec, c);
    const o = st.orden[key] || { col: "p", dir: 1 };
    const empates = new Map();
    sec.filas.forEach((r) => r.p != null && empates.set(r.p, (empates.get(r.p) || 0) + 1));
    const filas = ordenar(sec.filas.filter((r) => coincide(r, sec)), cols, o);

    const hayFinal = (c.eventos[st.ev] || []).some((x) => x.concurso === "III");
    const dosSaltos = st.ev === "SALTO" && sec.concurso === "I" && n > 1;
    const titulo = sec.tipo === "general" ? "General individual"
      : sec.tipo === "equipos" ? "Equipos"
      : dosSaltos ? (sec.modalidad === "SALTO" ? "Salto · Clasificación a la final (promedio de 2 saltos)"
        : "Salto · Primer salto (cuenta para el general)")
      : NOMBRE[st.ev] + (n > 1 && sec.modalidad !== st.ev ? ", " + sec.modalidad.toLowerCase() : "") +
        (sec.concurso === "III" ? " · Final" : hayFinal ? " · Clasificación" : "");
    let cuenta = `${sec.filas.length} ${sec.tipo === "equipos" ? "equipos" : "gimnastas"}`;
    if (sec.tipo === "aparato" && sec.concurso === "I" && total && sec.filas.length < total) cuenta = `${sec.filas.length} de ${total} gimnastas`;
    let meta = `${textoConcurso(sec)}. ${cuenta}. <a href="${esc(sec.oficial)}" rel="noopener">Ver en el sitio oficial</a>`;
    if (sec.adelantado && sec.adelantado.length) {
      meta += `<br><span class="adelantado">Incluye las últimas notas de ${sec.adelantado.map((a) => NOMBRE[a] || a).join(", ")}` +
        ", que el sitio oficial todavía no sumó a esta clasificación. Totales y puestos recalculados con la regla oficial.</span>";
    }

    const head = cols.map((col) => {
      const sort = o.col === col.id ? (o.dir > 0 ? "ascending" : "descending") : null;
      return `<th class="${col.cls}" data-sec="${key}" data-col="${col.id}" tabindex="0"` +
        `${col.title ? ` title="${col.title}"` : ""}${sort ? ` aria-sort="${sort}"` : ""}>${esc(col.label)}</th>`;
    }).join("");
    const body = filas.map((r) => filaHTML(r, sec, cols, empates,
      `${key}|${sec.tipo === "equipos" ? r.pais : r.n}`, nuevas, c.aparatos)).join("");
    const vacio = filas.length ? "" : `<p class="aviso">Nadie coincide con «${esc(el.buscar.value)}».</p>`;
    const ancha = sec.tipo !== "aparato";
    const tabla = `<table class="${ancha ? "ancha" : ""}"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
    return `<section class="seccion"><h2>${esc(titulo)}</h2><p class="meta">${meta}</p>` +
      (filas.length ? (ancha ? `<div class="desplazable">${tabla}</div>` : tabla) : vacio) + "</section>";
  }

  // Before the apparatus final has scores: who is in it, from the official marks.
  function finalistasHTML(c, secs) {
    if (secs.some((x) => x.concurso === "III")) return "";
    const q = [...secs].filter((x) => x.concurso === "I" && x.filas.some((r) => r.q))
      .sort((x, y) => (y.modalidad === st.ev) - (x.modalidad === st.ev))[0];
    if (!q) return "";
    const filas = [...q.filas].filter((r) => r.q).sort((a, b) => (a.q > b.q) - (a.q < b.q) || (a.p ?? 99) - (b.p ?? 99));
    const li = filas.map((r) => `<li${r.pais === "CHI" ? ' class="chi"' : ""}>${marcaQ(r)} <b>${esc(r.n)}</b> ` +
      `<span>${bandera(r.pais)} ${esc(r.pais)} · ${r.x ? esc(r.x) : f3(r.nota)}</span></li>`).join("");
    return `<section class="seccion finalistas"><h2>${esc(NOMBRE[st.ev] || st.ev)} · Final</h2>` +
      `<p class="meta">Todavía sin notas: aparecerán aquí en cuanto se publiquen. Clasificados (Q) y reservas (R) según el sitio oficial, con su nota de clasificación${st.ev === "SALTO" ? " (promedio de 2 saltos)" : ""}.</p>` +
      `<ol>${li}</ol></section>`;
  }

  // sections of the current event: final first, then (vault) the two-vault
  // qualification, then the rest
  function seccionesDe(c) {
    const orden = (x) => (x.concurso === "III" ? 0 : x.modalidad === st.ev ? 1 : 2);
    return [...(c.eventos[st.ev] || [])].sort((x, y) => orden(x) - orden(y));
  }

  function pintarContenido() {
    const c = categoria();
    if (!c) {
      el.contenido.innerHTML = st.data
        ? '<p class="aviso">Todavía no hay notas publicadas.</p>'
        : `<p class="aviso">${st.error ? "No se pudieron cargar las notas. Reintentando…" : "Cargando notas…"}</p>`;
      return;
    }
    const secs = seccionesDe(c);
    const general = c.eventos.general[0];
    const total = general ? general.filas.length : 0;
    const nuevas = new Map();
    el.contenido.innerHTML = secs.length
      ? finalistasHTML(c, secs) + secs.map((s, i) => seccionHTML(c, s, i, secs.length, total, nuevas)).join("")
      : `<p class="aviso">Todavía no hay notas de ${esc(NOMBRE[st.ev] || st.ev)}. Aparecerán aquí solas en cuanto se publiquen.</p>`;
    st.firmas = nuevas;
    st.vista = vistaActual();
    el.leyendaE.textContent = c.e === "deduccion" ? "deducciones de ejecución (Nota = D − E)" : "nota de ejecución (Nota = D + E)";
  }

  function pintarSelector() {
    const cats = categorias();
    const c = categoria();
    if (!c) {
      el.generos.hidden = el.niveles.hidden = true;
      return;
    }
    const destino = (x) => hashDe(x, eventosDe(x).includes(st.ev) ? st.ev : "general");
    const generos = ["M", "F"].filter((g) => cats.some((x) => x.genero === g));
    el.generos.innerHTML = generos.map((g) => {
      const x = cats.find((y) => y.genero === g && nivelDe(y) === nivelDe(c)) || cats.find((y) => y.genero === g);
      return `<a href="${destino(x)}"${g === c.genero ? ' aria-current="page"' : ""}>${GENERO[g]}</a>`;
    }).join("");
    el.generos.hidden = generos.length < 2;
    const mismas = cats.filter((x) => x.genero === c.genero);
    el.niveles.innerHTML = mismas.map((x) =>
      `<a href="${destino(x)}"${x === c ? ' aria-current="page"' : ""}>${esc(etiqueta(x))}</a>`).join("");
    el.niveles.hidden = mismas.length < 2;
  }

  function pintarChips() {
    const c = categoria();
    el.chips.innerHTML = eventosDe(c).map((ev) => {
      const secs = c ? c.eventos[ev] || [] : [];
      const n = secs.reduce((m, s) => Math.max(m, s.filas.length), 0);
      const cls = ["chip", n ? "" : "vacio", st.nuevos.has(ev) ? "nuevo" : ""].filter(Boolean).join(" ");
      return `<a class="${cls}" href="${hashDe(c, ev)}"${ev === st.ev ? ' aria-current="page"' : ""}>` +
        `${NOMBRE[ev] || ev}${n ? `<small>${n}</small>` : ""}</a>`;
    }).join("");
  }

  function pintarCabecera() {
    const d = st.data;
    if (!d) return;
    const comp = d.competencia;
    const titulo = comp.nombre.replace(/\s+GAM\s+GAF\s*$/i, "");
    el.titulo.textContent = titulo;
    document.title = `Resultados | ${titulo}${/\d{4}$/.test(titulo) ? "" : " " + comp.inicio.slice(0, 4)}`;
    if (d.final) {
      el.pie.innerHTML = `Copia de los <a href="${esc(comp.oficial)}" rel="noopener">resultados oficiales de CONSUGISOFT</a>. Si algo no coincide, vale el sitio oficial.`;
    }
    el.lugar.textContent = comp.lugar.replace(" - ", ", ");
    const f1 = new Date(comp.inicio + "T12:00:00"), f2 = new Date(comp.fin + "T12:00:00");
    const mes = f2.toLocaleDateString("es", { month: "long" });
    const c = categoria();
    el.sub.textContent = (c ? `${GENERO[c.genero]} ${etiqueta(c).toLowerCase()}, ` : "") +
      `${f1.getDate()} al ${f2.getDate()} de ${mes}`;
    el.oficial.href = comp.oficial;
    pintarSelector();
  }

  function pintarEstado() {
    const d = st.data;
    el.estado.className = "estado";
    if (!d) {
      el.estadoTxt.textContent = st.error ? "No se pudieron cargar las notas. Reintentando…" : "Cargando notas…";
      if (st.error) el.estado.classList.add("mal");
      return;
    }
    if (d.final) {
      el.estadoTxt.textContent = "Resultados finales.";
      return;
    }
    if (d.pausa) { // set by hand between competition days; the updater drops it
      el.estadoTxt.textContent = d.pausa;
      return;
    }
    const comprobado = Date.parse(d.comprobado);
    if (Date.now() - comprobado > STALE_MS) {
      el.estadoTxt.textContent = `Sin actualizar desde las ${hora(comprobado)}: las notas pueden no estar al día.`;
      el.estado.classList.add("mal");
    } else {
      el.estadoTxt.textContent = `En vivo. Último cambio de notas a las ${hora(Date.parse(d.cambio))}.` +
        (st.error ? " Sin conexión, reintentando." : "");
      el.estado.classList.add(st.error ? "mal" : "vivo");
    }
  }

  function pintarTodo() {
    pintarCabecera();
    pintarChips();
    pintarContenido();
    pintarEstado();
    document.documentElement.style.setProperty("--alto-nav", el.nav.offsetHeight + "px");
  }

  function verChipActual() {
    const a = el.chips.querySelector('[aria-current="page"]');
    if (a) a.scrollIntoView({ block: "nearest", inline: "center" });
  }

  /* ---------- data ---------- */

  function marcarNuevos(viejo, nuevo) {
    if (!viejo) return;
    const a = viejo.categorias.find((c) => slug(c) === st.quien);
    const b = nuevo.categorias.find((c) => slug(c) === st.quien);
    if (!a || !b) return;
    for (const ev of eventosDe(b)) {
      if (ev !== st.ev && JSON.stringify(a.eventos[ev]) !== JSON.stringify(b.eventos[ev])) st.nuevos.add(ev);
    }
  }

  async function cargar() {
    try {
      const r = await fetch(`data.json?t=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const d = await r.json();
      // data.json written before girls were added has no gender fields
      for (const c of d.categorias) {
        c.genero = c.genero || "M";
        c.aparatos = c.aparatos || ["SUELO", "ARZONES", "ANILLAS", "SALTO", "PARALELAS", "BARRA"];
        c.e = c.e || "deduccion";
      }
      st.error = false;
      if (!st.data || d.version !== st.data.version) {
        const primera = !st.data;
        marcarNuevos(st.data, d);
        st.data = d;
        if (primera || !categorias().some((c) => slug(c) === st.quien)) leerHash();
        pintarTodo();
        if (primera) verChipActual();
        return;
      }
      st.data.comprobado = d.comprobado;
      st.data.cambio = d.cambio;
    } catch (e) {
      st.error = true;
      if (!st.data) pintarContenido();
    }
    pintarEstado();
  }

  let timer = null;
  function programar() {
    clearTimeout(timer);
    if (st.data && st.data.final) return; // a finished competition never changes
    if (!document.hidden) timer = setTimeout(() => cargar().finally(programar), POLL_MS);
  }

  /* ---------- events ---------- */

  window.addEventListener("hashchange", () => {
    const antes = st.quien;
    leerHash();
    if (st.quien !== antes) st.nuevos.clear();
    st.nuevos.delete(st.ev);
    pintarTodo();
    verChipActual();
  });

  el.buscar.addEventListener("input", () => {
    st.q = norm(el.buscar.value.trim());
    pintarContenido();
  });

  function alOrdenar(th) {
    const key = th.dataset.sec, col = th.dataset.col;
    const o = st.orden[key] || { col: "p", dir: 1 };
    if (o.col === col) o.dir = -o.dir;
    else {
      const c = categoria();
      const sec = seccionesDe(c)[Number(key.split("|")[2])];
      const def = columnas(sec, c).find((x) => x.id === col);
      o.col = col;
      o.dir = def && def.asc ? 1 : -1;
    }
    st.orden[key] = o;
    pintarContenido();
  }

  el.contenido.addEventListener("click", (e) => {
    const th = e.target.closest("th[data-col]");
    if (th) return alOrdenar(th);
    const b = e.target.closest(".desplegar");
    if (b) {
      const k = b.dataset.equipo;
      st.abiertos.has(k) ? st.abiertos.delete(k) : st.abiertos.add(k);
      pintarContenido();
    }
  });
  el.contenido.addEventListener("keydown", (e) => {
    const th = e.target.closest("th[data-col]");
    if (th && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); alOrdenar(th); }
  });

  // Phones pause background tabs: refresh as soon as the page is visible again.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(timer);
    else cargar().finally(programar);
  });
  window.addEventListener("resize", () =>
    document.documentElement.style.setProperty("--alto-nav", el.nav.offsetHeight + "px"));
  setInterval(pintarEstado, 30000);

  pintarChips();
  cargar().finally(programar);
})();
