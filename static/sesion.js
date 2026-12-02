// Compartido por todas las páginas: muestra los enlaces solo-admin, conecta el botón de
// salir y rellena el avatar con la inicial del usuario conectado.
fetch("/api/yo").then((r) => (r.ok ? r.json() : null)).then((u) => {
  if (!u) return;
  if (u.rol === "admin") document.querySelectorAll("[data-solo-admin]").forEach((e) => (e.hidden = false));
  const avatar = document.getElementById("avatar-iniciales");
  if (avatar && u.username) avatar.textContent = u.username.charAt(0).toUpperCase();
}).catch(() => {});

document.querySelectorAll("[data-logout]").forEach((b) => b.addEventListener("click", async () => {
  await fetch("/api/logout", { method: "POST" });
  location.href = "/login";
}));

// Cuenta de usuarios con sesión activa, mostrada en la cabecera: se pide al cargar y se
// refresca cada 30 s. No hace nada si la página no tiene el indicador (por ejemplo, /login).
async function actualizarSesionesActivas() {
  const el = document.getElementById("sesiones-activas");
  if (!el) return;
  try {
    const r = await fetch("/api/sesiones/activas").then((x) => x.json());
    document.getElementById("sesiones-activas-n").textContent = r.activas;
    el.hidden = false;
  } catch (e) {}
}
actualizarSesionesActivas();
setInterval(actualizarSesionesActivas, 30000);

// Diálogo para cambiar la propia contraseña, abierto desde el botón de la cabecera.
document.querySelectorAll("[data-abrir-contrasena]").forEach((b) => b.addEventListener("click", () => {
  const dialogo = document.getElementById("dialogo-contrasena");
  document.getElementById("error-contrasena").hidden = true;
  document.getElementById("form-contrasena").reset();
  dialogo.showModal();
}));

document.querySelectorAll("[data-cerrar-contrasena]").forEach((b) => b.addEventListener("click", () => {
  document.getElementById("dialogo-contrasena").close();
}));

const formContrasena = document.getElementById("form-contrasena");
if (formContrasena) {
  formContrasena.addEventListener("submit", async (e) => {
    e.preventDefault();
    const error = document.getElementById("error-contrasena");
    error.hidden = true;
    if (document.getElementById("nueva").value !== document.getElementById("confirmar").value) {
      error.textContent = "Las contraseñas nuevas no coinciden.";
      error.hidden = false;
      return;
    }
    const datos = new FormData(e.target);
    const r = await fetch("/api/yo/password", { method: "POST", body: datos });
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      error.textContent = j.detail || "No se pudo cambiar la contraseña.";
      error.hidden = false;
      return;
    }
    e.target.reset();
    document.getElementById("dialogo-contrasena").close();
  });
}
