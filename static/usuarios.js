const $ = (s) => document.querySelector(s);

async function iniciar() {
  const yo = await fetch("/api/yo").then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (!yo || yo.rol !== "admin") { $("#aviso-no-admin").hidden = false; return; }
  $("#zona-admin").hidden = false;
  await listar();
}

async function listar() {
  const r = await fetch("/api/usuarios");
  const j = await r.json();
  $("#lista-usuarios").innerHTML = j.usuarios.map((u) => `
    <tr>
      <td>${esc(u.username)}</td>
      <td>${esc(u.rol)}</td>
      <td>${esc(u.creado)}</td>
      <td><button type="button" class="enlace" data-eliminar="${esc(u.username)}">Eliminar</button></td>
    </tr>`).join("");
  $("#lista-usuarios").querySelectorAll("[data-eliminar]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm(`¿Eliminar la cuenta «${b.dataset.eliminar}»?`)) return;
    await fetch(`/api/usuarios/${encodeURIComponent(b.dataset.eliminar)}`, { method: "DELETE" });
    listar();
  }));
}

$("#form-crear").addEventListener("submit", async (e) => {
  e.preventDefault();
  const error = $("#error-crear");
  error.hidden = true;
  const datos = new FormData(e.target);
  const r = await fetch("/api/usuarios", { method: "POST", body: datos });
  if (!r.ok) {
    const j = await r.json().catch(() => ({}));
    error.textContent = j.detail || "No se pudo crear la cuenta.";
    error.hidden = false;
    return;
  }
  e.target.reset();
  listar();
});

function esc(t) {
  return String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

iniciar();
