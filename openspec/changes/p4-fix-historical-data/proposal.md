# Proposal

## Why

FAROL necesita pasar de un entorno de desarrollo local a un servidor real, y el histórico necesita abrirse más allá de los agregados mensuales: quien lo use debe poder consultar los datos individuales (puntos) que sustentan esas medias y recuentos, filtrados por zona, fecha, etc., igual que ya puede consultar las imágenes analizadas en la Galería.

## What Changes

- **Despliegue:** se añade un `Caddyfile` que expone FAROL en `farol.skai.etsisi.upm.es` con HTTPS automático, haciendo de proxy inverso hacia `127.0.0.1:8025`. El contenedor de FAROL pasa a publicar el puerto 8025 solo en `127.0.0.1` (no en todas las interfaces), de modo que solo Caddy (local) pueda alcanzarlo directamente; Internet solo ve el dominio por HTTPS. Se documenta el despliegue en el servidor en el README.
- **Secretos fuera del repositorio (BREAKING para el histórico del repositorio git):** se añade `.gitignore` y se elimina del control de versiones `.env` (que contenía un `GFW_TOKEN` real) y `bd/*.sqlite`; quedan como archivos locales/de servidor, no versionados. Se documenta que hay que rotar el `GFW_TOKEN` ya expuesto en el historial de git, porque quitar el archivo no invalida un token que ya fue público.
- **Puntos del histórico (nueva funcionalidad):** la recopilación del histórico pasa a guardar, además de los agregados mensuales que ya guarda, cada punto individual que usa para calcularlos: la actividad de pesca por barco y celda, las detecciones de radar, los eventos de Global Fishing Watch (escalas en puerto, encuentros, merodeo, apagados de AIS) y los días con imagen Sentinel-2. Se añade una página **Consultar datos** (`/datos`), accesible desde la navegación junto a Galería, con una tabla paginada de esos puntos y filtros por zona, tipo de dato, rango de fechas y barco (cuando aplica), más una exportación CSV del resultado filtrado. Esto aplica solo a partir de esta recopilación en adelante: los años ya recopilados no tienen puntos guardados hasta que se vuelvan a recopilar.
- Fuera de alcance: no se guardan ni consultan los puntos de la rejilla de temperatura del mar y clorofila (siguen siendo solo la media mensual, como hoy), y no se fuerza una re-recopilación completa del histórico ya existente.

## Capabilities

### New Capabilities
- `despliegue`: cómo se sirve FAROL en producción (proxy inverso, puerto, manejo de secretos y datos locales fuera del control de versiones).
- `historico/puntos`: persistencia y consulta filtrable de los puntos individuales (actividad de barcos, detecciones de radar, eventos de GFW, días Sentinel-2) que sustentan los agregados mensuales del histórico.

### Modified Capabilities
_(ninguna: este es el primer conjunto de specs del proyecto y no hay una spec previa que describa el histórico agregado ya existente; esta propuesta no cambia su comportamiento externo)_

## Impact

- **Código:** `docker-compose.yml` (publicación del puerto), nuevo `Caddyfile`, `.gitignore` nuevo, `farol/historico/bd.py` (nueva tabla `puntos`), `farol/historico/fuente_gfw.py` y `farol/historico/fuente_s2.py` (persistir puntos en vez de descartarlos tras agregar), nuevo `farol/historico/puntos.py` (consulta/filtrado/export), `app.py` (endpoints `/api/historico/puntos*` y ruta `/datos`), nuevos `static/datos.html` / `static/datos.js` / estilos, y enlace de navegación en las páginas existentes.
- **Datos:** crecimiento del tamaño de `bd/historico.sqlite` a partir de ahora (antes solo guardaba agregados); sin cambios en el formato de los agregados existentes ni en sus exportaciones (CSV, grafo).
- **Operación:** quien despliegue debe tener Caddy instalado y apuntando su configuración a este `Caddyfile`, rotar el `GFW_TOKEN` expuesto, y recrear su `.env` local (ya no se versiona).
