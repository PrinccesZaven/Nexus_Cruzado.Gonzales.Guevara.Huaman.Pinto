"""Datos y funciones de apoyo para las pruebas: base en memoria, sesiones y una afirmación propia."""
import unittest

from modelo import autenticacion as auth, catalogo, clientes, config
from modelo.base_datos import conexion as bd, datos_iniciales

CLAVES = {usuario: clave for usuario, _, _, clave in datos_iniciales.USUARIOS}
CLAVE_ADMIN = CLAVES["richard.soto"]
CLAVE_CLIENTE = "MiClave2026"
MOUSE = "Mouse inalámbrico Teros TE-1230CS"


def numero_de_categoria(nombre):
    """Lo que se escribe en la consola para elegir una categoría: «S» por cada página y su N°."""
    con = base()
    try:
        numero = next(n for n, c in enumerate(catalogo.listar_categorias(con), 1) if c["nombre"] == nombre)
        return ["S"] * ((numero - 1) // config.ELEMENTOS_POR_PAGINA) + [str(numero)]
    finally:
        con.close()


def numero_en_lista(nombre, en_linea=False):
    """Lo que se escribe en la consola para elegir un producto: «S» por cada página que hay que
    avanzar (15 por página) y después su N°, en todo el catálogo (venta) o solo en lo que se compra en línea."""
    from modelo import pagos
    con = base()
    try:
        productos = [p for p in catalogo.listar_productos(con)
                     if not en_linea or (p["stock"] > 0 and pagos.se_vende_en_linea(p))]
        numero = next(n for n, p in enumerate(productos, 1) if p["nombre"] == nombre)
        return ["S"] * ((numero - 1) // config.ELEMENTOS_POR_PAGINA) + [str(numero)]
    finally:
        con.close()


def base():
    """Base de datos nueva en memoria, con el esquema y los datos iniciales."""
    con = bd.conectar(":memory:")
    bd.inicializar(con)
    return con


def sesion(con, usuario):
    """Inicia sesión con una de las cuentas iniciales."""
    return auth.iniciar_sesion(con, usuario, CLAVES[usuario])


def producto(con, nombre):
    """Busca un producto del inventario inicial por su nombre."""
    return catalogo.buscar_por_nombre(con, nombre)


def contar(con, tabla):
    """Cantidad de filas de una tabla (el nombre lo escribe la prueba, nunca un usuario)."""
    return bd.uno(con, f"SELECT COUNT(*) FROM {tabla}")[0]


def cliente_con_cuenta(con, numero="45871236", nombre="María Núñez", telefono="976543210"):
    """Registra un cliente con DNI y su cuenta. Salidas: la fila del cliente."""
    return clientes.registrarse(con, "DNI", numero, nombre, telefono, CLAVE_CLIENTE)


class Prueba(unittest.TestCase):
    """TestCase con una afirmación extra para probar muchos valores inválidos a la vez."""

    def assertRechaza(self, error, funcion, *casos):
        """Afirma que la función lanza el error con cada uno de los casos (y dice cuál falló)."""
        for caso in casos:
            with self.subTest(caso=str(caso)[:30]), self.assertRaises(error):
                funcion(caso)
