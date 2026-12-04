"""Compra en línea del cliente con pago simulado.

Propósito: que el cliente compre desde su cuenta y pague con tarjeta, Yape o Plin, o
transferencia, sin dinero real. La "pasarela" es una simulación: aprueba todo pago válido,
salvo los datos de prueba de config.TARJETAS_RECHAZADAS, CODIGOS_YAPE_RECHAZADOS y
OPERACIONES_RECHAZADAS, que sirven para probar un pago rechazado.

Decisiones de seguridad:
- El número completo de la tarjeta y el código de seguridad (CVV) se validan y se descartan:
  solo se guarda la marca y los últimos 4 dígitos ("Visa terminada en 1111"). La base de datos
  además rechaza cualquier detalle con 13 o más dígitos seguidos.
- Si el pago se rechaza, no se guarda la venta ni se descuenta stock.
- Una compra en línea admite como máximo 10 unidades por producto y S/ 20,000.00 en total.
"""
from modelo import config, validaciones as v
from modelo.errores import ErrorNegocio, ErrorPago
from modelo.recursion import todos
from modelo.ventas import calcular_totales, confirmar_venta, generar_codigo_operacion, preparar_lineas


def _campo(datos, nombre):
    """Lee un campo del pago; si falta, devuelve texto vacío para que el validador lo rechace con su mensaje."""
    return str(datos.get(nombre) or "")


def preparar_pago(metodo, datos):
    """Valida los datos del método de pago elegido.

    Entradas: "TARJETA", "YAPE" o "TRANSFERENCIA" y un diccionario con los campos escritos.
    Salidas: {"metodo", "detalle" enmascarado, "rechazo" (motivo simulado o None)}. Nunca devuelve
    el número de tarjeta ni el CVV.
    Errores: ErrorValidacion con el campo que está mal.
    """
    metodo = v.validar_opcion(metodo or "", tuple(config.METODOS_PAGO))
    if metodo == "TARJETA":
        numero, marca = v.validar_numero_tarjeta(_campo(datos, "numero_tarjeta"))
        v.validar_titular(_campo(datos, "titular"))
        v.validar_vencimiento(_campo(datos, "vencimiento"))
        v.validar_cvv(_campo(datos, "cvv"), marca)
        return {"metodo": metodo, "detalle": f"{marca} terminada en {numero[-4:]}",
                "rechazo": config.TARJETAS_RECHAZADAS.get(numero)}
    if metodo == "YAPE":
        celular = v.validar_telefono(_campo(datos, "celular_pago"))
        codigo = v.validar_codigo_aprobacion(_campo(datos, "codigo_aprobacion"))
        return {"metodo": metodo, "detalle": f"Yape o Plin, celular terminado en {celular[-3:]}",
                "rechazo": config.CODIGOS_YAPE_RECHAZADOS.get(codigo)}
    banco = v.validar_opcion(_campo(datos, "banco"), tuple(config.BANCOS))
    operacion = v.validar_operacion_bancaria(_campo(datos, "operacion"))
    return {"metodo": metodo, "detalle": f"Transferencia {config.BANCOS[banco]}, operación terminada en {operacion[-4:]}",
            "rechazo": config.OPERACIONES_RECHAZADAS.get(operacion)}


def autorizar(pago, monto):
    """Pasarela simulada: aprueba o rechaza el cobro.

    Entradas: pago preparado y monto en céntimos.
    Salidas: el código de operación del cobro aprobado.
    Errores: ErrorPago con el motivo del rechazo.
    """
    if monto > config.MONTO_MAXIMO_COMPRA_EN_LINEA:
        raise ErrorPago(f"Pago rechazado: una compra en línea no puede superar S/ "
                        f"{config.MONTO_MAXIMO_COMPRA_EN_LINEA / 100:,.2f}.")
    if pago["rechazo"]:
        raise ErrorPago(f"Pago rechazado: {pago['rechazo']} No se cobró nada.")
    return generar_codigo_operacion()


def se_vende_en_linea(producto):
    """Indica si un producto se puede pagar en línea.

    Decisión: un equipo que por sí solo supera el tope de la compra en línea (S/ 20,000.00),
    como la Ricoh Pro C5300S, se vende con asesoría y se cotiza por WhatsApp, como en la web.
    """
    return producto["precio_centimos"] <= config.MONTO_MAXIMO_COMPRA_EN_LINEA


def validar_carrito_en_linea(con, carrito):
    """Revisa los límites de una compra en línea y devuelve sus líneas y totales.

    Reglas: hasta 10 unidades por producto (comprobado recursivamente), stock suficiente y el
    tope de monto de la compra en línea.
    Salidas: tupla (líneas, totales).
    """
    maximo = config.MAX_UNIDADES_POR_PRODUCTO_EN_LINEA
    if not todos(list(carrito.values()), lambda cantidad: 1 <= cantidad <= maximo):
        raise ErrorNegocio(f"En línea puede comprar hasta {maximo} unidades de cada producto.")
    lineas = preparar_lineas(con, carrito)
    caro = next((l for l in lineas if l["precio_unitario"] > config.MONTO_MAXIMO_COMPRA_EN_LINEA), None)
    if caro:
        raise ErrorNegocio(f"{caro['nombre']} se vende con asesoría: cotícelo por WhatsApp con un asesor.")
    return lineas, calcular_totales(lineas)


def comprar_en_linea(con, sesion, carrito, metodo, datos):
    """Compra completa de un cliente: valida carrito y pago, autoriza el cobro simulado y guarda todo.

    Entradas: conexión, sesión del cliente, carrito {producto_id: cantidad}, método y datos del pago.
    Salidas: la venta registrada (con su código de operación).
    Errores: ErrorValidacion (dato mal escrito), ErrorNegocio (stock o límites), ErrorPago (rechazo).
    """
    if sesion.cliente_id is None:
        raise ErrorNegocio("Solo los clientes pueden comprar en línea.")
    pago = preparar_pago(metodo, datos)
    _, totales = validar_carrito_en_linea(con, carrito)
    codigo = autorizar(pago, totales["total"])
    return confirmar_venta(con, sesion.cliente_id, carrito, sesion.usuario_id, "EN_LINEA",
                           {"metodo": pago["metodo"], "detalle": pago["detalle"], "codigo_operacion": codigo})


CAMPOS_SENSIBLES = ("numero_tarjeta", "cvv", "codigo_aprobacion", "operacion")


def es_campo_sensible(nombre):
    """Indica si un campo de formulario no debe guardarse ni repetirse (tarjeta, CVV, códigos, contraseñas)."""
    return nombre in CAMPOS_SENSIBLES or "clave" in nombre

