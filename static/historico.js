const NS = "http://www.w3.org/2000/svg";
const C = { naranja: "#f0a830", cian: "#3cc8dc", gris: "#9aa9b3", rojo: "#e5484d", azul: "#3c96ff", coral: "#f05a3c", verde: "#2ea078", mar: "#24586b" };
let zonas = [], zonaActual = null, criterios = {};

async function iniciar() {
  const [r, costaR] = await Promise.all([
    fetch("/api/historico/zonas").then((x) => x.json()),
    fetch("/api/historico/costa").then((x) => x.json()),
  ]);
  zonas = r.zonas; criterios = r.criterios;
  document.querySelectorAll(".umbral-m").forEach((e) => e.textContent = num(criterios.umbral_eslora_m));
  document.querySelectorAll(".umbral-mn").forEach((e) => e.textContent = num(criterios.distancia_conflicto_mn));
  $("#aviso-gfw").textContent = r.gfw_disponible ? "" : "Sin GFW_TOKEN solo se recopilarán los datos del mar y de Sentinel-2.";
  const pestanas = [{ id: "todos", nombre: "Todos" }, ...zonas];
  $("#zonas").innerHTML = pestanas.map((z) => `<button role="tab" aria-selected="false" data-zona="${z.id}">${z.nombre}</button>`).join("");
  document.querySelectorAll("#zonas button").forEach((b) => b.addEventListener("click", () => elegir(b.dataset.zona)));
  if ($("#mapa-zonas")) dibujarMapa(costaR.lineas, zonas);
  const inicial = location.hash.slice(1);
  elegir(pestanas.some((z) => z.id === inicial) ? inicial : zonas[0].id);
}

async function elegir(id) {
  zonaActual = id;
  history.replaceState(null, "", `#${id}`);
  document.querySelectorAll("#zonas button").forEach((b) => b.setAttribute("aria-selected", b.dataset.zona === id));
  document.querySelectorAll("#mapa-zonas .marca-zona").forEach((g) => g.classList.toggle("seleccionada", g.dataset.zona === id));
  const z = id === "todos" ? { nombre: "Todos", provincia: "Angola" } : zonas.find((x) => x.id === id);
  const d = await fetch(`/api/historico/series?zona=${encodeURIComponent(id)}`).then((x) => x.json());
  const hayDatos = d.meses.length && Object.keys(d.series).some((k) => k !== "estacion");
  $("#sin-datos").hidden = hayDatos;
  $("#panel").hidden = !hayDatos;
  if (typeof onHistoricoZonaCambiada === "function") onHistoricoZonaCambiada(id);
  if (!hayDatos) return;
  pintar(z, d);
}

// Mapa esquemático de la costa (sin mapas ni conexión externa): proyección equirectangular
// local centrada en la propia costa, igual que costa.py/_km() hacen para distancias.
function proyectarMapa(lineas, listaZonas) {
  const puntos = lineas.flat().concat(listaZonas.map((z) => [z.lon, z.lat]));
  const lons = puntos.map((p) => p[0]), lats = puntos.map((p) => p[1]);
  const lonMin = Math.min(...lons), lonMax = Math.max(...lons);
  const latMin = Math.min(...lats), latMax = Math.max(...lats);
  const coslat = Math.cos((latMin + latMax) / 2 * Math.PI / 180);
  const lonSpan = (lonMax - lonMin) * coslat || 1, latSpan = (latMax - latMin) || 1;
  const maxW = 220, maxH = 480, margen = 14;
  let w = maxW, h = w * (latSpan / lonSpan);
  if (h > maxH) { h = maxH; w = h * (lonSpan / latSpan); }
  const proy = (lon, lat) => [
    margen + (lon - lonMin) * coslat * (w - 2 * margen) / lonSpan,
    margen + (latMax - lat) * (h - 2 * margen) / latSpan,
  ];
  return { w: w + 2 * margen, h: h + 2 * margen, proy };
}

function dibujarMapa(lineas, listaZonas) {
  const cont = $("#mapa-zonas");
  cont.innerHTML = "";
  if (!lineas || !lineas.length) return;
  const { w, h, proy } = proyectarMapa(lineas, listaZonas);
  const svg = el("svg", { viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": "Mapa de la costa de Angola con las zonas de estudio" }, cont);
  lineas.forEach((linea) => {
    const d = linea.map(([lon, lat], i) => `${i ? "L" : "M"}${proy(lon, lat).join(" ")}`).join("");
    el("path", { d, fill: "none", stroke: C.mar, "stroke-width": "1.2" }, svg);
  });
  listaZonas.forEach((z) => {
    const [x, y] = proy(z.lon, z.lat);
    const g = el("g", { class: "marca-zona", "data-zona": z.id, tabindex: "0", role: "button", "aria-label": `Ver ${z.nombre}` }, svg);
    el("circle", { cx: x, cy: y, r: "5" }, g);
    el("text", { x: x + 7, y: y + 3 }, g).textContent = z.nombre;
    g.addEventListener("click", () => elegir(z.id));
    g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); elegir(z.id); } });
  });
}

const suma = (a) => (a || []).reduce((s, v) => s + (v || 0), 0);
const media = (a) => { const v = (a || []).filter((x) => x != null); return v.length ? v.reduce((s, x) => s + x, 0) / v.length : null; };

function pintar(z, d) {
  const s = d.series, fu = d.fuentes || {}, meses = d.meses;
  $("#nombre-zona").textContent = `${z.nombre} · ${z.provincia}`;
  $("#detalle-mes").hidden = true;
  $("#periodo").textContent = `Datos mensuales de ${fmtMes(meses[0])} a ${fmtMes(meses[meses.length - 1])}.`;

  const horas = suma(s.gfw_pesca_horas), horasG = suma(s.gfw_pesca_horas_mayor14);
  const mesesConflicto = (s.conflicto_barcos_mayor14_4mn || []).filter((v) => v > 0).length;
  const radarSin = suma(s.gfw_radar_sin_ais), radarCon = suma(s.gfw_radar_con_ais);
  const cajas = [
    { v: num(horas), t: "horas de pesca registradas por AIS", c: "var(--tinta)" },
    { v: horas ? `${num(100 * horasG / horas)} %` : "—", t: `de esas horas, de barcos de más de ${num(criterios.umbral_eslora_m)} m`, c: C.naranja },
    { v: num(mesesConflicto), t: `meses con barcos grandes a menos de ${num(criterios.distancia_conflicto_mn)} millas`, c: C.rojo },
    { v: radarSin + radarCon ? `${num(100 * radarSin / (radarSin + radarCon))} %` : "—", t: "de las detecciones de radar, sin AIS", c: C.coral },
    { v: s.mar_temperatura_c ? `${num(media(s.mar_temperatura_c), 1)} °C` : "—", t: "temperatura media del mar", c: C.mar },
  ];
  $("#resumen").innerHTML = cajas.map((k) => `<div class="cifra-caja" style="--c:${k.c}"><div class="valor">${k.v}</div><div class="etiqueta">${k.t}</div></div>`).join("");

  grafico("#g-conflicto", meses, [
    { n: "Barcos de más de 14 m a menos de 4 millas", v: s.conflicto_barcos_mayor14_4mn, f: fu.conflicto_barcos_mayor14_4mn, c: C.rojo, tipo: "barra" },
    { n: "Horas de pesca dentro de la franja (eje derecho)", v: s.conflicto_horas_mayor14_4mn, f: fu.conflicto_horas_mayor14_4mn, c: C.naranja, tipo: "linea", derecho: true },
  ], { alto: 200 });
  grafico("#g-pesca", meses, [
    { n: "Más de 14 m", v: s.gfw_pesca_horas_mayor14, f: fu.gfw_pesca_horas_mayor14, c: C.naranja },
    { n: "Menos de 14 m", v: s.gfw_pesca_horas_menor14, f: fu.gfw_pesca_horas_menor14, c: C.cian },
    { n: "Eslora desconocida", v: s.gfw_pesca_horas_eslora_desconocida, f: fu.gfw_pesca_horas_eslora_desconocida, c: C.gris },
  ], { apilado: true, tipo: "barra" });
  grafico("#g-radar", meses, [
    { n: "Con AIS", v: s.gfw_radar_con_ais, f: fu.gfw_radar_con_ais, c: C.azul },
    { n: "Sin AIS", v: s.gfw_radar_sin_ais, f: fu.gfw_radar_sin_ais, c: C.coral },
  ]);
  grafico("#g-eventos", meses, [
    { n: "Escalas en puerto", v: s.gfw_escalas_puerto, f: fu.gfw_escalas_puerto, c: C.verde },
    { n: "Encuentros", v: s.gfw_encuentros, f: fu.gfw_encuentros, c: C.naranja },
    { n: "Merodeo", v: s.gfw_merodeo, f: fu.gfw_merodeo, c: C.azul },
    { n: "Apagados de AIS", v: s.gfw_apagados_ais, f: fu.gfw_apagados_ais, c: C.coral },
  ]);
  grafico("#g-sst", meses, [{ n: "°C", v: s.mar_temperatura_c, f: fu.mar_temperatura_c, c: C.mar }], { decimales: 1, sinCero: true });
  grafico("#g-chl", meses, [{ n: "mg/m³", v: s.mar_clorofila_mg_m3, f: fu.mar_clorofila_mg_m3, c: C.verde }], { decimales: 1 });
  grafico("#g-s2", meses, [{ n: "Días útiles", v: s.s2_dias_utiles, f: fu.s2_dias_utiles, c: C.mar, tipo: "barra" }]);
}

// Muestra el valor exacto y la fuente de un mes concreto, al pulsar sobre un gráfico
function mostrarDetalleMes(mes, i, series) {
  const filas = series.filter((x) => x.v[i] != null)
    .map((x) => `<li><strong>${esc(x.n)}:</strong> ${num(x.v[i], 2)}${x.f && x.f[i] ? ` — fuente: ${esc(x.f[i])}` : ""}</li>`);
  const d = $("#detalle-mes");
  d.innerHTML = `<p class="titulo-mes">${esc(fmtMes(mes))}</p><ul>${filas.join("") || "<li>Sin datos este mes.</li>"}</ul>`;
  d.hidden = false;
}

function fmtMes(m) {
  const [a, mm] = m.split("-");
  return `${["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"][+mm - 1]} de ${a}`;
}

function el(tag, attrs, padre) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (padre) padre.appendChild(e);
  return e;
}

// Gráfico mensual sencillo: barras (apiladas o no) y líneas, con el cacimbo sombreado
function grafico(sel, meses, series, op = {}) {
  const cont = $(sel);
  cont.innerHTML = "";
  series = series.filter((x) => x.v && x.v.some((v) => v != null));
  if (!series.length) { cont.innerHTML = `<p class="sin-serie">Sin datos para esta zona. Puede que la fuente no se haya recopilado todavía.</p>`; return; }
  const W = Math.max(320, Math.round(cont.clientWidth || 600)), H = op.alto || 190, mi = 44, md = series.some((x) => x.derecho) ? 44 : 12, ms = 10, mb = 24;
  const ancho = (W - mi - md) / meses.length;
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": series.map((x) => x.n).join(", ") }, cont);
  meses.forEach((m, i) => { const mes = +m.slice(5, 7); if (mes >= 5 && mes <= 9) el("rect", { x: mi + i * ancho, y: ms, width: ancho, height: H - ms - mb, class: "cacimbo" }, svg); });

  const izq = series.filter((x) => !x.derecho), der = series.filter((x) => x.derecho);
  const maxDe = (lista, apilado) => {
    if (apilado) return Math.max(1e-9, ...meses.map((_, i) => lista.reduce((s, x) => s + (x.v[i] || 0), 0)));
    const vals = lista.flatMap((x) => x.v.filter((v) => v != null));
    return Math.max(1e-9, ...vals);
  };
  const minDe = (lista) => op.sinCero ? Math.min(...lista.flatMap((x) => x.v.filter((v) => v != null))) : 0;
  const escala = (lista, apilado) => {
    let lo = minDe(lista), hi = maxDe(lista, apilado);
    if (op.sinCero) { const r = hi - lo || 1; lo -= r * 0.1; hi += r * 0.1; }
    if (!op.decimales) hi = Math.max(hi, 3);
    return { lo, hi, y: (v) => H - mb - ((v - lo) / (hi - lo)) * (H - ms - mb) };
  };
  const eI = escala(izq, op.apilado), eD = der.length ? escala(der) : null;
  for (let k = 0; k <= 3; k++) {
    const v = eI.lo + (eI.hi - eI.lo) * k / 3, y = eI.y(v);
    el("line", { x1: mi, x2: W - md, y1: y, y2: y, class: "rejilla" }, svg);
    el("text", { x: mi - 6, y: y + 4, "text-anchor": "end", class: "eje" }, svg).textContent = num(v, op.decimales || 0);
    if (eD) { const vd = eD.lo + (eD.hi - eD.lo) * k / 3; el("text", { x: W - md + 6, y: y + 4, class: "eje" }, svg).textContent = num(vd); }
  }
  meses.forEach((m, i) => { if (m.endsWith("-01") && (W > 600 || +m.slice(0, 4) % 2 === 0)) el("text", { x: mi + i * ancho + 2, y: H - 6, class: "eje" }, svg).textContent = m.slice(0, 4); });

  const barras = izq.filter((x) => (x.tipo || op.tipo) === "barra");
  const acumulado = new Array(meses.length).fill(0);
  barras.forEach((x, j) => {
    meses.forEach((_, i) => {
      const v = x.v[i]; if (!v) return;
      const base = op.apilado ? acumulado[i] : 0;
      const bw = op.apilado ? ancho * 0.8 : ancho * 0.8 / barras.length;
      const bx = mi + i * ancho + ancho * 0.1 + (op.apilado ? 0 : j * bw);
      const y1 = eI.y(base + v), y0 = eI.y(base);
      el("rect", { x: bx, y: y1, width: Math.max(bw, 1), height: Math.max(y0 - y1, 0.5), fill: x.c }, svg);
      if (op.apilado) acumulado[i] += v;
    });
  });
  series.filter((x) => (x.tipo || op.tipo || "linea") === "linea").forEach((x) => {
    const e = x.derecho ? eD : eI;
    let d = "";
    x.v.forEach((v, i) => { if (v == null) return; d += `${d && x.v[i - 1] != null ? "L" : "M"}${(mi + (i + 0.5) * ancho).toFixed(1)} ${e.y(v).toFixed(1)}`; });
    el("path", { d, fill: "none", stroke: x.c, "stroke-width": 2 }, svg);
  });
  meses.forEach((m, i) => {
    const franja = el("rect", { x: mi + i * ancho, y: ms, width: ancho, height: H - ms - mb, class: "franja-mes", tabindex: "0", role: "button", "aria-label": `Ver datos de ${fmtMes(m)}` }, svg);
    franja.addEventListener("click", () => mostrarDetalleMes(m, i, series));
    franja.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); mostrarDetalleMes(m, i, series); } });
  });

  const ley = document.createElement("div");
  ley.className = "leyenda-g";
  ley.innerHTML = series.map((x) => `<span style="--c:${x.c}">${x.n}</span>`).join("");
  cont.appendChild(ley);
}

// Recopilación (solo existe en la página completa de histórico, no en la Galería)
if ($("#form-recopilar")) {
  $("#form-recopilar").addEventListener("submit", async (e) => {
    e.preventDefault();
    const datos = new FormData(e.target);
    datos.set("forzar", $("#forzar").checked);
    const r = await fetch("/api/historico/recopilar", { method: "POST", body: datos });
    if (!r.ok) { const j = await r.json().catch(() => ({})); alert(j.detail || "No se pudo iniciar la recopilación."); return; }
    seguir();
  });
  fetch("/api/historico/progreso").then((x) => x.json()).then((p) => { if (p.en_marcha) seguir(); });
}

async function seguir() {
  $("#registro").hidden = false;
  $("#boton-recopilar").disabled = true;
  $("#boton-recopilar").textContent = "Recopilando…";
  const p = await fetch("/api/historico/progreso").then((x) => x.json());
  $("#registro").textContent = p.mensajes.join("\n");
  if (p.en_marcha) { setTimeout(seguir, 3000); return; }
  $("#boton-recopilar").disabled = false;
  $("#boton-recopilar").textContent = "Recopilar datos";
  if (zonaActual) elegir(zonaActual);
}

window.HistoricoVista = { iniciar };
