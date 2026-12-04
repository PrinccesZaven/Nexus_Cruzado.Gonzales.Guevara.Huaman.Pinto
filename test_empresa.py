"""Pruebas del catálogo y los datos tomados de nexusdigitalsrl.com: empresa, marcas, categorías,
productos, colecciones (Gamers y Ofertas), precio anterior de las ofertas y logo."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from modelo import catalogo, config, empresa, pagos, validaciones as v
from modelo.base_datos import datos_iniciales as d
from modelo.errores import ErrorNegocio, ErrorValidacion
from pruebas.apoyo import MOUSE, Prueba, base, producto


class PruebasEmpresa(unittest.TestCase):
    def test_datos_de_la_web(self):
        e = empresa.datos()
        self.assertEqual((e["razon_social"], e["eslogan"], e["lema"]),
                         ("NEXUS DIGITAL S.R.L.", "Lo mejor en tecnología", "Venta, Soporte y Soluciones"))
        self.assertIn("Jr. Del Comercio 360, Cajamarca", e["tiendas"])
        self.assertEqual(e["telefonos_texto"], "967 312 229 / 944 762 847")
        self.assertTrue(all(url.startswith("https://") for _, url in e["redes"] + e["politicas"]))

    def test_enlaces_a_la_web(self):
        self.assertEqual(empresa.enlace_producto("Mouse gamer Teros TE-1211G"),
                         "https://www.nexusdigitalsrl.com/search?q=Mouse+gamer+Teros+TE-1211G")
        self.assertEqual(empresa.enlace_coleccion("gamers"), "https://www.nexusdigitalsrl.com/collections/gamers")
        self.assertIsNone(empresa.enlace_coleccion(None))
        self.assertEqual(empresa.enlace_whatsapp("Hola"), "https://wa.me/51944762847?text=Hola")

    def test_logo_oficial_o_respaldo(self):
        with tempfile.TemporaryDirectory() as carpeta:
            self.assertIsNone(empresa.archivo_logo(carpeta))
            (Path(carpeta) / "logo_nexus.png").write_bytes(b"\x89PNG")
            self.assertEqual(empresa.archivo_logo(carpeta), "logo_nexus.png")


class PruebasDatosIniciales(Prueba):
    def test_cada_producto_cumple_las_reglas_del_sistema(self):
        nombres = set()
        for p in d.PRODUCTOS:
            with self.subTest(producto=p["nombre"]):
                self.assertEqual(v.validar_nombre_producto(p["nombre"]), p["nombre"])
                self.assertEqual(v.validar_descripcion(p["descripcion"]), p["descripcion"])
                self.assertTrue(config.MONTO_PRODUCTO[0] <= p["precio"] <= config.MONTO_PRODUCTO[1])
                self.assertTrue(p["antes"] is None or p["antes"] > p["precio"])
                self.assertNotIn(p["nombre"].casefold(), nombres)
                nombres.add(p["nombre"].casefold())

    def test_marcas_y_categorias_existen(self):
        marcas = {m for m, _ in d.MARCAS}
        categorias = {c[0] for c in d.CATEGORIAS}
        for p in d.PRODUCTOS:
            with self.subTest(producto=p["nombre"]):
                self.assertTrue(p["marca"] is None or p["marca"] in marcas)
                self.assertIn(p["categoria"], categorias)


class PruebasCatalogoWeb(Prueba):
    def setUp(self):
        self.con = base()

    def tearDown(self):
        self.con.close()

    def test_carga_inicial_completa(self):
        self.assertEqual(len(catalogo.listar_productos(self.con)), len(d.PRODUCTOS))
        self.assertEqual(len(catalogo.listar_marcas(self.con)), len(d.MARCAS))
        self.assertEqual([m["nombre"] for m in catalogo.listar_marcas(self.con, solo_aliadas=True)],
                         ["Brother", "Epson", "HP", "Konica Minolta", "Kyocera", "Lenovo", "LG", "Oukitel", "Ricoh",
                          "Teros", "Toshiba"])

    def test_costo_estimado_deja_el_margen_recomendado(self):
        p = producto(self.con, "Brother DCP-T530DW")
        self.assertEqual((p["precio_centimos"], p["costo_centimos"]), (75_000, 63_750))
        self.assertEqual(producto(self.con, MOUSE)["costo_centimos"], 2_300)

    def test_colecciones_gamers_y_ofertas(self):
        gamers = [p["nombre"] for p in catalogo.listar_productos(self.con, coleccion="gamers")]
        self.assertEqual(len(gamers), 5)
        self.assertIn("Monitor LG 24BR650 24 pulgadas", gamers)
        ofertas = {p["nombre"]: p["precio_antes_centimos"] for p in catalogo.listar_productos(self.con, coleccion="ofertas")}
        self.assertEqual(ofertas, {"Brother MFC-T930DW": 140_000, "Mouse gamer Teros TE-1211G": 6_000,
                                   "Oukitel WP35 5G 24GB + 256GB": 150_000})

    def test_filtro_por_marca_y_categoria(self):
        lg = next(m for m in catalogo.listar_marcas(self.con) if m["nombre"] == "LG")
        self.assertEqual(len(catalogo.listar_productos(self.con, marca_id=lg["id"])), 2)
        tintas = next(c for c in catalogo.listar_categorias(self.con) if c["nombre"] == "Tintas originales")
        epson = next(m for m in catalogo.listar_marcas(self.con) if m["nombre"] == "Epson")
        self.assertEqual(len(catalogo.listar_productos(self.con, tintas["id"], marca_id=epson["id"])), 8)

    def test_oferta_guarda_el_precio_anterior(self):
        p = producto(self.con, "Brother HL-1212W")
        catalogo.actualizar_precio(self.con, p["id"], 37_990, oferta=True)
        self.assertEqual((producto(self.con, "Brother HL-1212W")["precio_antes_centimos"]), 40_000)
        catalogo.actualizar_precio(self.con, p["id"], 36_990, oferta=True)
        self.assertEqual(producto(self.con, "Brother HL-1212W")["precio_antes_centimos"], 40_000)
        with self.assertRaisesRegex(ErrorNegocio, "menor que el actual"):
            catalogo.actualizar_precio(self.con, p["id"], 41_000, oferta=True)
        catalogo.actualizar_precio(self.con, p["id"], 39_990)
        self.assertIsNone(producto(self.con, "Brother HL-1212W")["precio_antes_centimos"])

    def test_registrar_con_marca_descripcion_y_gamers(self):
        teros = next(m for m in catalogo.listar_marcas(self.con) if m["nombre"] == "Teros")
        pid = catalogo.registrar_producto(self.con, "Teclado gamer Teros TE-4062", 11, 5_000, 7_990, 5, "Teros SAC", 1,
                                          teros["id"], "Teclado mecánico con luces RGB.", True)
        p = catalogo.obtener_producto(self.con, pid)
        self.assertEqual((p["marca"], p["gamer"], p["descripcion"]), ("Teros", 1, "Teclado mecánico con luces RGB."))
        with self.assertRaisesRegex(ErrorNegocio, "marca"):
            catalogo.registrar_producto(self.con, "Teclado X", 11, 5_000, 7_990, 0, "Prov", 1, 999)

    def test_descripcion_opcional_con_limites(self):
        self.assertIsNone(v.validar_descripcion("   "))
        self.assertRechaza(ErrorValidacion, v.validar_descripcion, "Corta", "x" * 201, "<b>Negrita</b>")

    def test_equipos_de_mas_de_20000_se_cotizan(self):
        ricoh = producto(self.con, "Ricoh Pro C5300S")
        self.assertFalse(pagos.se_vende_en_linea(ricoh))
        self.assertTrue(pagos.se_vende_en_linea(producto(self.con, MOUSE)))
        with self.assertRaisesRegex(ErrorNegocio, "WhatsApp"):
            pagos.validar_carrito_en_linea(self.con, {ricoh["id"]: 1})

    def test_la_base_protege_ofertas_marcas_y_secciones(self):
        p = producto(self.con, MOUSE)
        for sql, datos in (("UPDATE productos SET precio_antes_centimos = ? WHERE id = ?", (3_500, p["id"])),
                           ("UPDATE productos SET gamer = 2 WHERE id = ?", (p["id"],)),
                           ("UPDATE productos SET descripcion = 'corta' WHERE id = ?", (p["id"],)),
                           ("UPDATE productos SET precio_centimos = 10000001 WHERE id = ?", (p["id"],)),
                           ("UPDATE categorias SET seccion_web = 'https://otro.com' WHERE id = 1", ()),
                           ("INSERT INTO marcas (nombre) VALUES ('teros')", ())):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                with self.con:
                    self.con.execute(sql, datos)


if __name__ == "__main__":
    unittest.main()
