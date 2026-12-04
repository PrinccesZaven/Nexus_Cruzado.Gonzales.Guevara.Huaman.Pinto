"""Ventas: carrito, descuentos por monto, IGV y registro transaccional.

Propósito: calcular el total de una venta y guardarla completa o no guardarla.

Reglas: 7 % de descuento desde S/ 5 000 y 12 % desde S/ 10 000, pero el descuento nunca deja
la venta por debajo del costo. Los precios ya incluyen IGV (18 %) y la boleta lo desglosa.

Recursión: el tramo de descuento se busca recursivamente, las líneas del carrito se preparan
recursivamente (como máximo 20 productos por venta) y los totales se suman por mitades.
"""
import secrets
from datetime import datetime
from decimal import Decimal

from modelo import config, dinero
from modelo.base_datos.conexion import consultar, uno
from modelo.errores import ErrorNegocio
from modelo.recursion import sumar


def porcentaje_descuento(subtotal, tramos=config.TRAMOS_DESCUENTO):
    """Busca recursivamente el primer tramo alcanzado (los tramos van de mayor a menor).

    Entradas: subtotal en céntimos.
    Salidas: Decimal (0.12, 0.07 o 0).
    """
    if not tramos:
        return Decimal("0")
    umbral, porcentaje = tramos[0]
    return porcentaje if subtotal >= umbral else porcentaje_descuento(subtotal, tramos[1:])


def falta_para_descuento(subtotal, tramos=tuple(reversed(config.TRAMOS_DESCUENTO))):
    """Cuánto falta para el siguiente tramo de descuento (búsqueda recursiva de menor a mayor).

    Salidas: tupla (céntimos que faltan, porcentaje) o None si ya tiene el descuento máximo.
    """
    if not tramos:
        return None
    umbral, porcentaje = tramos[0]
    return (umbral - subtotal, porcentaje) if subtotal < umbral else falta_para_descuento(subtotal, tramos[1:])


def calcular_totales(lineas):
    """Calcula subtotal, descuento, total, IGV y ganancia de un conjunto de líneas.

    Entradas: lista de líneas con "cantidad", "precio_unitario" y "costo_unitario".
    Salidas: diccionario con todos los montos en céntimos.
    """
    subtotal = sumar(lineas, lambda l: l["cantidad"] * l["precio_unitario"])
    costo = sumar(lineas, lambda l: l["cantidad"] * l["costo_unitario"])
    porcentaje = porcentaje_descuento(subtotal)
    descuento_teorico = dinero.aplicar_porcentaje(subtotal, porcentaje)
    descuento = min(descuento_teorico, max(0, subtotal - costo))
    total = subtotal - descuento
    base, igv = dinero.desglosar_igv(total)
    return {"subtotal": subtotal, "porcentaje_descuento": porcentaje, "descuento": descuento,
            "descuento_limitado": descuento < descuento_teorico, "total": total, "base_imponible": base, "igv": igv,
            "costo_total": costo, "ganancia": total - costo}


def _preparar(con, items):
    """Convierte recursivamente los pares (producto, cantidad) del carrito en líneas validadas."""
    if not items:
        return []
    (producto_id, cantidad), resto = items[0], items[1:]
    p = uno(con, "SELECT id, nombre, precio_centimos, costo_centimos, stock FROM productos WHERE id = ?", producto_id)
    minimo, maximo = config.UNIDADES_POR_OPERACION
    if p is None:
        raise ErrorNegocio("Uno de los productos ya no existe.")
    if not minimo <= cantidad <= maximo:
        raise ErrorNegocio(f"Cantidad no válida para {p['nombre']}: debe estar entre {minimo} y {maximo}.")
    if p["precio_centimos"] <= p["costo_centimos"]:
        raise ErrorNegocio(f"{p['nombre']} tiene un precio que no cubre su costo. Actualícelo en el catálogo.")
    if cantidad > p["stock"]:
        raise ErrorNegocio(f"Stock insuficiente de {p['nombre']}: pidió {cantidad}, hay {p['stock']}.")
    linea = {"producto_id": p["id"], "nombre": p["nombre"], "cantidad": cantidad,
             "precio_unitario": p["precio_centimos"], "costo_unitario": p["costo_centimos"],
             "subtotal": cantidad * p["precio_centimos"]}
    return [linea] + _preparar(con, resto)


def preparar_lineas(con, carrito):
    """Valida el carrito contra la base de datos y arma las líneas de la venta.

    Entradas: diccionario {producto_id: cantidad}.
    Salidas: lista de líneas.
    Errores: ErrorNegocio si está vacío, tiene demasiados productos o algún producto no cumple.
    """
    if not carrito:
        raise ErrorNegocio("El carrito está vacío.")
    if len(carrito) > config.MAX_PRODUCTOS_POR_VENTA:
        raise ErrorNegocio(f"Una venta admite hasta {config.MAX_PRODUCTOS_POR_VENTA} productos distintos.")
    return _preparar(con, list(carrito.items()))


PAGO_EN_TIENDA = {"metodo": "EFECTIVO", "detalle": "Pago en caja de la tienda"}


def generar_codigo_operacion():
    """Código único de operación, por ejemplo "NX-20261126-4F9A2C"."""
    return f"NX-{datetime.now():%Y%m%d}-{secrets.token_hex(3).upper()}"


def confirmar_venta(con, cliente_id, carrito, usuario_id, canal="TIENDA", pago=None):
    """Guarda la venta en una sola transacción: venta, detalle, descuento de stock y pago.

    Si cualquier paso falla, no se guarda nada.
    Entradas: cliente, carrito {producto_id: cantidad}, cuenta que registra la venta, canal
    ("TIENDA" o "EN_LINEA") y el pago ya autorizado (método, detalle enmascarado y código de
    operación). Sin pago se registra un pago en efectivo en la caja de la tienda.
    Salidas: diccionario con el id de la venta, la fecha, las líneas, los totales y el código de operación.
    """
    pago = {**PAGO_EN_TIENDA, "codigo_operacion": generar_codigo_operacion(), **(pago or {})}
    with con:
        lineas = preparar_lineas(con, carrito)
        t = calcular_totales(lineas)
        vid = con.execute("INSERT INTO ventas (cliente_id, subtotal_centimos, descuento_centimos, total_centimos, "
                          "igv_centimos, usuario_id, canal) VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (cliente_id, t["subtotal"], t["descuento"], t["total"], t["igv"], usuario_id, canal)).lastrowid
        con.execute("INSERT INTO pagos (venta_id, metodo, detalle, codigo_operacion, monto_centimos) VALUES (?, ?, ?, ?, ?)",
                    (vid, pago["metodo"], pago["detalle"], pago["codigo_operacion"], t["total"]))
        for l in lineas:
            con.execute("INSERT INTO detalle_venta (venta_id, producto_id, cantidad, precio_unitario_centimos, "
                        "costo_unitario_centimos, subtotal_centimos) VALUES (?, ?, ?, ?, ?, ?)",
                        (vid, l["producto_id"], l["cantidad"], l["precio_unitario"], l["costo_unitario"], l["subtotal"]))
            if con.execute("UPDATE productos SET stock = stock - ?, actualizado_en = datetime('now', 'localtime') "
                           "WHERE id = ? AND stock >= ?", (l["cantidad"], l["producto_id"], l["cantidad"])).rowcount != 1:
                raise ErrorNegocio(f"Stock insuficiente de {l['nombre']}.")
    return {"venta_id": vid, "fecha": uno(con, "SELECT fecha FROM ventas WHERE id = ?", vid)["fecha"],
            "lineas": lineas, "codigo_operacion": pago["codigo_operacion"], **t}


def obtener_venta(con, venta_id, cliente_id=None):
    """Datos completos de una boleta.

    Entradas: id de la venta y, si la pide un cliente, su cliente_id: así solo puede ver
    sus propias boletas.
    Salidas: diccionario con cabecera, pago, líneas y totales, o None si no existe o no es suya.
    """
    filtro, parametros = ("v.id = ? AND v.cliente_id = ?", (venta_id, cliente_id)) if cliente_id else ("v.id = ?", (venta_id,))
    v = uno(con, "SELECT v.id AS venta_id, v.fecha, v.subtotal_centimos AS subtotal, v.descuento_centimos AS descuento, "
                 "v.total_centimos AS total, v.igv_centimos AS igv, v.canal, c.tipo_documento, c.numero_documento, "
                 "c.nombre AS cliente, u.nombre AS vendedor, pa.metodo, pa.detalle AS detalle_pago, pa.codigo_operacion, "
                 "pa.fecha AS fecha_pago FROM ventas v JOIN clientes c ON c.id = v.cliente_id "
                 "JOIN usuarios u ON u.id = v.usuario_id LEFT JOIN pagos pa ON pa.venta_id = v.id "
                 f"WHERE {filtro}", *parametros)
    if v is None:
        return None
    lineas = consultar(con, "SELECT p.nombre, d.cantidad, d.precio_unitario_centimos AS precio_unitario, "
                            "d.subtotal_centimos AS subtotal FROM detalle_venta d JOIN productos p ON p.id = d.producto_id "
                            "WHERE d.venta_id = ? ORDER BY d.id", venta_id)
    return {**dict(v), "base_imponible": v["total"] - v["igv"], "lineas": [dict(l) for l in lineas]}
