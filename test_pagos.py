"""Pruebas de la compra en línea con pago simulado: validación de tarjeta, Yape, transferencia,
rechazos, límites y que nunca se guarde el número de tarjeta."""
import unittest
from datetime import date

from modelo import autenticacion as auth, config, pagos, validaciones as v, ventas
from modelo.base_datos import conexion as bd
from modelo.errores import ErrorNegocio, ErrorPago, ErrorValidacion
from pruebas.apoyo import CLAVE_ADMIN, CLAVE_CLIENTE, Prueba, base, cliente_con_cuenta, contar, producto

TARJETA_OK = {"numero_tarjeta": "4111 1111 1111 1111", "titular": "Maria Nunez", "vencimiento": "08/29", "cvv": "123"}


class PruebasDatosDePago(Prueba):
    def test_tarjetas_de_prueba(self):
        for numero, marca in (("4111 1111 1111 1111", "Visa"), ("5555555555554444", "Mastercard"),
                              ("3714 496353 98431", "American Express")):
            with self.subTest(numero=numero):
                self.assertEqual(v.validar_numero_tarjeta(numero)[1], marca)

    def test_tarjetas_invalidas(self):
        self.assertRechaza(ErrorValidacion, v.validar_numero_tarjeta, "4111 1111 1111 1112", "6011111111111117",
                           "411111111111111", "4111-1111-1111-1111", "4444444444444444", "", "4111 1111 1111 111a",
                           "4" * 40)

    def test_luhn_recursivo(self):
        self.assertEqual(v.suma_luhn("4111111111111111") % 10, 0)
        self.assertNotEqual(v.suma_luhn("4111111111111112") % 10, 0)
        self.assertEqual(v.marca_tarjeta("5212345678901234"), ("Mastercard", 16))
        self.assertIsNone(v.marca_tarjeta("6011111111111117"))

    def test_vencimiento_cvv_y_titular(self):
        hoy = date(2026, 11, 26)
        self.assertEqual(v.validar_vencimiento("11/26", hoy), (11, 2026))
        self.assertRechaza(ErrorValidacion, lambda t: v.validar_vencimiento(t, hoy), "10/26", "13/28", "0829", "08/2029", "08/40")
        self.assertEqual(v.validar_cvv("1234", "American Express"), "1234")
        self.assertRechaza(ErrorValidacion, lambda t: v.validar_cvv(t, "Visa"), "12", "1234", "12a")
        self.assertEqual(v.validar_titular("Maria Nunez"), "MARIA NUNEZ")
        self.assertRechaza(ErrorValidacion, v.validar_titular, "Maria", "Maria Nunez" + " Gonzales" * 4, "M4ria Nunez")

    def test_yape_y_transferencia(self):
        self.assertEqual(v.validar_codigo_aprobacion("482913"), "482913")
        self.assertRechaza(ErrorValidacion, v.validar_codigo_aprobacion, "12345", "123456", "111111", "48291a")
        self.assertEqual(v.validar_operacion_bancaria("12345670"), "12345670")
        self.assertRechaza(ErrorValidacion, v.validar_operacion_bancaria, "12345", "1" * 13, "00000000")

    def test_detalle_nunca_lleva_el_numero_completo(self):
        pago = pagos.preparar_pago("TARJETA", TARJETA_OK)
        self.assertEqual(pago["detalle"], "Visa terminada en 1111")
        self.assertNotIn("cvv", pago)
        self.assertTrue(pagos.es_campo_sensible("numero_tarjeta") and pagos.es_campo_sensible("clave2"))


class PruebasCompraEnLinea(unittest.TestCase):
    def setUp(self):
        self.con = base()
        cliente_con_cuenta(self.con)
        self.sesion = auth.iniciar_sesion_cliente(self.con, "DNI", "45871236", CLAVE_CLIENTE)
        self.mouse = producto(self.con, "Mouse inalámbrico Teros TE-1230CS")

    def tearDown(self):
        self.con.close()

    def comprar(self, metodo="TARJETA", datos=TARJETA_OK, cantidad=2):
        return pagos.comprar_en_linea(self.con, self.sesion, {self.mouse["id"]: cantidad}, metodo, datos)

    def test_compra_aprobada_con_tarjeta(self):
        venta = self.comprar()
        recibo = ventas.obtener_venta(self.con, venta["venta_id"], self.sesion.cliente_id)
        self.assertEqual((recibo["canal"], recibo["metodo"], recibo["detalle_pago"]),
                         ("EN_LINEA", "TARJETA", "Visa terminada en 1111"))
        self.assertRegex(recibo["codigo_operacion"], r"^NX-\d{8}-[0-9A-F]{6}$")
        self.assertEqual(producto(self.con, "Mouse inalámbrico Teros TE-1230CS")["stock"], self.mouse["stock"] - 2)

    def test_yape_y_transferencia_aprobados(self):
        self.comprar("YAPE", {"celular_pago": "976543210", "codigo_aprobacion": "482913"}, 1)
        self.comprar("TRANSFERENCIA", {"banco": "BCP", "operacion": "87654320"}, 1)
        self.assertEqual(contar(self.con, "pagos"), 2)

    def test_pago_rechazado_no_guarda_nada(self):
        casos = (("TARJETA", {**TARJETA_OK, "numero_tarjeta": "4222 2222 2222 2220"}, "Fondos insuficientes"),
                 ("TARJETA", {**TARJETA_OK, "numero_tarjeta": "4333333333333339"}, "bloqueada"),
                 ("YAPE", {"celular_pago": "976543210", "codigo_aprobacion": "405162"}, "ya fue usado"),
                 ("TRANSFERENCIA", {"banco": "BBVA", "operacion": "12340056"}, "no encontró"))
        for metodo, datos, motivo in casos:
            with self.subTest(motivo=motivo), self.assertRaisesRegex(ErrorPago, motivo):
                self.comprar(metodo, datos)
        self.assertEqual((contar(self.con, "ventas"), contar(self.con, "pagos")), (0, 0))
        self.assertEqual(producto(self.con, "Mouse inalámbrico Teros TE-1230CS")["stock"], self.mouse["stock"])

    def test_limites_de_la_compra_en_linea(self):
        with self.assertRaisesRegex(ErrorNegocio, "hasta 10 unidades"):
            self.comprar(cantidad=config.MAX_UNIDADES_POR_PRODUCTO_EN_LINEA + 1)
        with self.assertRaisesRegex(ErrorValidacion, "Opción no válida"):
            self.comprar("BITCOIN", {})

    def test_base_rechaza_guardar_un_numero_de_tarjeta(self):
        venta = self.comprar()
        with self.assertRaises(Exception):
            bd.ejecutar(self.con, "UPDATE pagos SET detalle = 'Visa 4111111111111111' WHERE venta_id = ?", venta["venta_id"])

    def test_personal_no_compra_en_linea(self):
        admin = auth.iniciar_sesion(self.con, "richard.soto", CLAVE_ADMIN)
        with self.assertRaises(ErrorNegocio):
            pagos.comprar_en_linea(self.con, admin, {self.mouse["id"]: 1}, "TARJETA", TARJETA_OK)

    def test_venta_en_tienda_registra_pago_en_caja(self):
        venta = ventas.confirmar_venta(self.con, self.sesion.cliente_id, {self.mouse["id"]: 1}, 1)
        recibo = ventas.obtener_venta(self.con, venta["venta_id"])
        self.assertEqual((recibo["canal"], recibo["metodo"]), ("TIENDA", "EFECTIVO"))


if __name__ == "__main__":
    unittest.main()
