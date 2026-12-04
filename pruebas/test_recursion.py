"""Pruebas de los algoritmos recursivos (modelo/recursion.py)."""
import sys
import unittest
from datetime import datetime
from decimal import Decimal

from modelo import recursion as r


class PruebasRecursion(unittest.TestCase):
    def test_sumar_y_contar(self):
        self.assertEqual(r.sumar([]), 0)
        self.assertEqual(r.sumar([1, 2, 3, 4, 5]), 15)
        self.assertEqual(r.sumar([{"m": 10}, {"m": 5}], lambda e: e["m"]), 15)
        self.assertEqual(r.contar("Aeiou xyz", str.isupper), 1)

    def test_divide_y_venceras_no_desborda_la_pila(self):
        grande = list(range(100_000))
        self.assertGreater(len(grande), sys.getrecursionlimit())
        self.assertEqual(r.sumar(grande), sum(grande))
        self.assertEqual(r.maximo(grande), 99_999)
        self.assertEqual(r.ordenar_mezcla(grande[::-1])[:3], [0, 1, 2])

    def test_todos_alguno_filtrar(self):
        self.assertTrue(r.todos("12345", str.isdigit))
        self.assertFalse(r.todos("123a5", str.isdigit))
        self.assertTrue(r.todos("", str.isdigit))
        self.assertTrue(r.alguno("abc1", str.isdigit))
        self.assertEqual(r.filtrar([5, 2, 8, 1], lambda x: x > 3), [5, 8])

    def test_ordenamientos_coinciden_con_sorted(self):
        datos = [5, 3, 9, 1, 5, 7, 2, 8]
        self.assertEqual(r.ordenar_mezcla(datos), sorted(datos))
        self.assertEqual(r.ordenar_mezcla(datos, descendente=True), sorted(datos, reverse=True))
        self.assertEqual(r.ordenar_burbuja(datos), sorted(datos))
        self.assertEqual(r.ordenar_burbuja([]), [])
        self.assertEqual(r.ordenar_burbuja(["b", "A", "c"], clave=str.casefold), ["A", "b", "c"])

    def test_mezcla_es_estable(self):
        filas = [("a", 2), ("b", 1), ("c", 2), ("d", 1)]
        self.assertEqual(r.ordenar_mezcla(filas, clave=lambda f: f[1]), [("b", 1), ("d", 1), ("a", 2), ("c", 2)])

    def test_busqueda_binaria(self):
        datos = [1, 3, 5, 7, 9, 11]
        self.assertEqual([r.buscar_binaria(datos, x) for x in (1, 7, 11)], [0, 3, 5])
        self.assertEqual(r.buscar_binaria(datos, 4), -1)
        self.assertEqual(r.buscar_binaria([], 4), -1)

    def test_arbol_aplanar_y_total_por_rama(self):
        filas = [{"id": 1, "padre_id": None, "nombre": "B", "n": 1}, {"id": 2, "padre_id": 1, "nombre": "Hijo", "n": 2},
                 {"id": 3, "padre_id": 2, "nombre": "Nieto", "n": 3}, {"id": 4, "padre_id": None, "nombre": "A", "n": 4}]
        arbol = r.construir_arbol(filas)
        self.assertEqual([n["nombre"] for n in arbol], ["A", "B"])
        self.assertEqual([(n["nombre"], n["nivel"]) for n in r.aplanar(arbol)],
                         [("A", 0), ("B", 0), ("Hijo", 1), ("Nieto", 2)])
        self.assertEqual(r.total_por_rama(arbol[1], lambda n: n["n"]), 6)

    def test_a_json_recorre_estructuras_anidadas(self):
        dato = {"a": [Decimal("1.50"), {"b": (datetime(2026, 1, 2, 3, 4), 2)}]}
        self.assertEqual(r.a_json(dato), {"a": [1.5, {"b": ["2026-01-02T03:04:00", 2]}]})

    def test_agrupar_miles_y_rachas(self):
        self.assertEqual([r.agrupar_miles(x) for x in ("5", "1234", "1234567")], ["5", "1,234", "1,234,567"])
        self.assertEqual([r.racha_maxima(x) for x in ("", "abc", "Aaaana", "xx")], [0, 1, 4, 2])

    def test_primera_falla(self):
        self.assertIsNone(r.primera_falla(()))
        self.assertEqual(r.primera_falla(((False, "a"), (True, "b"), (True, "c"))), "b")


if __name__ == "__main__":
    unittest.main()
