"""Controlador web: crea y configura la aplicación Flask.

Propósito: unir el modelo (reglas y datos) con la vista web (plantillas Jinja en vista/web).
crear_app() configura la sesión segura, registra las rutas, los filtros de Jinja y el manejo
de errores. Punto de entrada: servidor_web.py.
"""
import secrets
import sqlite3
from datetime import timedelta
from flask import Flask, flash, g, render_template, request, session
from werkzeug.exceptions import HTTPException

from controlador.web import seguridad
from controlador.web.apoyo import volver
from modelo import config, empresa, reportes, validaciones
from modelo.base_datos import conexion as bd
from modelo.pagos import es_campo_sensible
from modelo.errores import ErrorAutenticacion, ErrorNegocio, ErrorValidacion
from modelo.registro import registrar_evento
from vista import formato

RUTA_CLAVE = config.RUTA_DATOS / ".clave_web"
MENU = (
    ("Inicio", "web.inicio", "inicio", "panel"),
    ("Catálogo", "web.catalogo", "caja", "catalogo"),
    ("Vender", "web.venta", "carrito", "ventas"),
    ("Servicio técnico", "web.servicio", "llave", "servicio_tecnico"),
    ("Clientes", "web.clientes", "tarjeta", "clientes"),
    ("Mis trabajos", "web.mis_trabajos", "llave", "mis_trabajos"),
    ("Mi cuenta", "web.mi_cuenta", "inicio", "portal_cliente"),
    ("Tienda", "web.tienda", "caja", "portal_cliente"),
    ("Mi carrito", "web.mi_carrito", "bolsa", "portal_cliente"),
    ("Mis compras", "web.mis_compras", "recibo", "portal_cliente"),
    ("Mis equipos", "web.mis_equipos", "llave", "portal_cliente"),
    ("Historial", "web.historial", "reloj", "historial"),
    ("Trabajadores", "web.trabajadores", "personas", "trabajadores"),
    ("Reglas de validación", "web.reglas", "candado", "catalogo"),
    ("Contacto y tiendas", "web.contacto", "ubicacion", "contacto"),
)
ERRORES = {400: "La solicitud no es válida.", 403: "Su usuario no tiene permiso para ver esta página.",
           404: "No encontramos esta página.", 405: "Esa acción no está permitida desde aquí.",
           413: "Los datos enviados son demasiado grandes.", 415: "El formato del envío no está permitido.", 500: "Ocurrió un error interno. Intente nuevamente."}


def _clave_secreta():
    """Lee la clave que firma las cookies, o la crea la primera vez en modelo/datos/.clave_web."""
    RUTA_CLAVE.parent.mkdir(parents=True, exist_ok=True)
    if not RUTA_CLAVE.exists():
        RUTA_CLAVE.write_text(secrets.token_hex(32), encoding="utf-8")
        RUTA_CLAVE.chmod(0o600)
    return RUTA_CLAVE.read_text(encoding="utf-8").strip()


def _preparar_base(app):
    """Respalda una base antigua, crea las tablas si faltan y actualiza el historial JSON."""
    respaldo = bd.respaldar_si_es_antigua(app.config["BASE_DATOS"])
    if respaldo:
        app.logger.warning("Base de datos anterior respaldada en %s.", respaldo.name)
    conexion = bd.conectar(app.config["BASE_DATOS"])
    try:
        bd.inicializar(conexion)
        reportes.actualizar_historial_json(conexion, app.config["HISTORIAL"])
    finally:
        conexion.close()


def _registrar_plantillas(app):
    """Filtros y funciones disponibles en todas las plantillas Jinja.

    Los textos salen de vista/formato.py (capa de vista) y los enlaces a la web de la empresa,
    de modelo/empresa.py. Los datos de la empresa se leen una vez, al crear la aplicación.
    """
    for nombre in ("soles", "fecha", "fecha_corta", "estado", "disponibilidad"):
        app.add_template_filter(getattr(formato, nombre), nombre)
    app.add_template_filter(lambda s: f"S/ {s:,.2f}", "sol")
    app.add_template_global(formato.margen, "margen")
    app.add_template_global(formato.ahorro, "ahorro")
    for nombre in ("enlace_producto", "enlace_coleccion", "enlace_whatsapp"):
        app.add_template_global(getattr(empresa, nombre), nombre)
    datos_empresa = empresa.datos()
    app.add_template_global(validaciones.regla, "regla")
    app.add_template_global(validaciones.reglas_de, "reglas_de")

    @app.context_processor
    def contexto():
        """Variables comunes a todas las plantillas: sesión, token CSRF, datos previos, ajustes y menú del rol."""
        sesion = g.get("sesion")
        unidades = sum(session.get("carrito_cliente", {}).values()) if sesion and sesion.puede("portal_cliente") else 0
        return {"sesion": sesion, "csrf": seguridad.token_csrf, "previo": session.pop("previo", {}), "ajustes": config,
                "empresa": datos_empresa,
                "unidades_carrito": unidades,
                "menu": [m for m in MENU if sesion and sesion.puede(m[3])],
                "actual": (request.endpoint or "").partition(".")[2]}


def _registrar_errores(app):
    """Manejo central de errores: datos inválidos, errores técnicos y códigos HTTP."""
    @app.errorhandler(ErrorValidacion)
    @app.errorhandler(ErrorNegocio)
    @app.errorhandler(ErrorAutenticacion)
    def error_de_datos(e):
        """Dato inválido o regla de negocio: muestra el mensaje y vuelve al formulario con lo que se escribió."""
        flash(str(e) or "Los datos no son válidos.", "error")
        session["previo"] = {k: v[:300] for k, v in request.form.items() if k != "csrf" and not es_campo_sensible(k)}
        return volver()

    @app.errorhandler(sqlite3.Error)
    @app.errorhandler(OSError)
    def error_tecnico(e):
        """Error de base de datos o de archivos: se registra en el log y se muestra un mensaje general."""
        registrar_evento("ERROR", f"web {request.path} {e!r}", g.sesion.usuario if g.get("sesion") else "sistema")
        if request.method == "POST":
            flash("La base de datos rechazó los datos por una regla de integridad." if isinstance(e, sqlite3.IntegrityError)
                  else "Ocurrió un error al guardar o leer los datos. Intente nuevamente.", "error")
            return volver()
        return render_template("error.html", codigo=500, mensaje=ERRORES[500]), 500

    @app.errorhandler(HTTPException)
    def error_http(e):
        """Errores HTTP (403, 404, 405...): página de error con un mensaje claro."""
        codigo = e.code if e.code in ERRORES else 500
        mensaje = e.description if codigo == 400 and "formulario" in (e.description or "") else ERRORES[codigo]
        if codigo in (400, 415):
            registrar_evento("PETICION_RECHAZADA", f"web {request.method} {request.path} {mensaje}",
                             g.sesion.usuario if g.get("sesion") else "anonimo")
        return render_template("error.html", codigo=codigo, mensaje=mensaje), codigo


def crear_app(**ajustes):
    """Crea la aplicación Flask lista para usar.

    Entradas: ajustes opcionales (las pruebas indican otra base de datos, otro historial y otra clave).
    Salidas: la aplicación Flask.
    """
    app = Flask(__name__, template_folder=str(config.RUTA_PLANTILLAS), static_folder=str(config.RUTA_ESTATICOS))
    app.config.update({"BASE_DATOS": config.RUTA_BASE_DATOS, "HISTORIAL": config.RUTA_HISTORIAL_JSON,
                       "SESSION_COOKIE_NAME": "nexus_sesion", "SESSION_COOKIE_HTTPONLY": True,
                       "SESSION_COOKIE_SAMESITE": "Lax", "PERMANENT_SESSION_LIFETIME": timedelta(hours=8),
                       "MAX_CONTENT_LENGTH": 64 * 1024, **ajustes})
    app.secret_key = app.config.get("SECRET_KEY") or _clave_secreta()
    _preparar_base(app)

    from controlador.web import rutas_administrador, rutas_cliente, rutas_cuenta, rutas_taller  # noqa: F401
    from controlador.web.plano import web
    app.register_blueprint(web)
    app.before_request(seguridad.cargar_sesion)
    app.before_request(seguridad.verificar_peticion)
    app.before_request(seguridad.verificar_csrf)
    app.after_request(seguridad.cabeceras)
    app.teardown_appcontext(seguridad.cerrar_conexion)
    _registrar_plantillas(app)
    _registrar_errores(app)
    return app
