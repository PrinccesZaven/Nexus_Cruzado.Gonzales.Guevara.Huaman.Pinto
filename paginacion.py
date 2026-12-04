"""Paginación de listas: como mucho 15 elementos por página.

Propósito: que ninguna lista larga (catálogo, tienda, historial, clientes, compras, trabajos)
se muestre entera. La consola y el sitio web reciben la misma página ya cortada, con los datos
para dibujar la navegación (anterior, números y siguiente).

Recursión: numeros_de_pagina arma recursivamente la lista de números que se muestran, con None
donde van puntos suspensivos (1 … 4 5 6 … 9).
"""
from modelo import config


def total_paginas(total, por_pagina=config.ELEMENTOS_POR_PAGINA):
    """Cantidad de páginas para un total de elementos (al menos 1, aunque la lista esté vacía)."""
    return max(1, -(-total // por_pagina))


def numeros_de_pagina(actual, ultima, numero=1, vecinas=1):
    """Números de página que se muestran, de forma recursiva desde «numero» hasta «ultima».

    Decisión: siempre la primera, la última y las vecinas de la actual; los saltos se marcan con
    None una sola vez. Ejemplo: actual 5 de 9 da [1, None, 4, 5, 6, None, 9].
    """
    if numero > ultima:
        return []
    visible = numero in (1, ultima) or abs(numero - actual) <= vecinas
    if visible:
        return [numero] + numeros_de_pagina(actual, ultima, numero + 1, vecinas)
    siguiente = actual - vecinas if numero < actual else ultima
    return [None] + numeros_de_pagina(actual, ultima, siguiente, vecinas)


def paginar(elementos, pagina=1, por_pagina=config.ELEMENTOS_POR_PAGINA):
    """Corta una lista en la página pedida.

    Entradas: la lista completa, el número de página (si se pasa del rango, se usa la primera o la
    última) y cuántos elementos por página (15).
    Salidas: diccionario con "elementos" (los de la página), "pagina", "paginas", "total",
    "desde" y "hasta" (posición del primero y del último, contando desde 1), "inicio" (índice del
    primero en la lista completa) y "numeros" (para la navegación).
    """
    elementos = list(elementos)
    total = len(elementos)
    paginas = total_paginas(total, por_pagina)
    pagina = min(max(1, pagina), paginas)
    inicio = (pagina - 1) * por_pagina
    corte = elementos[inicio:inicio + por_pagina]
    return {"elementos": corte, "pagina": pagina, "paginas": paginas, "total": total, "inicio": inicio,
            "desde": inicio + 1 if corte else 0, "hasta": inicio + len(corte),
            "numeros": numeros_de_pagina(pagina, paginas)}
