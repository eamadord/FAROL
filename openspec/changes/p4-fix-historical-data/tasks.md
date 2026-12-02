# Tasks

## 1. Despliegue detrás de Caddy

- [x] 1.1 Añadir `Caddyfile` en la raíz del repositorio con el bloque `farol.skai.etsisi.upm.es { reverse_proxy 127.0.0.1:8025 }`, y verificar que coincide con la configuración que ya usa el servidor.
- [x] 1.2 Cambiar en `docker-compose.yml` la publicación del puerto de `"8025:8025"` a `"127.0.0.1:8025:8025"`, y verificar con `docker compose up -d` seguido de un intento de conexión desde otra máquina (o `curl` a la IP de la interfaz pública) que el puerto 8025 ya no responde directamente, solo en `127.0.0.1`.
- [x] 1.3 Documentar en el README una sección de despliegue: dónde colocar el `Caddyfile` en el servidor, que hay que recargar Caddy tras colocarlo, y que FAROL solo escucha en loopback detrás de él. Verificar leyendo la sección renderizada.

## 2. Secretos y datos fuera del control de versiones

- [x] 2.1 Añadir `.gitignore` con `.env`, `bd/*.sqlite`, `__pycache__/`, `*.pyc`, y verificar con `git status` que, tras tocar esos archivos, no aparecen como cambios.
- [x] 2.2 Ejecutar `git rm --cached .env bd/historico.sqlite bd/galeria.sqlite` (manteniendo los archivos en disco) y confirmar con `git ls-files` que ya no están en el árbol versionado.
- [x] 2.3 Añadir una nota en el README (sección de despliegue o de configuración) avisando de que el `GFW_TOKEN` que estaba en el `.env` ya versionado quedó expuesto en el historial de git y debe rotarse en Global Fishing Watch antes o al desplegar; verificar que la nota es visible junto a las instrucciones de `.env`.

## 3. Persistencia de los puntos discretos del histórico

- [x] 3.1 Añadir la tabla `puntos` (y sus índices) al `ESQUEMA` de `farol/historico/bd.py`, y una función `guardar_puntos(con, filas)` junto a `guardar()`; verificar que una nueva `bd.conexion()` sobre una base de datos vacía crea la tabla sin errores.
- [x] 3.2 Modificar `fuente_gfw._agregar_pesca` para guardar un punto `gfw_pesca` (zona, mes, posición, barco, horas) por cada entrada de `por_barco` antes/al agregar, sin cambiar las filas de `actividad_barcos` ni del agregado mensual que ya produce; verificar ejecutando `recopilar(desde=<año reciente>, hasta=<mismo año>, zonas=[<una zona>], fuentes=["gfw_pesca"])` sobre una base de datos de prueba y comprobando con una consulta SQL que aparecen filas en `puntos` con `tipo='gfw_pesca'` coherentes con `actividad_barcos`.
- [x] 3.3 Modificar `fuente_gfw.recopilar_radar` para guardar un punto `gfw_radar` (zona, mes, posición, con_ais, dentro_4mn, cantidad) por cada entrada cruda de `_filas_4wings(DS_RADAR, ...)`, sin cambiar el agregado mensual; verificar igual que 3.2 con `fuentes=["gfw_radar"]`.
- [x] 3.4 Modificar `fuente_gfw.recopilar_eventos` para guardar un punto (`gfw_escala_puerto`, `gfw_encuentro`, `gfw_merodeo` o `gfw_apagado_ais` según el dataset) por cada evento de `_eventos(...)`, con su barco, posición y fecha exacta, sin cambiar el recuento mensual; verificar igual que 3.2 con `fuentes=["gfw_eventos"]`.
- [x] 3.5 Modificar `fuente_s2.recopilar` para guardar un punto `s2_imagen` (zona, fecha exacta, nubosidad) por cada día en `por_dia`, sin cambiar el agregado mensual; verificar igual que 3.2 con `fuentes=["sentinel2"]`.
- [x] 3.6 Verificar que el histórico agregado no ha cambiado: tras los pasos 3.2–3.5, comparar `/api/historico/series` y las exportaciones CSV/grafo de una zona ya recopilada antes y después del cambio y confirmar que los valores agregados son idénticos.

## 4. Consulta y exportación de puntos (backend)

- [x] 4.1 Crear `farol/historico/puntos.py` con `consultar(zona=None, tipo=None, desde=None, hasta=None, vessel_id=None, pagina=1, tam_pagina=200)` (filtra, cuenta total y pagina) y `csv(**filtros)` (misma consulta, sin paginar, en CSV); verificar con filtros combinados sobre datos de prueba que cada uno devuelve solo las filas esperadas.
- [x] 4.2 Añadir en `app.py`: `GET /api/historico/puntos/tipos` (catálogo tipo→etiqueta), `GET /api/historico/puntos` (JSON paginado con los mismos filtros), `GET /api/historico/puntos/exportar` (CSV con los mismos filtros); verificar con peticiones manuales (`curl`/`/docs`) que cada filtro restringe el resultado y que la exportación coincide con la consulta equivalente.
- [x] 4.3 Añadir `GET /datos` sirviendo `static/datos.html`; verificar que, sin sesión iniciada, redirige a `/login` igual que `/galeria`.

## 5. Página «Consultar datos»

- [x] 5.1 Crear `static/datos.html` siguiendo la cabecera/navegación de `galeria.html`, con controles de filtro (zona, tipo de dato, fecha desde/hasta, barco) y una tabla de resultados con paginación.
- [x] 5.2 Crear `static/datos.js`: carga zonas y tipos para los filtros, pide `/api/historico/puntos` al cambiar cualquier filtro o de página, pinta la tabla, y arma el enlace de exportar CSV con los filtros activos.
- [x] 5.3 Añadir el enlace «Consultar datos» (`/datos`) a la navegación compartida en `index.html`, `historico.html`, `galeria.html`, `usuarios.html` y `datos.html`.
- [x] 5.4 Verificar en el navegador, con sesión iniciada: aplicar cada filtro reduce la tabla como se espera, cambiar de página trae más resultados, y «Exportar CSV» descarga solo las filas visibles con esos filtros.

## 6. Verificación final

- [ ] 6.1 Ejecutar `docker compose up --build -d` con la configuración final y confirmar que `http://127.0.0.1:8025` responde en el servidor pero no es alcanzable desde otra máquina por ese puerto.
- [ ] 6.2 Con el `Caddyfile` colocado en el servidor y Caddy recargado, verificar que `https://farol.skai.etsisi.upm.es` sirve FAROL correctamente (login, histórico, galería y `/datos`).
- [x] 6.3 Ejecutar `openspec validate p4-fix-historical-data --strict` y confirmar que pasa.

## Workflow follow-up

- Archivar el cambio (`openspec archive p4-fix-historical-data`) una vez verificado en el servidor real.
