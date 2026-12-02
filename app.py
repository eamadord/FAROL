"""FAROL · servicio web. Arranque:  uvicorn app:app --host 0.0.0.0 --port 8000"""
from pathlib import Path

from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Request, Response as Resp, UploadFile
import threading
from collections import deque

from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from farol import __version__, auth, config, costa, enrutador, galeria, llm, servicio
from farol.historico import exportar as h_exportar
from farol.historico import puntos as h_puntos
from farol.historico.recopilar import FUENTES, recopilar
from farol.historico.zonas import cargar as cargar_zonas

BASE = Path(__file__).parent
MAX_MB = 300
COOKIE_SESION = "farol_sesion"
RUTAS_PUBLICAS = {"/login", "/api/login"}


def requiere_login(request: Request, farol_sesion: str | None = Cookie(None, alias=COOKIE_SESION)):
    ruta = request.url.path
    if ruta in RUTAS_PUBLICAS or ruta.startswith("/static/"):
        return None
    with galeria.conexion() as con:
        usuario = auth.usuario_de_sesion(con, farol_sesion)
    if usuario:
        return usuario
    if ruta.startswith("/api/"):
        raise HTTPException(401, "No autenticado.")
    raise HTTPException(307, headers={"Location": "/login"})


def requiere_admin(usuario=Depends(requiere_login)):
    if usuario is None or usuario["rol"] != "admin":
        raise HTTPException(403, "Solo un administrador puede hacer esto.")
    return usuario


app = FastAPI(title="FAROL", version=__version__,
              description="Detección de embarcaciones en imágenes aéreas y de satélite",
              dependencies=[Depends(requiere_login)])
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


@app.get("/login", include_in_schema=False)
def pagina_login():
    return FileResponse(BASE / "static" / "login.html")


@app.post("/api/login")
def login(respuesta: Resp, username: str = Form(...), password: str = Form(...)):
    with galeria.conexion() as con:
        fila = con.execute("SELECT * FROM usuarios WHERE username = ?", (username.strip(),)).fetchone()
        if not fila or not auth.verificar(password, fila["hash"], fila["sal"]):
            raise HTTPException(401, "Usuario o contraseña incorrectos.")
        token = auth.crear_sesion(con, fila["username"])
    respuesta.set_cookie(COOKIE_SESION, token, httponly=True, samesite="lax", max_age=int(auth.DURACION_SESION.total_seconds()))
    return {"ok": True, "username": fila["username"], "rol": fila["rol"]}


@app.post("/api/logout")
def logout(respuesta: Resp, farol_sesion: str | None = Cookie(None, alias=COOKIE_SESION)):
    if farol_sesion:
        with galeria.conexion() as con:
            auth.borrar_sesion(con, farol_sesion)
    respuesta.delete_cookie(COOKIE_SESION)
    return {"ok": True}


@app.get("/api/yo")
def yo(usuario=Depends(requiere_login)):
    return {"username": usuario["username"], "rol": usuario["rol"]}


@app.get("/api/sesiones/activas")
def sesiones_activas():
    with galeria.conexion() as con:
        return {"activas": auth.contar_sesiones_activas(con)}


@app.post("/api/yo/password")
def yo_cambiar_password(actual: str = Form(...), nueva: str = Form(...), usuario=Depends(requiere_login)):
    with galeria.conexion() as con:
        if not auth.cambiar_contrasena(con, usuario["username"], actual, nueva):
            raise HTTPException(400, "Contraseña actual incorrecta.")
    return {"ok": True}


@app.post("/api/usuarios", dependencies=[Depends(requiere_admin)])
def usuarios_crear(username: str = Form(...), password: str = Form(...), rol: str = Form("usuario")):
    username = username.strip()
    if rol not in ("admin", "usuario"):
        raise HTTPException(400, "Rol no válido.")
    if not username or not password:
        raise HTTPException(400, "Usuario y contraseña son obligatorios.")
    hash_, sal = auth.cifrar(password)
    with galeria.conexion() as con:
        if con.execute("SELECT 1 FROM usuarios WHERE username = ?", (username,)).fetchone():
            raise HTTPException(409, "Ya existe un usuario con ese nombre.")
        con.execute("INSERT INTO usuarios VALUES (?,?,?,?,?)", (username, hash_, sal, rol, galeria.ahora()))
    return {"ok": True}


@app.get("/api/usuarios", dependencies=[Depends(requiere_admin)])
def usuarios_listar():
    with galeria.conexion() as con:
        filas = con.execute("SELECT username, rol, creado FROM usuarios ORDER BY creado").fetchall()
    return {"usuarios": [dict(f) for f in filas]}


@app.delete("/api/usuarios/{username}", dependencies=[Depends(requiere_admin)])
def usuarios_eliminar(username: str):
    with galeria.conexion() as con:
        if not con.execute("SELECT 1 FROM usuarios WHERE username = ?", (username,)).fetchone():
            raise HTTPException(404, "No existe ese usuario.")
        con.execute("DELETE FROM usuarios WHERE username = ?", (username,))
        con.execute("DELETE FROM sesiones WHERE username = ?", (username,))
    return {"ok": True}


@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/usuarios", include_in_schema=False)
def pagina_usuarios():
    return FileResponse(BASE / "static" / "usuarios.html")


@app.get("/galeria", include_in_schema=False)
def pagina_galeria():
    return FileResponse(BASE / "static" / "galeria.html")


@app.get("/datos", include_in_schema=False)
def pagina_datos():
    return FileResponse(BASE / "static" / "datos.html")


@app.get("/api/estado")
def estado():
    c = costa.cargar()
    return {"version": __version__, "detectores": enrutador.estado(), "ia_disponible": llm.disponible(),
            "linea_costa": {"fuente": c.fuente, "precision_m": c.precision_m} if c else None,
            "criterios": {"umbral_eslora_m": config.UMBRAL_ESLORA_M,
                          "distancia_conflicto_mn": config.DISTANCIA_CONFLICTO_MN}}


@app.post("/api/analizar")
def analizar(archivo: UploadFile = File(...),
             gsd_m: float | None = Form(None),
             fecha: str = Form(""),
             lugar: str = Form(""),
             confianza: float = Form(0.3),
             usar_gfw: bool = Form(False),
             ventana_dias: int = Form(3),
             usar_llm: bool = Form(False),
             usar_ambiente: bool = Form(True),
             fuente: str = Form(""),
             fuente_url: str = Form(""),
             fuente_atribucion: str = Form(""),
             norte: float | None = Form(None),
             sur: float | None = Form(None),
             este: float | None = Form(None),
             oeste: float | None = Form(None)):
    datos = archivo.file.read()
    if not datos:
        raise HTTPException(400, "El archivo está vacío.")
    if len(datos) > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"El archivo supera {MAX_MB} MB.")
    opciones = {"gsd_m": gsd_m or None, "fecha": fecha.strip(), "lugar": lugar.strip(),
                "confianza": min(max(confianza, 0.05), 0.95), "usar_gfw": usar_gfw,
                "ventana_dias": ventana_dias, "usar_llm": usar_llm, "usar_ambiente": usar_ambiente,
                "limites": (norte, sur, este, oeste) if None not in (norte, sur, este, oeste) else None,
                "fuente": fuente.strip(), "fuente_url": fuente_url.strip(),
                "fuente_atribucion": fuente_atribucion.strip()}
    try:
        resultado = servicio.analizar(datos, archivo.filename or "imagen", opciones)
    except Exception as e:
        raise HTTPException(422, f"No se pudo leer o analizar la imagen: {e}")
    galeria.guardar(resultado)
    return resultado


@app.get("/api/galeria")
def galeria_listar():
    return {"analisis": galeria.listar()}


@app.get("/api/galeria/{id}")
def galeria_obtener(id: str):
    entrada = galeria.obtener(id)
    if entrada is None:
        raise HTTPException(404, "No existe ese análisis.")
    return entrada


# ---------------------------------------------------------------------------
# Histórico mensual por zona
# ---------------------------------------------------------------------------
_recopilacion = {"en_marcha": False, "mensajes": deque(maxlen=200)}


@app.get("/historico", include_in_schema=False)
def pagina_historico():
    return FileResponse(BASE / "static" / "historico.html")


@app.get("/api/historico/zonas")
def h_zonas():
    return {"zonas": cargar_zonas(), "fuentes": {k: v[0] for k, v in FUENTES.items()},
            "gfw_disponible": enrutador.DETECTORES[1].disponible()[0],
            "criterios": {"umbral_eslora_m": config.UMBRAL_ESLORA_M, "distancia_conflicto_mn": config.DISTANCIA_CONFLICTO_MN}}


@app.get("/api/historico/costa")
def h_costa():
    c = costa.cargar()
    return {"lineas": c.contornos() if c else []}


@app.get("/api/historico/series")
def h_series(zona: str):
    return h_exportar.series(zona)


@app.get("/api/historico/exportar")
def h_exportar_endpoint(formato: str = "csv"):
    if formato == "grafo":
        return Response(h_exportar.grafo_json(), media_type="application/json",
                        headers={"Content-Disposition": "attachment; filename=farol_historico_grafo_orca.json"})
    return Response(h_exportar.csv_ancho(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=farol_historico_mensual.csv"})


@app.post("/api/historico/recopilar")
def h_recopilar(desde: int = Form(2016), hasta: int | None = Form(None), forzar: bool = Form(False)):
    if _recopilacion["en_marcha"]:
        raise HTTPException(409, "Ya hay una recopilación en marcha.")

    def tarea():
        _recopilacion["en_marcha"] = True
        _recopilacion["mensajes"].clear()
        try:
            recopilar(desde, hasta, forzar=forzar, progreso=_recopilacion["mensajes"].append)
        except Exception as e:
            _recopilacion["mensajes"].append(f"Error: {e}")
        finally:
            _recopilacion["en_marcha"] = False

    threading.Thread(target=tarea, daemon=True).start()
    return {"ok": True}


@app.get("/api/historico/progreso")
def h_progreso():
    return {"en_marcha": _recopilacion["en_marcha"], "mensajes": list(_recopilacion["mensajes"])[-15:]}


# ---------------------------------------------------------------------------
# Puntos del histórico: los datos individuales detrás de los agregados mensuales
# ---------------------------------------------------------------------------
@app.get("/api/historico/puntos/tipos")
def h_puntos_tipos():
    return {"tipos": h_puntos.TIPOS}


@app.get("/api/historico/puntos")
def h_puntos_listar(zona: str = "", tipo: str = "", desde: str = "", hasta: str = "", vessel_id: str = "",
                     pagina: int = 1, tam_pagina: int = 200):
    return h_puntos.consultar(zona=zona or None, tipo=tipo or None, desde=desde or None, hasta=hasta or None,
                               vessel_id=vessel_id or None, pagina=pagina, tam_pagina=tam_pagina)


@app.get("/api/historico/puntos/exportar")
def h_puntos_exportar(zona: str = "", tipo: str = "", desde: str = "", hasta: str = "", vessel_id: str = ""):
    return Response(h_puntos.csv(zona=zona or None, tipo=tipo or None, desde=desde or None, hasta=hasta or None,
                                  vessel_id=vessel_id or None),
                    media_type="text/csv", headers={"Content-Disposition": "attachment; filename=farol_historico_puntos.csv"})
