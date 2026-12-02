# Design

## Context

See `proposal.md` — *Why* for motivation. Relevant current state:

- `Dockerfile`/`docker-compose.yml` already run FAROL on port 8025, but `docker-compose.yml` publishes it as `"8025:8025"` (all interfaces) with no proxy in front and no TLS.
- `.env` (containing a real `GFW_TOKEN`) and `bd/*.sqlite` are committed to git; there is no `.gitignore`.
- The historico recopilación pipeline (`farol/historico/fuente_gfw.py`, `fuente_mar.py`, `fuente_s2.py`) fetches granular, position-level data from Global Fishing Watch, NOAA ERDDAP and Copernicus, but every `recopilar_*`/`_agregar_*` function immediately collapses it into monthly sums and discards the individual records — only `actividad_barcos` (vessel × zone × month totals, no position) and the monthly `mensual` table survive. There is no storage or query path for the underlying points today.
- The web UI follows a consistent per-page pattern: a FastAPI route serves a static HTML page, a dedicated `static/<pagina>.js` drives it, `static/comun.js` provides small shared helpers (`$`, `num`, `esc`), and every page repeats the same header/nav markup (see `static/galeria.html`, `static/historico.html`). All routes and `/api/*` endpoints sit behind the global `requiere_login` dependency already in `app.py`.

## Goals / Non-Goals

**Goals:**
- Make the existing Docker setup safe to expose on a real server behind Caddy, on the domain already chosen by the user (`farol.skai.etsisi.upm.es`).
- Stop versioning secrets and local data in git going forward.
- Let a logged-in user browse and filter the individual discrete records behind the historico aggregates, from a new page, without changing any existing aggregate behavior (CSV/grafo exports, charts) or its current output.

**Non-Goals:**
- Containerizing or otherwise managing Caddy itself (the user already runs/configures it as a host-level service; this change only adds the `Caddyfile` the proposal describes and adjusts FAROL's own port binding to match).
- Scrubbing the already-exposed `GFW_TOKEN` from git history (rewriting history is a separate, disruptive decision left to the user; see Risks).
- Storing or querying the SST/chlorophyll satellite grid as points (decided out of scope; stays aggregate-only).
- Backfilling points for years already recopilados before this change (decided: only future recopilaciones produce points).

## Decisions

### 1. One `puntos` table, one row per discrete record, shared across point types
Add a single table to `historico.sqlite` (via `farol/historico/bd.py`'s existing `ESQUEMA`/`conexion()` pattern, so it's created automatically, additively, like the other tables):

```sql
CREATE TABLE IF NOT EXISTS puntos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  zona TEXT, tipo TEXT, mes TEXT, fecha TEXT, lon REAL, lat REAL,
  vessel_id TEXT, valor REAL, unidad TEXT, extra TEXT, fuente TEXT, creado TEXT);
CREATE INDEX IF NOT EXISTS idx_puntos_filtro ON puntos(zona, tipo, mes);
CREATE INDEX IF NOT EXISTS idx_puntos_fecha ON puntos(fecha);
CREATE INDEX IF NOT EXISTS idx_puntos_barco ON puntos(vessel_id);
```

`tipo` is one of: `gfw_pesca`, `gfw_radar`, `gfw_escala_puerto`, `gfw_encuentro`, `gfw_merodeo`, `gfw_apagado_ais`, `s2_imagen`. `fecha` holds the exact date when the source has one (events, Sentinel-2 days); for the monthly-only sources (pesca, radar) it stays `NULL` and filtering falls back to `mes`. `extra` is a small JSON blob for fields that only apply to some types (`dentro_4mn`, `con_ais`, event end time), instead of adding sparse columns.

**Alternative considered:** a separate table per source (`puntos_pesca`, `puntos_radar`, `puntos_eventos`, `puntos_s2`), mirroring the per-source modules. Rejected because the query/filter/export endpoint needs to show and filter across all of them together (the proposal's "cada uno de los puntos", filterable "por zona, fecha, etc." without the user picking a table first), so a single shared shape with a `tipo` discriminator is simpler to query, paginate and export uniformly. A dedicated table remains possible later if one source's shape diverges enough to need it.

### 2. Persist points at the point where each source already has them, before aggregating
Each `recopilar_*`/`_agregar_*` function already builds the individual records in memory right before summing them:
- `fuente_gfw._agregar_pesca`: insert one `gfw_pesca` point per `(mes, vessel_id)` entry from `_pesca_por_4wings`/`_pesca_por_eventos` (position, hours) — currently only `por_barco[(mes, vid)]` survives.
- `fuente_gfw.recopilar_radar`: insert one `gfw_radar` point per raw `_filas_4wings(DS_RADAR, ...)` entry (position, con_ais, count) — currently only `agg[mes][etiqueta]` survives.
- `fuente_gfw.recopilar_eventos`: insert one point per event yielded by `_eventos(...)` (type, vessel, position, start) — currently only `cuenta[mes]` survives.
- `fuente_s2.recopilar`: insert one `s2_imagen` point per `(dia, nubes)` entry in `por_dia` — currently only the monthly aggregate survives.

This keeps each source module responsible for its own point shape (same separation of concerns as today), and the monthly aggregate computation is untouched — points are an addition alongside it, not a replacement. `bd.py` gets one new helper, `guardar_puntos(con, filas)`, used by all four call sites.

**Alternative considered:** deriving points later from the raw API responses in a separate pass. Rejected: GFW/Copernicus responses aren't retained anywhere after the `recopilar_*` call returns, so re-deriving them would mean re-fetching from the external APIs (double the requests, double the rate-limit exposure) for no benefit.

### 3. Query/pagination/export as a new `farol/historico/puntos.py` module
Mirrors the existing `farol/historico/exportar.py` module: a `consultar(zona=None, tipo=None, desde=None, hasta=None, vessel_id=None, pagina=1, tam_pagina=200)` function builds a single parameterized `SELECT` with optional `WHERE` clauses and `LIMIT`/`OFFSET`, plus a matching `COUNT(*)` for the total; and a `csv(**filtros)` function reuses the same filtering to stream a CSV of exactly the filtered rows (same pattern as `exportar.csv_ancho()`).

### 4. New endpoints and page, following the existing app.py/static conventions
- `GET /api/historico/puntos/tipos` — static catalog `{tipo: etiqueta}` for the filter dropdown (mirrors `h_zonas()`'s `fuentes` field).
- `GET /api/historico/puntos` — filtered, paginated JSON (`{total, pagina, tam_pagina, puntos: [...]}`).
- `GET /api/historico/puntos/exportar` — same filters as query params, streams CSV (same `Response(..., media_type="text/csv", headers={"Content-Disposition": ...})` pattern as `h_exportar_endpoint`).
- `GET /datos` — serves `static/datos.html`, added to `RUTAS_PUBLICAS`-protected routes the same way `/galeria` already is (no change needed to `requiere_login`, it already covers any non-`/api/`, non-`/static/` path).
- `static/datos.html` + `static/datos.js` (+ shares `static/estilo.css`, small page-specific CSS if needed) follow the same header/nav/`comun.js` pattern as `galeria.html`. The nav link `<a href="/datos">Consultar datos</a>` is added to the shared nav block in `index.html`, `historico.html`, `galeria.html`, `usuarios.html` and the new `datos.html` itself, right after "Galería".

### 5. Caddy stays external to docker-compose; FAROL binds to loopback only
Per the user's own `Caddyfile` (`farol.skai.etsisi.upm.es { reverse_proxy 127.0.0.1:8025 }`), Caddy runs as a host-level service, not inside `docker-compose.yml`. The only change needed in `docker-compose.yml` is the port mapping: `"127.0.0.1:8025:8025"` instead of `"8025:8025"`, so the published port is only reachable from the host itself (where Caddy runs), not from the network directly. The `Caddyfile` the proposal adds is a copy of that block, committed at the repo root for reference/deployment, with a README note on where it needs to live on the server (typically `/etc/caddy/Caddyfile` or wherever the server's Caddy instance is configured to load from) and that Caddy needs reloading/restarting after it's placed there.

### 6. Secrets/data hygiene via `.gitignore` + `git rm --cached`
Add `.gitignore` covering `.env`, `bd/*.sqlite`, `__pycache__/`, `*.pyc`. Remove `.env` and `bd/*.sqlite` from git tracking with `git rm --cached` (keeps the files on disk, only stops version-controlling them). This is a normal, additive commit (new `.gitignore`, two deletions from the tree) — not a history rewrite.

## Risks / Trade-offs

- **[Risk]** The `GFW_TOKEN` already committed in `.env` (see `1cf76ed`) stays in git history even after this change removes `.env` from tracking going forward → **Mitigation:** the proposal already calls for rotating that token at Global Fishing Watch; this is an operator action (tracked as a task), not something resolved by a repo change. Rewriting git history to purge it is a separate, disruptive decision (force-push, coordinating with anyone else who has the repo cloned) left to the user if they want it later.
- **[Risk]** `gfw_pesca` and `gfw_radar` points are one row per vessel/detection per grid cell per month, per zone — this is the highest-volume point type and could noticeably grow `historico.sqlite` over ~10 years × 7 zones → **Mitigation:** the SST/chlorophyll grid (the highest-volume candidate of all) was already excluded per the user's decision; the remaining types are bounded by actual vessel/detection activity, not a fixed grid, and the query endpoint paginates server-side rather than ever returning the whole table at once.
- **[Risk]** Changing `fuente_gfw.py`/`fuente_s2.py` to also write points touches code that already has non-trivial error handling (`Parcial`, partial failures) → **Mitigation:** points are inserted alongside the existing aggregation logic in the same transaction/function, using the same `filas`/records the aggregation already computes, so a source that raises `Parcial` partway through still persists points for whatever it already processed, consistent with how it already persists partial aggregates today.

## Migration Plan

1. Add `.gitignore`; `git rm --cached .env bd/historico.sqlite bd/galeria.sqlite`; commit. Operator rotates `GFW_TOKEN` and recreates a local, untracked `.env` on the server from `.env.example`.
2. Add `Caddyfile` at the repo root; update `docker-compose.yml`'s port mapping to `127.0.0.1:8025:8025`; document both in the README's deployment section.
3. Add the `puntos` table (additive schema change, created automatically on next `bd.conexion()`, no migration script needed) and the four recopilación call sites that populate it; add `farol/historico/puntos.py`, the new endpoints, and the `/datos` page.
4. Deploy: `docker compose up --build -d` on the server, place the `Caddyfile` where the server's Caddy instance loads it from, reload Caddy, verify `https://farol.skai.etsisi.upm.es` reaches FAROL and that port 8025 is not reachable from outside the host.
5. Rollback: previous behavior is fully preserved (aggregates, exports, charts unchanged); if the `puntos` feature needs to be rolled back, reverting the code change is enough — the additive table simply stops being written to/read from, with no cleanup required.
