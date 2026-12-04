"""Formato de presentación común a la consola y al sitio web.

Propósito: que los textos que ve el usuario (estados, fechas, disponibilidad, márgenes, ahorro
de una oferta) se escriban igual en las dos vistas. Son funciones puras: reciben datos ya
calculados por el modelo y devuelven texto. No consultan la base de datos.

Decisión: el formato de soles se reutiliza de modelo.dinero (función pura, sin acceso a datos),
porque el modelo también lo necesita en sus mensajes de error y así existe una sola versión.
"""
from decimal import Decimal

from modelo import config, dinero

ESTADOS = {"PENDIENTE": "Pendiente", "EN_PROCESO": "En proceso", "COMPLETADO": "Listo para entregar",
           "ENTREGADO": "Entregado", "CANCELADO": "Cancelado"}
MESES_CORTOS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
soles = dinero.formatear


def estado(clave):
    """Nombre legible de un estado del taller ("EN_PROCESO" da "En proceso")."""
    return ESTADOS.get(clave, clave)


def disponibilidad(stock):
    """Texto de disponibilidad para el cliente, sin revelar el stock exacto cuando sobra."""
    if stock == 0:
        return "Agotado"
    return "Últimas unidades" if stock <= config.STOCK_MINIMO_ALERTA else "Disponible"


def margen(costo, precio):
    """Margen de un precio como texto ("18.1 %")."""
    return dinero.formatear_porcentaje(dinero.margen_real(costo, precio).quantize(Decimal("0.001")))


def ahorro(antes, precio):
    """Descuento de una oferta como texto ("-25 %"), igual que la etiqueta de la tienda web."""
    if not antes or antes <= precio:
        return ""
    return f"-{(Decimal(antes - precio) * 100 / antes).quantize(Decimal('1'))} %"


def fecha(texto):
    """"2026-11-20 14:30:00" a "20/11/2026 14:30"."""
    return f"{texto[8:10]}/{texto[5:7]}/{texto[:4]} {texto[11:16]}" if texto else ""


def fecha_corta(texto):
    """"2026-11-20 14:30:00" a "20 nov, 14:30"."""
    return f"{int(texto[8:10])} {MESES_CORTOS[int(texto[5:7]) - 1]}, {texto[11:16]}" if texto else ""


NOMBRES_CAMPOS = {"nombre": "nombre", "categoria_id": "categoría", "marca_id": "marca", "proveedor": "proveedor",
                  "descripcion": "descripción", "gamer": "colección Gamers"}


def lista_de_campos(campos):
    """Une nombres de campos en español: ["nombre", "marca_id"] → "nombre y marca"."""
    nombres = [NOMBRES_CAMPOS.get(c, c) for c in campos]
    return nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1]
