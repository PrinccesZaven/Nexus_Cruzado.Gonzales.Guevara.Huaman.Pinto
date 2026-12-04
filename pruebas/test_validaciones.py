"""Pruebas de validaciones: límites, documentos peruanos, nombres, montos, contraseñas e inyecciones."""
import re
import time
import unittest

from modelo import config, validaciones as v
from modelo.errores import ErrorValidacion
from modelo.registro import neutralizar
from pruebas.apoyo import Prueba


def ruc_de_persona(dni):
    """Arma un RUC 10 válido a partir de un DNI (para probar la regla del prefijo 10)."""
    primeros = "10" + dni
    return primeros + str(v.digito_verificador_ruc(primeros))


class PruebasDni(Prueba):
    def test_dni_validos(self):
        for dni in ("45871236", " 70214589 ", "07894561"):
            with self.subTest(dni=dni):
                self.assertEqual(v.validar_dni(dni), dni.strip())

    def test_dni_con_mas_de_un_cero_inicial(self):
        self.assertRechaza(ErrorValidacion, v.validar_dni, "00000001", "00123456", "00789456")

    def test_dni_repetidos_y_secuencias(self):
        self.assertRechaza(ErrorValidacion, v.validar_dni, "11111111", "99999999", "12345678", "87654321", "01234567")

    def test_dni_mal_formados(self):
        self.assertRechaza(ErrorValidacion, v.validar_dni, "", "1234567", "123456789", "4587123a", "١٢٣٤٥٦٧٨",
                           "45 871236", "-4587123", "4587123.6")

    def test_mensaje_explica_el_cero(self):
        with self.assertRaisesRegex(ErrorValidacion, r"como máximo 1 cero \(tiene 7\)"):
            v.validar_dni("00000001")

    def test_dni_con_mas_de_un_cero_en_cualquier_posicion(self):
        """Se cuentan todos los ceros, no solo los del inicio."""
        self.assertRechaza(ErrorValidacion, v.validar_dni, "10000001", "45800236", "10203040", "40501203")
        self.assertEqual(v.validar_dni("07894561"), "07894561")
        self.assertEqual(v.validar_dni("70214589"), "70214589")

    def test_contar_ceros_recursivo(self):
        self.assertEqual(v.contar_ceros(""), 0)
        self.assertEqual(v.contar_ceros("10203040"), 4)
        self.assertEqual(v.contar_ceros("45871236"), 0)


class PruebasRuc(Prueba):
    def test_ruc_validos(self):
        self.assertEqual(v.validar_ruc("20131312955"), "20131312955")
        ruc = ruc_de_persona("45871236")
        self.assertEqual(v.validar_ruc(ruc), ruc)

    def test_ruc_invalidos(self):
        self.assertRechaza(ErrorValidacion, v.validar_ruc, "20131312954", "30131312955", "2013131295", "201313129550",
                           ruc_de_persona("00000001"), ruc_de_persona("12345678"))

    def test_digito_verificador_recursivo(self):
        self.assertEqual(v.suma_ponderada("2013131295", v.PESOS_RUC), 94)
        self.assertEqual(v.digito_verificador_ruc("2013131295"), 5)


class PruebasNombres(Prueba):
    def test_nombres_reales(self):
        for nombre in ("María Núñez", "Bernardo O'Higgins", "Ana-Lucía Ruiz", "José de la Cruz", "Luz María Vásquez Díaz"):
            with self.subTest(nombre=nombre):
                self.assertEqual(v.validar_nombre_persona(nombre), nombre)

    def test_limites_de_nombre(self):
        minimo, maximo = config.NOMBRE_PERSONA_LONGITUD
        self.assertRechaza(ErrorValidacion, v.validar_nombre_persona,
                           "Ana", "María", "de la", "A B", "Ana P", "J. Pérez", "Ana " + "Pérez" * 10,
                           "Uno Dos Tres Cuatro Cinco Seis Siete", "Maríaaaa Pérez", "Ana Pérez2", "Ana  ")
        with self.assertRaisesRegex(ErrorValidacion, f"entre {minimo} y {maximo}"):
            v.validar_nombre_persona("Ana " + "Pérez " * 9)

    def test_razon_social_y_producto(self):
        self.assertEqual(v.validar_razon_social("Minera Yanacocha S.R.L."), "Minera Yanacocha S.R.L.")
        self.assertEqual(v.validar_nombre_producto("SSD Kingston NV2 1 TB"), "SSD Kingston NV2 1 TB")
        self.assertRechaza(ErrorValidacion, v.validar_nombre_producto, "12345", "AB", "X" * 51, "Mouseeee")
        self.assertRechaza(ErrorValidacion, v.validar_razon_social, "123 456", "S.A.")

    def test_textos_libres_con_limites_por_campo(self):
        self.assertEqual(v.validar_falla("No enciende"), "No enciende")
        self.assertRechaza(ErrorValidacion, v.validar_falla, "No prende", "1234567890", "x" * 201)


class PruebasNumeros(Prueba):
    def test_celulares(self):
        self.assertEqual(v.validar_telefono("976 543 210"), "976543210")
        self.assertRechaza(ErrorValidacion, v.validar_telefono, "876543210", "97654321", "999999999", "987654321")

    def test_enteros_sin_ceros_a_la_izquierda(self):
        self.assertEqual(v.validar_entero("0", 0, 9), 0)
        self.assertRechaza(ErrorValidacion, lambda t: v.validar_entero(t, 0, 100), "007", "-1", "1.5", "²", "1e3", "١", "101")

    def test_cantidades(self):
        self.assertEqual(v.validar_cantidad("999"), 999)
        self.assertRechaza(ErrorValidacion, v.validar_cantidad, "0", "1000", "05")

    def test_montos(self):
        self.assertEqual([v.validar_monto(t) for t in ("1500", "1500.9", "S/ 99.90")], [150_000, 150_090, 9_990])
        self.assertRechaza(ErrorValidacion, v.validar_monto, "nan", "inf", "1e5", "-5", "1,5", "12.345", "²", "0x10",
                           "5 5", "", "0050", "0.50", "0.99", "100000.01")
        self.assertEqual(v.validar_monto("1"), 100)
        self.assertEqual(v.validar_monto("0", "Costo", config.MONTO_REPARACION), 0)


class PruebasUsuariosYClaves(Prueba):
    def test_usuarios(self):
        for usuario in ("richard.soto", "trabajador1", "ana_vega"):
            self.assertEqual(v.validar_nombre_usuario(usuario), usuario)
        self.assertRechaza(ErrorValidacion, v.validar_nombre_usuario, "ana", "1ana", "ana..vega", "ana.", "_ana",
                           "ana vega", "a" * 21, "' OR '1'='1")

    def test_claves(self):
        self.assertEqual(v.validar_clave_nueva("Cajamarca2026", "ana.vega"), "Cajamarca2026")
        self.assertRechaza(ErrorValidacion, lambda c: v.validar_clave_nueva(c, "ana.vega"),
                           "Corta1", "sinmayuscula1", "SINMINUSCULA1", "SinNumeros", " Espacio123", "Aaaaa1234",
                           "Ana.vega2026", "C" * 60 + "aa11x")
        with self.assertRaisesRegex(ErrorValidacion, "documento"):
            v.validar_clave_nueva("Clave45871236", "45871236")


class PruebasInyeccion(Prueba):
    ATAQUES = ("Robert'); DROP TABLE clientes;--", "' OR '1'='1", "admin'--", "<script>alert(1)</script>",
               "=HYPERLINK(\"http://x\")", "Ana\x1b[2J Pérez", "Ana\nFALSA | VENTA", "Ana​ Pérez",
               "${jndi:ldap://x}", "a" * 500)

    def test_ataques_rechazados_en_todos_los_textos(self):
        for validador in (v.validar_nombre_persona, v.validar_nombre_producto, v.validar_razon_social,
                          v.validar_proveedor, v.validar_falla, v.validar_trabajo,
                          v.validar_equipo, v.validar_descripcion):
            self.assertRechaza(ErrorValidacion, validador, *self.ATAQUES)

    def test_patron_no_se_congela(self):
        inicio = time.perf_counter()
        self.assertRechaza(ErrorValidacion, v.validar_nombre_persona, "a" * 49 + "!", "Ab " * 16 + "!")
        self.assertLess(time.perf_counter() - inicio, 0.1)

    def test_log_no_admite_lineas_falsas(self):
        self.assertNotIn("\n", neutralizar("venta\n2026-01-01 | VENTA | falsa"))


class PruebasNuevosLimites(Prueba):
    def test_busqueda(self):
        self.assertEqual(v.validar_busqueda("  ssd  1TB "), "ssd 1TB")
        self.assertEqual(v.validar_busqueda(""), "")
        self.assertRechaza(ErrorValidacion, v.validar_busqueda, "<script>", "x" * 41, "a'; DROP", "%_%")

    def test_cuadro_de_varias_lineas(self):
        self.assertEqual(v.validar_falla("No enciende\r\ndespués de la caída"),
                         "No enciende después de la caída")

    def test_contrasena_enorme_no_se_procesa(self):
        from modelo import autenticacion as auth
        from modelo.errores import ErrorAutenticacion
        from pruebas.apoyo import base
        con = base()
        try:
            with self.assertRaisesRegex(ErrorAutenticacion, "incorrectos"):
                auth.iniciar_sesion(con, "richard.soto", "A1" * 5000)
        finally:
            con.close()


class PruebasCerosYEspacios(Prueba):
    """Versión 9: límite de ceros en todo número y espacios contados en el máximo de cada texto."""

    def test_espacios_cuentan_en_el_maximo(self):
        self.assertEqual(v.validar_nombre_persona("Ana" + " " * 40 + "Pérez"), "Ana Pérez")
        casos = ((v.validar_nombre_persona, "Ana" + " " * 43 + "Pérez", 51),
                 (v.validar_nombre_producto, "Mouse" + " " * 41 + "Teros", 51),
                 (v.validar_razon_social, "Minera" + " " * 51 + "Yana", 61),
                 (v.validar_titular, "Maria" + " " * 31 + "Nunez", 41),
                 (v.validar_busqueda, "ssd" + " " * 38, 41))
        for funcion, texto, largo in casos:
            with self.subTest(funcion=funcion.__name__):
                with self.assertRaisesRegex(ErrorValidacion, rf"contando los espacios \(tiene {largo}\)"):
                    funcion(texto)

    def test_salto_de_linea_cuenta_como_un_caracter(self):
        base = ("No enciende después de la caída. " * 7)[:197]
        self.assertTrue(v.validar_falla(base + "\r\nok"))
        with self.assertRaisesRegex(ErrorValidacion, r"tiene 201"):
            v.validar_falla(base + "x\r\nok")

    def test_ceros_en_cada_numero(self):
        aceptados = ((v.validar_telefono, "976543210"), (v.validar_codigo_aprobacion, "482913"),
                     (v.validar_operacion_bancaria, "87654320"), (v.validar_operacion_bancaria, "12340056"),
                     (lambda t: v.validar_cvv(t, "Visa"), "120"), (v.validar_numero_tarjeta, "4222 2222 2222 2220"))
        for funcion, numero in aceptados:
            with self.subTest(aceptado=numero):
                self.assertTrue(funcion(numero))
        rechazados = ((v.validar_telefono, "900123456", "1 cero"), (v.validar_ruc, "20100070970", "2 ceros"),
                      (v.validar_numero_tarjeta, "4000 0000 0000 0002", "2 ceros (tiene 14)"),
                      (v.validar_numero_tarjeta, "5105 1051 0510 5100", "2 ceros (tiene 6)"),
                      (lambda t: v.validar_cvv(t, "Visa"), "100", "1 cero"),
                      (v.validar_codigo_aprobacion, "405060", "1 cero (tiene 3)"),
                      (v.validar_operacion_bancaria, "12340000", "2 ceros (tiene 4)"))
        for funcion, numero, mensaje in rechazados:
            with self.subTest(rechazado=numero):
                with self.assertRaisesRegex(ErrorValidacion, rf"como máximo {re.escape(mensaje)}"):
                    funcion(numero)

    def test_la_base_rechaza_precios_menores_a_un_sol_y_documentos_con_ceros(self):
        import sqlite3
        from pruebas.apoyo import base
        con = base()
        try:
            for sql, datos in (("INSERT INTO productos (nombre, categoria_id, costo_centimos, precio_centimos) "
                                "VALUES (?, 1, ?, ?)", ("Cable USB", 100, 99)),
                               ("INSERT INTO productos (nombre, categoria_id, costo_centimos, precio_centimos) "
                                "VALUES (?, 1, ?, ?)", ("Cable HDMI", 50, 150)),
                               ("INSERT INTO clientes (tipo_documento, numero_documento, nombre) VALUES (?, ?, ?)",
                                ("DNI", "10000001", "Ana Pérez")),
                               ("INSERT INTO clientes (tipo_documento, numero_documento, nombre, telefono) "
                                "VALUES (?, ?, ?, ?)", ("DNI", "45871236", "Ana Pérez", "900123456"))):
                with self.subTest(datos=datos), self.assertRaises(sqlite3.IntegrityError):
                    con.execute(sql, datos)
        finally:
            con.close()


if __name__ == "__main__":
    unittest.main()
