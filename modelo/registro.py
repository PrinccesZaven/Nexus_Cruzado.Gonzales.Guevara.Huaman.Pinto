"""Bitácora de operaciones (archivo de log).

Propósito: dejar constancia de quién hizo qué y cuándo, sin datos personales y sin permitir
que un texto malicioso fabrique líneas falsas.
"""
import logging
import re
from datetime import datetime

from modelo import config


def neutralizar(texto):
    """Quita saltos de línea, tabulaciones y barras verticales de un texto para el log.

    Entradas: cualquier valor.
    Salidas: texto de una sola línea, de 300 caracteres como máximo.
    """
    return re.sub(r"[\r\n\t|]", " ", str(texto))[:300]


def registrar_evento(tipo, detalle, usuario="sistema"):
    """Agrega una línea al log de operaciones.

    Entradas: tipo de evento (por ejemplo "VENTA"), detalle y usuario que lo hizo.
    Salidas: ninguna. Si el archivo no se puede escribir, lo avisa con el módulo logging (el
    modelo no imprime en pantalla) y el sistema sigue funcionando.
    """
    linea = " | ".join((f"{datetime.now():%Y-%m-%d %H:%M:%S}", neutralizar(usuario),
                        neutralizar(tipo).upper(), neutralizar(detalle)))
    try:
        config.RUTA_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(config.RUTA_LOG, "a", encoding="utf-8") as archivo:
            archivo.write(linea + "\n")
    except OSError as e:
        logging.getLogger(__name__).warning("No se pudo escribir en el log: %s", e)
