"""Seguridad del sitio web: conexión por petición, sesión, CSRF, permisos y cabeceras.

Decisiones:
- La sesión guarda solo el id, el rol y una "huella" de la contraseña. En cada petición se
  vuelve a leer la cuenta: si fue eliminada o cambió su contraseña, la sesión se cierra.
- Cada formulario lleva un token CSRF: otra página no puede enviar acciones en nombre del usuario.
- Las cabeceras CSP impiden ejecutar scripts que no vengan del propio sitio.
"""
import hmac
import re
import secrets
import unicodedata
from functools import wraps

from flask import abort, current_app, flash, g, redirect, request, session, url_for

from modelo import autenticacion as auth, config, reportes
from modelo.base_datos import conexion as bd
from modelo.registro import registrar_evento


def con():
    """Conexión a la base de datos de la petición actual (se abre una sola vez por petición)."""
    if "con" not in g:
        g.con = bd.conectar(current_app.config["BASE_DATOS"])
    return g.con


def cerrar_conexion(_=None):
    """Cierra la conexión al terminar la petición."""
    conexion = g.pop("con", None)
    if conexion is not None:
        conexion.close()


def _huella(clave_hash):
    """Resumen HMAC de la huella de la contraseña: cambia si la contraseña cambia y no revela nada."""
    return hmac.new(current_app.secret_key.encode(), clave_hash.encode(), "sha256").hexdigest()[:32]


def iniciar_sesion_web(sesion):
    """Guarda la sesión en la cookie firmada, empezando desde cero para evitar fijación de sesión."""
    session.clear()
    session.permanent = True
    session.update(uid=sesion.usuario_id, rol=sesion.rol,
                   huella=_huella(auth.obtener_usuario(con(), sesion.usuario_id)["clave_hash"]))


def renovar_huella():
    """Actualiza la huella tras cambiar la propia contraseña, para no cerrar la sesión actual."""
    session["huella"] = _huella(auth.obtener_usuario(con(), g.sesion.usuario_id)["clave_hash"])


def cargar_sesion():
    """Antes de cada petición: reconstruye g.sesion desde la base o cierra una sesión que ya no es válida."""
    if request.endpoint == "static" or "uid" not in session:
        return
    fila = auth.obtener_usuario(con(), session["uid"])
    if fila and not fila["eliminado_en"] and fila["rol"] == session.get("rol") and hmac.compare_digest(
            session.get("huella", ""), _huella(fila["clave_hash"])):
        g.sesion = auth.Sesion(fila["id"], fila["usuario"], fila["nombre"], fila["rol"], fila["cliente_id"])
    else:
        session.clear()


NOMBRE_CAMPO = re.compile(rf"[a-z][a-z0-9_]{{0,{config.LONGITUD_NOMBRE_CAMPO - 1}}}")
MENSAJE_PETICION = "El formulario contiene datos no permitidos. Revise lo que escribió y vuelva a intentarlo."


def _valor_peligroso(valor):
    """Indica si un valor supera el largo permitido o trae caracteres de control o invisibles (salvo saltos de línea)."""
    return len(valor) > config.LONGITUD_VALOR_CAMPO or any(
        unicodedata.category(c) in ("Cc", "Cf") and c not in "\r\n\t" for c in valor)


def verificar_peticion():
    """Antes de cada petición: primera barrera contra inyecciones, antes de que el dato llegue a una ruta.

    Rechaza (400 o 415):
    - envíos POST con contenido que no sea un formulario normal (application/x-www-form-urlencoded),
      por ejemplo JSON o archivos;
    - más de 40 campos, nombres de campo raros o un mismo campo repetido (contaminación de parámetros);
    - valores de más de 300 caracteres o con caracteres de control o invisibles.
    Después, cada ruta valida su dato con el modelo (lista blanca por campo).
    """
    if request.endpoint == "static":
        return
    if request.method == "POST" and request.content_length and request.mimetype != "application/x-www-form-urlencoded":
        abort(415)
    for origen in (request.args, request.form):
        if len(origen) > config.MAX_CAMPOS_POR_FORMULARIO:
            abort(400, MENSAJE_PETICION)
        for clave, valores in origen.lists():
            if not NOMBRE_CAMPO.fullmatch(clave) or len(valores) > 1 or _valor_peligroso(valores[0]):
                abort(400, MENSAJE_PETICION)


def token_csrf():
    """Devuelve el token CSRF de la sesión, creándolo si no existe."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def verificar_csrf():
    """Antes de cada POST: rechaza el envío si el token no coincide con el de la sesión."""
    if request.method == "POST":
        enviado, esperado = request.form.get("csrf", ""), session.get("csrf", "")
        if not (enviado and esperado and hmac.compare_digest(enviado, esperado)):
            abort(400, "El formulario expiró o no es válido. Vuelva a intentarlo.")


def requiere(permiso=None):
    """Decorador de rutas: exige sesión iniciada y, si se indica, un permiso del rol.

    Sin sesión redirige al inicio de sesión; sin permiso responde 403 y lo registra.
    """
    def decorador(vista):
        """Recibe la función de la ruta y devuelve la versión protegida."""
        @wraps(vista)
        def envoltura(*args, **kwargs):
            """Comprueba sesión y permiso antes de ejecutar la ruta."""
            sesion = g.get("sesion")
            if sesion is None:
                flash("Inicie sesión para continuar.", "aviso")
                return redirect(url_for("web.entrar"))
            if permiso and not sesion.puede(permiso):
                registrar_evento("ACCESO_DENEGADO", f"web permiso={permiso} ruta={request.path}", sesion.usuario)
                abort(403)
            return vista(*args, **kwargs)
        return envoltura
    return decorador


def hecho(evento, detalle, mensaje, usuario=None):
    """Pasos posteriores a toda operación exitosa: log, historial JSON y mensaje verde."""
    registrar_evento(evento, detalle, usuario or g.sesion.usuario)
    try:
        reportes.actualizar_historial_json(con(), current_app.config["HISTORIAL"])
    except OSError as e:
        registrar_evento("ERROR_HISTORIAL", e)
        flash("La operación se guardó, pero no se pudo actualizar el historial JSON.", "aviso")
    flash(mensaje, "exito")


def cabeceras(respuesta):
    """Después de cada petición: agrega las cabeceras de seguridad y evita guardar páginas privadas en caché."""
    respuesta.headers.update({
        "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
                                   "font-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; "
                                   "base-uri 'none'; object-src 'none'",
        "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()"})
    if request.endpoint != "static":
        respuesta.headers["Cache-Control"] = "no-store"
    return respuesta
