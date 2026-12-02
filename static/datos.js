const TAM_PAGINA = 50;
let pagina = 1;

async function cargarFiltros() {
  const [zonasR, tiposR] = await Promise.all([
    fetch("/api/historico/zonas").then((r) => r.json()),
    fetch("/api/historico/puntos/tipos").then((r) => r.json()),
  ]);
  const selZona = $("#f-zona");
  zonasR.zonas.forEach((z) => selZona.insertAdjacentHTML("beforeend", `<option value="${esc(z.id)}">${esc(z.nombre)}</option>`));
  const selTipo = $("#f-tipo");
  Object.entries(tiposR.tipos).forEach(([id, etiqueta]) =>
    selTipo.insertAdjacentHTML("beforeend", `<option value="${esc(id)}">${esc(etiqueta)}</option>`));
}

function filtrosActuales() {
  const datos = new FormData($("#form-filtros"));
  const params = new URLSearchParams();
  for (const [k, v] of datos.entries()) if (v) params.set(k, v);
  return params;
}

function formatearPosicion(p) {
  return p.lat != null && p.lon != null ? `${p.lat.toFixed(4)}, ${p.lon.toFixed(4)}` : "—";
}

async function cargarPuntos() {
  const params = filtrosActuales();
  $("#enlace-exportar").href = `/api/historico/puntos/exportar?${params}`;
  params.set("pagina", pagina);
  params.set("tam_pagina", TAM_PAGINA);
  const r = await fetch(`/api/historico/puntos?${params}`).then((x) => x.json());
  const filas = r.puntos;
  $("#filas-puntos").innerHTML = filas.map((p) => `
    <tr>
      <td>${esc(p.zona)}</td><td>${esc(p.tipo)}</td><td>${esc(p.fecha || p.mes)}</td>
      <td>${formatearPosicion(p)}</td><td>${esc(p.vessel_id || "—")}</td>
      <td>${p.valor != null ? num(p.valor, 2) + (p.unidad ? " " + esc(p.unidad) : "") : "—"}</td>
      <td>${esc(p.fuente || "")}</td>
    </tr>`).join("");
  $("#sin-puntos").hidden = filas.length > 0;
  const totalPaginas = Math.max(1, Math.ceil(r.total / TAM_PAGINA));
  $("#texto-pagina").textContent = `Página ${pagina} de ${totalPaginas} (${r.total} puntos)`;
  $("#pagina-anterior").disabled = pagina <= 1;
  $("#pagina-siguiente").disabled = pagina >= totalPaginas;
  $("#resumen-datos").textContent = `${r.total} puntos encontrados.`;
}

$("#form-filtros").addEventListener("input", () => { pagina = 1; cargarPuntos(); });
$("#pagina-anterior").addEventListener("click", () => { if (pagina > 1) { pagina--; cargarPuntos(); } });
$("#pagina-siguiente").addEventListener("click", () => { pagina++; cargarPuntos(); });

(async function iniciar() {
  await cargarFiltros();
  await cargarPuntos();
})();
