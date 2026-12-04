"""Cálculos con dinero.

Propósito: hacer todos los cálculos de precios, márgenes, descuentos e IGV con enteros
(céntimos) y Decimal, nunca con float, para que S/ 0.10 + S/ 0.20 dé exactamente S/ 0.30.

Unidades: los montos están en céntimos (S/ 12.50 = 1250) y los márgenes en puntos básicos
(PB): 10 000 PB = 100 %, 1 500 PB = 15 %.
"""
from decimal import ROUND_HALF_UP, Decimal

from modelo import config
from modelo.recursion import agrupar_miles

PB = 10_000


def redondear(valor):
    """Redondea un Decimal al entero más cercano (0.5 sube), como en una caja registradora.

    Entradas: Decimal.
    Salidas: entero.
    """
    return int(valor.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def soles_a_centimos(soles):
    """Convierte soles (Decimal) a céntimos (entero).

    Entradas: Decimal("12.5").
    Salidas: 1250.
    """
    return redondear(soles * 100)


def formatear(centimos):
    """Muestra un monto en soles con separador de miles (agrupado de forma recursiva).

    Entradas: céntimos, por ejemplo 125090.
    Salidas: texto "S/ 1,250.90".
    """
    signo = "-" if centimos < 0 else ""
    soles, resto = divmod(abs(centimos), 100)
    return f"{signo}{config.MONEDA} {agrupar_miles(str(soles))}.{resto:02d}"


def aplicar_porcentaje(centimos, porcentaje):
    """Calcula un porcentaje de un monto.

    Entradas: céntimos y porcentaje como Decimal (0.07 = 7 %).
    Salidas: céntimos redondeados.
    """
    return redondear(Decimal(centimos) * porcentaje)


def formatear_porcentaje(porcentaje):
    """Muestra un porcentaje sin ceros de sobra.

    Entradas: Decimal("0.07").
    Salidas: "7 %".
    """
    return f"{(porcentaje * 100).normalize():f} %"


def precio_para_margen(costo, margen_pb):
    """Precio mínimo para obtener un margen sobre el precio de venta.

    Fórmula: precio = costo / (1 - margen), redondeada hacia arriba para no perder margen.
    Entradas: costo en céntimos y margen en PB (de 0 a 9 999).
    Salidas: precio en céntimos.
    """
    if not 0 <= margen_pb < PB:
        raise ValueError("El margen debe estar entre 0 % y 99.99 %.")
    return -(-costo * PB // (PB - margen_pb))


def redondear_precio_comercial(centimos):
    """Sube un precio al siguiente valor terminado en .90 (por ejemplo, 1 333.34 a 1 333.90).

    Entradas: céntimos.
    Salidas: céntimos terminados en 90, nunca menores que el valor recibido.
    """
    candidato = centimos // 100 * 100 + 90
    return candidato if candidato >= centimos else candidato + 100


def margen_real(costo, precio):
    """Margen sobre el precio de venta.

    Entradas: costo y precio en céntimos.
    Salidas: Decimal; 0.25 significa que el 25 % del precio es ganancia.
    """
    return Decimal(precio - costo) / Decimal(precio)


def desglosar_igv(total):
    """Separa la base imponible y el IGV de un total que ya incluye IGV.

    Entradas: total en céntimos.
    Salidas: tupla (base, igv) en céntimos; base + igv = total.
    """
    base = redondear(Decimal(total) / (1 + config.TASA_IGV))
    return base, total - base
