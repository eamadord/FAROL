# Spec Delta

## Purpose

Permite consultar los datos individuales (puntos) que el histórico usa para calcular sus medias y recuentos mensuales por zona, en vez de ver solo el agregado, igual que la Galería permite consultar los análisis de imagen guardados.

## ADDED Requirements

### Requirement: Persistencia de los puntos discretos recopilados
Cada vez que se recopila el histórico, el sistema SHALL guardar, además de los agregados mensuales que ya guarda, cada punto individual discreto que usa para calcularlos: la actividad de pesca por barco y celda (GFW), las detecciones de radar (GFW), los eventos de GFW (escalas en puerto, encuentros, merodeo, apagados de AIS) y los días con imagen Sentinel-2. Los puntos de la rejilla de temperatura del mar y clorofila quedan fuera: esas siguen siendo solo la media mensual.

#### Scenario: Recopilar pesca guarda un punto por barco y celda
- **WHEN** se recopila la fuente de pesca de Global Fishing Watch para una zona y un año
- **THEN** por cada barco y celda con actividad ese mes se guarda un punto con su posición, el barco, el mes y las horas de pesca, además de seguir actualizando el agregado mensual existente

#### Scenario: Recopilar eventos guarda cada evento individual
- **WHEN** se recopila alguna de las fuentes de eventos de GFW (escalas en puerto, encuentros, merodeo, apagados de AIS) para una zona y un año
- **THEN** por cada evento devuelto por GFW se guarda un punto con su tipo, posición, barco (si lo tiene) y fecha, además de seguir actualizando el recuento mensual existente

#### Scenario: Recopilar Sentinel-2 guarda cada día con imagen
- **WHEN** se recopila la disponibilidad de imágenes Sentinel-2 para una zona y un año
- **THEN** por cada día con imagen se guarda un punto con su fecha y su nubosidad, además de seguir actualizando el agregado mensual existente

#### Scenario: Los puntos de temperatura y clorofila no se guardan
- **WHEN** se recopila la fuente de temperatura del mar y clorofila para una zona y un año
- **THEN** solo se actualiza la media mensual existente; no se guarda ningún punto individual de la rejilla de satélite

#### Scenario: Los años ya recopilados no tienen puntos hasta recopilarse de nuevo
- **WHEN** una zona y un año ya estaban recopilados (con sus agregados mensuales) antes de este cambio
- **THEN** no aparece ningún punto para ese año hasta que se recopile de nuevo (por ejemplo, con la opción de forzar), aunque sus agregados mensuales sigan disponibles igual que antes

### Requirement: Consulta filtrable de los puntos guardados
El sistema SHALL ofrecer una forma de consultar los puntos guardados, filtrados por zona, tipo de dato, rango de fechas y barco (cuando el tipo de dato tiene barco asociado), devolviendo los resultados de forma paginada.

#### Scenario: Filtrar por zona y rango de fechas
- **WHEN** alguien consulta los puntos indicando una zona y un rango de fechas
- **THEN** solo se devuelven los puntos de esa zona cuya fecha (o mes, si el punto no tiene día exacto) cae dentro del rango indicado

#### Scenario: Filtrar por tipo de dato
- **WHEN** alguien consulta los puntos indicando un tipo de dato (por ejemplo, solo detecciones de radar, o solo escalas en puerto)
- **THEN** solo se devuelven puntos de ese tipo

#### Scenario: Filtrar por barco
- **WHEN** alguien consulta los puntos indicando un identificador de barco
- **THEN** solo se devuelven los puntos de tipos que tienen barco asociado y que coinciden con ese barco

#### Scenario: Consulta sin filtros devuelve resultados paginados
- **WHEN** alguien consulta los puntos sin indicar ningún filtro
- **THEN** el sistema no devuelve todos los puntos guardados de golpe, sino una página de resultados con forma de pedir la siguiente

### Requirement: Página para consultar los datos
El sistema SHALL ofrecer una página web, accesible desde la navegación junto a Galería para cualquier persona que haya iniciado sesión, donde se vean los puntos guardados en una tabla con los mismos filtros (zona, tipo de dato, rango de fechas, barco) y se pueda exportar a CSV el resultado filtrado.

#### Scenario: Consultar datos desde la navegación
- **WHEN** una persona con la sesión iniciada abre la página de consultar datos
- **THEN** ve la tabla de puntos con sus filtros, y la navegación de esa página incluye un enlace a Galería y viceversa

#### Scenario: Exportar a CSV lo filtrado
- **WHEN** alguien aplica unos filtros en la página de consultar datos y pulsa exportar a CSV
- **THEN** descarga un CSV con los puntos que cumplen esos filtros, no con todos los puntos guardados

#### Scenario: Acceso sin sesión iniciada
- **WHEN** alguien sin sesión iniciada intenta abrir la página o la consulta de datos
- **THEN** se le redirige a iniciar sesión, igual que con el resto de páginas de FAROL
