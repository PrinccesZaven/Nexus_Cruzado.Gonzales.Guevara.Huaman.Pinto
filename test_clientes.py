"""Pruebas del portal del cliente en el modelo: registro, acceso, privacidad y resumen."""
import unittest

from modelo import autenticacion as auth, clientes, servicio_tecnico as st, ventas
from modelo.errores import ErrorAutenticacion, ErrorNegocio
from pruebas.apoyo import CLAVE_CLIENTE, base, cliente_con_cuenta, producto, sesion


class PruebasClientes(unittest.TestCase):
    def setUp(self):
        self.con = base()
        self.admin = sesion(self.con, "richard.soto")

    def tearDown(self):
        self.con.close()

    def test_registro_y_acceso_con_documento(self):
        cliente = cliente_con_cuenta(self.con)
        s = auth.iniciar_sesion_cliente(self.con, "DNI", "45871236", CLAVE_CLIENTE)
        self.assertEqual((s.rol, s.cliente_id, s.nombre_rol), ("CLIENTE", cliente["id"], "Cliente"))
        self.assertTrue(s.puede("portal_cliente"))
        self.assertFalse(s.puede("catalogo") or s.puede("ventas") or s.puede("mis_trabajos"))

    def test_cliente_no_entra_por_el_acceso_del_personal(self):
        cliente_con_cuenta(self.con)
        with self.assertRaises(ErrorAutenticacion):
            auth.iniciar_sesion(self.con, "45871236", CLAVE_CLIENTE)

    def test_acceso_cliente_con_mismo_mensaje(self):
        cliente_con_cuenta(self.con)
        mensajes = []
        for tipo, numero in (("DNI", "45871236"), ("DNI", "70214589")):
            with self.assertRaises(ErrorAutenticacion) as e:
                auth.iniciar_sesion_cliente(self.con, tipo, numero, "OtraClave99")
            mensajes.append(str(e.exception))
        self.assertEqual(mensajes[0], mensajes[1])

    def test_cliente_que_ya_compro_debe_confirmar_su_celular(self):
        clientes.registrar_cliente(self.con, "DNI", "70214589", "José Cabrera", "945112233")
        with self.assertRaisesRegex(ErrorNegocio, "celular no coincide"):
            clientes.registrarse(self.con, "DNI", "70214589", "José Cabrera", "976543210", CLAVE_CLIENTE)
        clientes.registrarse(self.con, "DNI", "70214589", "José Cabrera", "945112233", CLAVE_CLIENTE)
        with self.assertRaisesRegex(ErrorNegocio, "Ya existe una cuenta"):
            clientes.registrarse(self.con, "DNI", "70214589", "José Cabrera", "945112233", CLAVE_CLIENTE)

    def test_cliente_sin_celular_registrado_necesita_al_administrador(self):
        cliente = clientes.registrar_cliente(self.con, "DNI", "70214589", "José Cabrera")
        with self.assertRaisesRegex(ErrorNegocio, "administrador"):
            clientes.registrarse(self.con, "DNI", "70214589", "José Cabrera", "945112233", CLAVE_CLIENTE)
        auth.crear_cuenta_cliente(self.con, cliente, CLAVE_CLIENTE)
        self.assertEqual(auth.iniciar_sesion_cliente(self.con, "DNI", "70214589", CLAVE_CLIENTE).cliente_id, cliente["id"])

    def test_cada_cliente_ve_solo_lo_suyo(self):
        ana = cliente_con_cuenta(self.con)
        jose = cliente_con_cuenta(self.con, "70214589", "José Cabrera", "945112233")
        mouse = producto(self.con, "Mouse inalámbrico Teros TE-1230CS")
        venta = ventas.confirmar_venta(self.con, ana["id"], {mouse["id"]: 1}, self.admin.usuario_id)
        st.registrar_orden(self.con, ana["id"], "Laptop HP 240", "No enciende", 15_000, self.admin.usuario_id)
        self.assertIsNotNone(ventas.obtener_venta(self.con, venta["venta_id"], ana["id"]))
        self.assertIsNone(ventas.obtener_venta(self.con, venta["venta_id"], jose["id"]))
        self.assertEqual((len(clientes.mis_compras(self.con, jose["id"])), st.equipos_del_cliente(self.con, jose["id"])), (0, []))
        equipos = st.equipos_del_cliente(self.con, ana["id"])
        self.assertEqual(equipos[0]["etapas"][0]["situacion"], "actual")

    def test_resumen_con_sumas_recursivas(self):
        ana = cliente_con_cuenta(self.con)
        tinta = producto(self.con, "Tinta Epson T664 Negro")
        for cantidad in (1, 2):
            ventas.confirmar_venta(self.con, ana["id"], {tinta["id"]: cantidad}, self.admin.usuario_id)
        r = clientes.resumen_cliente(self.con, ana["id"])
        self.assertEqual((r["compras"], r["total"], r["ahorro"], r["equipos_en_taller"]), (2, 12_000, 0, 0))

    def test_lista_de_clientes_para_el_administrador(self):
        cliente_con_cuenta(self.con)
        clientes.registrar_cliente(self.con, "RUC", "20131312955", "SUNAT")
        filas = clientes.listar_clientes(self.con)
        self.assertEqual([(f["nombre"], bool(f["cuenta_id"])) for f in filas], [("María Núñez", True), ("SUNAT", False)])


if __name__ == "__main__":
    unittest.main()
