const $ = (s) => document.querySelector(s);
const formulario = $("#formulario");
const archivo = $("#archivo");
const zona = $("#zona-subida");
const boton = $("#boton");
let ultimo = null;

const TIPOS = { barco: "Barco", puerto: "Puerto", barco_radar: "Radar" };
const fmt = (n, d = 1) => (n == null ? "—" : Number(n).toLocaleString("es-ES", { maximumFractionDigits: d, minimumFractionDigits: d }));

// Estado del servicio: qué detectores y opciones están disponibles
fetch("/api/estado").then((r) => r.json()).then((e) => {
  $("#version").textContent = `Versión ${e.version}`;
  const gfw = e.detectores.find((d) => d.id === "gfw");
  if (gfw && !gfw.disponible) {
    $("#usar_gfw").disabled = true;
    $("#ayuda-gfw").textContent = `No disponible: ${gfw.motivo}.`;
  }
  if (!e.ia_disponible) {
    $("#usar_llm").disabled = true;
    $("#ayuda-llm").textContent = "No disponible: falta ANTHROPIC_API_KEY en la configuración.";
  }
  const aereo = e.detectores.find((d) => d.id === "aereo");
  if (aereo && !aereo.disponible) mostrarError(`El detector aéreo no está listo: ${aereo.motivo}`);
}).catch(() => {});

// Selección y arrastre de archivo
function elegido() {
  const f = archivo.files[0];
  if (!f) return;
  $("#zona-titulo").textContent = f.name;
  $("#zona-ayuda").textContent = `${(f.size / 1048576).toLocaleString("es-ES", { maximumFractionDigits: 1 })} MB. Pulsa para cambiarla.`;
  zona.classList.add("lista");
  $("#error-archivo").hidden = true;
}
archivo.addEventListener("change", elegido);
["dragenter", "dragover"].forEach((t) => zona.addEventListener(t, (e) => { e.preventDefault(); zona.classList.add("sobre"); }));
["dragleave", "drop"].forEach((t) => zona.addEventListener(t, (e) => { e.preventDefault(); zona.classList.remove("sobre"); }));
zona.addEventListener("drop", (e) => {
  if (e.dataTransfer.files.length) { archivo.files = e.dataTransfer.files; elegido(); }
});

$("#confianza").addEventListener("input", (e) => {
  $("#confianza-valor").textContent = fmt(e.target.value, 2);
});

function mostrarError(texto) {
  const p = $("#error-archivo");
  p.textContent = texto;
  p.hidden = false;
}

// Envío
formulario.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!archivo.files[0]) { mostrarError("Elige una imagen antes de analizar."); archivo.focus(); return; }
  const datos = new FormData(formulario);
  datos.set("usar_gfw", $("#usar_gfw").checked);
  datos.set("usar_llm", $("#usar_llm").checked);
  datos.set("usar_ambiente", $("#usar_ambiente").checked);
  for (const k of ["norte", "sur", "este", "oeste"]) if (!$("#" + k).value) datos.delete(k);
  const lim = ["norte", "sur", "este", "oeste"].map((k) => $("#" + k).value).filter(Boolean).length;
  if (lim > 0 && lim < 4) { mostrarError("Para georreferenciar hacen falta los cuatro bordes: norte, sur, este y oeste."); return; }
  if (!$("#gsd_m").value) datos.delete("gsd_m");

  boton.disabled = true;
  boton.textContent = "Analizando…";
  $("#barrido").hidden = false;
  $("#vacio").hidden = true;
  try {
    const r = await fetch("/api/analizar", { method: "POST", body: datos });
    let j;
    try { j = await r.json(); } catch { throw new Error(`El servicio ha tenido un error interno (código ${r.status}). Revisa la ventana donde se está ejecutando.`); }
    if (!r.ok) throw new Error(j.detail || "El servicio no ha podido analizar la imagen.");
    ultimo = j;
    pintar(j);
  } catch (err) {
    mostrarError(err.message);
    if (!ultimo) $("#vacio").hidden = false;
  } finally {
    boton.disabled = false;
    boton.textContent = "Detectar barcos";
    $("#barrido").hidden = true;
  }
});

// Resultados
function pintar(j) {
  const img = $("#imagen");
  img.src = `data:image/jpeg;base64,${j.imagen_anotada}`;
  img.alt = `Imagen ${j.escena.archivo} con las detecciones marcadas`;
  img.hidden = false;
  $("#controles-visor").hidden = false;
  document.querySelectorAll(".conmutador button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.vista === "anotada"));

  const r = j.recuento;
  const leyenda = [];
  if (r.mayor_14m) leyenda.push(`<span style="--c:#f0a830">Más de ${j.criterios.umbral_eslora_m} m</span>`);
  if (r.menor_14m) leyenda.push(`<span style="--c:#3cc8dc">Menos de ${j.criterios.umbral_eslora_m} m</span>`);
  if (r.sin_clasificar) leyenda.push(`<span style="--c:#f0a830">Barco sin medir</span>`);
  if (r.conflictos) leyenda.push(`<span style="--c:#e5484d">Conflicto</span>`);
  if (r.puertos) leyenda.push(`<span style="--c:#2ea078">Puerto</span>`);
  if (r.radar_con_ais != null) leyenda.push(`<span style="--c:#3c96ff">Radar con AIS</span>`, `<span style="--c:#f05a3c">Radar sin AIS</span>`);
  $("#leyenda").innerHTML = leyenda.join("");

  const u = j.criterios.umbral_eslora_m, mn = j.criterios.distancia_conflicto_mn;
  const cajas = [
    { v: r.barcos, t: "barcos detectados", c: "var(--tinta)" },
    { v: r.mayor_14m, t: `de más de ${fmt(u, 0)} m`, c: "#f0a830" },
    { v: r.menor_14m, t: `de menos de ${fmt(u, 0)} m`, c: "#3cc8dc" },
    { v: r.conflictos, t: `grandes a menos de ${fmt(mn, 0)} millas`, c: "#e5484d" },
  ];
  if (r.radar_con_ais != null) cajas.push({ v: r.radar_con_ais + r.radar_sin_ais, t: "vistos por el radar de GFW", c: "#3c96ff" });
  $("#cifras").innerHTML = cajas.map((k) => `<div class="cifra-caja" style="--c:${k.c}"><div class="valor">${k.v.toLocaleString("es-ES")}</div><div class="etiqueta">${esc(k.t)}</div></div>`).join("");

  const partes = [];
  if (j.longitud_barcos_m) partes.push(`Eslora mediana de ${fmt(j.longitud_barcos_m.mediana)} m (entre ${fmt(j.longitud_barcos_m.min)} y ${fmt(j.longitud_barcos_m.max)} m).`);
  if (r.cerca_del_umbral) partes.push(`${r.cerca_del_umbral} con eslora cerca de ${fmt(u, 0)} m: clasificación dudosa.`);
  if (r.en_puerto) partes.push(`${r.en_puerto} dentro de zona portuaria (no cuentan como conflicto).`);
  if (r.varados_en_tierra) partes.push(`${r.varados_en_tierra} varados en tierra.`);
  if (r.coinciden_con_gfw) partes.push(`${r.coinciden_con_gfw} con posible coincidencia en el radar de GFW.`);
  if (j.criterios.linea_costa) partes.push(`Línea de costa: ${j.criterios.linea_costa} (precisión ~${fmt(j.criterios.precision_costa_m, 0)} m).`);
  partes.push(`Analizada en ${fmt(j.tiempo_s)} s.`);
  $("#detalle").textContent = partes.join(" ");

  const e = j.escena;
  const res = e.resolucion_m_px
    ? `${fmt(e.resolucion_m_px, 2)} m/píxel (${{ georreferencia: "leída del GeoTIFF", limites: "calculada a partir de las coordenadas", usuario: "indicada a mano" }[e.origen_resolucion] || ""})`
    : "desconocida";
  const pasos = [
    { nivel: e.resolucion_m_px ? "ok" : "aviso", titulo: "Imagen", texto: `${e.ancho_px.toLocaleString("es-ES")} × ${e.alto_px.toLocaleString("es-ES")} píxeles. Resolución ${res}. ${e.georreferenciada ? "Con coordenadas." : "Sin coordenadas."}` },
    { nivel: j.calidad.apta ? "ok" : "aviso", titulo: "Calidad", texto: j.calidad.apta ? `Apta para el análisis (contraste ${fmt(j.calidad.contraste)}, ${fmt(j.calidad.pct_blanco)} % de zonas blancas).` : j.calidad.problemas.join("; ") + "." },
    ...j.plan.map((p) => ({ nivel: p.nivel, titulo: p.nombre, texto: p.aplica ? `${p.motivo} ${p.detecciones} resultados.` : `No se usa. ${p.motivo}` })),
  ];
  $("#pasos").innerHTML = pasos.map((p) => `<li data-nivel="${p.nivel}"><span class="titulo">${esc(p.titulo)}</span><span class="texto">${esc(p.texto)}</span></li>`).join("");

  const a = j.ambiente || {};
  const filasAmb = [];
  if (a.estacion) filasAmb.push(["Estación", a.estacion]);
  const sst = a.temperatura_mar, chl = a.clorofila, col = a.color_agua_imagen;
  if (sst) filasAmb.push(["Temperatura del mar", sst.valor != null ? `${fmt(sst.valor)} °C (dato del ${sst.fecha_dato}, ${sst.producto})` : `No disponible: ${sst.error}`]);
  if (chl) filasAmb.push(["Clorofila (color del agua)", chl.valor != null ? `${fmt(chl.valor, 2)} mg/m³: ${chl.interpretacion} (dato del ${chl.fecha_dato})` : `No disponible: ${chl.error}`]);
  if (col) filasAmb.push(["Color en la imagen", col.hex ? `<span class="muestra-color" style="background:${col.hex}"></span>${esc(col.categoria)}` : `No disponible: ${col.error}`, true]);
  if (a.nota) filasAmb.push(["Nota", a.nota]);
  $("#ambiente").hidden = !filasAmb.length;
  $("#lista-ambiente").innerHTML = filasAmb.map(([k, v, html]) => `<dt>${esc(k)}</dt><dd>${html ? v : esc(v)}</dd>`).join("");

  $("#avisos").hidden = !j.avisos.length;
  $("#avisos").innerHTML = j.avisos.map((a) => `<p>${esc(a)}</p>`).join("");
  $("#interpretacion").hidden = !j.interpretacion;
  $("#texto-ia").textContent = j.interpretacion || "";

  const filas = j.detecciones.slice(0, 500);
  $("#resumen-tabla").textContent = `Ver las detecciones (${j.detecciones.length.toLocaleString("es-ES")}${j.detecciones.length > 500 ? ", se muestran las 500 primeras" : ""})`;
  const tamano = (d) => d.categoria === "mayor_14m" ? `más de ${fmt(u, 0)} m` : d.categoria === "menor_14m" ? `menos de ${fmt(u, 0)} m` : "—";
  const gfwTxt = (d) => d.gfw && Object.keys(d.gfw).length ? `${d.gfw.con_ais ? "con AIS" : "sin AIS"}${d.gfw.nombre ? ": " + d.gfw.nombre : ""} (${fmt(d.gfw.distancia_km, 1)} km)` : (d.con_ais === true ? "con AIS" : d.con_ais === false ? "sin AIS" : "—");
  $("#tabla").innerHTML = `<thead><tr><th>#</th><th>Tipo</th><th>Eslora (m)</th><th>Tamaño</th><th>Distancia a costa (mn)</th><th>Situación</th><th>Conflicto</th><th>Confianza</th><th>Latitud</th><th>Longitud</th><th>GFW / AIS</th></tr></thead><tbody>` +
    filas.map((d, i) => {
      const sit = d.en_puerto ? "en puerto" : d.en_tierra ? "varado en tierra" : d.distancia_costa_mn != null ? "en el agua" : "—";
      return `<tr class="${d.conflicto ? "conflicto" : ""}"><td>${i + 1}</td><td>${esc(TIPOS[d.clase] || d.clase)}</td><td>${fmt(d.longitud_m)}${d.cerca_umbral ? " (dudoso)" : ""}</td><td>${tamano(d)}</td><td>${d.distancia_costa_mn != null ? fmt(d.distancia_costa_mn, 2) : "—"}</td><td>${sit}</td><td>${d.conflicto ? "Sí" : d.conflicto === false ? "No" : "—"}</td><td>${d.confianza != null ? fmt(d.confianza, 2) : "—"}</td><td>${d.lat != null ? d.lat.toFixed(5) : "—"}</td><td>${d.lon != null ? d.lon.toFixed(5) : "—"}</td><td>${esc(gfwTxt(d))}</td></tr>`;
    }).join("") + "</tbody>";

  $("#resultado").hidden = false;
}

function esc(t) {
  return String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

// Controles del visor
document.querySelectorAll(".conmutador button").forEach((b) => b.addEventListener("click", () => {
  if (!ultimo) return;
  document.querySelectorAll(".conmutador button").forEach((x) => x.setAttribute("aria-pressed", x === b));
  $("#imagen").src = `data:image/jpeg;base64,${b.dataset.vista === "anotada" ? ultimo.imagen_anotada : ultimo.imagen_original}`;
}));
$("#zoom").addEventListener("click", (e) => {
  const activo = $("#lienzo").classList.toggle("zoom");
  e.target.setAttribute("aria-pressed", activo);
  e.target.textContent = activo ? "Ajustar a la pantalla" : "Ver a tamaño real";
});

// Descargas
function descargar(nombre, contenido, tipo) {
  const url = URL.createObjectURL(new Blob([contenido], { type: tipo }));
  const a = Object.assign(document.createElement("a"), { href: url, download: nombre });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
document.querySelectorAll("[data-descarga]").forEach((b) => b.addEventListener("click", () => {
  if (!ultimo) return;
  const base = (ultimo.escena.archivo || "imagen").replace(/\.[^.]+$/, "");
  const tipo = b.dataset.descarga;
  if (tipo === "geojson") descargar(`${base}_farol.geojson`, JSON.stringify(ultimo.geojson, null, 2), "application/geo+json");
  if (tipo === "grafo") descargar(`${base}_grafo_orca.json`, JSON.stringify(ultimo.grafo, null, 2), "application/json");
  if (tipo === "csv") {
    const cols = ["clase", "detector", "confianza", "longitud_m", "categoria", "cerca_umbral", "distancia_costa_mn", "en_tierra", "en_puerto", "conflicto", "lat", "lon", "x", "y", "fecha", "con_ais"];
    const csv = [cols.join(",")].concat(ultimo.detecciones.map((d) => cols.map((c) => d[c] ?? "").join(","))).join("\n");
    const amb = ultimo.geojson.properties;
    const extra = ["estacion", "temperatura_mar_c", "clorofila_mg_m3", "color_agua_hex"];
    const csv2 = [cols.concat(["gfw_con_ais", "gfw_nombre", "gfw_bandera"], extra).join(",")].concat(ultimo.detecciones.map((d) => cols.map((c) => d[c] ?? "").concat([d.gfw?.con_ais ?? "", d.gfw?.nombre ?? "", d.gfw?.bandera ?? ""], extra.map((k) => amb[k] ?? "")).map((v) => `"${String(v).replace(/"/g, '""')}"`).join(","))).join("\n");
    descargar(`${base}_detecciones.csv`, csv2, "text/csv");
  }
  if (tipo === "imagen") {
    const bin = atob(ultimo.imagen_anotada);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    descargar(`${base}_farol.jpg`, bytes, "image/jpeg");
  }
}));
