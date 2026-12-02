const form = document.querySelector("#form-login");
const error = document.querySelector("#error-login");

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  error.hidden = true;
  const datos = new FormData(form);
  try {
    const r = await fetch("/api/login", { method: "POST", body: datos });
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      throw new Error(j.detail || "No se pudo iniciar sesión.");
    }
    const destino = new URLSearchParams(location.search).get("destino");
    location.href = destino && destino.startsWith("/") ? destino : "/";
  } catch (err) {
    error.textContent = err.message;
    error.hidden = false;
  }
});
