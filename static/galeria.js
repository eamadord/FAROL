const TIPOS = { barco: "Barco", puerto: "Puerto", barco_radar: "Radar" };

let analisisGaleria = [];
let zonasHistorico = null;
let detalleCache = new Map();

// Compara "Lugar" de un análisis con el nombre de una zona ignorando mayúsculas y acentos
// (p. ej. "n'zeto" == "N'zeto"), sin necesitar coincidencia exacta de cadena.
const normalizarLugar = (t) => (t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

async function iniciar() {
  const r = await fetch("/api/galeria").then((x) => x.json());
  analisisGaleria = r.analisis;
  $("#sin-analisis").hidden = analisisGaleria.length > 0;
  $("#lista-galeria").innerHTML = analisisGaleria.map((a) => `
    <li><button type="button" data-id="${esc(a.id)}">
      <span class="titulo">${esc(a.nombre_archivo || a.id)}</span>
      <span class="meta">${esc(a.lugar || "")} ${a.fecha_imagen ? "· " + esc(a.fecha_imagen) : ""}</span>
    </button></li>`).join("");
  $("#lista-galeria").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => seleccionar(b.dataset.id)));
  if (analisisGaleria.length) seleccionar(analisisGaleria[0].id);
}

async function cargarZonasHistorico() {
  if (!zonasHistorico) {
    zonasHistorico = (await fetch("/api/historico/zonas").then((x) => x.json())).zonas;
  }
  return zonasHistorico;
}

function detalleDe(id) {
  if (!detalleCache.has(id)) {
    detalleCache.set(id, fetch(`/api/galeria/${encodeURIComponent(id)}`).then((x) => x.json()));
  }
  return detalleCache.get(id);
}

async function seleccionar(id) {
  document.querySelectorAll("#lista-galeria button").forEach((b) => b.setAttribute("aria-current", b.dataset.id === id));
  const entrada = await fetch(`/api/galeria/${encodeURIComponent(id)}`).then((x) => x.json());
  const j = entrada.resultado;
  const panel = $("#detalle-analisis");
  panel.hidden = false;

  $("#da-titulo").textContent = entrada.nombre_archivo || entrada.id;
  $("#da-meta").textContent = `${entrada.lugar ? entrada.lugar + " · " : ""}${entrada.fecha_imagen || "fecha desconocida"} · guardado el ${entrada.creado}`;

  const ref = $("#da-referencia");
  if (entrada.fuente_url || entrada.fuente_atribucion) {
    ref.hidden = false;
    const partes = [];
    if (entrada.fuente) partes.push(esc(entrada.fuente));
    if (entrada.fuente_url) partes.push(`<a href="${esc(entrada.fuente_url)}" target="_blank" rel="noopener">${esc(entrada.fuente_url)}</a>`);
    if (entrada.fuente_atribucion) partes.push(esc(entrada.fuente_atribucion));
    $("#da-referencia-texto").innerHTML = partes.join(" — ");
  } else {
    ref.hidden = true;
  }

  $("#da-overlay").hidden = true;
  $("#da-overlay-error").hidden = true;
  const pareceImagen = entrada.fuente_url && /\.(jpe?g|png|gif|webp|tiff?|bmp)(\?|#|$)/i.test(entrada.fuente_url);
  $("#da-ver-overlay").hidden = !pareceImagen;
  $("#da-ver-overlay").onclick = () => mostrarOverlay(entrada.fuente_url, j);

  const rec = j.recuento || {};
  const cajas = [
    { v: rec.barcos ?? 0, t: "barcos detectados" },
    { v: rec.mayor_14m ?? 0, t: "de más de 14 m" },
    { v: rec.conflictos ?? 0, t: "en conflicto" },
    { v: rec.puertos ?? 0, t: "puertos" },
  ];
  $("#da-cifras").innerHTML = cajas.map((k) => `<div class="cifra-caja"><div class="valor">${k.v}</div><div class="etiqueta">${esc(k.t)}</div></div>`).join("");

  const dets = (j.detecciones || []).slice(0, 500);
  $("#da-detecciones").innerHTML = dets.map((d, i) => `
    <tr><td>${i + 1}</td><td>${esc(TIPOS[d.clase] || d.clase)}</td><td>${num(d.longitud_m, 1)}</td>
    <td>${d.confianza != null ? num(d.confianza, 2) : "—"}</td>
    <td>${d.lat != null ? d.lat.toFixed(5) : "—"}</td><td>${d.lon != null ? d.lon.toFixed(5) : "—"}</td></tr>`).join("");
}

// Dibuja la imagen de referencia con las detecciones superpuestas, sin guardar nunca los
// píxeles: la imagen se pide en directo al enlace de origen, y las formas salen de las
// coordenadas ya guardadas (igual que servicio.py:_anotar() dibuja la vista en directo).
function mostrarOverlay(url, j) {
  const escena = j.escena || {};
  const anchoPx = escena.ancho_px, altoPx = escena.alto_px, gsd = escena.resolucion_m_px;
  const panel = $("#da-overlay"), img = $("#da-img"), svg = $("#da-svg"), error = $("#da-overlay-error");
  error.hidden = true;
  if (!anchoPx || !altoPx) { panel.hidden = true; error.hidden = false; return; }
  const grosor = Math.max(1, anchoPx / 400);
  const formas = (j.detecciones || []).map((d) => {
    if (d.poligono_px && d.poligono_px.length) {
      const puntos = d.poligono_px.map((p) => p.join(",")).join(" ");
      return `<polygon points="${puntos}" fill="none" stroke="#e5484d" stroke-width="${grosor}"/>`;
    }
    if (d.x != null && d.y != null && d.precision_m && gsd) {
      const r = d.precision_m / gsd / 2;
      return `<circle cx="${d.x}" cy="${d.y}" r="${r}" fill="none" stroke="#3c96ff" stroke-width="${grosor}"/>`;
    }
    return "";
  }).join("");
  svg.setAttribute("viewBox", `0 0 ${anchoPx} ${altoPx}`);
  svg.innerHTML = formas;
  img.onerror = () => { panel.hidden = true; error.hidden = false; };
  img.onload = () => { panel.hidden = false; };
  img.src = url;
}

// Selector "Imágenes analizadas" / "Histórico": el histórico reutiliza historico.js,
// y solo se inicializa la primera vez que se abre esa pestaña.
let historicoIniciado = false;
function cambiarModoGaleria(modo) {
  $("#selector-modo").value = modo;
  $("#modo-imagenes").hidden = modo !== "imagenes";
  $("#modo-historico").hidden = modo !== "historico";
  if (modo === "historico" && !historicoIniciado) {
    historicoIniciado = true;
    window.HistoricoVista.iniciar();
  }
}
$("#selector-modo").addEventListener("change", (e) => cambiarModoGaleria(e.target.value));

// Dentro del panel Histórico de la Galería: lista los análisis de imagen guardados cuya
// "Lugar" coincide con la zona elegida (o todos, bajo "Todos"). El recuento de detecciones
// se pide bajo demanda a /api/galeria/{id} (no viene en el listado resumido) para no
// bloquear el renderizado inicial de la lista.
let coincidenciasHistorico = [];

async function onHistoricoZonaCambiada(id) {
  const zonas = await cargarZonasHistorico();
  const zona = id === "todos" ? null : zonas.find((z) => z.id === id);
  coincidenciasHistorico = id === "todos"
    ? analisisGaleria
    : analisisGaleria.filter((a) => normalizarLugar(a.lugar) === normalizarLugar(zona && zona.nombre));
  renderizarCatalogoHistorico();
}

// Aplica los filtros de fecha/lugar (además de la zona ya elegida) sobre coincidenciasHistorico
// y vuelve a pintar la lista. Se llama al cambiar de zona y al editar cualquier filtro.
function renderizarCatalogoHistorico() {
  const desde = $("#filtro-desde").value;
  const hasta = $("#filtro-hasta").value;
  const lugarTexto = normalizarLugar($("#filtro-lugar").value);
  const filtradas = coincidenciasHistorico.filter((a) => {
    if (desde && (!a.fecha_imagen || a.fecha_imagen < desde)) return false;
    if (hasta && (!a.fecha_imagen || a.fecha_imagen > hasta)) return false;
    if (lugarTexto && !normalizarLugar(a.lugar).includes(lugarTexto)) return false;
    return true;
  });
  $("#sin-analisis-historico").hidden = filtradas.length > 0;
  const lista = $("#lista-analisis-historico");
  lista.innerHTML = filtradas.map((a) => `
    <li><button type="button" data-id="${esc(a.id)}">
      <span class="titulo">${esc(a.nombre_archivo || a.id)}</span>
      <span class="meta">${a.fecha_imagen ? esc(a.fecha_imagen) + " · " : ""}<span data-resumen-id="${esc(a.id)}">cargando detecciones…</span></span>
    </button></li>`).join("");
  lista.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
    cambiarModoGaleria("imagenes");
    seleccionar(b.dataset.id);
  }));
  filtradas.forEach(async (a) => {
    const entrada = await detalleDe(a.id);
    const rec = (entrada.resultado && entrada.resultado.recuento) || {};
    const span = lista.querySelector(`[data-resumen-id="${CSS.escape(a.id)}"]`);
    if (span) span.textContent = `${rec.barcos ?? 0} barcos detectados`;
  });
}
["filtro-desde", "filtro-hasta", "filtro-lugar"].forEach((id) => $(`#${id}`).addEventListener("input", renderizarCatalogoHistorico));

iniciar();
