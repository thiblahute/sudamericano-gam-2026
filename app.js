/* Resultados GAM, Sudamericano Infanto Juvenil 2026.
   Renders data.json (rebuilt from the official site by scripts/update.py)
   and re-reads it every POLL_MS without reloading the page. */
(() => {
  "use strict";

  const POLL_MS = 10000;
  const STALE_MS = 12 * 60 * 1000; // updater heartbeat is every 10 min

  const APARATOS = ["SUELO", "ARZONES", "ANILLAS", "SALTO", "PARALELAS", "BARRA"];
  const EVENTOS = ["general", "equipos", ...APARATOS];
  const NOMBRE = {
    general: "General", equipos: "Equipos", SUELO: "Suelo", ARZONES: "Arzones",
    ANILLAS: "Anillas", SALTO: "Salto", PARALELAS: "Paralelas", BARRA: "Barra",
  };
  const ISO2 = {
    ARG: "AR", BOL: "BO", BRA: "BR", CHI: "CL", COL: "CO", ECU: "EC", PAR: "PY",
    PER: "PE", URU: "UY", VEN: "VE", PAN: "PA", CRC: "CR", GUA: "GT", MEX: "MX",
    DOM: "DO", PUR: "PR", CUB: "CU", GUY: "GY", SUR: "SR", ESA: "SV", HON: "HN",
  };

  const $ = (s) => document.querySelector(s);
  const el = {
    chips: $("#chips"), nav: $("#eventos"), contenido: $("#contenido"),
    buscar: $("#buscar"), categoria: $("#categoria"), estado: $("#estado"),
    estadoTxt: $("#estado-txt"), lugar: $("#lugar"), titulo: $("#titulo"),
    sub: $("#sub"), oficial: $("#oficial"),
  };

  const st = {
    data: null,
    cat: 0,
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

  const categorias = () => (st.data ? st.data.categorias : []);
  const categoria = () => categorias()[st.cat];

  function etiquetaCategoria(c) {
    const base = c.id.replace(/\bGAM\b/i, "").trim().toLowerCase();
    const dup = categorias().filter((x) => x.id === c.id).length > 1;
    return "GAM " + base.charAt(0).toUpperCase() + base.slice(1) + (dup ? ` (subdivisión ${c.subdivision})` : "");
  }
  const slug = (c) => norm(c.id).replace(/[^a-z0-9]+/g, "-") +
    (categorias().filter((x) => x.id === c.id).length > 1 ? "-" + c.subdivision : "");

  /* ---------- URL hash: #suelo, or #infantil-gam/suelo with several categories ---------- */

  function leerHash() {
    const h = decodeURIComponent(location.hash.slice(1)).toLowerCase();
    const partes = h.split("/");
    const ev = EVENTOS.find((e) => e.toLowerCase() === partes[partes.length - 1]);
    if (ev) st.ev = ev;
    if (partes.length > 1) {
      const i = categorias().findIndex((c) => slug(c) === partes[0]);
      if (i >= 0) st.cat = i;
    }
  }

  function hashDe(ev) {
    return "#" + (categorias().length > 1 ? slug(categoria()) + "/" : "") + ev.toLowerCase();
  }

  /* ---------- columns and sorting ---------- */

  function columnas(sec) {
    const p = { id: "p", label: "#", cls: "c-p", val: (r) => r.p, asc: true, title: "Puesto" };
    const n = { id: "n", label: sec.tipo === "equipos" ? "País" : "Gimnasta", cls: "c-n",
      val: (r) => (sec.tipo === "equipos" ? paisNombre(r.pais) : r.n), asc: true };
    if (sec.tipo === "aparato") {
      const cols = [p, n,
        { id: "nota", label: "Nota", cls: "c-nota", val: (r) => r.nota },
        { id: "d", label: "D", cls: "c-x", val: (r) => r.d, title: "Dificultad" },
        { id: "e", label: "E", cls: "c-x", val: (r) => r.e, asc: true, title: "Deducciones de ejecución" }];
      if (sec.filas.some((r) => r.pen)) cols.push({ id: "pen", label: "Pen.", cls: "c-x", val: (r) => r.pen, asc: true, title: "Penalización" });
      if (sec.filas.some((r) => r.bon)) cols.push({ id: "bon", label: "Bon.", cls: "c-x", val: (r) => r.bon, title: "Bonificación" });
      return cols;
    }
    const aps = APARATOS.filter((a) => sec.filas.some((r) => r.ap[a] != null));
    const nota = (r, a) => (sec.tipo === "general" ? (r.ap[a] ? r.ap[a].nota : null) : r.ap[a] ?? null);
    return [p, n, { id: "total", label: "Total", cls: "c-total", val: (r) => r.total },
      ...aps.map((a) => ({ id: a, label: NOMBRE[a], cls: "c-ap", ap: a, val: (r) => nota(r, a) }))];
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

  function puesto(r, empates) {
    if (r.p == null) return "";
    return r.p + (empates.get(r.p) > 1 ? '<i title="Empate">=</i>' : "");
  }

  function quien(r) {
    return `<b>${esc(r.n)}</b><span>${bandera(r.pais)} ${esc(r.pais)}${r.b != null ? " · " + r.b : ""}</span>`;
  }

  function filaHTML(r, sec, cols, empates, key, nuevas) {
    let celdas;
    let firma;
    if (sec.tipo === "aparato") {
      firma = [r.p, r.nota, r.d, r.e, r.pen, r.bon, r.x].join("|");
      celdas = cols.map((c) => {
        if (c.id === "p") return `<td class="c-p">${puesto(r, empates)}</td>`;
        if (c.id === "n") return `<td class="c-n">${quien(r)}</td>`;
        if (c.id === "nota") return `<td class="c-nota">${r.x ? esc(r.x) : f3(r.nota)}</td>`;
        return `<td class="c-x">${f3(c.val(r))}</td>`;
      });
    } else if (sec.tipo === "general") {
      firma = [r.p, r.total, ...APARATOS.map((a) => (r.ap[a] ? r.ap[a].nota : ""))].join("|");
      celdas = cols.map((c) => {
        if (c.id === "p") return `<td class="c-p">${puesto(r, empates)}</td>`;
        if (c.id === "n") return `<td class="c-n">${quien(r)}</td>`;
        if (c.id === "total") return `<td class="c-total">${f3(r.total)}</td>`;
        const x = r.ap[c.ap];
        if (!x) return '<td class="c-ap"></td>';
        const det = [x.d != null ? "D " + f3(x.d) : "", x.e != null ? "E " + f3(x.e) : "",
          x.pen ? "Pen. " + f3(x.pen) : ""].filter(Boolean).join(" ");
        return `<td class="c-ap"><b>${f3(x.nota)}${x.p ? `<sup>${x.p}º</sup>` : ""}</b><span>${det}</span></td>`;
      });
    } else {
      firma = [r.p, r.total, ...APARATOS.map((a) => r.ap[a] ?? "")].join("|");
      const abierto = st.abiertos.has(r.pais) || (st.q && r.g.some((g) => norm(g.n).includes(st.q)));
      celdas = cols.map((c) => {
        if (c.id === "p") return `<td class="c-p">${puesto(r, empates)}</td>`;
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
    return [st.cat, st.ev, st.q].join("|");
  }

  function textoConcurso(sec) {
    return `Concurso ${sec.concurso}` + (sec.concurso === "III" ? ", final por aparato" : "");
  }

  function seccionHTML(sec, i, n, total, nuevas) {
    const key = `${st.cat}|${st.ev}|${i}`;
    const cols = columnas(sec);
    const o = st.orden[key] || { col: "p", dir: 1 };
    const empates = new Map();
    sec.filas.forEach((r) => r.p != null && empates.set(r.p, (empates.get(r.p) || 0) + 1));
    const filas = ordenar(sec.filas.filter((r) => coincide(r, sec)), cols, o);

    const titulo = sec.tipo === "general" ? "General individual"
      : sec.tipo === "equipos" ? "Equipos"
      : NOMBRE[st.ev] + (n > 1 && sec.modalidad !== st.ev ? ", " + sec.modalidad.toLowerCase() : "");
    let cuenta = `${sec.filas.length} ${sec.tipo === "equipos" ? "equipos" : "gimnastas"}`;
    if (sec.tipo === "aparato" && total && sec.filas.length < total) cuenta = `${sec.filas.length} de ${total} gimnastas`;
    let meta = `${textoConcurso(sec)}. ${cuenta}. <a href="${esc(sec.oficial)}" rel="noopener">Ver en el sitio oficial</a>`;
    if (sec.adelantado && sec.adelantado.length) {
      meta += `<br><span class="adelantado">Incluye las últimas notas de ${sec.adelantado.map((a) => NOMBRE[a]).join(", ")}` +
        ", que el sitio oficial todavía no sumó a esta clasificación. Totales y puestos recalculados con la regla oficial.</span>";
    }

    const head = cols.map((c) => {
      const sort = o.col === c.id ? (o.dir > 0 ? "ascending" : "descending") : null;
      return `<th class="${c.cls}" data-sec="${key}" data-col="${c.id}" tabindex="0"` +
        `${c.title ? ` title="${c.title}"` : ""}${sort ? ` aria-sort="${sort}"` : ""}>${esc(c.label)}</th>`;
    }).join("");
    const body = filas.map((r) => filaHTML(r, sec, cols, empates,
      `${key}|${sec.tipo === "equipos" ? r.pais : r.n}`, nuevas)).join("");
    const vacio = filas.length ? "" : `<p class="aviso">Nadie coincide con «${esc(el.buscar.value)}».</p>`;
    const ancha = sec.tipo !== "aparato";
    const tabla = `<table class="${ancha ? "ancha" : ""}"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
    return `<section class="seccion"><h2>${esc(titulo)}</h2><p class="meta">${meta}</p>` +
      (filas.length ? (ancha ? `<div class="desplazable">${tabla}</div>` : tabla) : vacio) + "</section>";
  }

  function pintarContenido() {
    const c = categoria();
    if (!c) {
      el.contenido.innerHTML = st.data
        ? '<p class="aviso">Todavía no hay notas masculinas publicadas.</p>'
        : `<p class="aviso">${st.error ? "No se pudieron cargar las notas. Reintentando…" : "Cargando notas…"}</p>`;
      return;
    }
    const secs = c.eventos[st.ev] || [];
    const general = c.eventos.general[0];
    const total = general ? general.filas.length : 0;
    const nuevas = new Map();
    el.contenido.innerHTML = secs.length
      ? secs.map((s, i) => seccionHTML(s, i, secs.length, total, nuevas)).join("")
      : `<p class="aviso">Todavía no hay notas de ${esc(NOMBRE[st.ev])}. Aparecerán aquí solas en cuanto se publiquen.</p>`;
    st.firmas = nuevas;
    st.vista = vistaActual();
  }

  function pintarChips() {
    const c = categoria();
    el.chips.innerHTML = EVENTOS.map((ev) => {
      const secs = c ? c.eventos[ev] || [] : [];
      const n = secs.length ? secs[0].filas.length : 0;
      const cls = ["chip", n ? "" : "vacio", st.nuevos.has(ev) ? "nuevo" : ""].filter(Boolean).join(" ");
      return `<a class="${cls}" href="${hashDe(ev)}"${ev === st.ev ? ' aria-current="page"' : ""}>` +
        `${NOMBRE[ev]}${n ? `<small>${n}</small>` : ""}</a>`;
    }).join("");
  }

  function pintarCabecera() {
    const d = st.data;
    if (!d) return;
    const comp = d.competencia;
    el.titulo.textContent = comp.nombre.replace(/\s+GAM\s+GAF\s*$/i, "");
    el.lugar.textContent = comp.lugar.replace(" - ", ", ");
    const f1 = new Date(comp.inicio + "T12:00:00"), f2 = new Date(comp.fin + "T12:00:00");
    const mes = f2.toLocaleDateString("es", { month: "long" });
    const c = categoria();
    el.sub.textContent = (c ? etiquetaCategoria(c) : "GAM") + `, ${f1.getDate()} al ${f2.getDate()} de ${mes}`;
    el.oficial.href = comp.oficial;
    const cats = categorias();
    el.categoria.hidden = cats.length < 2;
    el.categoria.innerHTML = cats.map((x, i) =>
      `<option value="${i}"${i === st.cat ? " selected" : ""}>${esc(etiquetaCategoria(x))}</option>`).join("");
  }

  function pintarEstado() {
    const d = st.data;
    el.estado.className = "estado";
    if (!d) {
      el.estadoTxt.textContent = st.error ? "No se pudieron cargar las notas. Reintentando…" : "Cargando notas…";
      if (st.error) el.estado.classList.add("mal");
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
    const a = viejo.categorias[st.cat], b = nuevo.categorias[st.cat];
    if (!a || !b) return;
    for (const ev of EVENTOS) {
      if (ev !== st.ev && JSON.stringify(a.eventos[ev]) !== JSON.stringify(b.eventos[ev])) st.nuevos.add(ev);
    }
  }

  async function cargar() {
    try {
      const r = await fetch(`data.json?t=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const d = await r.json();
      st.error = false;
      if (!st.data || d.version !== st.data.version) {
        const primera = !st.data;
        marcarNuevos(st.data, d);
        st.data = d;
        if (st.cat >= d.categorias.length) st.cat = 0;
        if (primera) leerHash();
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
    if (!document.hidden) timer = setTimeout(() => cargar().finally(programar), POLL_MS);
  }

  /* ---------- events ---------- */

  window.addEventListener("hashchange", () => {
    leerHash();
    st.nuevos.delete(st.ev);
    pintarTodo();
    verChipActual();
  });

  el.buscar.addEventListener("input", () => {
    st.q = norm(el.buscar.value.trim());
    pintarContenido();
  });

  el.categoria.addEventListener("change", () => {
    st.cat = Number(el.categoria.value);
    st.nuevos.clear();
    history.replaceState(null, "", hashDe(st.ev));
    pintarTodo();
  });

  function alOrdenar(th) {
    const key = th.dataset.sec, col = th.dataset.col;
    const o = st.orden[key] || { col: "p", dir: 1 };
    if (o.col === col) o.dir = -o.dir;
    else {
      const sec = categoria().eventos[st.ev][Number(key.split("|")[2])];
      const def = columnas(sec).find((c) => c.id === col);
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

  leerHash();
  pintarChips();
  cargar().finally(programar);
})();
