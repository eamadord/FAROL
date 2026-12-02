# Spec Delta

## Purpose

Define cómo se sirve FAROL en un servidor de producción: quién lo expone a Internet, por qué puerto se comunican sus piezas, y qué no debe acabar en el control de versiones.

## ADDED Requirements

### Requirement: Proxy inverso delante de la aplicación
FAROL SHALL ejecutarse escuchando únicamente en `127.0.0.1:8025`, sin publicar ese puerto en interfaces externas, y un proxy inverso (Caddy) SHALL ser el único punto de entrada público, sirviendo el dominio configurado por HTTPS y reenviando las peticiones a `127.0.0.1:8025`.

#### Scenario: Una petición HTTPS al dominio llega a la aplicación
- **WHEN** alguien visita `https://farol.skai.etsisi.upm.es` desde fuera del servidor
- **THEN** Caddy termina el HTTPS y reenvía la petición a FAROL en `127.0.0.1:8025`, y la respuesta de FAROL llega de vuelta al visitante

#### Scenario: El puerto de la aplicación no es alcanzable directamente desde fuera
- **WHEN** alguien fuera del servidor intenta conectar directamente al puerto 8025 de la máquina
- **THEN** la conexión no llega a FAROL, porque el contenedor solo publica ese puerto en `127.0.0.1` (loopback), no en todas las interfaces

### Requirement: Secretos y datos locales fuera del control de versiones
El repositorio SHALL excluir del control de versiones el archivo de configuración con secretos (`.env`) y los archivos de base de datos locales (`bd/*.sqlite`), de modo que clonar el repositorio no exponga credenciales ni datos recopilados por un despliegue concreto.

#### Scenario: Un clon nuevo del repositorio no trae secretos ni datos
- **WHEN** alguien clona el repositorio desde cero
- **THEN** no encuentra ningún `.env` con valores reales ni ningún `bd/*.sqlite` entre los archivos del repositorio, solo `.env.example` como plantilla

#### Scenario: Cambiar el `.env` o la base de datos local no genera cambios para versionar
- **WHEN** alguien edita su `.env` local o su base de datos `bd/historico.sqlite` deja de estar vacía tras recopilar datos
- **THEN** `git status` no muestra esos archivos como modificados ni como nuevos, porque están ignorados
