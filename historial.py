"""Eliminación de registros del historial: ventas, compras al proveedor y trabajos del taller.

Propósito: corregir registros hechos por error sin dejar el inventario descuadrado. Cada
eliminación se hace en una sola transacción: o se deshace todo lo que ese registro cambió,
o no se toca nada.

Reglas del negocio:
- Venta: se borra con su pago y su detalle, y las unidades vuelven al stock.
- Compra: se restan del stock las unidades que entraron (no puede quedar stock negativo) y el
  costo del producto se recalcula con el promedio ponderado de las compras que quedan.
- Trabajo del taller: solo si ya está cerrado (ENTREGADO o CANCELADO); uno abierto se cancela
  primero, para no perder el equipo de un cliente.
Quién puede hacerlo lo decide el controlador (solo el administrador).
"""
from modelo import config
from modelo.base_datos.conexion import consultar, uno
from modelo.errores import ErrorNegocio
from modelo.recursion import sumar

ESTADOS_ELIMINABLES = ("ENTREGADO", "CANCELADO")


def obtener_compra(con, compra_id):
    """Una compra con el nombre del producto, su stock y su precio actual, o None."""
    return uno(con, "SELECT co.*, p.nombre AS producto, p.stock, p.costo_centimos, p.precio_centimos "
                    "FROM compras co JOIN productos p ON p.id = co.producto_id WHERE co.id = ?", compra_id)


def costo_sin_compra(compras_restantes, costo_actual):
    """Costo promedio ponderado de las compras que quedan, redondeado al céntimo.

    Entradas: lista de (cantidad, costo_unitario) y el costo actual (se conserva si no queda ninguna).
    La suma de unidades y de montos se hace de forma recursiva con sumar.
    """
    unidades = sumar(compras_restantes, lambda c: c[0])
    if unidades == 0:
        return costo_actual
    monto = sumar(compras_restantes, lambda c: c[0] * c[1])
    return (2 * monto + unidades) // (2 * unidades)


def eliminar_compra(con, compra_id):
    """Elimina una compra al proveedor y deshace su efecto en el inventario.

    Salidas: {"compra": fila, "costo_anterior": int, "costo_nuevo": int}.
    Errores: ErrorNegocio si no existe, si ya se vendieron esas unidades (el stock quedaría
    negativo) o si el costo recalculado no deja ganancia con el precio actual.
    """
    compra = obtener_compra(con, compra_id)
    if compra is None:
        raise ErrorNegocio("La compra no existe.")
    if compra["stock"] < compra["cantidad"]:
        raise ErrorNegocio(f"No se puede eliminar: la compra trajo {compra['cantidad']} unidades de "
                           f"«{compra['producto']}» y solo quedan {compra['stock']} en stock (el resto ya se vendió).")
    restantes = [(f["cantidad"], f["costo_unitario_centimos"]) for f in consultar(
        con, "SELECT cantidad, costo_unitario_centimos FROM compras WHERE producto_id = ? AND id <> ?",
        compra["producto_id"], compra_id)]
    nuevo = costo_sin_compra(restantes, compra["costo_centimos"])
    if nuevo >= compra["precio_centimos"]:
        raise ErrorNegocio(f"No se puede eliminar: el costo pasaría a S/ {nuevo / 100:,.2f} y el precio de venta "
                           f"(S/ {compra['precio_centimos'] / 100:,.2f}) ya no dejaría ganancia. Suba primero el precio.")
    with con:
        con.execute("DELETE FROM compras WHERE id = ?", (compra_id,))
        con.execute("UPDATE productos SET stock = stock - ?, costo_centimos = ?, "
                    "actualizado_en = datetime('now', 'localtime') WHERE id = ?",
                    (compra["cantidad"], nuevo, compra["producto_id"]))
    return {"compra": compra, "costo_anterior": compra["costo_centimos"], "costo_nuevo": nuevo}


def obtener_venta_simple(con, venta_id):
    """Una venta con el nombre del cliente y sus líneas (producto, cantidad y stock actual), o None."""
    venta = uno(con, "SELECT v.*, c.nombre AS cliente FROM ventas v JOIN clientes c ON c.id = v.cliente_id "
                     "WHERE v.id = ?", venta_id)
    if venta is None:
        return None
    lineas = consultar(con, "SELECT d.producto_id, d.cantidad, p.nombre AS producto, p.stock FROM detalle_venta d "
                            "JOIN productos p ON p.id = d.producto_id WHERE d.venta_id = ? ORDER BY d.id", venta_id)
    return {**dict(venta), "lineas": [dict(l) for l in lineas]}


def eliminar_venta(con, venta_id):
    """Elimina una venta (con su pago y su detalle) y devuelve las unidades al stock.

    Salidas: la venta eliminada con sus líneas.
    Errores: ErrorNegocio si no existe o si al devolver unidades un producto superaría el stock máximo.
    """
    venta = obtener_venta_simple(con, venta_id)
    if venta is None:
        raise ErrorNegocio("La venta no existe.")
    for linea in venta["lineas"]:
        if linea["stock"] + linea["cantidad"] > config.MAX_STOCK_POR_PRODUCTO:
            raise ErrorNegocio(f"No se puede devolver el stock de «{linea['producto']}»: superaría "
                               f"{config.MAX_STOCK_POR_PRODUCTO} unidades.")
    with con:
        for linea in venta["lineas"]:
            con.execute("UPDATE productos SET stock = stock + ?, actualizado_en = datetime('now', 'localtime') "
                        "WHERE id = ?", (linea["cantidad"], linea["producto_id"]))
        con.execute("DELETE FROM pagos WHERE venta_id = ?", (venta_id,))
        con.execute("DELETE FROM detalle_venta WHERE venta_id = ?", (venta_id,))
        con.execute("DELETE FROM ventas WHERE id = ?", (venta_id,))
    return venta


def obtener_trabajo(con, orden_id):
    """Un trabajo del taller con el nombre del cliente, o None."""
    return uno(con, "SELECT o.*, c.nombre AS cliente FROM ordenes_servicio o "
                    "JOIN clientes c ON c.id = o.cliente_id WHERE o.id = ?", orden_id)


def eliminar_trabajo(con, orden_id):
    """Elimina un trabajo del taller que ya está cerrado.

    Salidas: la fila eliminada.
    Errores: ErrorNegocio si no existe o si sigue abierto (PENDIENTE, EN_PROCESO o COMPLETADO sin entregar).
    """
    trabajo = obtener_trabajo(con, orden_id)
    if trabajo is None:
        raise ErrorNegocio("El trabajo no existe.")
    if trabajo["estado"] not in ESTADOS_ELIMINABLES:
        raise ErrorNegocio(f"El trabajo N° {orden_id} está {trabajo['estado'].replace('_', ' ')}: solo se eliminan "
                           "trabajos ENTREGADOS o CANCELADOS. Cancélelo o entréguelo primero.")
    with con:
        con.execute("DELETE FROM ordenes_servicio WHERE id = ?", (orden_id,))
    return trabajo
