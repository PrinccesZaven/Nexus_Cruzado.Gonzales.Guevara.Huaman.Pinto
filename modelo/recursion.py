"""Algoritmos recursivos reutilizables.

Propósito: reunir en un solo módulo las funciones recursivas que usan el resto del modelo,
la vista y el controlador (sumar, buscar, ordenar, recorrer árboles, convertir a JSON).

Decisión de diseño: cuando la lista puede ser larga (ventas, productos, historial), se usa
"divide y vencerás": la función se llama a sí misma con cada mitad. Así la profundidad de la
recursión es log2(n) (unas 20 llamadas para un millón de elementos) y nunca se supera el límite
de recursión de Python (1000). La recursión lineal (un elemento por llamada) solo se usa donde
el tamaño está acotado: textos de hasta 300 caracteres, árboles de pocos niveles o listas de
pocas decenas de elementos.
"""
from datetime import date, datetime
from decimal import Decimal


def sumar(elementos, valor=lambda e: e):
    """Suma recursiva por mitades.

    Entradas: una secuencia y, opcionalmente, una función que extrae el número de cada elemento.
    Salidas: la suma (0 si la secuencia está vacía).
    """
    if not elementos:
        return 0
    if len(elementos) == 1:
        return valor(elementos[0])
    mitad = len(elementos) // 2
    return sumar(elementos[:mitad], valor) + sumar(elementos[mitad:], valor)


def contar(elementos, condicion):
    """Cuenta recursivamente cuántos elementos cumplen una condición.

    Entradas: secuencia y función que devuelve True o False.
    Salidas: número entero.
    """
    return sumar(elementos, lambda e: 1 if condicion(e) else 0)


def todos(elementos, condicion):
    """Indica si todos los elementos cumplen la condición (recursión por mitades).

    Entradas: secuencia (también sirve un texto) y la condición.
    Salidas: True si todos la cumplen; True también para una secuencia vacía.
    """
    if len(elementos) <= 1:
        return not elementos or bool(condicion(elementos[0]))
    mitad = len(elementos) // 2
    return todos(elementos[:mitad], condicion) and todos(elementos[mitad:], condicion)


def alguno(elementos, condicion):
    """Indica si al menos un elemento cumple la condición (recursión por mitades).

    Entradas: secuencia y condición.
    Salidas: True o False.
    """
    return not todos(elementos, lambda e: not condicion(e))


def filtrar(elementos, condicion):
    """Devuelve, en el mismo orden, los elementos que cumplen la condición.

    Entradas: secuencia y condición.
    Salidas: lista nueva.
    """
    if len(elementos) <= 1:
        return [e for e in elementos if condicion(e)]
    mitad = len(elementos) // 2
    return filtrar(elementos[:mitad], condicion) + filtrar(elementos[mitad:], condicion)


def maximo(elementos, clave=lambda e: e):
    """Devuelve el elemento con la clave más alta (el primero, si hay empate).

    Entradas: secuencia y función clave.
    Salidas: el elemento, o None si la secuencia está vacía.
    """
    if not elementos:
        return None
    if len(elementos) == 1:
        return elementos[0]
    mitad = len(elementos) // 2
    izquierda, derecha = maximo(elementos[:mitad], clave), maximo(elementos[mitad:], clave)
    return izquierda if clave(izquierda) >= clave(derecha) else derecha


def ordenar_mezcla(elementos, clave=lambda e: e, descendente=False):
    """Ordenamiento por mezcla (merge sort) recursivo y estable.

    Entradas: secuencia, función clave y si el orden es de mayor a menor.
    Salidas: lista nueva ordenada; la original no cambia.
    """
    elementos = list(elementos)
    if len(elementos) <= 1:
        return elementos
    mitad = len(elementos) // 2
    return _mezclar(ordenar_mezcla(elementos[:mitad], clave, descendente),
                    ordenar_mezcla(elementos[mitad:], clave, descendente), clave, descendente)


def _mezclar(izquierda, derecha, clave, descendente):
    """Une dos listas ya ordenadas en una sola lista ordenada."""
    resultado, i, j = [], 0, 0
    while i < len(izquierda) and j < len(derecha):
        a, b = clave(izquierda[i]), clave(derecha[j])
        if (a >= b) if descendente else (a <= b):
            resultado.append(izquierda[i])
            i += 1
        else:
            resultado.append(derecha[j])
            j += 1
    return resultado + izquierda[i:] + derecha[j:]


def ordenar_burbuja(elementos, clave=lambda e: e):
    """Ordenamiento burbuja en versión recursiva, para listas cortas.

    Cada llamada hace una pasada que lleva el mayor al final y luego se llama a sí misma
    con el resto. Se usa para hermanos de un mismo nivel del árbol de categorías (pocos
    elementos); para listas largas se usa ordenar_mezcla.

    Entradas: secuencia y función clave.
    Salidas: lista nueva ordenada de menor a mayor.
    """
    lista = list(elementos)
    if len(lista) <= 1:
        return lista
    lista, hubo_cambio = _pasada_burbuja(lista, 0, clave, False)
    if not hubo_cambio:
        return lista
    return ordenar_burbuja(lista[:-1], clave) + lista[-1:]


def _pasada_burbuja(lista, i, clave, hubo_cambio):
    """Una pasada recursiva de burbuja: compara la posición i con la siguiente."""
    if i >= len(lista) - 1:
        return lista, hubo_cambio
    if clave(lista[i]) > clave(lista[i + 1]):
        lista[i], lista[i + 1] = lista[i + 1], lista[i]
        hubo_cambio = True
    return _pasada_burbuja(lista, i + 1, clave, hubo_cambio)


def buscar_binaria(ordenados, objetivo, clave=lambda e: e, inicio=0, fin=None):
    """Búsqueda binaria recursiva en una lista ordenada por la misma clave.

    Entradas: lista ordenada, valor buscado, función clave y límites internos.
    Salidas: la posición del elemento, o -1 si no está.
    """
    fin = len(ordenados) - 1 if fin is None else fin
    if inicio > fin:
        return -1
    medio = (inicio + fin) // 2
    valor = clave(ordenados[medio])
    if valor == objetivo:
        return medio
    if valor < objetivo:
        return buscar_binaria(ordenados, objetivo, clave, medio + 1, fin)
    return buscar_binaria(ordenados, objetivo, clave, inicio, medio - 1)


def construir_arbol(filas, padre=None, nivel=0, orden=lambda f: f["nombre"].casefold()):
    """Arma un árbol a partir de filas que indican su padre (campo "padre_id").

    Entradas: filas con "id" y "padre_id", el id del padre a partir del cual construir y el nivel.
    Salidas: lista de nodos (diccionarios) con "nivel" e "hijos", ordenados por nombre.
    """
    hermanos = ordenar_burbuja([f for f in filas if f["padre_id"] == padre], orden)
    return [{**dict(f), "nivel": nivel, "hijos": construir_arbol(filas, f["id"], nivel + 1, orden)}
            for f in hermanos]


def aplanar(arbol):
    """Recorre un árbol en preorden (padre antes que sus hijos) y lo convierte en lista.

    Entradas: lista de nodos con "hijos".
    Salidas: lista de nodos sin la clave "hijos", en el orden en que se muestran; cada nodo indica
    con "tiene_hijos" si agrupa otros (en el catálogo, una categoría que no es final).
    """
    if not arbol:
        return []
    nodo, *resto = arbol
    sin_hijos = {**{k: v for k, v in nodo.items() if k != "hijos"}, "tiene_hijos": bool(nodo["hijos"])}
    return [sin_hijos] + aplanar(nodo["hijos"]) + aplanar(resto)


def total_por_rama(nodo, valor):
    """Suma un valor en un nodo y en todos sus descendientes.

    Entradas: nodo del árbol y función que da el valor propio de cada nodo.
    Salidas: el total de la rama.
    """
    return valor(nodo) + sumar(nodo["hijos"], lambda hijo: total_por_rama(hijo, valor))


def a_json(valor):
    """Convierte recursivamente un valor a tipos que JSON puede guardar.

    Recorre diccionarios, listas, tuplas y filas de SQLite a cualquier profundidad.
    Entradas: cualquier valor.
    Salidas: el mismo contenido con Decimal convertido a float y fechas a texto ISO.
    """
    if isinstance(valor, dict):
        return {str(k): a_json(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [a_json(v) for v in valor]
    if hasattr(valor, "keys") and hasattr(valor, "__getitem__"):
        return a_json({k: valor[k] for k in valor.keys()})
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    return valor


def agrupar_miles(digitos, separador=","):
    """Inserta separadores de miles en un texto de dígitos, de derecha a izquierda.

    Entradas: texto solo con dígitos, por ejemplo "1234567".
    Salidas: "1,234,567".
    """
    if len(digitos) <= 3:
        return digitos
    return agrupar_miles(digitos[:-3], separador) + separador + digitos[-3:]


def racha_maxima(texto, i=1, actual=1, maxima=1):
    """Longitud de la racha más larga de un mismo carácter seguido (sin distinguir mayúsculas).

    Recursión lineal acotada: los textos validados nunca superan 300 caracteres.
    Entradas: texto.
    Salidas: entero; por ejemplo, 4 para "Aaaana".
    """
    if i >= len(texto):
        return maxima if texto else 0
    actual = actual + 1 if texto[i].casefold() == texto[i - 1].casefold() else 1
    return racha_maxima(texto, i + 1, actual, max(maxima, actual))


def primera_falla(reglas):
    """Recorre una lista de reglas (falla, mensaje) y devuelve el mensaje de la primera que falla.

    Entradas: secuencia de pares (bool, texto).
    Salidas: el texto de la primera regla incumplida, o None si todas se cumplen.
    """
    if not reglas:
        return None
    falla, mensaje = reglas[0]
    return mensaje if falla else primera_falla(reglas[1:])
