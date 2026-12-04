"""Funciones de apoyo compartidas por las rutas web.

Propósito: leer y validar campos de formularios con el modelo, sin repetir código en cada ruta.
"""
from urllib.parse import urlparse

from flask import abort, flash, g, redirect, request, session, url_for

from controlador.web.seguridad import con
from modelo import catalogo, clientes, config, paginacion, validaciones as v
from modelo.errores import ErrorValidacion
from modelo.registro import registrar_evento

VOLVER_PERMITIDO = {"web.inicio", "web.servicio", "web.mis_trabajos"}


def pagina(elementos, parametro="pagina"):
    """Página pedida en la dirección (?pagina=2) de una lista, con 15 elementos como máximo.

    Un número de página mal escrito (letras, negativo, enorme) se avisa y se muestra la primera.
    Salidas: el diccionario de modelo.paginacion.paginar.
    """
    numero = 1
    if request.args.get(parametro):
        try:
            numero = v.validar_entero(request.args[parametro], 1, config.MAX_PAGINAS, "La página")
        except ErrorValidacion as e:
            flash(str(e), "error")
    return paginacion.paginar(elementos, numero)


def busqueda():
    """Texto de búsqueda de la dirección (?q=...), validado; vacío si no es válido."""
    try:
        return v.validar_busqueda(request.args.get("q", ""))
    except ErrorValidacion as e:
        flash(str(e), "error")
        return ""


def campo(nombre, validador, *args):
    """Lee un campo del formulario y lo valida con una función del modelo.

    Entradas: nombre del campo, validador y argumentos extra del validador.
    Salidas: el valor validado. Errores: ErrorValidacion (lo atiende el manejador global).
    """
    return validador(request.form.get(nombre, ""), *args)


def o_404(fila):
    """Devuelve la fila o responde 404 si no existe."""
    return fila if fila is not None else abort(404)


def ir(destino="web.inicio"):
    """Redirige al destino pedido en el campo oculto "volver", solo si está en la lista permitida."""
    pedido = request.form.get("volver")
    return redirect(url_for(pedido if pedido in VOLVER_PERMITIDO else destino))


def clave_doble(usuario):
    """Valida la contraseña nueva y su repetición (campos "clave" y "clave2")."""
    clave = v.validar_clave_nueva(request.form.get("clave", ""), usuario)
    if clave != request.form.get("clave2", ""):
        raise ErrorValidacion("Las dos contraseñas no coinciden.")
    return clave


def documento_del_formulario():
    """Lee y valida el tipo y número de documento del formulario. Salidas: (tipo, número)."""
    tipo = campo("tipo", v.validar_opcion, ("DNI", "RUC"))
    return tipo, campo("numero", lambda t: v.validar_documento(tipo, t))


def cliente_del_formulario():
    """Busca el cliente del formulario; si no existe, lo registra con su nombre y celular.

    Salidas: la fila del cliente.
    Errores: ErrorValidacion si es nuevo y falta el nombre.
    """
    tipo, numero = documento_del_formulario()
    existente = clientes.buscar_cliente(con(), tipo, numero)
    if existente:
        return existente
    if not request.form.get("nombre", "").strip():
        raise ErrorValidacion(f"No hay un cliente con ese {tipo}. Escriba su "
                              f"{'nombre completo' if tipo == 'DNI' else 'razón social'} para registrarlo.")
    nombre = campo("nombre", lambda t: v.validar_nombre_cliente(tipo, t, numero))
    telefono = request.form.get("telefono", "").strip()
    nuevo = clientes.registrar_cliente(con(), tipo, numero, nombre, v.validar_telefono(telefono) if telefono else None)
    registrar_evento("CLIENTE_NUEVO", f"web id={nuevo['id']} tipo={tipo}", g.sesion.usuario)
    return nuevo


def volver():
    """Regresa a la página anterior si es del mismo sitio; si no, al inicio."""
    anterior = request.referrer
    return redirect(anterior if anterior and urlparse(anterior).netloc == request.host else url_for("web.inicio"))


def leer_carrito(clave):
    """Carrito guardado en la sesión bajo una clave ("carrito" del vendedor o "carrito_cliente").

    Salidas: diccionario {producto_id: cantidad}.
    """
    return {int(k): q for k, q in session.get(clave, {}).items()}


def guardar_carrito(clave, carrito):
    """Guarda el carrito en la sesión (las claves de la cookie deben ser texto)."""
    session[clave] = {str(k): q for k, q in carrito.items()}


def sanear_carrito(clave, carrito, pendientes=None, cambios=()):
    """Ajusta recursivamente el carrito al stock actual: quita productos agotados y baja cantidades.

    Entradas: clave de sesión, carrito y la lista de productos que falta revisar.
    Salidas: el carrito ajustado (avisa con un mensaje si algo cambió).
    """
    pendientes = list(carrito) if pendientes is None else pendientes
    if not pendientes:
        if cambios:
            guardar_carrito(clave, carrito)
            flash(f"El stock cambió y se ajustó el carrito: {', '.join(cambios)}.", "aviso")
        return carrito
    pid, resto = pendientes[0], pendientes[1:]
    p = catalogo.obtener_producto(con(), pid)
    if p is None or p["stock"] == 0:
        carrito.pop(pid)
        cambios += (p["nombre"] if p else "un producto eliminado",)
    elif carrito[pid] > p["stock"]:
        carrito[pid] = p["stock"]
        cambios += (p["nombre"],)
    return sanear_carrito(clave, carrito, resto, cambios)
