"""Pruebas del modelo con base de datos: dinero, descuentos, catálogo en árbol, ventas, taller,
cuentas del personal, historial JSON y migración."""
import json
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from modelo import autenticacion as auth, catalogo, clientes, config, dinero, reportes, servicio_tecnico as st, ventas
from modelo.base_datos import conexion as bd
from modelo.errores import ErrorAutenticacion, ErrorNegocio
from pruebas.apoyo import CLAVE_ADMIN, CLAVES, MOUSE, base, contar, producto, sesion


class PruebasDinero(unittest.TestCase):
    def test_precio_para_margen_y_redondeo(self):
        self.assertEqual(dinero.precio_para_margen(100_000, 2500), 133_334)
        self.assertEqual([dinero.redondear_precio_comercial(c) for c in (133_334, 133_390, 133_395)],
                         [133_390, 133_390, 133_490])

    def test_igv_y_formato(self):
        self.assertEqual(dinero.desglosar_igv(11_800), (10_000, 1_800))
        self.assertEqual([dinero.formatear(c) for c in (125_090, 5, -99_999_900)], ["S/ 1,250.90", "S/ 0.05", "-S/ 999,999.00"])
        self.assertEqual(dinero.formatear_porcentaje(Decimal("0.07")), "7 %")


class PruebasDescuentos(unittest.TestCase):
    def test_tramos_en_los_limites(self):
        for subtotal, esperado in ((499_999, "0"), (500_000, "0.07"), (999_999, "0.07"), (1_000_000, "0.12")):
            with self.subTest(subtotal=subtotal):
                self.assertEqual(ventas.porcentaje_descuento(subtotal), Decimal(esperado))

    def test_cuanto_falta_para_el_descuento(self):
        self.assertEqual(ventas.falta_para_descuento(420_000), (80_000, Decimal("0.07")))
        self.assertEqual(ventas.falta_para_descuento(600_000), (400_000, Decimal("0.12")))
        self.assertIsNone(ventas.falta_para_descuento(1_000_000))

    def test_descuento_no_deja_vender_bajo_costo(self):
        t = ventas.calcular_totales([{"cantidad": 1, "precio_unitario": 1_000_000, "costo_unitario": 950_000}])
        self.assertEqual((t["descuento_limitado"], t["descuento"], t["ganancia"]), (True, 50_000, 0))


class PruebasCatalogo(unittest.TestCase):
    def setUp(self):
        self.con = base()

    def tearDown(self):
        self.con.close()

    def test_arbol_y_margenes_heredados(self):
        nombres = [(c["nombre"], c["nivel"]) for c in catalogo.listar_categorias(self.con)]
        self.assertIn(("Tintas originales", 2), nombres)
        self.assertLess(nombres.index(("Insumos", 1)), nombres.index(("Tintas originales", 2)))
        tintas = catalogo.obtener_categoria(self.con, next(c["id"] for c in catalogo.listar_categorias(self.con)
                                                           if c["nombre"] == "Tintas originales"))
        self.assertEqual((tintas["margen_minimo_pb"], tintas["ruta"], tintas["seccion_web"]),
                         (2000, "Consumibles y repuestos > Insumos > Tintas originales", "perifericos-copia"))

    def test_productos_por_rama(self):
        computo = next(c for c in catalogo.arbol_categorias(self.con) if c["nombre"] == "Computadoras y monitores")
        self.assertEqual(computo["productos_rama"], 13)
        self.assertEqual(len(catalogo.listar_productos(self.con, computo["id"])), 13)
        self.assertEqual(len(catalogo.ids_de_rama(self.con, computo["id"])), 4)

    def test_busqueda_por_texto_marca_y_binaria(self):
        self.assertEqual([p["nombre"] for p in catalogo.listar_productos(self.con, texto="teros")],
                         ["Audífono inalámbrico Teros TE-8033N", "Monitor Teros TE-2417S 24 pulgadas",
                          "Monitor Teros TE-2471G 23.8 pulgadas", "Mouse gamer Teros TE-1211G",
                          "Mouse inalámbrico Teros TE-1230CS", "Tomacorriente inteligente Teros TE9102W"])
        self.assertEqual(len(catalogo.listar_productos(self.con, texto="SATA")), 2)
        self.assertEqual(catalogo.listar_productos(self.con, texto="%"), [])
        self.assertEqual(catalogo.buscar_por_nombre(self.con, MOUSE.upper())["nombre"], MOUSE)
        self.assertIsNone(catalogo.buscar_por_nombre(self.con, "Teclado"))

    def test_recomendacion_y_registro(self):
        categoria = catalogo.obtener_categoria(self.con, 5)
        s = catalogo.recomendar_precios(100_000, categoria)
        precios = [s[n]["precio"] for n in ("minimo", "recomendado", "premium")]
        self.assertEqual(precios, sorted(precios))
        for d in s.values():
            self.assertGreaterEqual(d["margen"], Decimal(d["margen_objetivo_pb"]) / 10_000)
            self.assertEqual(d["precio"] % 100, 90)
        pid = catalogo.registrar_producto(self.con, "SSD Kingston 1TB", 5, 100_000, s["recomendado"]["precio"], 4,
                                          "Kingston Perú", 1)
        self.assertEqual(bd.uno(self.con, "SELECT cantidad FROM compras WHERE producto_id = ?", pid)[0], 4)

    def test_no_permite_precio_bajo_costo_ni_duplicados(self):
        for nombre, costo, precio in (("Disco X", 10_000, 9_000), (MOUSE.lower(), 10_000, 20_000)):
            with self.assertRaises(ErrorNegocio):
                catalogo.registrar_producto(self.con, nombre, 1, costo, precio, 1, "Prov", 1)

    def test_reposicion_con_costo_promedio_y_tope_de_stock(self):
        self.assertEqual(catalogo.calcular_costo_promedio(10, 10_000, 10, 20_000), 15_000)
        mouse = producto(self.con, "Mouse inalámbrico Teros TE-1230CS")
        r = catalogo.reponer_stock(self.con, mouse["id"], 30, 2_500, "Teros SAC", 1)
        self.assertEqual((r["costo_nuevo"], producto(self.con, "Mouse inalámbrico Teros TE-1230CS")["stock"]), (2_400, 60))
        with self.assertRaises(ErrorNegocio):
            catalogo.reponer_stock(self.con, mouse["id"], config.MAX_STOCK_POR_PRODUCTO, 2_500, "Teros SAC", 1)

    def test_check_de_la_base(self):
        for sql in ("UPDATE productos SET stock = -1", "UPDATE productos SET stock = 10000",
                    "INSERT INTO clientes (tipo_documento, numero_documento, nombre) VALUES ('DNI', '00000001', 'Ana Paz')",
                    "INSERT INTO categorias (nombre) VALUES ('Sin margen ni padre')"):
            with self.subTest(sql=sql[:40]), self.assertRaises(sqlite3.IntegrityError):
                bd.ejecutar(self.con, sql)


class PruebasVentasYTaller(unittest.TestCase):
    def setUp(self):
        self.con = base()
        self.admin = sesion(self.con, "richard.soto")
        self.uno, self.dos = sesion(self.con, "trabajador1"), sesion(self.con, "trabajador2")
        self.cliente = clientes.registrar_cliente(self.con, "DNI", "45871236", "Ana Pérez")

    def tearDown(self):
        self.con.close()

    def vender(self, carrito):
        return ventas.confirmar_venta(self.con, self.cliente["id"], carrito, self.admin.usuario_id)

    def orden(self, tecnico=None):
        return st.registrar_orden(self.con, self.cliente["id"], "Laptop HP 240", "No enciende", 0, self.admin.usuario_id,
                                  tecnico.usuario_id if tecnico else None)

    def test_consulta_parametrizada_neutraliza_inyeccion(self):
        ataque = "x'); DROP TABLE clientes;--"
        self.assertEqual(clientes.registrar_cliente(self.con, "DNI", "70214589", ataque)["nombre"], ataque)
        self.assertEqual(contar(self.con, "clientes"), 2)

    def test_venta_completa(self):
        mouse = producto(self.con, "Mouse inalámbrico Teros TE-1230CS")
        venta = self.vender({mouse["id"]: 2})
        self.assertEqual(venta["total"], 2 * mouse["precio_centimos"])
        self.assertEqual(producto(self.con, "Mouse inalámbrico Teros TE-1230CS")["stock"], mouse["stock"] - 2)
        boleta = ventas.obtener_venta(self.con, venta["venta_id"])
        self.assertEqual((boleta["cliente"], boleta["vendedor"], len(boleta["lineas"])), ("Ana Pérez", "Richard Soto", 1))

    def test_venta_con_stock_insuficiente_no_guarda_nada(self):
        mouse, laptop = producto(self.con, "Mouse inalámbrico Teros TE-1230CS"), producto(self.con, "Notebook Lenovo V15 Core i7-13620H")
        with self.assertRaises(ErrorNegocio):
            self.vender({mouse["id"]: 1, laptop["id"]: laptop["stock"] + 1})
        self.assertEqual((contar(self.con, "ventas"), producto(self.con, "Mouse inalámbrico Teros TE-1230CS")["stock"]), (0, mouse["stock"]))

    def test_limites_del_carrito(self):
        with self.assertRaises(ErrorNegocio):
            self.vender({})
        with self.assertRaises(ErrorNegocio):
            self.vender({producto(self.con, "Mouse inalámbrico Teros TE-1230CS")["id"]: 1000})

    def test_ciclo_de_vida_de_un_trabajo(self):
        o = self.orden(self.uno)
        with self.assertRaises(ErrorNegocio):
            st.entregar_al_cliente(self.con, o)
        st.iniciar_trabajo(self.con, self.uno.usuario_id, o)
        st.completar_trabajo(self.con, self.uno.usuario_id, o, "Cambio de fuente de poder")
        self.assertEqual(st.obtener_orden(self.con, o)["estado"], "COMPLETADO")
        st.entregar_al_cliente(self.con, o)
        self.assertEqual(st.obtener_orden(self.con, o)["estado"], "ENTREGADO")

    def test_cada_tecnico_solo_toca_lo_suyo(self):
        o = self.orden(self.uno)
        for accion in (lambda: st.completar_trabajo(self.con, self.dos.usuario_id, o, "Trabajo ajeno"),
                       lambda: st.iniciar_trabajo(self.con, self.dos.usuario_id, o)):
            with self.assertRaises(ErrorNegocio):
                accion()
        self.assertEqual([f["id"] for f in st.mis_trabajos(self.con, self.uno.usuario_id)], [o])
        self.assertEqual(st.mis_trabajos(self.con, self.dos.usuario_id), [])

    def test_linea_de_tiempo_recursiva(self):
        situaciones = lambda estado: [e["situacion"] for e in st.linea_de_tiempo(estado)]
        self.assertEqual(situaciones("PENDIENTE"), ["actual", "pendiente", "pendiente", "pendiente"])
        self.assertEqual(situaciones("COMPLETADO"), ["hecha", "hecha", "actual", "pendiente"])
        self.assertEqual(situaciones("CANCELADO"), ["pendiente"] * 4)

    def test_historial_json_con_ganancia_correcta(self):
        self.vender({producto(self.con, "Tinta Epson T664 Negro")["id"]: 3})
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "historial" / "nexus_digital_historial.json"
            reportes.actualizar_historial_json(self.con, ruta)
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            self.assertEqual(list(ruta.parent.iterdir()), [ruta])
        venta = datos["ventas"][0]
        self.assertEqual((datos["empresa"], venta["total"], venta["ganancia"], venta["vendedor"]),
                         ("NEXUS DIGITAL S.R.L.", 120.0, 36.0, "richard.soto"))
        self.assertEqual((datos["resumen"]["ganancia_bruta"], datos["resumen"]["producto_estrella"]),
                         (36.0, "Tinta Epson T664 Negro"))


class PruebasCuentasDelPersonal(unittest.TestCase):
    def setUp(self):
        self.con = base()

    def tearDown(self):
        self.con.close()

    def test_claves_guardadas_como_huella(self):
        huella = bd.uno(self.con, "SELECT clave_hash FROM usuarios WHERE usuario = 'richard.soto'")[0]
        self.assertNotIn(CLAVE_ADMIN, huella)
        self.assertTrue(huella.startswith("scrypt$"))
        self.assertNotEqual(auth.generar_hash(CLAVE_ADMIN), auth.generar_hash(CLAVE_ADMIN))

    def test_cuentas_iniciales_entran_con_su_clave(self):
        for usuario, clave in CLAVES.items():
            self.assertEqual(auth.iniciar_sesion(self.con, usuario, clave).usuario, usuario)

    def test_mismo_mensaje_si_falla_usuario_o_clave(self):
        mensajes = []
        for usuario, clave in (("richard.soto", "OtraClave99"), ("nadie", CLAVE_ADMIN)):
            with self.assertRaises(ErrorAutenticacion) as e:
                auth.iniciar_sesion(self.con, usuario, clave)
            mensajes.append(str(e.exception))
        self.assertEqual(mensajes[0], mensajes[1])

    def test_bloqueo_tras_intentos_fallidos(self):
        for _ in range(config.MAX_INTENTOS_FALLIDOS):
            self.assertRaises(ErrorAutenticacion, auth.iniciar_sesion, self.con, "richard.soto", "MalaClave1")
        with self.assertRaisesRegex(ErrorAutenticacion, "bloqueada"):
            auth.iniciar_sesion(self.con, "richard.soto", CLAVE_ADMIN)

    def test_permisos_por_rol(self):
        admin, tecnico = sesion(self.con, "richard.soto"), sesion(self.con, "trabajador1")
        for permiso in ("panel", "catalogo", "ventas", "servicio_tecnico", "historial", "trabajadores", "clientes"):
            self.assertTrue(admin.puede(permiso))
            self.assertFalse(tecnico.puede(permiso))
        self.assertTrue(tecnico.puede("mis_trabajos") and not admin.puede("mis_trabajos"))
        self.assertFalse(admin.puede("portal_cliente") or tecnico.puede("portal_cliente"))

    def test_trabajadores(self):
        admin = sesion(self.con, "richard.soto")
        nuevo = auth.crear_trabajador(self.con, "pedro.ruiz", "Pedro Ruiz", "Taller2026tres")
        self.assertEqual(auth.iniciar_sesion(self.con, "pedro.ruiz", "Taller2026tres").usuario_id, nuevo)
        self.assertTrue(auth.eliminar_trabajador(self.con, admin, nuevo)["borrado"])
        self.assertRaises(ErrorNegocio, auth.eliminar_trabajador, self.con, admin, admin.usuario_id)


class PruebasMigracion(unittest.TestCase):
    def test_base_antigua_se_respalda(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "nexus_digital.sqlite"
            antigua = sqlite3.connect(ruta)
            antigua.execute("CREATE TABLE usuarios (id INTEGER PRIMARY KEY)")
            antigua.execute("PRAGMA user_version = 4")
            antigua.commit()
            antigua.close()
            respaldo = bd.respaldar_si_es_antigua(ruta)
            self.assertTrue(respaldo.exists() and not ruta.exists() and "_v4_" in respaldo.name)
            con = bd.conectar(ruta)
            bd.inicializar(con)
            con.close()
            self.assertIsNone(bd.respaldar_si_es_antigua(ruta))


if __name__ == "__main__":
    unittest.main()
