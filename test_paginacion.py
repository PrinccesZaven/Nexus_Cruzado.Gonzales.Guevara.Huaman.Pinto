"""Pruebas de la paginación: modelo (cortes y números recursivos) y sitio web (15 por página,
filtros que se conservan y números de página inválidos)."""
import re
import tempfile
import unittest
from pathlib import Path

from controlador.web import crear_app
from modelo import catalogo, config
from modelo.paginacion import numeros_de_pagina, paginar, total_paginas
from pruebas.apoyo import CLAVES, CLAVE_CLIENTE, base


class PruebasModeloPaginacion(unittest.TestCase):
    def test_cortes_de_15(self):
        self.assertEqual(config.ELEMENTOS_POR_PAGINA, 15)
        p = paginar(range(101), 2)
        self.assertEqual((p["elementos"][0], len(p["elementos"]), p["desde"], p["hasta"], p["paginas"]), (15, 15, 16, 30, 7))
        ultima = paginar(range(101), 7)
        self.assertEqual((len(ultima["elementos"]), ultima["desde"], ultima["hasta"]), (11, 91, 101))

    def test_pagina_fuera_de_rango_se_ajusta(self):
        self.assertEqual(paginar(range(20), 99)["pagina"], 2)
        self.assertEqual(paginar(range(20), -3)["pagina"], 1)
        vacia = paginar([], 5)
        self.assertEqual((vacia["pagina"], vacia["paginas"], vacia["desde"], vacia["elementos"]), (1, 1, 0, []))

    def test_total_de_paginas(self):
        self.assertEqual([total_paginas(n) for n in (0, 1, 15, 16, 30, 31)], [1, 1, 1, 2, 2, 3])

    def test_numeros_recursivos_con_saltos(self):
        self.assertEqual(numeros_de_pagina(1, 1), [1])
        self.assertEqual(numeros_de_pagina(1, 3), [1, 2, 3])
        self.assertEqual(numeros_de_pagina(5, 9), [1, None, 4, 5, 6, None, 9])
        self.assertEqual(numeros_de_pagina(9, 9), [1, None, 8, 9])
        self.assertEqual(len(numeros_de_pagina(5000, config.MAX_PAGINAS)), 7)


class PruebasWebPaginacion(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        ruta = Path(self.carpeta.name)
        self.app = crear_app(BASE_DATOS=ruta / "web.sqlite", HISTORIAL=ruta / "historial.json", SECRET_KEY="clave-" * 8)
        self.c = self.app.test_client()

    def tearDown(self):
        self.carpeta.cleanup()

    def token(self, url="/entrar"):
        return re.search(r'name="csrf" value="([^"]+)"', self.c.get(url).get_data(as_text=True)).group(1)

    def pagina(self, url):
        return self.c.get(url).get_data(as_text=True)

    def entrar_admin(self):
        self.c.post("/entrar", data={"csrf": self.token(), "usuario": "richard.soto", "clave": CLAVES["richard.soto"]})

    def filas(self, html):
        return html.count('<td><span class="producto">')

    def test_catalogo_del_administrador_de_15_en_15(self):
        self.entrar_admin()
        primera, segunda = self.pagina("/catalogo"), self.pagina("/catalogo?pagina=2")
        self.assertEqual((self.filas(primera), self.filas(segunda), self.filas(self.pagina("/catalogo?pagina=7"))),
                         (15, 15, 11))
        self.assertIn("1 a 15 de 101 productos", primera)
        self.assertIn("16 a 30 de 101 productos", segunda)
        self.assertIn('href="/catalogo?pagina=2"', primera)
        self.assertIn('aria-current="page">2<', segunda)

    def test_los_filtros_se_conservan_al_cambiar_de_pagina(self):
        self.entrar_admin()
        html = self.pagina("/catalogo?q=tinta")
        self.assertIn("de 10 productos", html)
        con = base()
        try:
            telefonos = next(c for c in catalogo.listar_categorias(con) if c["nombre"] == "Teléfonos")
            total = len(catalogo.listar_productos(con, telefonos["id"]))
        finally:
            con.close()
        con_categoria = self.pagina(f"/catalogo?categoria={telefonos['id']}")
        self.assertIn(f"1 a 15 de {total} productos", con_categoria)
        self.assertIn(f"/catalogo?pagina=2&amp;categoria={telefonos['id']}", con_categoria)

    def test_pagina_invalida_avisa_y_muestra_la_primera(self):
        self.entrar_admin()
        for valor in ("abc", "-1", "0", "99999999"):
            with self.subTest(valor=valor):
                html = self.pagina(f"/catalogo?pagina={valor}")
                self.assertIn("La página", html)
                self.assertIn("1 a 15 de 101 productos", html)
        self.assertIn("91 a 101 de 101 productos", self.pagina("/catalogo?pagina=50"))

    def test_otras_listas_paginadas(self):
        self.entrar_admin()
        for url in ("/vender", "/clientes", "/historial?ver=compras", "/historial?ver=ventas", "/servicio",
                    "/trabajadores", "/historial?ver=compras&pagina=2"):
            with self.subTest(url=url):
                self.assertEqual(self.c.get(url).status_code, 200)
        self.assertIn("1 a 15 de 101 compras", self.pagina("/historial?ver=compras"))

    def test_tienda_del_cliente_de_15_en_15(self):
        self.c.post("/registro", data={"csrf": self.token("/registro"), "tipo": "DNI", "numero": "45871236",
                                       "nombre": "María Núñez", "telefono": "976543210", "clave": CLAVE_CLIENTE,
                                       "clave2": CLAVE_CLIENTE})
        self.c.post("/entrar/cliente", data={"csrf": self.token("/entrar?como=cliente"), "tipo": "DNI",
                                             "numero": "45871236", "clave": CLAVE_CLIENTE})
        html = self.pagina("/tienda?pagina=3")
        self.assertEqual(html.count('class="vitrina__item"'), 15)
        self.assertIn("31 a 45 de 101 productos", html)
        self.assertIn("/tienda?pagina=4", html)
        for url in ("/mi-cuenta/compras", "/mi-cuenta/equipos"):
            with self.subTest(url=url):
                self.assertEqual(self.c.get(url).status_code, 200)


if __name__ == "__main__":
    unittest.main()
