"""Aplicación de consola: arranque, pantalla de acceso y menú principal por rol.

Propósito: abrir la base de datos, elegir cómo entra el usuario (personal, cliente o registro
de cliente) y mostrar solo las opciones que su rol puede usar.
"""
import time

from controlador.consola import administrador, cliente, taller
from controlador.consola.comun import actualizar_historial, elegir_opcion, protegido, ver_contacto
from modelo import autenticacion as auth, config, empresa, validaciones as v
from modelo.base_datos import conexion as bd
from modelo.errores import ErrorAutenticacion, ErrorNegocio, OperacionCancelada
from modelo.registro import registrar_evento
from vista.consola import entradas as entrada, pantallas as pantalla

OPCIONES = (
    ("Ver mi cuenta", cliente.ver_resumen, "portal_cliente"),
    ("Tienda: ver productos por categoría", cliente.ver_tienda, "portal_cliente"),
    ("Comprar en la tienda y pagar en línea", cliente.comprar, "portal_cliente"),
    ("Mis compras y boletas", cliente.ver_mis_compras, "portal_cliente"),
    ("Estado de mis equipos en reparación", cliente.ver_mis_equipos, "portal_cliente"),
    ("Actualizar mi celular", cliente.actualizar_celular, "portal_cliente"),
    ("Catálogo: añadir productos y comprar artículos", administrador.menu_catalogo, "catalogo"),
    ("Vender: el cliente compra productos", administrador.flujo_venta, "ventas"),
    ("Servicio técnico: registrar, asignar y entregar trabajos", administrador.menu_servicio_tecnico, "servicio_tecnico"),
    ("Clientes: ver y dar acceso", administrador.menu_clientes, "clientes"),
    ("Mis trabajos de mantenimiento", taller.menu_mis_trabajos, "mis_trabajos"),
    ("Ver historial e informes", administrador.menu_historial, "historial"),
    ("Trabajadores: crear, eliminar y cambiar contraseñas", administrador.menu_trabajadores, "trabajadores"),
    ("Cambiar mi contraseña", None, None),
    ("Contacto, tiendas y horario", ver_contacto, "contacto"),
)


def ejecutar():
    """Punto de entrada de la consola: prepara la base y repite acceso y menú hasta que el usuario sale."""
    respaldo = bd.respaldar_si_es_antigua(config.RUTA_BASE_DATOS)
    if respaldo:
        pantalla.aviso(f"La base de datos era de una versión anterior. Se guardó un respaldo en {respaldo.name} "
                       "y se creó una base nueva.")
    con = bd.conectar(config.RUTA_BASE_DATOS)
    try:
        bd.inicializar(con)
        actualizar_historial(con)
        while (sesion := pantalla_de_acceso(con)) and menu_principal(con, sesion) != "salir":
            pass
        pantalla.despedida()
    except (KeyboardInterrupt, EOFError):
        pantalla.nota("\nSistema cerrado por el usuario.")
    finally:
        con.close()


def _fallo_de_acceso(e, identificador):
    """Muestra el error de acceso, lo registra y espera un segundo para frenar los intentos masivos."""
    pantalla.error(e)
    registrar_evento("LOGIN_FALLIDO", f"usuario={identificador}")
    time.sleep(config.SEGUNDOS_ESPERA_TRAS_FALLO)


def acceso_personal(con):
    """Inicio de sesión del administrador o de un técnico. Salidas: Sesion o None."""
    pantalla.titulo("ACCESO DEL PERSONAL")
    usuario = entrada.pedir(entrada.etiqueta("Usuario", config.USUARIO_LONGITUD), v.validar_nombre_usuario)
    try:
        return auth.iniciar_sesion(con, usuario, entrada.pedir_clave())
    except ErrorAutenticacion as e:
        _fallo_de_acceso(e, usuario)


def acceso_cliente(con):
    """Inicio de sesión de un cliente con su documento. Salidas: Sesion o None."""
    pantalla.titulo("ACCESO DE CLIENTES")
    tipo, numero = entrada.pedir_documento()
    try:
        return auth.iniciar_sesion_cliente(con, tipo, numero, entrada.pedir_clave())
    except ErrorAutenticacion as e:
        _fallo_de_acceso(e, numero)


def pantalla_de_acceso(con):
    """Primera pantalla: personal, cliente, crear cuenta de cliente o ver el contacto de la empresa.

    Salidas: la Sesion iniciada, o None si el usuario elige salir.
    """
    while True:
        pantalla.encabezado_empresa(empresa.datos(), "BIENVENIDO")
        pantalla.menu_acceso()
        op = elegir_opcion(4, ("0",))
        if op == "0":
            return None
        try:
            if op == "3":
                cliente.flujo_registrarse(con)
                continue
            if op == "4":
                ver_contacto(con)
                continue
            sesion = {"1": acceso_personal, "2": acceso_cliente}.get(op, lambda c: None)(con)
        except OperacionCancelada as e:
            pantalla.aviso(f"Operación cancelada. {e}".strip())
            continue
        except ErrorNegocio as e:
            pantalla.error(e)
            continue
        if sesion:
            registrar_evento("LOGIN", "inicio de sesión", sesion.usuario)
            pantalla.exito(f"Bienvenido(a), {sesion.nombre}.")
            return sesion


def flujo_cambiar_mi_clave(con, sesion):
    """Cambio de la contraseña propia, para cualquier rol."""
    pantalla.titulo("CAMBIAR MI CONTRASEÑA")
    actual = entrada.pedir_clave("Contraseña actual: ")
    usuario = sesion.usuario
    auth.cambiar_clave(con, sesion.usuario_id, actual, entrada.pedir_clave_nueva(usuario))
    registrar_evento("CLAVE_CAMBIADA", "cambio de contraseña propia", usuario)
    pantalla.exito("Contraseña actualizada.")


def menu_principal(con, sesion):
    """Menú con las opciones permitidas para el rol de la sesión.

    Salidas: "cerrar" (vuelve a la pantalla de acceso) o "salir" (termina el programa).
    """
    opciones = [(texto, funcion or flujo_cambiar_mi_clave, permiso) for texto, funcion, permiso in OPCIONES
                if permiso is None or sesion.puede(permiso)]
    while True:
        pantalla.menu(f"{sesion.nombre} ({sesion.nombre_rol})", [texto for texto, _, _ in opciones],
                      [("9", "Cerrar sesión"), ("0", "Salir")])
        op = elegir_opcion(len(opciones), ("9", "0"))
        if op in ("9", "0"):
            registrar_evento("LOGOUT", "cierre de sesión" if op == "9" else "salida del sistema", sesion.usuario)
            return "cerrar" if op == "9" else "salir"
        if op:
            _, funcion, permiso = opciones[int(op) - 1]
            protegido(funcion, con, sesion, permiso)
