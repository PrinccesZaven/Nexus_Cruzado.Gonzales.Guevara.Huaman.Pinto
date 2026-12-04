"""Clientes de la tienda y su portal.

Propósito: registrar clientes (personas con DNI o empresas con RUC), crear su cuenta y darles
acceso solo a su propia información: sus compras, sus boletas y el estado de sus equipos en
reparación.

Regla de seguridad del registro: si el cliente ya compró en la tienda, para crear su cuenta debe
escribir el mismo celular que dejó en la tienda. Así nadie puede ver las compras de otra persona
solo con saber su DNI. Si en la tienda no se registró su celular, la cuenta la crea el
administrador.
"""
from modelo import autenticacion, recursion
from modelo.base_datos.conexion import consultar, ejecutar, uno
from modelo.errores import ErrorNegocio

_CLIENTE = "SELECT id, tipo_documento, numero_documento, nombre, telefono, creado_en FROM clientes"


def buscar_cliente(con, tipo, numero):
    """Busca un cliente por tipo y número de documento. Salidas: la fila o None."""
    return uno(con, _CLIENTE + " WHERE tipo_documento = ? AND numero_documento = ?", tipo, numero)


def obtener_cliente(con, cliente_id):
    """Un cliente por su id, o None."""
    return uno(con, _CLIENTE + " WHERE id = ?", cliente_id)


def registrar_cliente(con, tipo, numero, nombre, telefono=None):
    """Registra un cliente nuevo.

    Entradas: datos ya validados; el celular es opcional.
    Salidas: la fila del cliente.
    Errores: ErrorNegocio si el documento ya está registrado.
    """
    if buscar_cliente(con, tipo, numero):
        raise ErrorNegocio("Ya existe un cliente con ese documento.")
    ejecutar(con, "INSERT INTO clientes (tipo_documento, numero_documento, nombre, telefono) VALUES (?, ?, ?, ?)",
             tipo, numero, nombre, telefono)
    return buscar_cliente(con, tipo, numero)


def registrarse(con, tipo, numero, nombre, telefono, clave):
    """Registro de un cliente desde la consola o la web.

    Si el documento es nuevo, crea el cliente y su cuenta. Si ya compró antes, exige que el
    celular coincida con el registrado en la tienda.
    Entradas: datos validados (celular obligatorio) y contraseña validada.
    Salidas: la fila del cliente.
    Errores: ErrorNegocio si ya tiene cuenta o si el celular no coincide.
    """
    cliente = buscar_cliente(con, tipo, numero)
    if cliente is None:
        cliente = registrar_cliente(con, tipo, numero, nombre, telefono)
    elif autenticacion.cuenta_de_cliente(con, cliente["id"]):
        raise ErrorNegocio("Ya existe una cuenta con ese documento. Inicie sesión.")
    elif cliente["telefono"] is None:
        raise ErrorNegocio("Usted ya es cliente, pero no tenemos su celular. Pida al administrador que active su cuenta.")
    elif cliente["telefono"] != telefono:
        raise ErrorNegocio("El celular no coincide con el que registró en la tienda.")
    autenticacion.crear_cuenta_cliente(con, cliente, clave)
    return cliente


def actualizar_telefono(con, cliente_id, telefono):
    """Cambia el celular de un cliente (ya validado)."""
    ejecutar(con, "UPDATE clientes SET telefono = ? WHERE id = ?", telefono, cliente_id)


def _escapar_like(texto):
    """Escapa los comodines de LIKE (%, _ y \\) para buscar el texto tal cual."""
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def listar_clientes(con, texto=""):
    """Clientes con su número de compras, total gastado y si tienen cuenta, ordenados por nombre.

    Entradas: texto opcional (ya validado) que se busca en el nombre o en el número de documento.
    """
    filas = consultar(con, "SELECT c.id, c.tipo_documento, c.numero_documento, c.nombre, c.telefono, c.creado_en, "
                           "(SELECT COUNT(*) FROM ventas v WHERE v.cliente_id = c.id) AS compras, "
                           "(SELECT COALESCE(SUM(total_centimos), 0) FROM ventas v WHERE v.cliente_id = c.id) AS total, "
                           "(SELECT COUNT(*) FROM ordenes_servicio o WHERE o.cliente_id = c.id) AS equipos, "
                           "u.id AS cuenta_id, u.ultimo_acceso FROM clientes c "
                           "LEFT JOIN usuarios u ON u.cliente_id = c.id AND u.eliminado_en IS NULL"
                           " WHERE ? = '' OR c.nombre LIKE ? ESCAPE '\\' OR c.numero_documento LIKE ? ESCAPE '\\'",
                      texto, *[f"%{_escapar_like(texto)}%"] * 2)
    return recursion.ordenar_mezcla(filas, clave=lambda f: f["nombre"].casefold())


def mis_compras(con, cliente_id):
    """Compras de un cliente, de la más reciente a la más antigua, con cantidad de productos."""
    return consultar(con, "SELECT v.id, v.fecha, v.total_centimos, v.descuento_centimos, "
                          "(SELECT SUM(cantidad) FROM detalle_venta d WHERE d.venta_id = v.id) AS unidades "
                          "FROM ventas v WHERE v.cliente_id = ? ORDER BY v.id DESC", cliente_id)


def resumen_cliente(con, cliente_id):
    """Resumen del portal: compras, total gastado (suma recursiva), ahorro y equipos en el taller."""
    compras = mis_compras(con, cliente_id)
    abiertos = uno(con, "SELECT COUNT(*) FROM ordenes_servicio WHERE cliente_id = ? "
                        "AND estado IN ('PENDIENTE', 'EN_PROCESO', 'COMPLETADO')", cliente_id)[0]
    return {"compras": len(compras), "total": recursion.sumar(compras, lambda v: v["total_centimos"]),
            "ahorro": recursion.sumar(compras, lambda v: v["descuento_centimos"]), "equipos_en_taller": abiertos}
