# FAROL · Fishing Activity Remote Observation Layer

Servicio web para observar la actividad pesquera en la costa de Angola. Forma parte del conjunto ORCA (cadenas de valor en grafo) y SONAR (encuestas). Tiene dos partes:

- **Histórico por zona** (`/historico`): recopila series mensuales de unos diez años para las siete zonas de estudio a partir de datos ya disponibles, y las muestra en un panel.
- **Analizar imagen** (`/`): sube una imagen (por ejemplo, una captura de Google Earth) y detecta los barcos que aparecen.

## Histórico mensual por zona

Para cada zona y cada mes guarda:

| Dato | Fuente | Desde |
|---|---|---|
| Horas de pesca y número de barcos, por tamaño (más y menos de 14 m) | Global Fishing Watch, AIS + registro de barcos | 2012 |
| **Conflicto:** barcos de más de 14 m y sus horas de pesca a menos de 4 millas de la costa | GFW + línea de costa | 2012 |
| Barcos detectados por radar, con y sin AIS, totales y dentro de 4 millas | GFW, Sentinel-1 | 2017 |
| Escalas en puerto, encuentros entre barcos, merodeo y apagados de AIS | GFW, eventos | 2012 |
| Temperatura superficial del mar (media mensual en la franja de 25 km) | NOAA, MUR SST mensual | 2003 |
| Clorofila, el indicador del color del agua (media mensual) | NOAA, MODIS Aqua mensual | 2003 |
| Días con imagen Sentinel-2 y nubosidad | Copernicus | 2015 |
| Estación (lluvias o cacimbo) | Calendario | — |

Las zonas están en `datos/zonas.json`: cada una tiene un rectángulo de unos 20 km de costa y 25 km mar adentro. **Revisad esas coordenadas antes de la primera recopilación.**

Además de cada zona, el panel tiene una pestaña **«Todos»** con la vista agregada de toda Angola: las horas, recuentos y eventos se suman entre zonas, y las medidas físicas (temperatura del mar, clorofila, nubosidad) se promedian; una zona sin dato ese mes simplemente no cuenta en el agregado, no se trata como cero. En cualquier pestaña, al pulsar sobre un mes de un gráfico se ve su valor exacto y la fuente que lo produjo (por ejemplo, «Global Fishing Watch · pesca por AIS»); en la vista «Todos» se listan todas las fuentes de zona que contribuyeron a ese mes.

Sobre la lista de pestañas hay también un **mapa esquemático de la costa**, dibujado a partir de la línea de costa y las coordenadas de `datos/zonas.json` que FAROL ya trae consigo: no usa mapas de un servicio externo ni necesita conexión a internet, y pulsar sobre una zona del mapa selecciona esa zona igual que su pestaña (y al revés).

### Recopilar

Desde el panel (`/historico`, botón «Recopilar datos») o desde la línea de comandos:

```powershell
# todas las zonas y fuentes desde 2016 (la primera vez tarda bastante)
docker compose exec farol python -m farol.historico recopilar --desde 2016

# prueba rápida con una zona y un año
docker compose exec farol python -m farol.historico recopilar --desde 2024 --hasta 2024 --zonas tombwa

# ver qué se ha recopilado y los últimos errores
docker compose exec farol python -m farol.historico estado
```

Es incremental: no vuelve a descargar los años ya completos (salvo el año en curso). Los datos se guardan en `bd/historico.sqlite`, en tu carpeta, y no se pierden al reconstruir el contenedor.

### Exportar

- **Tabla mensual en CSV:** una fila por zona y mes, una columna por dato.
- **Grafo para ORCA:** nodos `Lugar`, `ObservacionMensual` (con todos los datos del mes) y `Embarcacion` (con nombre, bandera, arte y eslora), y aristas `FAENA_EN` de cada barco a cada zona con sus horas por mes y si estuvo en conflicto.

### Qué no cubre el histórico

Los barcos pequeños sin AIS no aparecen en ninguna de estas fuentes: no llevan transpondedor y el radar no los ve. Para ellos solo hay «fotos fijas», analizando capturas históricas de Google Earth en la sección «Analizar imagen».

## Analizar imagen: qué extrae

- **Número de barcos** y su eslora estimada.
- **Barcos por tamaño:** de más y de menos de 14 m. Los que están cerca del umbral (±1,5 m) se marcan como dudosos.
- **Distancia a la orilla en millas náuticas**, y si cada barco está en el agua, varado en tierra o dentro de una zona portuaria.
- **Conflicto:** barco de más de 14 m a menos de 4 millas de la costa, fuera de puerto y no varado. Se marca en rojo.
- **Cruce con Global Fishing Watch:** si el radar detectó un barco a menos de 2 km, se añade si llevaba AIS y su identidad.
- **Datos del mar:** estación del año (lluvias o cacimbo), temperatura superficial del mar, clorofila (el indicador estándar del color del agua) y el color del agua medido en la propia imagen.

Los umbrales se cambian en el `.env` (ver Configuración).

## Usar capturas de Google Earth

1. En Google Earth Pro, pon la vista **orientada al norte y sin inclinación**: pulsa `R` (o `N` y luego `U`). Es imprescindible para que las coordenadas encajen.
2. Desactiva en *Archivo > Guardar > Guardar imagen* el título, la leyenda y la escala, para que no tapen la imagen.
3. Anota la **fecha de las imágenes** que aparece en la barra inferior.
4. Pasa el ratón por la esquina superior izquierda y por la inferior derecha y anota sus coordenadas (latitud y longitud en grados decimales: *Herramientas > Opciones > Grados decimales*).
5. En FAROL sube la captura y escribe la fecha y los cuatro bordes: norte y oeste de la primera esquina, sur y este de la segunda.

Las capturas de Google Earth están sujetas a sus condiciones de uso; conservad siempre la atribución «© Google».

## Galería de análisis

Cada vez que se analiza una imagen, el recuento, la tabla de detecciones y el resto de datos extraídos se guardan en `datos/galeria.sqlite` y quedan disponibles más tarde en **Galería** (`/galeria`). **Nunca se guarda la imagen original ni la anotada** (ni en base64 ni de ninguna otra forma): solo los datos y, si se indicó al subirla, la referencia a su origen y su licencia o atribución, para no incumplir los derechos de autor de la imagen.

Si la referencia del origen es un enlace directo a una imagen (termina en `.jpg`, `.png`, etc.), un análisis guardado tiene el botón **«Ver sobre la imagen»**: pide esa imagen al enlace indicado (nunca la guarda ni la vuelve a servir FAROL) y dibuja encima, en el navegador, las detecciones ya guardadas. Es un intento de mejor esfuerzo: si el enlace no carga como imagen (por ejemplo, un enlace a una ubicación de Google Earth en vez de a la imagen en sí), el botón no aparece o se muestra un aviso en su lugar, y el resto de los datos se ve igual que siempre.

La Galería tiene también una pestaña **«Histórico»** con el mismo panel por zona (y la vista «Todos») que `/historico`, para no tener que cambiar de página para consultarlo.

## Cómo funciona

Cada imagen pasa por cuatro pasos, que la interfaz muestra al terminar el análisis:

1. **Imagen.** Se lee la resolución (metros por píxel) y las coordenadas si es un GeoTIFF. Si es una foto normal (JPG/PNG), la resolución se puede indicar a mano.
2. **Calidad.** Se comprueba que no esté vacía, cubierta de nubes o sin contraste.
3. **Detectores.** Un enrutador decide cuáles tienen sentido según la resolución:
   - **Detector aéreo** (hasta ~5 m/píxel): modelo YOLO de cajas orientadas, entrenado con el dataset aéreo DOTA. Detecta barcos y zonas portuarias y estima la eslora.
   - **Radar de Global Fishing Watch** (cualquier resolución, si la imagen tiene coordenadas y fecha): barcos de más de ~10–15 m detectados por Sentinel-1, con y sin AIS. Es la única opción útil con Sentinel-2 (10 m/píxel).
4. **Resultado.** Imagen anotada, recuento, tabla, y descargas en GeoJSON, CSV y grafo de nodos y aristas para ORCA. Opcionalmente, una interpretación con IA (Claude) que valora el resultado y propone preguntas para SONAR.

## Acceso

FAROL exige iniciar sesión (usuario y contraseña) para usar cualquier página o endpoint; solo `/login` y los archivos estáticos quedan abiertos. Al arrancar por primera vez, antes de que exista ninguna cuenta, se crea automáticamente una cuenta administradora `admin` / `admin`.

**Cambiad esa contraseña por defecto en cuanto arranquéis FAROL por primera vez** (o compartáis la URL con más gente): iniciad sesión como `admin`, entrad en **Usuarios** (`/usuarios`, visible solo para administradores) y recread la cuenta `admin` con una contraseña propia — no hay rotación forzada automática, así que si no se cambia a mano se queda con la contraseña por defecto. Desde esa misma página, un administrador puede crear, listar y eliminar las cuentas del resto de usuarios del proyecto; no hay registro propio ni recuperación de contraseña por correo, así que cada cuenta la crea el administrador con la contraseña que le dé a la persona.

## Arrancar con Docker (recomendado)

Necesitas Docker Desktop. En PowerShell, dentro de esta carpeta:

```powershell
copy .env.example .env      # y rellena los tokens que tengas (todos son opcionales)
docker compose up --build
```

Abre <http://localhost:8025>. La documentación de la API está en <http://localhost:8025/docs>.

## Arrancar sin Docker

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/descargar_modelo.py     # solo si no está ya en modelos/
$env:GFW_TOKEN = "..."                 # opcional
$env:ANTHROPIC_API_KEY = "..."         # opcional
uvicorn app:app --port 8025
```

## Desplegar en un servidor (con Caddy)

En producción, `docker-compose.yml` publica FAROL solo en `127.0.0.1:8025` (no en todas las interfaces): no es alcanzable directamente desde fuera del servidor. Caddy es quien expone el servicio a Internet, como proxy inverso con HTTPS automático.

```powershell
copy .env.example .env      # rellena los tokens; este archivo ya no se versiona
docker compose up --build -d
```

El repositorio incluye un `Caddyfile` de referencia:

```
farol.skai.etsisi.upm.es {
	reverse_proxy 127.0.0.1:8025
}
```

Para activarlo, copia ese bloque (o el archivo entero) a la configuración de Caddy del servidor — normalmente `/etc/caddy/Caddyfile`, o donde la instalación de Caddy del servidor esté configurada para cargar sus sitios — y recarga Caddy (`caddy reload` o `systemctl reload caddy`, según cómo esté instalado). Mientras FAROL solo escuche en `127.0.0.1`, la única forma de llegar a él desde fuera es a través de ese dominio.

**Importante:** el `GFW_TOKEN` que había en el `.env` ya versionado en git quedó expuesto en el historial del repositorio. Antes de desplegar (o si ya se ha desplegado), rota ese token en <https://globalfishingwatch.org/our-apis/> y pon el nuevo en el `.env` local del servidor — quitar el archivo del control de versiones no invalida un token que ya fue público.

## Configuración

| Variable | Para qué sirve |
|---|---|
| `GFW_TOKEN` | Activa el radar de Global Fishing Watch. Token gratuito para uso no comercial en <https://globalfishingwatch.org/our-apis/> |
| `ANTHROPIC_API_KEY` | Activa la interpretación con IA |
| `FAROL_LLM_MODELO` | Modelo de Claude a usar (por defecto `claude-sonnet-5-5`) |
| `FAROL_MODELO` | Ruta a otro modelo de detección en ONNX |
| `FAROL_UMBRAL_ESLORA_M` | Eslora que separa barcos grandes y pequeños (por defecto 14) |
| `FAROL_MARGEN_ESLORA_M` | Margen alrededor del umbral para marcar como dudoso (por defecto 1,5) |
| `FAROL_DISTANCIA_CONFLICTO_MN` | Distancia mínima a la costa para barcos grandes, en millas náuticas (por defecto 4) |
| `FAROL_RADIO_CRUCE_GFW_KM` | Distancia máxima para considerar que un barco coincide con una detección de radar (por defecto 2) |
| `FAROL_SST_DATASET`, `FAROL_CHL_DATASET` | Productos de temperatura y clorofila en ERDDAP (por defecto MUR SST y MODIS Aqua) |

## Enchufar vuestro propio detector de barquitas

El sistema está preparado para el día que tengáis imágenes de alta resolución de las playas angoleñas:

1. Anotad las barquitas (CVAT o Roboflow) en formato YOLO OBB.
2. Entrenad partiendo del modelo actual: `yolo obb train model=yolo11n-obb.pt data=barquitas.yaml imgsz=1024`.
3. Exportad a ONNX: `yolo export model=best.pt format=onnx`.
4. Copiad el `.onnx` a `modelos/` y apuntad `FAROL_MODELO` a él. Si las clases tienen otros nombres, añadidlas al diccionario `CLASES` de `farol/detectores/aereo_onnx.py`.

Para añadir un detector de otro tipo, se crea una clase que herede de `Detector` (`farol/detectores/base.py`) y se registra en `farol/enrutador.py`. El resto del sistema (interfaz, exportaciones, grafo) no cambia.

## Estructura

```
app.py                      API y servidor web (FastAPI)
farol/modelos.py            formatos comunes: Escena y Deteccion
farol/entrada.py            lectura de GeoTIFF, JPG y PNG
farol/calidad.py            control de calidad
farol/enrutador.py          qué detector usar según la imagen
farol/detectores/           detector aéreo (ONNX) y radar de GFW
farol/llm.py                interpretación opcional con Claude
farol/exportar.py           GeoJSON y grafo para ORCA
farol/servicio.py           orquestación del análisis
static/                     interfaz web
modelos/                    modelos de detección
```

## Fuentes de datos auxiliares

- **Línea de costa:** OpenStreetMap (© colaboradores de OpenStreetMap, licencia ODbL), descargada al construir la imagen Docker con `scripts/descargar_costa.py`. Si no hay conexión, se usa la de Natural Earth incluida, mucho menos precisa (~1 km).
- **Temperatura del mar y clorofila:** servidores ERDDAP de la NOAA (MUR SST, 0,01°, diaria; MODIS Aqua, 4 km, 8 días). Son públicos y no requieren cuenta.

## Limitaciones

- **El detector aéreo no está entrenado con embarcaciones africanas.** DOTA contiene sobre todo puertos, barcos mercantes y deportivos. Con canoas y botes artesanales en arena puede fallar hasta que se reentrene con imágenes locales.
- **La eslora es una estimación.** Con imágenes de ~0,3 m el error puede ser de 1–2 m; por eso se marcan como dudosos los barcos cerca de 14 m. Requiere que la resolución o las coordenadas sean correctas.
- **La distancia a la costa depende de la línea de costa.** Con OpenStreetMap el error es de decenas de metros; con Natural Earth puede ser de 1 km.
- **El cruce con GFW es aproximado:** el radar pasa a otra hora y otro día que la imagen, y sus posiciones son celdas de ~1 km. Indica una posible coincidencia, no una identificación.
- **El color medido en la imagen es orientativo:** Google Earth ajusta el color de sus mosaicos. Para comparar zonas y fechas, usad la clorofila.
- **Necesita alta resolución.** Por encima de ~2 m/píxel la fiabilidad cae, y a 10 m/píxel (Sentinel-2) no se usa.
- **Histórico de GFW:** la actividad por AIS solo incluye barcos con transpondedor; la eslora sale del registro de GFW y falta para algunos barcos (aparecen como «eslora desconocida»). Las detecciones de radar empiezan en 2017.
- **Las detecciones de radar se agregan en celdas de ~1 km**, no son la posición exacta del barco.
- **Licencias.** El modelo YOLO11 de Ultralytics tiene licencia AGPL-3.0: si FAROL se ofrece como servicio público, hay que publicar también su código fuente (o adquirir una licencia comercial de Ultralytics). Los datos de Global Fishing Watch son para uso no comercial.
