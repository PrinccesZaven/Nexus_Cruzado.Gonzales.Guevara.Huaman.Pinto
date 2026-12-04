"""Versión 12: validaciones independientes por campo, editar y eliminar productos, y eliminar
registros del historial (modelo, web y consola).

Valores de prueba usados aquí (los mismos de la guía):
- Producto inicial «SSD Kingston A400 240 GB» (marca Kingston, categoría Almacenamiento).
- Mouse inicial «Mouse inalámbrico Teros TE-1230CS» (marca Teros, colección Gamers).
"""
import io
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from controlador.consola.aplicacion import ejecutar
from controlador.web import crear_app
from modelo import catalogo, config, historial as hist, servicio_tecnico as st, validaciones as v, ventas
from modelo.base_datos import conexion as bd
from modelo.errores import ErrorNegocio, ErrorValidacion
from pruebas.apoyo import CLAVE_ADMIN, CLAVES, MOUSE, Prueba, base, cliente_con_cuenta, numero_en_lista, producto, sesion

SSD = "SSD Kingston A400 240 GB"


class PruebasReglasPorCampo(Prueba):
    """Cada campo tiene sus propias reglas: lo que vale para uno no vale para otro."""

    def test_nombre_del_producto_debe_incluir_su_marca(self):
        self.assertEqual(v.validar_nombre_producto("Mouse gamer Teros TE-1211G", "Teros"), "Mouse gamer Teros TE-1211G")
        self.assertEqual(v.validar_nombre_producto("Impresora EPSON L3250", "Epson"), "Impresora EPSON L3250")
        self.assertRechaza(ErrorValidacion, lambda t: v.validar_nombre_producto(t, "Teros"),
                           "Mouse gamer TE-1211G", "Teros", "TEROS")
        self.assertRechaza(ErrorValidacion, v.validar_nombre_producto, "A-12", "Mouse--X", "1 TB 99")

    def test_razon_social_con_ruc_20_exige_forma_societaria(self):
        self.assertEqual(v.validar_razon_social("Minera Yanacocha S.R.L.", "20131312955"), "Minera Yanacocha S.R.L.")
        self.assertEqual(v.validar_razon_social("Deltron Peru SAC", "20131312955"), "Deltron Peru SAC")
        self.assertEqual(v.validar_razon_social("Gobierno Regional", "15123456786"), "Gobierno Regional")
        self.assertRechaza(ErrorValidacion, lambda t: v.validar_razon_social(t, "20131312955"), "SUNAT", "S.A.", "Hola--S.A.C.")

    def test_ruc_10_usa_las_reglas_del_nombre_de_persona(self):
        self.assertEqual(v.validar_nombre_cliente("RUC", "Carlos Díaz", "10458712361"), "Carlos Díaz")
        self.assertRechaza(ErrorValidacion, lambda t: v.validar_nombre_cliente("RUC", t, "10458712361"),
                           "Ferretería 2000", "Carlos")

    def test_proveedor_tiene_sus_propias_reglas(self):
        self.assertEqual(v.validar_proveedor("Deltron Perú S.A.C."), "Deltron Perú S.A.C.")
        self.assertRechaza(ErrorValidacion, v.validar_proveedor, "S.A.C.", "12345", "Prov/Norte", "D'Ono Perú", "AB")

    def test_descripcion_sin_enlaces_y_con_dos_palabras(self):
        self.assertIsNone(v.validar_descripcion("   "))
        self.assertEqual(v.validar_descripcion("Panel IPS de 165 Hz con HDMI."), "Panel IPS de 165 Hz con HDMI.")
        self.assertRechaza(ErrorValidacion, v.validar_descripcion, "Ver www.nexus.com ya", "Recomendado",
                           "https://x.com aquí", "Buenooooo producto")
        with self.assertRaisesRegex(ErrorValidacion, "agregar información"):
            v.validar_descripcion("Mouse gamer Teros TE-1211G", "Mouse gamer Teros TE-1211G")

    def test_textos_del_taller_son_campos_distintos(self):
        self.assertEqual(v.validar_equipo("Laptop HP 15-dw1001la"), "Laptop HP 15-dw1001la")
        self.assertRechaza(ErrorValidacion, v.validar_equipo, "HP 15", "12 34 56")
        self.assertRechaza(ErrorValidacion, v.validar_falla, "Noenciende", "1234567890 ab")
        with self.assertRaisesRegex(ErrorValidacion, "El trabajo realizado"):
            v.validar_trabajo("Listo")
        with self.assertRaisesRegex(ErrorValidacion, "La falla"):
            v.validar_falla("Listo")

    def test_tabla_de_reglas_cubre_cada_campo_con_ejemplos(self):
        campos = [r[1] for r in v.REGLAS]
        self.assertEqual(len(campos), len(set(campos)), "Cada campo aparece una sola vez")
        for nombre in ("DNI", "RUC", "Nombre", "Proveedor", "Descripción", "Categoría", "Precio de venta", "Oferta",
                       "Celular", "Equipo", "Falla reportada", "Número de tarjeta"):
            self.assertIsNotNone(v.regla(nombre), nombre)
        for grupo, campo, funcion, reglas, acepta, rechaza in v.REGLAS:
            with self.subTest(campo=campo):
                self.assertTrue(reglas and acepta and rechaza)
                self.assertTrue(hasattr(v, funcion) or hasattr(catalogo, funcion), funcion)


class PruebasEditarProducto(Prueba):
    def setUp(self):
        self.con = base()
        self.ssd = producto(self.con, SSD)
        self.kingston = catalogo.listar_marcas(self.con)
        self.kingston = next(m for m in self.kingston if m["nombre"] == "Kingston")

    def tearDown(self):
        self.con.close()

    def editar(self, **cambios):
        p = catalogo.obtener_producto(self.con, self.ssd["id"])
        datos = {"nombre": p["nombre"], "categoria_id": p["categoria_id"], "marca_id": p["marca_id"],
                 "proveedor": p["proveedor"], "descripcion": p["descripcion"], "gamer": bool(p["gamer"]), **cambios}
        return catalogo.editar_producto(self.con, self.ssd["id"], **datos)

    def test_cambia_nombre_proveedor_y_marca(self):
        self.assertEqual(self.ssd["proveedor"], "Inventario inicial")
        cambios = self.editar(nombre="SSD Kingston A400 480 GB", proveedor="Deltron Perú S.A.C.")
        self.assertEqual(cambios, ["nombre", "proveedor"])
        p = catalogo.obtener_producto(self.con, self.ssd["id"])
        self.assertEqual((p["nombre"], p["proveedor"], p["stock"]), ("SSD Kingston A400 480 GB", "Deltron Perú S.A.C.", 12))

    def test_sin_cambios_devuelve_lista_vacia(self):
        self.assertEqual(self.editar(), [])

    def test_historial_muestra_el_nombre_nuevo(self):
        from modelo import reportes
        self.editar(nombre="SSD Kingston A400 480 GB")
        self.assertIn("SSD Kingston A400 480 GB", [c["producto"] for c in reportes.historial_compras(self.con)])

    def test_reglas_que_dependen_de_otros_datos(self):
        teros = next(m for m in catalogo.listar_marcas(self.con) if m["nombre"] == "Teros")
        padre = bd.uno(self.con, "SELECT id FROM categorias WHERE nombre = 'Impresoras, escáneres y fotocopiadoras'")["id"]
        casos = (({"nombre": MOUSE}, "Ya existe"),
                 ({"categoria_id": padre}, "agrupa otras categorías"),
                 ({"gamer": True}, "colección Gamers"),
                 ({"marca_id": teros["id"]}, "debe incluir su marca"),
                 ({"marca_id": 999_999}, "La marca no existe"))
        for cambios, mensaje in casos:
            with self.subTest(cambios=cambios), self.assertRaisesRegex((ErrorNegocio, ErrorValidacion), mensaje):
                self.editar(**cambios)

    def test_eliminar_solo_si_nunca_se_vendio(self):
        admin = sesion(self.con, "richard.soto")
        cliente = cliente_con_cuenta(self.con)
        mouse = producto(self.con, MOUSE)
        ventas.confirmar_venta(self.con, cliente["id"], {mouse["id"]: 1}, admin.usuario_id)
        with self.assertRaisesRegex(ErrorNegocio, "ya se vendieron 1 unidades"):
            catalogo.eliminar_producto(self.con, mouse["id"])
        catalogo.eliminar_producto(self.con, self.ssd["id"])
        self.assertIsNone(catalogo.obtener_producto(self.con, self.ssd["id"]))
        self.assertIsNone(bd.uno(self.con, "SELECT 1 FROM compras WHERE producto_id = ?", self.ssd["id"]))


class PruebasPreciosRazonables(Prueba):
    def setUp(self):
        self.con = base()
        self.ssd = producto(self.con, SSD)

    def tearDown(self):
        self.con.close()

    def test_precio_maximo_diez_veces_el_costo(self):
        costo = self.ssd["costo_centimos"]
        with self.assertRaisesRegex(ErrorNegocio, "más de 10 veces el costo"):
            catalogo.actualizar_precio(self.con, self.ssd["id"], costo * 10 + 1)
        catalogo.actualizar_precio(self.con, self.ssd["id"], costo * 10)

    def test_oferta_no_baja_mas_del_70_por_ciento(self):
        costo = self.ssd["costo_centimos"]
        catalogo.actualizar_precio(self.con, self.ssd["id"], costo * 5)
        with self.assertRaisesRegex(ErrorNegocio, "más del 70 %"):
            catalogo.actualizar_precio(self.con, self.ssd["id"], costo * 5 * 29 // 100, oferta=True)
        catalogo.actualizar_precio(self.con, self.ssd["id"], costo * 5 * 30 // 100 + 1, oferta=True)

    def test_registrar_rechaza_gamers_fuera_de_su_categoria(self):
        almacenamiento = bd.uno(self.con, "SELECT id FROM categorias WHERE nombre = 'Almacenamiento'")["id"]
        with self.assertRaisesRegex(ErrorNegocio, "colección Gamers"):
            catalogo.registrar_producto(self.con, "SSD gamer de prueba 1 TB", almacenamiento, 20_000, 26_000, 1,
                                        "Deltron Perú", None, gamer=True)


class PruebasEliminarDelHistorial(Prueba):
    def setUp(self):
        self.con = base()
        self.admin = sesion(self.con, "richard.soto")
        self.cliente = cliente_con_cuenta(self.con)
        self.ssd = producto(self.con, SSD)

    def tearDown(self):
        self.con.close()

    def stock(self):
        return catalogo.obtener_producto(self.con, self.ssd["id"])

    def test_eliminar_venta_devuelve_el_stock(self):
        vid = ventas.confirmar_venta(self.con, self.cliente["id"], {self.ssd["id"]: 3}, self.admin.usuario_id)["venta_id"]
        self.assertEqual(self.stock()["stock"], 9)
        hist.eliminar_venta(self.con, vid)
        self.assertEqual(self.stock()["stock"], 12)
        for tabla in ("ventas", "detalle_venta", "pagos"):
            self.assertIsNone(bd.uno(self.con, f"SELECT 1 FROM {tabla} WHERE {'id' if tabla == 'ventas' else 'venta_id'} = ?", vid))

    def test_eliminar_compra_resta_stock_y_recalcula_el_costo(self):
        costo_inicial = self.ssd["costo_centimos"]
        catalogo.reponer_stock(self.con, self.ssd["id"], 4, costo_inicial + 2_000, "Deltron Perú", self.admin.usuario_id)
        self.assertNotEqual(self.stock()["costo_centimos"], costo_inicial)
        ultima = bd.uno(self.con, "SELECT MAX(id) AS id FROM compras")["id"]
        r = hist.eliminar_compra(self.con, ultima)
        self.assertEqual((self.stock()["stock"], r["costo_nuevo"], self.stock()["costo_centimos"]),
                         (12, costo_inicial, costo_inicial))

    def test_compra_ya_vendida_no_se_elimina(self):
        ventas.confirmar_venta(self.con, self.cliente["id"], {self.ssd["id"]: 5}, self.admin.usuario_id)
        origen = bd.uno(self.con, "SELECT id FROM compras WHERE producto_id = ?", self.ssd["id"])["id"]
        with self.assertRaisesRegex(ErrorNegocio, "solo quedan 7 en stock"):
            hist.eliminar_compra(self.con, origen)

    def test_trabajo_solo_si_esta_cerrado(self):
        oid = st.registrar_orden(self.con, self.cliente["id"], "Laptop HP 240", "No enciende", 0, self.admin.usuario_id)
        with self.assertRaisesRegex(ErrorNegocio, "PENDIENTE"):
            hist.eliminar_trabajo(self.con, oid)
        st.cancelar(self.con, oid)
        hist.eliminar_trabajo(self.con, oid)
        self.assertIsNone(hist.obtener_trabajo(self.con, oid))

    def test_costo_sin_compra_es_promedio_ponderado(self):
        self.assertEqual(hist.costo_sin_compra([(2, 1000), (2, 2000)], 999), 1500)
        self.assertEqual(hist.costo_sin_compra([], 999), 999)


class PruebasWebEdicion(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        ruta = Path(self.carpeta.name)
        self.bd = ruta / "web.sqlite"
        self.app = crear_app(BASE_DATOS=self.bd, HISTORIAL=ruta / "historial.json", SECRET_KEY="clave-de-prueba-" * 4)
        self.c = self.app.test_client()
        self.c.post("/entrar", data={"csrf": self.token("/entrar"), "usuario": "richard.soto", "clave": CLAVE_ADMIN})

    def tearDown(self):
        self.carpeta.cleanup()

    def token(self, url):
        return re.search(r'name="csrf" value="([^"]+)"', self.c.get(url).get_data(as_text=True)).group(1)

    def enviar(self, url, datos, origen):
        return self.c.post(url, data={"csrf": self.token(origen), **datos}, headers={"Referer": "http://localhost" + origen})

    def fila(self, sql, *p):
        con = bd.conectar(self.bd)
        try:
            return bd.uno(con, sql, *p)
        finally:
            con.close()

    def test_editar_producto_desde_la_web(self):
        p = self.fila("SELECT * FROM productos WHERE nombre = ?", SSD)
        url = f"/catalogo/{p['id']}/editar"
        pagina = self.c.get(url).get_data(as_text=True)
        self.assertIn("Proveedor habitual", pagina)
        self.assertIn("Reglas de «Nombre»", pagina)
        self.assertIn("disabled", pagina)  # categorías que agrupan otras no se pueden elegir
        datos = {"nombre": "SSD Kingston A400 480 GB", "categoria": str(p["categoria_id"]), "marca": str(p["marca_id"]),
                 "descripcion": p["descripcion"], "proveedor": "Deltron Perú S.A.C."}
        self.enviar(url, datos, url)
        nuevo = self.fila("SELECT nombre, proveedor FROM productos WHERE id = ?", p["id"])
        self.assertEqual(tuple(nuevo), ("SSD Kingston A400 480 GB", "Deltron Perú S.A.C."))
        self.assertIn("actualizado: nombre y proveedor", self.c.get("/catalogo").get_data(as_text=True))

    def test_editar_con_nombre_sin_marca_muestra_el_error(self):
        p = self.fila("SELECT * FROM productos WHERE nombre = ?", SSD)
        url = f"/catalogo/{p['id']}/editar"
        self.enviar(url, {"nombre": "Disco SSD A400", "categoria": str(p["categoria_id"]), "marca": str(p["marca_id"]),
                          "proveedor": "Deltron"}, url)
        self.assertIn("debe incluir su marca (Kingston)", self.c.get(url).get_data(as_text=True))
        self.assertEqual(self.fila("SELECT nombre FROM productos WHERE id = ?", p["id"])[0], SSD)

    def test_eliminar_producto_pide_confirmar(self):
        p = self.fila("SELECT id FROM productos WHERE nombre = ?", SSD)
        url = f"/catalogo/{p['id']}/editar"
        self.enviar(f"/catalogo/{p['id']}/eliminar", {}, url)
        self.assertIn("Marque la casilla", self.c.get(url).get_data(as_text=True))
        self.enviar(f"/catalogo/{p['id']}/eliminar", {"confirmo": "1"}, url)
        self.assertIsNone(self.fila("SELECT 1 FROM productos WHERE id = ?", p["id"]))

    def test_eliminar_compra_del_historial(self):
        self.assertIn("Eliminar", self.c.get("/historial?ver=compras").get_data(as_text=True))
        p = self.fila("SELECT id, stock FROM productos WHERE nombre = ?", SSD)
        compra = self.fila("SELECT id FROM compras WHERE producto_id = ?", p["id"])["id"]
        url = f"/historial/compras/{compra}/eliminar"
        pagina = self.c.get(url).get_data(as_text=True)
        self.assertIn(f"{p['stock']} → 0", pagina)
        self.enviar(url, {"confirmo": "1"}, url)
        self.assertEqual(self.fila("SELECT stock FROM productos WHERE id = ?", p["id"])[0], 0)
        self.assertIn("eliminada del historial", self.c.get("/historial?ver=compras").get_data(as_text=True))

    def test_tipo_de_historial_inexistente_da_404(self):
        self.assertEqual(self.c.get("/historial/clientes/1/eliminar").status_code, 404)
        self.assertEqual(self.c.get("/historial/ventas/999/eliminar").status_code, 404)

    def test_pagina_de_reglas(self):
        pagina = self.c.get("/reglas").get_data(as_text=True)
        for texto in ("Reglas de validación", "validar_dni", "validar_proveedor", "20131312955", "Se rechaza"):
            self.assertIn(texto, pagina)


class PruebasConsolaEdicion(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        ruta = Path(self.carpeta.name)
        self.bd = ruta / "consola.sqlite"
        self.parches = [mock.patch.object(config, "RUTA_BASE_DATOS", self.bd),
                        mock.patch.object(config, "RUTA_HISTORIAL_JSON", ruta / "historial.json"),
                        mock.patch.object(config, "RUTA_LOG", ruta / "log.txt")]
        for parche in self.parches:
            parche.start()

    def tearDown(self):
        for parche in self.parches:
            parche.stop()
        self.carpeta.cleanup()

    def sesion(self, *entradas):
        salida = io.StringIO()
        with mock.patch("builtins.input", side_effect=list(entradas)), redirect_stdout(salida):
            ejecutar()
        return salida.getvalue()

    def fila(self, sql, *p):
        con = bd.conectar(self.bd)
        try:
            return bd.uno(con, sql, *p)
        finally:
            con.close()

    def test_editar_proveedor_y_nombre_desde_la_consola(self):
        texto = self.sesion("1", "richard.soto", CLAVE_ADMIN, "1", "6", *numero_en_lista(SSD),
                            "4", "Deltron Perú S.A.C.", "1", "Disco A400", "SSD Kingston A400 480 GB", "S", "0", "0", "0")
        self.assertIn("EDITAR PRODUCTO", texto)
        self.assertIn("debe incluir su marca (Kingston)", texto)
        self.assertIn("actualizado: nombre y proveedor", texto)
        self.assertIsNotNone(self.fila("SELECT 1 FROM productos WHERE nombre = 'SSD Kingston A400 480 GB' "
                                       "AND proveedor = 'Deltron Perú S.A.C.'"))

    def test_eliminar_compra_desde_el_historial_de_consola(self):
        con = base()
        compra = bd.uno(con, "SELECT c.id FROM compras c JOIN productos p ON p.id = c.producto_id WHERE p.nombre = ?", SSD)[0]
        con.close()
        texto = self.sesion("1", "richard.soto", CLAVE_ADMIN, "5", "5", "2", "0", str(compra), "S", "0", "0")
        self.assertIn("compra al proveedor n°", texto.lower())
        self.assertIn("eliminada del historial", texto)
        self.assertEqual(self.fila("SELECT stock FROM productos WHERE nombre = ?", SSD)[0], 0)

    def test_ver_reglas_desde_la_consola(self):
        texto = self.sesion("1", "richard.soto", CLAVE_ADMIN, "1", "8", "2", "0", "0")
        self.assertIn("REGLAS DE VALIDACIÓN: CLIENTE", texto)
        self.assertIn("validar_dni", texto)


if __name__ == "__main__":
    unittest.main()
