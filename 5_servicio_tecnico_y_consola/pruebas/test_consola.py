"""Pruebas de la consola completa: se simula lo que escribe el usuario y se revisa lo que se imprime."""
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from modelo import config
from controlador.consola.aplicacion import ejecutar
from modelo.base_datos import conexion as bd
from pruebas.apoyo import CLAVE_ADMIN, CLAVE_CLIENTE, MOUSE, numero_de_categoria, numero_en_lista


class PruebasConsola(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        ruta = Path(self.carpeta.name)
        self.bd = ruta / "consola.sqlite"
        self.parches = [mock.patch.object(config, "RUTA_BASE_DATOS", self.bd),
                        mock.patch.object(config, "RUTA_HISTORIAL_JSON", ruta / "historial.json"),
                        mock.patch.object(config, "RUTA_LOG", ruta / "log.txt"),
                        mock.patch.object(config, "SEGUNDOS_ESPERA_TRAS_FALLO", 0)]
        for parche in self.parches:
            parche.start()

    def tearDown(self):
        for parche in self.parches:
            parche.stop()
        self.carpeta.cleanup()

    def sesion(self, *entradas):
        """Ejecuta la consola con las entradas dadas y devuelve todo lo que imprimió."""
        salida = io.StringIO()
        with mock.patch("builtins.input", side_effect=list(entradas)), redirect_stdout(salida):
            ejecutar()
        return salida.getvalue()

    def test_cliente_crea_su_cuenta_y_ve_su_resumen(self):
        texto = self.sesion("3", "1", "45871236", "María Núñez", "976543210", CLAVE_CLIENTE, CLAVE_CLIENTE,
                            "2", "1", "45871236", CLAVE_CLIENTE, "1", "0")
        self.assertIn("Cuenta creada, María Núñez", texto)
        self.assertIn("MI CUENTA: MARÍA NÚÑEZ", texto)
        self.assertIn("Hasta luego.", texto)

    def test_dni_con_ceros_se_rechaza_y_se_cancela_al_quinto_intento(self):
        texto = self.sesion("3", "1", *["00000001"] * config.MAX_INTENTOS_POR_DATO, "0")
        self.assertEqual(texto.count("El DNI puede tener como máximo 1 cero (tiene 7)."), config.MAX_INTENTOS_POR_DATO)
        self.assertIn("Se agotaron los 5 intentos", texto)

    def test_administrador_vende_con_cliente_nuevo(self):
        texto = self.sesion("1", "richard.soto", CLAVE_ADMIN, "2", "1", "70214589", "José Cabrera", "",
                            *numero_en_lista(MOUSE), "2", "0", "S", "0")
        self.assertIn("BOLETA DE VENTA N° 000001", texto)
        self.assertIn("Atendido por: Richard Soto", texto)
        con = bd.conectar(self.bd)
        try:
            self.assertEqual(bd.uno(con, "SELECT stock FROM productos WHERE nombre = 'Mouse inalámbrico Teros TE-1230CS'")[0], 28)
        finally:
            con.close()

    def test_tecnico_solo_ve_su_menu(self):
        texto = self.sesion("1", "trabajador1", "Taller2026uno", "0")
        self.assertIn("Mis trabajos de mantenimiento", texto)
        self.assertNotIn("Vender: el cliente compra productos", texto)

    def test_cliente_compra_y_paga_con_yape_tras_un_rechazo(self):
        texto = self.sesion("3", "1", "45871236", "María Núñez", "976543210", CLAVE_CLIENTE, CLAVE_CLIENTE,
                            "2", "1", "45871236", CLAVE_CLIENTE, "3", *numero_en_lista(MOUSE, en_linea=True), "2", "0", "S",
                            "1", "4222 2222 2222 2220", "Maria Nunez", "08/29", "123", "S",
                            "2", "976543210", "482913", "0")
        self.assertIn("Pago rechazado: Fondos insuficientes.", texto)
        self.assertIn("PAGO APROBADO", texto)
        self.assertIn("Yape o Plin, celular terminado en 210", texto)

    def test_nombre_demasiado_largo_se_rechaza_con_su_limite(self):
        """El error dice cuántos caracteres se escribieron, contando también el espacio final."""
        texto = self.sesion("3", "1", "45871236", "Ana " + "Pérez " * 10, "", "0")
        self.assertIn("El nombre debe tener entre 5 y 50 caracteres, contando los espacios (tiene 64).", texto)


    def test_contacto_desde_la_pantalla_de_acceso(self):
        texto = self.sesion("4", "0")
        for dato in ("LO MEJOR EN TECNOLOGÍA".lower(), "Jr. Del Comercio 360, Cajamarca", "967 312 229",
                     "servicioalcliente@nexusdigitalsrl.com", "Olva Courier"):
            with self.subTest(dato=dato):
                self.assertIn(dato, texto.lower() if dato.islower() else texto)

    def test_tienda_de_consola_con_marca_oferta_y_enlace(self):
        """Elige la categoría «Mouse, teclados y audio» (en la página 2 de categorías)."""
        texto = self.sesion("3", "1", "45871236", "María Núñez", "976543210", CLAVE_CLIENTE, CLAVE_CLIENTE,
                            "2", "1", "45871236", CLAVE_CLIENTE, "2", *numero_de_categoria("Mouse, teclados y audio"),
                            "9", "0")
        self.assertIn("Marca", texto)
        self.assertIn("OFERTA -25 %, antes S/ 60.00 | GAMERS", texto)
        self.assertIn("https://www.nexusdigitalsrl.com/collections/computadoras-y-monitores-copia", texto)

    def test_listas_de_consola_de_15_en_15(self):
        """El catálogo completo se recorre con S y A, y cada página muestra 15 productos como máximo."""
        texto = self.sesion("1", "richard.soto", CLAVE_ADMIN, "1", "4", "S", "S", "A", "0", "0", "0")
        self.assertIn("Mostrando 1 a 15 de 101 · página 1 de 7", texto)
        self.assertIn("Mostrando 16 a 30 de 101 · página 2 de 7", texto)
        self.assertIn("Mostrando 31 a 45 de 101 · página 3 de 7", texto)
        self.assertIn("S = página siguiente, A = página anterior.", texto)
        self.assertNotIn(" 16  ", texto.split("Mostrando 1 a 15")[0])

    def test_numero_fuera_de_la_pagina_se_rechaza(self):
        texto = self.sesion("1", "richard.soto", CLAVE_ADMIN, "1", "2", "40", "0", "0", "0")
        self.assertIn("El número debe estar entre 1 y 15.", texto)

    def test_boleta_de_consola_con_datos_de_la_empresa(self):
        texto = self.sesion("1", "richard.soto", CLAVE_ADMIN, "2", "1", "70214589", "José Cabrera", "",
                            *numero_en_lista(MOUSE), "1", "0", "S", "0")
        self.assertIn("NEXUS DIGITAL S.R.L.", texto)
        self.assertIn("Tel. 967 312 229 / 944 762 847 - nexusdigitalsrl.com", texto)


if __name__ == "__main__":
    unittest.main()
