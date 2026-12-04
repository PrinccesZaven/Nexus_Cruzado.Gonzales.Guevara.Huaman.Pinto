"""Informes e historial automático en JSON.

Propósito: resumir el negocio (ingresos, costos, ganancia, stock bajo) y mantener el archivo
modelo/datos/nexus_digital_historial.json actualizado después de cada operación.

Recursión: el historial completo se convierte a JSON con a_json, que recorre recursivamente
diccionarios y listas anidadas; la ganancia de un período se suma por mitades.
"""
import json
import os
from datetime import datetime

from modelo import config
from modelo.empresa import EMPRESA
from modelo.base_datos.conexion import consultar, uno
from modelo.recursion import a_json, maximo, sumar


def _soles(campo, alias):
    """Fragmento SQL que convierte céntimos a soles con 2 decimales. Los paréntesis evitan errores de precedencia."""
    return f"ROUND(({campo}) / 100.0, 2) AS {alias}"


def _orden(limite, campo):
    """Fragmento SQL de orden: los más recientes primero si hay límite; si no, en orden de registro."""
    return (f" ORDER BY {campo} DESC LIMIT ?", (limite,)) if limite else (f" ORDER BY {campo}", ())


def resumen_general(con):
    """Informe de gestión: ventas, ingresos, descuentos, costo, ganancia, compras, clientes,
    trabajos abiertos, los tres más vendidos y los productos con stock bajo."""
    r = dict(uno(con, "SELECT (SELECT COUNT(*) FROM ventas) AS ventas_registradas, "
                      "(SELECT COALESCE(SUM(total_centimos), 0) FROM ventas) AS ingresos, "
                      "(SELECT COALESCE(SUM(descuento_centimos), 0) FROM ventas) AS descuentos_otorgados, "
                      "(SELECT COALESCE(SUM(cantidad * costo_unitario_centimos), 0) FROM detalle_venta) AS costo_de_lo_vendido, "
                      "(SELECT COUNT(*) FROM compras) AS compras_registradas, "
                      "(SELECT COALESCE(SUM(total_centimos), 0) FROM compras) AS invertido_en_compras, "
                      "(SELECT COUNT(*) FROM clientes) AS clientes, "
                      "(SELECT COUNT(*) FROM ventas WHERE canal = 'EN_LINEA') AS ventas_en_linea, "
                      "(SELECT COUNT(*) FROM usuarios WHERE rol = 'CLIENTE' AND eliminado_en IS NULL) AS clientes_con_cuenta, "
                      "(SELECT COUNT(*) FROM ordenes_servicio WHERE estado IN ('PENDIENTE', 'EN_PROCESO')) "
                      "AS ordenes_servicio_abiertas"))
    r["ganancia_bruta"] = r["ingresos"] - r["costo_de_lo_vendido"]
    vendidos = consultar(con, "SELECT p.nombre, SUM(d.cantidad) AS unidades FROM detalle_venta d "
                              "JOIN productos p ON p.id = d.producto_id GROUP BY p.id ORDER BY unidades DESC, p.nombre")
    r["mas_vendidos"] = [tuple(f) for f in vendidos[:3]]
    estrella = maximo(vendidos, clave=lambda f: f["unidades"])
    r["producto_estrella"] = estrella["nombre"] if estrella else None
    r["stock_bajo"] = [tuple(f) for f in consultar(
        con, "SELECT nombre, stock FROM productos WHERE stock <= ? ORDER BY stock, nombre", config.STOCK_MINIMO_ALERTA)]
    return r


def ultimas_ventas(con, limite=5):
    """Las últimas ventas (id, fecha, cliente y total)."""
    return consultar(con, "SELECT v.id, v.fecha, c.nombre AS cliente, v.total_centimos FROM ventas v "
                          "JOIN clientes c ON c.id = v.cliente_id ORDER BY v.id DESC LIMIT ?", limite)


def historial_compras(con, limite=None):
    """Compras al proveedor con montos en soles; las más recientes primero si se indica un límite."""
    orden, parametros = _orden(limite, "co.id")
    return [dict(f) for f in consultar(
        con, f"SELECT co.id AS compra_id, co.fecha, co.proveedor, pr.nombre AS producto, co.cantidad, "
             f"{_soles('co.costo_unitario_centimos', 'costo_unitario')}, {_soles('co.total_centimos', 'total')}, "
             f"COALESCE(u.usuario, 'sistema') AS registrado_por FROM compras co "
             f"JOIN productos pr ON pr.id = co.producto_id LEFT JOIN usuarios u ON u.id = co.usuario_id" + orden,
        *parametros)]


def historial_ventas(con, limite=None):
    """Ventas con canal (tienda o en línea), pago (método enmascarado y código), cliente, productos,
    totales y ganancia en soles."""
    orden, parametros = _orden(limite, "v.id")
    ventas = []
    for f in consultar(con, f"SELECT v.id AS venta_id, v.fecha, v.canal, u.usuario AS vendedor, "
                            f"COALESCE(pa.metodo, 'EFECTIVO') AS metodo_pago, pa.detalle AS detalle_pago, "
                            f"pa.codigo_operacion, c.tipo_documento, "
                            f"c.numero_documento, c.nombre, {_soles('v.subtotal_centimos', 'subtotal')}, "
                            f"{_soles('v.descuento_centimos', 'descuento')}, {_soles('v.total_centimos', 'total')}, "
                            f"{_soles('v.igv_centimos', 'igv_incluido')}, "
                            f"{_soles('v.total_centimos - (SELECT SUM(cantidad * costo_unitario_centimos) FROM detalle_venta WHERE venta_id = v.id)', 'ganancia')} "
                            f"FROM ventas v JOIN clientes c ON c.id = v.cliente_id JOIN usuarios u ON u.id = v.usuario_id "
                            f"LEFT JOIN pagos pa ON pa.venta_id = v.id"
                            + orden, *parametros):
        venta = dict(f)
        venta["cliente"] = {k: venta.pop(k) for k in ("tipo_documento", "numero_documento", "nombre")}
        venta["productos"] = [dict(d) for d in consultar(
            con, f"SELECT p.nombre AS producto, d.cantidad, {_soles('d.precio_unitario_centimos', 'precio_unitario')}, "
                 f"{_soles('d.subtotal_centimos', 'subtotal')} FROM detalle_venta d JOIN productos p ON p.id = d.producto_id "
                 f"WHERE d.venta_id = ? ORDER BY d.id", venta["venta_id"])]
        ventas.append(venta)
    return ventas


def historial_trabajos(con):
    """Todos los trabajos del taller, en orden de ingreso."""
    return [dict(f) for f in consultar(
        con, f"SELECT o.id AS trabajo_id, o.fecha_ingreso, c.nombre AS cliente, o.equipo, o.falla_reportada, o.estado, "
             f"COALESCE(t.usuario, 'sin asignar') AS trabajador, o.trabajo_realizado, o.completado_en, "
             f"{_soles('o.costo_estimado_centimos', 'costo_estimado')} FROM ordenes_servicio o "
             f"JOIN clientes c ON c.id = o.cliente_id LEFT JOIN usuarios t ON t.id = o.tecnico_id ORDER BY o.id")]


def construir_historial(con):
    """Arma el contenido completo del historial JSON (resumen, compras, ventas y trabajos)."""
    r = resumen_general(con)
    ventas = historial_ventas(con)
    return a_json({
        "empresa": EMPRESA["razon_social"], "sitio_web": EMPRESA["sitio_web"], "actualizado_en": datetime.now().isoformat(timespec="seconds"),
        "moneda": "PEN",
        "resumen": {"ventas_registradas": r["ventas_registradas"], "ingresos": r["ingresos"] / 100,
                    "ganancia_bruta": round(sumar(ventas, lambda v: v["ganancia"]), 2),
                    "compras_registradas": r["compras_registradas"],
                    "invertido_en_compras": r["invertido_en_compras"] / 100,
                    "producto_estrella": r["producto_estrella"]},
        "compras": historial_compras(con), "ventas": ventas, "trabajos_mantenimiento": historial_trabajos(con),
    })


def actualizar_historial_json(con, ruta=config.RUTA_HISTORIAL_JSON):
    """Reescribe el historial JSON de forma atómica (archivo temporal y luego reemplazo).

    Así, si el programa se corta a mitad de la escritura, el archivo anterior queda intacto.
    Salidas: la ruta del archivo.
    """
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_suffix(".tmp")
    temporal.write_text(json.dumps(construir_historial(con), indent=4, ensure_ascii=False), encoding="utf-8")
    os.replace(temporal, ruta)
    return ruta
