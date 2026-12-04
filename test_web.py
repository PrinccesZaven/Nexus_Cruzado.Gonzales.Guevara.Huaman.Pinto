"""Pruebas del sitio web (controlador Flask y plantillas Jinja) con el cliente de pruebas de Flask."""
import re
import tempfile
import unittest
from pathlib import Path

from modelo.base_datos import conexion as bd
from pruebas.apoyo import CLAVE_CLIENTE, CLAVES

try:
    from controlador.web import crear_app
except ImportError:
    crear_app = None


@unittest.skipIf(crear_app is None, "Flask no está instalado: ejecute la tarea «Instalar Flask».")
class PruebasWeb(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        ruta = Path(self.carpeta.name)
        self.bd = ruta / "web.sqlite"
        self.app = crear_app(BASE_DATOS=self.bd, HISTORIAL=ruta / "historial.json", SECRET_KEY="clave-de-prueba-" * 4)
        self.c = self.app.test_client()

    def tearDown(self):
        self.carpeta.cleanup()

    def token(self, url="/entrar"):
        """Token CSRF de un formulario de la página indicada."""
        return re.search(r'name="csrf" value="([^"]+)"', self.c.get(url).get_data(as_text=True)).group(1)

    def entrar(self, usuario="richard.soto", clave=None):
        return self.c.post("/entrar", data={"csrf": self.token(), "usuario": usuario, "clave": clave or CLAVES[usuario]})

    def enviar(self, url, datos=None, origen="/"):
        return self.c.post(url, data={"csrf": self.token(origen), **(datos or {})}, headers={"Referer": "http://localhost" + origen})

    def mensajes(self, url="/"):
        return self.c.get(url).get_data(as_text=True)

    def consulta(self, sql, *p):
        con = bd.conectar(self.bd)
        try:
            return bd.uno(con, sql, *p)
        finally:
            con.close()

    def test_sin_sesion_redirige_al_login(self):
        for url in ("/", "/catalogo", "/vender", "/mis-trabajos", "/historial/descargar"):
            self.assertEqual(self.c.get(url).headers["Location"], "/entrar")

    def test_login_y_cierre_de_sesion(self):
        self.assertEqual(self.entrar().headers["Location"], "/")
        self.assertIn("Equipos en el taller", self.mensajes())
        self.enviar("/salir")
        self.assertEqual(self.c.get("/").status_code, 302)

    def test_login_fallido_no_revela_el_usuario(self):
        a = self.entrar("richard.soto", "otraClave99").get_data(as_text=True)
        b = self.entrar("nadie", "otraClave99").get_data(as_text=True)
        for respuesta in (a, b):
            self.assertIn("Usuario o contraseña incorrectos.", respuesta)

    def test_post_sin_token_csrf_se_rechaza(self):
        self.entrar()
        r = self.c.post("/vender/anular", data={})
        self.assertEqual(r.status_code, 400)

    def test_trabajador_no_entra_a_paginas_del_admin(self):
        self.entrar("trabajador1")
        self.assertEqual(self.c.get("/").headers["Location"], "/mis-trabajos")
        for url in ("/catalogo", "/vender", "/servicio", "/historial", "/trabajadores"):
            self.assertEqual(self.c.get(url).status_code, 403)

    def test_cabeceras_de_seguridad(self):
        r = self.c.get("/entrar")
        self.assertIn("default-src 'self'", r.headers["Content-Security-Policy"])
        self.assertEqual((r.headers["X-Frame-Options"], r.headers["Cache-Control"]), ("DENY", "no-store"))
        self.assertIn("HttpOnly", self.entrar().headers["Set-Cookie"])

    def test_inyeccion_y_html_se_neutralizan(self):
        self.entrar()
        self.enviar("/vender/cliente", {"tipo": "DNI", "numero": "45871236", "nombre": "Ana <script>alert(1)</script>"}, "/vender")
        pagina = self.mensajes("/vender")
        self.assertIn("no es válido", pagina)
        self.assertNotIn("<script>alert", pagina)
        self.assertEqual(self.consulta("SELECT COUNT(*) FROM clientes")[0], 0)

    def test_venta_completa_con_boleta(self):
        self.entrar()
        self.enviar("/vender/cliente", {"tipo": "DNI", "numero": "45871236", "nombre": "Ana Pérez"}, "/vender")
        mouse = self.consulta("SELECT id, stock FROM productos WHERE nombre = 'Mouse inalámbrico Teros TE-1230CS'")
        self.enviar("/vender/agregar", {"producto": mouse["id"], "cantidad": "2"}, "/vender")
        self.assertIn("S/ 70.00", self.mensajes("/vender"))
        r = self.enviar("/vender/confirmar", {}, "/vender")
        boleta = self.c.get(r.headers["Location"]).get_data(as_text=True)
        self.assertIn("Boleta de venta N° 000001", boleta)
        self.assertIn("Ana Pérez", boleta)
        self.assertEqual(self.consulta("SELECT stock FROM productos WHERE id = ?", mouse["id"])[0], mouse["stock"] - 2)

    def test_no_se_agrega_mas_que_el_stock(self):
        self.entrar()
        self.enviar("/vender/cliente", {"tipo": "DNI", "numero": "45871236", "nombre": "Ana Pérez"}, "/vender")
        laptop = self.consulta("SELECT id, stock FROM productos WHERE nombre = 'Notebook Lenovo V15 Core i7-13620H'")
        self.enviar("/vender/agregar", {"producto": laptop["id"], "cantidad": str(laptop["stock"] + 1)}, "/vender")
        self.assertIn(f"debe estar entre 1 y {laptop['stock']}", self.mensajes("/vender"))

    def test_producto_nuevo_con_precio_recomendado(self):
        self.entrar()
        r = self.enviar("/catalogo/nuevo", {"nombre": "SSD Kingston 1TB", "categoria": "9", "proveedor": "Kingston Perú",
                                            "costo": "200", "cantidad": "5", "opcion": "recomendado"}, "/catalogo/nuevo")
        self.assertEqual(r.headers["Location"], "/catalogo")
        p = self.consulta("SELECT precio_centimos, costo_centimos, stock FROM productos WHERE nombre = 'SSD Kingston 1TB'")
        self.assertEqual((p["costo_centimos"], p["stock"], p["precio_centimos"] % 100), (20_000, 5, 90))

    def test_precio_manual_con_perdida_se_rechaza(self):
        self.entrar()
        self.enviar("/catalogo/nuevo", {"nombre": "Disco X", "categoria": "9", "proveedor": "Proveedor X", "costo": "200",
                                        "cantidad": "1", "opcion": "manual", "precio": "150"}, "/catalogo/nuevo")
        self.assertIn("vendería con pérdida", self.mensajes("/catalogo/nuevo"))
        self.assertIsNone(self.consulta("SELECT 1 FROM productos WHERE nombre = 'Disco X'"))

    def test_producto_de_menos_de_un_sol_se_rechaza(self):
        """El formulario muestra el rango y ni el costo ni el precio pueden bajar de S/ 1.00."""
        self.entrar()
        self.assertIn("S/ 1.00 a S/ 100,000.00", self.mensajes("/catalogo/nuevo"))
        for datos in ({"costo": "0.99", "opcion": "recomendado"}, {"costo": "0.50", "opcion": "manual", "precio": "0.90"}):
            with self.subTest(datos=datos):
                self.enviar("/catalogo/nuevo", {"nombre": "Cable USB", "categoria": "9", "proveedor": "Proveedor X",
                                                "cantidad": "1", **datos}, "/catalogo/nuevo")
                self.assertIn("debe estar entre S/ 1.00 y S/ 100,000.00", self.mensajes("/catalogo/nuevo"))
        self.assertIsNone(self.consulta("SELECT 1 FROM productos WHERE nombre = 'Cable USB'"))

    def test_trabajo_de_taller_de_principio_a_fin(self):
        self.entrar()
        tid = self.consulta("SELECT id FROM usuarios WHERE usuario = 'trabajador1'")[0]
        self.enviar("/servicio/nuevo", {"tipo": "DNI", "numero": "70214589", "nombre": "Luis Rojas", "equipo": "Laptop HP",
                                        "falla": "No enciende", "tecnico": str(tid)}, "/servicio/nuevo")
        oid = self.consulta("SELECT id FROM ordenes_servicio")[0]
        self.enviar("/salir")
        self.entrar("trabajador2")
        self.enviar(f"/mis-trabajos/{oid}/completar", {"trabajo": "Intento de trabajo ajeno"}, "/mis-trabajos")
        self.assertEqual(self.consulta("SELECT estado FROM ordenes_servicio")[0], "PENDIENTE")
        self.enviar("/salir", origen="/mis-trabajos")
        self.entrar("trabajador1")
        self.assertIn("Laptop HP", self.mensajes("/mis-trabajos"))
        self.enviar(f"/mis-trabajos/{oid}/completar", {"trabajo": "Cambio de fuente de poder"}, "/mis-trabajos")
        self.assertEqual(self.consulta("SELECT estado FROM ordenes_servicio")[0], "COMPLETADO")

    def test_admin_crea_trabajador_que_entra_con_su_clave(self):
        self.entrar()
        self.enviar("/trabajadores", {"nombre": "Ana Vega", "usuario": "ana.vega", "clave": "TallerAna26",
                                      "clave2": "TallerAna26"}, "/trabajadores")
        self.enviar("/salir")
        self.assertEqual(self.entrar("ana.vega", "TallerAna26").headers["Location"], "/")

    def test_cambiar_clave_cierra_otras_sesiones(self):
        otra = self.app.test_client()
        t = re.search(r'name="csrf" value="([^"]+)"', otra.get("/entrar").get_data(as_text=True)).group(1)
        otra.post("/entrar", data={"csrf": t, "usuario": "richard.soto", "clave": CLAVES["richard.soto"]})
        self.entrar()
        self.enviar("/mi-clave", {"clave_actual": CLAVES["richard.soto"], "clave": "RichardNexus77", "clave2": "RichardNexus77"}, "/mi-clave")
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertEqual(otra.get("/").headers["Location"], "/entrar")

    def test_descarga_del_historial(self):
        self.entrar()
        r = self.c.get("/historial/descargar")
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertEqual(r.get_json()["empresa"], "NEXUS DIGITAL S.R.L.")
        r.close()

    def cliente_registrado(self, numero="45871236", telefono="976543210"):
        """Registra un cliente por la web y entra a su cuenta."""
        self.enviar("/registro", {"tipo": "DNI", "numero": numero, "nombre": "María Núñez", "telefono": telefono,
                                  "clave": CLAVE_CLIENTE, "clave2": CLAVE_CLIENTE}, "/registro")
        token = self.token("/entrar?como=cliente")
        return self.c.post("/entrar/cliente", data={"csrf": token, "tipo": "DNI", "numero": numero, "clave": CLAVE_CLIENTE})

    def test_registro_y_portal_del_cliente(self):
        self.assertEqual(self.cliente_registrado().headers["Location"], "/")
        self.assertEqual(self.c.get("/").headers["Location"], "/mi-cuenta")
        for url in ("/mi-cuenta", "/tienda", "/tienda?categoria=1", "/tienda?q=teros", "/mi-cuenta/compras",
                    "/mi-cuenta/equipos", "/mi-cuenta/perfil", "/mi-clave"):
            with self.subTest(url=url):
                self.assertEqual(self.c.get(url).status_code, 200)
        tienda = self.mensajes("/tienda?q=mouse")
        self.assertIn("Mouse inalámbrico Teros TE-1230CS", tienda)
        self.assertNotIn("Costo", tienda)
        for url in ("/catalogo", "/vender", "/servicio", "/historial", "/trabajadores", "/clientes", "/mis-trabajos"):
            with self.subTest(url=url):
                self.assertEqual(self.c.get(url).status_code, 403)

    def test_cliente_no_ve_boletas_ajenas(self):
        con = bd.conectar(self.bd)
        try:
            from modelo import clientes, ventas
            otro = clientes.registrar_cliente(con, "DNI", "70214589", "José Cabrera")
            mouse = bd.uno(con, "SELECT id FROM productos WHERE nombre = 'Mouse inalámbrico Teros TE-1230CS'")["id"]
            ajena = ventas.confirmar_venta(con, otro["id"], {mouse: 1}, 1)["venta_id"]
        finally:
            con.close()
        self.cliente_registrado()
        self.assertEqual(self.c.get(f"/mi-cuenta/compras/{ajena}").status_code, 404)

    def test_dni_con_ceros_y_datos_falsos_se_rechazan(self):
        self.enviar("/registro", {"tipo": "DNI", "numero": "00000001", "nombre": "María Núñez", "telefono": "976543210",
                                  "clave": CLAVE_CLIENTE, "clave2": CLAVE_CLIENTE}, "/registro")
        self.assertIn("como máximo 1 cero (tiene 7)", self.mensajes("/registro"))
        self.assertEqual(self.consulta("SELECT COUNT(*) FROM clientes")[0], 0)

    def test_admin_crea_la_cuenta_de_un_cliente(self):
        self.entrar()
        self.enviar("/vender/cliente", {"tipo": "DNI", "numero": "70214589", "nombre": "José Cabrera"}, "/vender")
        cid = self.consulta("SELECT id FROM clientes")[0]
        self.assertIn("Sin cuenta", self.mensajes("/clientes"))
        self.enviar(f"/clientes/{cid}/acceso", {"clave": "JoseNexus26", "clave2": "JoseNexus26"}, f"/clientes/{cid}/acceso")
        self.enviar("/salir")
        token = self.token("/entrar?como=cliente")
        r = self.c.post("/entrar/cliente", data={"csrf": token, "tipo": "DNI", "numero": "70214589", "clave": "JoseNexus26"})
        self.assertEqual(r.headers["Location"], "/")

    def test_compra_en_linea_con_pago_rechazado_y_aprobado(self):
        self.cliente_registrado()
        mouse = self.consulta("SELECT id, stock FROM productos WHERE nombre = 'Mouse inalámbrico Teros TE-1230CS'")
        self.enviar("/tienda/agregar", {"producto": mouse["id"], "cantidad": "2"}, "/tienda")
        self.assertIn("Ir a pagar", self.mensajes("/mi-carrito"))
        tarjeta = {"metodo": "TARJETA", "numero_tarjeta": "4222 2222 2222 2220", "titular": "Maria Nunez",
                   "vencimiento": "08/29", "cvv": "123"}
        self.enviar("/mi-carrito/pagar", tarjeta, "/mi-carrito/pagar")
        pagina = self.mensajes("/mi-carrito/pagar")
        self.assertIn("Fondos insuficientes", pagina)
        self.assertNotIn("4222 2222 2222 2220", pagina)
        self.assertEqual(self.consulta("SELECT COUNT(*) FROM ventas")[0], 0)
        r = self.enviar("/mi-carrito/pagar", {**tarjeta, "numero_tarjeta": "4111 1111 1111 1111"}, "/mi-carrito/pagar")
        recibo = self.c.get(r.headers["Location"]).get_data(as_text=True)
        for texto in ("Pago aprobado", "Visa terminada en 1111", "Compra en línea"):
            self.assertIn(texto, recibo)
        self.assertEqual(self.consulta("SELECT stock FROM productos WHERE id = ?", mouse["id"])[0], mouse["stock"] - 2)
        self.assertNotIn("4111", self.consulta("SELECT detalle FROM pagos")[0].replace("1111", ""))

    def test_limite_de_unidades_en_la_tienda(self):
        self.cliente_registrado()
        mouse = self.consulta("SELECT id FROM productos WHERE nombre = 'Mouse inalámbrico Teros TE-1230CS'")["id"]
        self.enviar("/tienda/agregar", {"producto": mouse, "cantidad": "11"}, "/tienda")
        self.assertIn("debe estar entre 1 y 10", self.mensajes("/tienda"))

    def test_guardia_rechaza_peticiones_anomalas(self):
        self.entrar()
        token = self.token("/vender")
        casos = ({"csrf": token, "producto": "7\x00"}, {"csrf": token, "producto": ["7", "8"]},
                 {"csrf": token, "Producto": "7"}, {"csrf": token, "nombre": "a" * 301},
                 {"csrf": token, "nombre": "Ana\u202ePérez"}, {"csrf": token, **{f"c{i}": "1" for i in range(41)}})
        for datos in casos:
            with self.subTest(datos=str(datos)[:40]):
                self.assertEqual(self.c.post("/vender/agregar", data=datos).status_code, 400)
        self.assertEqual(self.c.post("/vender/agregar", json={"csrf": token}).status_code, 415)
        self.assertEqual(self.c.get("/historial?ver=" + "x" * 400).status_code, 400)

    def test_busqueda_de_la_tienda_no_acepta_codigo(self):
        self.cliente_registrado()
        pagina = self.mensajes("/tienda?q=%3Cscript%3Ealert(1)%3C/script%3E")
        self.assertIn("La búsqueda solo admite", pagina)
        self.assertNotIn("<script>alert", pagina)

    def test_todos_los_campos_tienen_limite(self):
        self.entrar()
        for url in ("/catalogo/nuevo", "/servicio/nuevo", "/trabajadores", "/mi-clave", "/vender", "/clientes"):
            with self.subTest(url=url):
                campos = re.findall(r"<(?:input|textarea)\b[^>]*>", self.mensajes(url))
                sin_limite = [c for c in campos if "maxlength" not in c and not re.search(r'type="(hidden|radio|checkbox)"', c)]
                self.assertEqual(sin_limite, [])


    def test_contacto_publico_con_los_datos_de_la_web(self):
        pagina = self.mensajes("/contacto")
        for texto in ("Jr. Del Comercio 360, Cajamarca", "Av. Aurelio Pastor Cueva K-8", "967 312 229",
                      "servicioalcliente@nexusdigitalsrl.com", "https://wa.me/51944762847", "Libro de reclamaciones",
                      "Olva Courier", "Lo mejor en tecnología"):
            with self.subTest(texto=texto):
                self.assertIn(texto, pagina)
        self.entrar()
        self.assertIn("Contacto y tiendas", self.mensajes("/"))

    def test_tienda_con_marcas_colecciones_ofertas_y_enlaces(self):
        self.cliente_registrado()
        gamers = self.mensajes("/tienda?coleccion=gamers")
        self.assertIn("Monitor LG 24BR650 24 pulgadas", gamers)
        self.assertNotIn("Ricoh IM 2500", gamers)
        self.assertIn("https://www.nexusdigitalsrl.com/collections/gamers", gamers)
        ofertas = self.mensajes("/tienda?coleccion=ofertas")
        self.assertIn("Brother MFC-T930DW", ofertas)
        self.assertIn("-25 %", ofertas)
        lg = self.consulta("SELECT id FROM marcas WHERE nombre = 'LG'")["id"]
        por_marca = self.mensajes(f"/tienda?marca={lg}")
        self.assertIn("Monitor LG 24BK550Y-B 23.8 pulgadas", por_marca)
        self.assertNotIn("Mouse gamer Teros", por_marca)
        self.assertIn("https://www.nexusdigitalsrl.com/search?q=Mouse+gamer+Teros+TE-1211G", gamers)
        self.assertIn("Marcas con las que trabajamos", gamers)
        self.assertIn("Cotizar por WhatsApp", self.mensajes("/tienda?q=ricoh"))
        self.assertIn("no válida", self.mensajes("/tienda?coleccion=<script>"))

    def test_equipo_de_mas_de_20000_no_se_agrega_al_carrito(self):
        self.cliente_registrado()
        ricoh = self.consulta("SELECT id FROM productos WHERE nombre = 'Ricoh Pro C5300S'")["id"]
        self.enviar("/tienda/agregar", {"producto": str(ricoh), "cantidad": "1"}, "/tienda")
        self.assertIn("cotícelo por WhatsApp", self.mensajes("/tienda"))

    def test_admin_registra_con_marca_y_pone_una_oferta(self):
        self.entrar()
        teros = self.consulta("SELECT id FROM marcas WHERE nombre = 'Teros'")["id"]
        monitores = self.consulta("SELECT id FROM categorias WHERE nombre = 'Monitores'")["id"]
        self.enviar("/catalogo/nuevo", {"nombre": "Monitor gamer Teros TE-2700G 27 pulgadas", "categoria": str(monitores),
                                        "marca": str(teros), "descripcion": "Panel IPS de 165 Hz con HDMI.", "gamer": "1",
                                        "proveedor": "Teros Perú", "costo": "200", "cantidad": "5",
                                        "opcion": "recomendado"}, "/catalogo/nuevo")
        p = self.consulta("SELECT id, marca_id, gamer, descripcion, proveedor, precio_centimos FROM productos "
                          "WHERE nombre = 'Monitor gamer Teros TE-2700G 27 pulgadas'")
        self.assertEqual((p["marca_id"], p["gamer"], p["descripcion"], p["proveedor"]),
                         (teros, 1, "Panel IPS de 165 Hz con HDMI.", "Teros Perú"))
        self.enviar(f"/catalogo/{p['id']}/precio", {"opcion": "manual", "precio": "225", "acepto_margen": "1",
                                                     "oferta": "1"}, f"/catalogo/{p['id']}/precio")
        oferta = self.consulta("SELECT precio_centimos, precio_antes_centimos FROM productos WHERE id = ?", p["id"])
        self.assertEqual(tuple(oferta), (22_500, p["precio_centimos"]))
        self.assertIn("Oferta", self.mensajes("/catalogo"))

    def test_marca_inexistente_se_rechaza(self):
        self.entrar()
        self.enviar("/catalogo/nuevo", {"nombre": "Disco Y", "categoria": "9", "marca": "999", "proveedor": "Prov",
                                        "costo": "200", "cantidad": "1", "opcion": "recomendado"}, "/catalogo/nuevo")
        self.assertIn("Elija una marca de la lista.", self.mensajes("/catalogo/nuevo"))


if __name__ == "__main__":
    unittest.main()
