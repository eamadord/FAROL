// Compartido entre historico.js y galeria.js, para poder cargar los dos en la misma página.
const $ = (s) => document.querySelector(s);
const num = (v, d = 0) => (v == null ? "—" : Number(v).toLocaleString("es-ES", { maximumFractionDigits: d, minimumFractionDigits: d }));
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
