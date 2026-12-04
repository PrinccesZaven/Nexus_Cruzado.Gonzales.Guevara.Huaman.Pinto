"""Rutas de cuenta: inicio de sesión del personal y de clientes, registro de clientes,
cierre de sesión, página de inicio según el rol y cambio de la propia contraseña.
"""
import time
from datetime import datetime

from flask import flash, g, redirect, render_template, request, session, url_for

from controlador.web.apoyo import campo, clave_doble, documento_del_formulario
from controlador.web.plano import web
from controlador.web.seguridad import con, hecho, iniciar_sesion_web, renovar_huella, requiere
from modelo import autenticacion as auth, clientes, config, reportes, servicio_tecnico as st, validaciones as v
from modelo.errores import ErrorAutenticacion, ErrorValidacion
from modelo.registro import registrar_evento

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
TABLERO = ("PENDIENTE", "EN_PROCESO", "COMPLETADO")


def tablero(conexion):
    """Trabajos abiertos y listos para entregar, agrupados por estado (columnas del tablero)."""
    ordenes = st.listar_ordenes(conexion, TABLERO)
    return {estado: [o for o in ordenes if o["estado"] == estado] for estado in TABLERO}


def saludo(nombre):
    """Saludo según la hora y fecha en español, por ejemplo ("Buenas tardes, Richard", "Viernes 20 de noviembre de 2026")."""
    ahora = datetime.now()
    parte = "Buenos días" if ahora.hour < 12 else "Buenas tardes" if ahora.hour < 19 else "Buenas noches"
    return (f"{parte}, {nombre.split()[0]}",
            f"{DIAS[ahora.weekday()].capitalize()} {ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}")


def _fallo(identificador, e, plantilla_como):
    """Registra un intento fallido, espera un segundo y vuelve a mostrar el formulario de acceso."""
    registrar_evento("LOGIN_FALLIDO", f"web {identificador}")
    time.sleep(config.SEGUNDOS_ESPERA_TRAS_FALLO)
    flash(str(e), "error")
    return render_template("entrar.html", como=plantilla_como, usuario=identificador), 401


def _entrar(sesion):
    """Inicia la sesión web y redirige al inicio del rol."""
    iniciar_sesion_web(sesion)
    registrar_evento("LOGIN", "inicio de sesión web", sesion.usuario)
    return redirect(url_for(".inicio"))


@web.route("/entrar", methods=("GET", "POST"))
def entrar():
    """Inicio de sesión. GET muestra la pestaña del personal o de clientes (?como=cliente); POST valida al personal."""
    if g.get("sesion"):
        return redirect(url_for(".inicio"))
    if request.method == "GET":
        return render_template("entrar.html", como=request.args.get("como", "personal"))
    usuario = request.form.get("usuario", "")[:40]
    try:
        sesion = auth.iniciar_sesion(con(), v.validar_nombre_usuario(usuario),
                                     request.form.get("clave", "")[:config.CLAVE_LONGITUD[1]])
    except ErrorValidacion:
        return _fallo(usuario, auth.MENSAJE_CREDENCIALES, "personal")
    except ErrorAutenticacion as e:
        return _fallo(usuario, e, "personal")
    return _entrar(sesion)


@web.post("/entrar/cliente")
def entrar_cliente():
    """Inicio de sesión de un cliente con su tipo y número de documento."""
    if g.get("sesion"):
        return redirect(url_for(".inicio"))
    numero = request.form.get("numero", "")[:11]
    try:
        tipo, numero = documento_del_formulario()
        sesion = auth.iniciar_sesion_cliente(con(), tipo, numero, request.form.get("clave", "")[:config.CLAVE_LONGITUD[1]])
    except ErrorValidacion:
        return _fallo(numero, auth.MENSAJE_CREDENCIALES_CLIENTE, "cliente")
    except ErrorAutenticacion as e:
        return _fallo(numero, e, "cliente")
    return _entrar(sesion)


@web.route("/registro", methods=("GET", "POST"))
def registro():
    """Crear cuenta de cliente. Si ya compró en la tienda, debe escribir el celular que dejó al comprar."""
    if g.get("sesion"):
        return redirect(url_for(".inicio"))
    if request.method == "GET":
        return render_template("registro.html")
    tipo, numero = documento_del_formulario()
    nombre = campo("nombre", lambda t: v.validar_nombre_cliente(tipo, t, numero))
    telefono = campo("telefono", v.validar_telefono)
    cliente = clientes.registrarse(con(), tipo, numero, nombre, telefono, clave_doble(numero))
    hecho("CUENTA_CLIENTE_CREADA", f"web cliente={cliente['id']}",
          f"Cuenta creada. Ya puede iniciar sesión con su {tipo}.", usuario=numero)
    return redirect(url_for(".entrar", como="cliente"))


@web.post("/salir")
@requiere()
def salir():
    """Cierra la sesión."""
    registrar_evento("LOGOUT", "cierre de sesión web", g.sesion.usuario)
    session.clear()
    flash("Sesión cerrada. Hasta luego.", "exito")
    return redirect(url_for(".entrar"))


@web.get("/")
@requiere()
def inicio():
    """Página de inicio según el rol: panel del administrador, trabajos del técnico o cuenta del cliente."""
    sesion = g.sesion
    if sesion.puede("mis_trabajos"):
        return redirect(url_for(".mis_trabajos"))
    if sesion.puede("portal_cliente"):
        return redirect(url_for(".mi_cuenta"))
    texto_saludo, hoy = saludo(sesion.nombre)
    return render_template("inicio.html", saludo=texto_saludo, hoy=hoy, tablero=tablero(con()),
                           r=reportes.resumen_general(con()), ultimas=reportes.ultimas_ventas(con(), 6))


@web.route("/mi-clave", methods=("GET", "POST"))
@requiere()
def mi_clave():
    """Cambio de la propia contraseña, para cualquier rol."""
    if request.method == "POST":
        auth.cambiar_clave(con(), g.sesion.usuario_id, request.form.get("clave_actual", "")[:config.CLAVE_LONGITUD[1]],
                           clave_doble(g.sesion.usuario))
        renovar_huella()
        hecho("CLAVE_CAMBIADA", "web cambio de contraseña propia", "Contraseña actualizada.")
        return redirect(url_for(".inicio"))
    return render_template("mi_clave.html")
