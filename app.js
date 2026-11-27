/* Resultados — Sudamericano Infanto Juvenil GAM GAF 2026 */
(function () {
  "use strict";

  let D = null;
  let PAISES = {};

  const $ = (id) => document.getElementById(id);
  const selCategoria = $("sel-categoria");
  const buscar = $("buscar");

  let vista = "general";

  const NOMBRES_MODALIDAD = {
    "SUELO": "Suelo", "SALTO": "Salto", "VIGA": "Viga", "BARRA": "Barra",
    "ANILLAS": "Anillas", "ARZONES": "Arzones", "PARALELAS": "Paralelas",
    "ASIMETRICAS": "Asimétricas",
    "PRIMER SALTO": "Primer salto", "SEGUNDO SALTO": "Segundo salto",
    "ALL AROUND F": "Clasificación general individual",
    "ALL AROUND M": "Clasificación general individual",
    "TEAM F": "Por equipos", "TEAM M": "Por equipos",
  };

  /* ---------- helpers ---------- */

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
    }[c]));
  }

  function pais(siglas) {
    const p = PAISES[siglas];
    return p ? p[0] + " " + p[1] : siglas;
  }

  function esMasculino(set) {
    return /masculino/i.test(set.genero || "") || /M$/.test(set.modalidad || "");
  }

  function etiquetaExtra(set) {
    return esMasculino(set) ? "Bonus" : "Ejec.";
  }

  function nombreModalidad(mod) {
    return NOMBRES_MODALIDAD[mod] || (mod[0] + mod.slice(1).toLowerCase());
  }

  function fmt(n, dec) {
    if (n == null) return "";
    return n.toFixed(dec == null ? 3 : dec);
  }

  function ordenConcurso(c) {
    return { "I": 1, "II": 2, "III": 3, "IV": 4 }[c] || 9;
  }

  /* ---------- data selection ---------- */

  function setsFiltrados() {
    const q = buscar.value.trim().toLowerCase();
    return D.sets
      .filter((s) => s.categoria === selCategoria.value)
      .filter((s) => !q || s.filas.some((f) =>
        ((f.nombre || "") + " " + (f.equipo || "")).toLowerCase().includes(q)))
      .sort((a, b) =>
        ordenConcurso(a.concurso) - ordenConcurso(b.concurso) ||
        a.modalidad.localeCompare(b.modalidad));
  }

  function filasVisibles(set, q) {
    return set.filas.filter((f) => !q ||
      ((f.nombre || "") + " " + (f.equipo || "")).toLowerCase().includes(q));
  }

  /* ---------- masthead ---------- */

  function pintarMasthead() {
    $("masthead-nombre").textContent = D.competencia.nombre;
    $("masthead-lugar").textContent = D.competencia.lugar;
    const f1 = new Date(D.competencia.inicio + "T12:00:00");
    const f2 = new Date(D.competencia.fin + "T12:00:00");
    const fmtFecha = (d) => d.toLocaleDateString("es", { day: "numeric", month: "long", year: "numeric" });
    $("masthead-fechas").textContent = fmtFecha(f1) + " – " + fmtFecha(f2);
    $("masthead-modalidad").textContent = "Gimnasia artística masculina";
    const vivo = document.getElementById("actualizado-hace");
    if (vivo) {
      vivo.textContent = hace(D.actualizado);
      vivo.hidden = false;
    }
    $("pie-actualizado").textContent = "Notas del sitio oficial al " + D.actualizado;
  }

  /* ---------- filters ---------- */

  function repintarFiltros() {
    const cats = [...new Set(D.sets.map((s) => s.categoria))];
    const catPrevio = selCategoria.value;
    selCategoria.innerHTML = cats.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    if (cats.includes(catPrevio)) selCategoria.value = catPrevio;
  }

  /* ---------- tables ---------- */

  function celdaAparato(cell, extraLabel, cls) {
    if (!cell) return `<td class="num nota-app ${cls || ""}"></td>`;
    const extra = cell.extra == null ? "" :
      `<span class="b">${esc(extraLabel)} ${fmt(cell.extra)}</span>`;
    return `<td class="num nota-app ${cls || ""}"><span class="d">D ${fmt(cell.d)}</span>${fmt(cell.nota)}${extra}</td>`;
  }

  function filaGeneral(f, set) {
    const extraLabel = etiquetaExtra(set);
    const claseMedalla = f.puesto === 1 ? "oro" : f.puesto === 2 ? "plata" : f.puesto === 3 ? "bronce" : "";
    const sublinea = set.team
      ? `<span class="pais">${(f.gimnastas || []).map((g) => `${esc(g.nombre)} ${fmt(g.nota)}`).join(" · ")}</span>`
      : `<span class="pais">${esc(pais(f.siglas))}</span>`;
    return `<tr class="${claseMedalla}">
      <td class="num puesto">${f.puesto ?? "—"}</td>
      <td class="num col-bib">${f.bib ?? ""}</td>
      <td class="nombre"><span class="nombre-gymnasta">${esc(f.nombre)}</span>${sublinea}</td>
      ${set.aparatos.map((a) => celdaAparato(f.aparatos[a], extraLabel, "col-aparato")).join("")}
      <td class="num total col-total">${fmt(f.total)}</td>
    </tr>`;
  }

  function pintarGeneral() {
    const cont = $("vista-general");
    cont.querySelectorAll(".tabla-set").forEach((t) => t.remove());
    const vacio = $("vacio-general");
    const sets = setsFiltrados();
    vacio.hidden = sets.length > 0;

    sets.forEach((set) => {
      const q = buscar.value.trim().toLowerCase();
      const filas = filasVisibles(set, q);
      if (!filas.length) return;
      const wrap = document.createElement("div");
      wrap.className = "tabla-set";
      wrap.innerHTML = `
        <div class="panel-head">
          <h2>${esc(nombreModalidad(set.modalidad))}</h2>
          <p>Concurso ${esc(set.concurso)} · ${esc(set.fase)} · Subdivisión ${esc(set.subdivision)}</p>
        </div>
        <div class="table-scroll"><table>
          <thead><tr>
            <th class="num">Puesto</th><th class="num col-bib">Nº</th><th>Nombre</th>
            ${set.aparatos.map((a) => `<th class="num col-aparato">${esc(nombreModalidad(a))}</th>`).join("")}
            <th class="num col-total">Total</th>
          </tr></thead>
          <tbody>${filas.map((f) => filaGeneral(f, set)).join("")}</tbody>
        </table></div>`;
      cont.appendChild(wrap);
    });
  }

  function pintarAparatos() {
    const cont = $("aparatos-contenido");
    cont.innerHTML = "";
    const sets = setsFiltrados()
      .filter((s) => !s.team && s.aparatos.length === 1)
      .filter((s) => ["SUELO", "SALTO", "VIGA", "BARRA", "ANILLAS", "ARZONES", "PARALELAS", "ASIMETRICAS", "PRIMER SALTO", "SEGUNDO SALTO"].includes(s.modalidad));
    const q = buscar.value.trim().toLowerCase();

    if (!sets.length) {
      cont.innerHTML = '<p class="vacio">Sin notas por aparato publicadas para esta combinación todavía.</p>';
      return;
    }

    sets.forEach((set) => {
      const extraLabel = etiquetaExtra(set);
      const ap = set.aparatos[0];
      const filas = filasVisibles(set, q)
        .filter((f) => f.aparatos[ap] && f.aparatos[ap].nota != null)
        .sort((a, b) => (a.aparatos[ap].puesto ?? 999) - (b.aparatos[ap].puesto ?? 999));
      const bloque = document.createElement("div");
      bloque.className = "aparato-bloque";
      bloque.innerHTML = `
        <h3>${esc(nombreModalidad(set.modalidad))} — Concurso ${esc(set.concurso)}</h3>
        <div class="table-scroll"><table>
          <thead><tr>
            <th class="num">Puesto</th><th class="num col-bib">Nº</th><th>Nombre</th>
            <th class="num">Nota</th><th class="num col-detalle">D</th><th class="num col-detalle">${esc(extraLabel)}</th>
          </tr></thead>
          <tbody>${filas.map((f) => {
            const cell = f.aparatos[ap];
            const p = cell.puesto;
            const clase = p === 1 ? "oro" : p === 2 ? "plata" : p === 3 ? "bronce" : "";
            return `<tr class="${clase}">
              <td class="num puesto">${p ?? "—"}</td>
              <td class="num col-bib">${f.bib ?? ""}</td>
              <td class="nombre"><span class="nombre-gymnasta">${esc(f.nombre)}</span>
                  <span class="pais">${esc(pais(f.siglas))}</span></td>
              <td class="num total">${fmt(cell.nota)}</td>
              <td class="num col-detalle">${fmt(cell.d)}</td>
              <td class="num col-detalle">${fmt(cell.extra)}</td>
            </tr>`;
          }).join("")}</tbody>
        </table></div>`;
      cont.appendChild(bloque);
    });
  }

  function pintarMedallero() {
    const thead = $("tabla-medallero").querySelector("thead");
    const tbody = $("tabla-medallero").querySelector("tbody");
    thead.innerHTML = `<tr><th class="num">Pos</th><th>País</th>
      <th class="num">🥇</th><th class="num">🥈</th><th class="num">🥉</th><th class="num">Total</th></tr>`;
    const q = buscar.value.trim().toLowerCase();
    const filas = D.medallero
      .map((m, i) => ({ ...m, pos: i + 1 }))
      .filter((m) => !q || m.pais.toLowerCase().includes(q));
    tbody.innerHTML = filas.map((m) => {
      const total = m.oro + m.plata + m.bronce;
      const clase = m.pos === 1 ? "oro" : m.pos === 2 ? "plata" : m.pos === 3 ? "bronce" : "";
      return `<tr class="${clase}">
        <td class="num puesto">${m.pos}</td>
        <td class="pais-celda">${esc(pais(m.siglas))}</td>
        <td class="num oro-n">${m.oro}</td>
        <td class="num plata-n">${m.plata}</td>
        <td class="num bronce-n">${m.bronce}</td>
        <td class="num total">${total}</td>
      </tr>`;
    }).join("");
  }

  /* ---------- sorting (click a column header) ---------- */

  function valorCelda(tr, idx) {
    const txt = tr.children[idx].innerText.trim();
    const num = parseFloat(txt.replace(",", "."));
    if (!isNaN(num) && /^[\s\-+\d.,:%()]+$/.test(txt)) return num;
    return txt.toLowerCase();
  }

  function ordenarTabla(th) {
    const table = th.closest("table");
    const tbody = table.tBodies[0];
    const idx = [...th.parentElement.children].indexOf(th);
    const desc = th.dataset.dir === "asc";
    [...thead_sel(table).children].forEach((h) => h.removeAttribute("data-dir"));
    th.dataset.dir = desc ? "desc" : "asc";
    [...tbody.rows]
      .sort((a, b) => {
        const va = valorCelda(a, idx), vb = valorCelda(b, idx);
        const cmp = typeof va === "number" && typeof vb === "number"
          ? va - vb
          : String(va).localeCompare(String(vb), "es");
        return desc ? -cmp : cmp;
      })
      .forEach((tr) => tbody.appendChild(tr));
  }

  function thead_sel(table) {
    return table.tHead.rows[0];
  }

  /* ---------- view switching ---------- */

  function mostrarVista() {
    $("vista-general").hidden = vista !== "general";
    $("vista-aparatos").hidden = vista !== "aparatos";
    $("vista-medallero").hidden = vista !== "medallero";
    $("tab-general").setAttribute("aria-selected", vista === "general");
    $("tab-aparatos").setAttribute("aria-selected", vista === "aparatos");
    $("tab-medallero").setAttribute("aria-selected", vista === "medallero");
    refrescar();
  }

  function refrescar() {
    if (vista === "general") pintarGeneral();
    else if (vista === "aparatos") pintarAparatos();
    else pintarMedallero();
  }

  function hace(actualizado) {
    const min = Math.max(0, Math.round((Date.now() - new Date(actualizado + ":00").getTime()) / 60000));
    if (min < 1) return "hace unos segundos";
    if (min === 1) return "hace 1 minuto";
    if (min < 60) return "hace " + min + " minutos";
    return "hace " + Math.round(min / 60) + " h";
  }

  const DATA_URLS = [
    "https://cdn.jsdelivr.net/gh/thiblahute/sudamericano-gam-2026@main/data.json",
    "data.json",
  ];

  function cargarDatos() {
    const estado = $("vacio-general");
    estado.textContent = "Cargando resultados…";
    estado.hidden = false;
    const p = DATA_URLS.reduce(
      (chain, url) => chain.catch(() => fetch(url, { cache: "no-store" }).then((r) => {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })),
      Promise.reject()
    );
    return p
      .then((r) => {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then((datos) => {
        if (D && datos.actualizado === D.actualizado) {
          estado.hidden = true;
          return false;
        }
        const primeraVez = !D;
        D = datos;
        PAISES = datos.paises;
        window.SITE_DATA = datos;
        if (primeraVez) {
          pintarMasthead();
          repintarFiltros();
          mostrarVista();
        } else {
          document.title = document.title.replace(/ \d+$/, "");
          repintarFiltros();
          refrescar();
        }
        return true;
      })
      .catch((e) => {
        console.error("No se pudo cargar data.json", e);
        estado.textContent = "No se pudieron cargar los resultados. Reintentando automáticamente…";
        return false;
      });
  }

  /* ---------- init ---------- */

  function init() {
    cargarDatos();

    selCategoria.addEventListener("change", repintarFiltros);
    buscar.addEventListener("input", refrescar);

    // click any column header to sort its table
    document.addEventListener("click", (e) => {
      const th = e.target.closest("thead th");
      if (th) ordenarTabla(th);
    });

    $("tab-general").addEventListener("click", () => { vista = "general"; mostrarVista(); });
    $("tab-aparatos").addEventListener("click", () => { vista = "aparatos"; mostrarVista(); });
    $("tab-medallero").addEventListener("click", () => { vista = "medallero"; mostrarVista(); });
  }

  init();
})();
