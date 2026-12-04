"""Conexión a SQLite, creación del esquema y datos iniciales.

Propósito: que el resto del modelo use la base de datos con tres funciones simples
(consultar, uno, ejecutar) y siempre con consultas parametrizadas (los "?"), que es lo que
impide la inyección SQL.
"""
import sqlite3
from datetime import datetime
from pathlib import Path

from modelo import config
from modelo.base_datos import datos_iniciales


def consultar(con, sql, *parametros):
    """Ejecuta un SELECT y devuelve todas las filas (lista de sqlite3.Row)."""
    return con.execute(sql, parametros).fetchall()


def uno(con, sql, *parametros):
    """Ejecuta un SELECT y devuelve la primera fila, o None si no hay resultados."""
    return con.execute(sql, parametros).fetchone()


def ejecutar(con, sql, *parametros):
    """Ejecuta un INSERT, UPDATE o DELETE dentro de una transacción.

    Salidas: el cursor, para leer lastrowid (id creado) o rowcount (filas afectadas).
    """
    with con:
        return con.execute(sql, parametros)


def conectar(ruta=config.RUTA_BASE_DATOS):
    """Abre la base de datos con filas accesibles por nombre y claves foráneas activas.

    Entradas: ruta del archivo .sqlite (se crea la carpeta si no existe) o ":memory:".
    Salidas: la conexión.
    """
    if str(ruta) != ":memory:":
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def respaldar_si_es_antigua(ruta=config.RUTA_BASE_DATOS):
    """Si la base es de una versión anterior del sistema, la renombra como respaldo.

    Entradas: ruta de la base.
    Salidas: la ruta del respaldo, o None si no hizo falta.
    Errores: sqlite3.DatabaseError si la base es de una versión más nueva.
    """
    ruta = Path(ruta)
    if not ruta.exists():
        return None
    con = sqlite3.connect(ruta)
    try:
        version = con.execute("PRAGMA user_version").fetchone()[0]
        tablas = con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]
    finally:
        con.close()
    if tablas == 0 or version == config.VERSION_ESQUEMA:
        return None
    if version > config.VERSION_ESQUEMA:
        raise sqlite3.DatabaseError("La base de datos es de una versión más nueva del sistema.")
    respaldo = ruta.with_name(f"{ruta.stem}_respaldo_v{version}_{datetime.now():%Y%m%d_%H%M%S}{ruta.suffix}")
    ruta.rename(respaldo)
    return respaldo


def _sembrar_categorias(con, categorias, i=0):
    """Inserta recursivamente las categorías de datos_iniciales, cada padre antes que sus hijos."""
    if i >= len(categorias):
        return
    nombre, padre, margenes, seccion = categorias[i]
    padre_id = uno(con, "SELECT id FROM categorias WHERE nombre = ?", padre)["id"] if padre else None
    con.execute("INSERT OR IGNORE INTO categorias (nombre, padre_id, margen_minimo_pb, margen_recomendado_pb, "
                "margen_premium_pb, seccion_web) VALUES (?, ?, ?, ?, ?, ?)",
                (nombre, padre_id, *(margenes or (None,) * 3), seccion))
    _sembrar_categorias(con, categorias, i + 1)


def _costo_estimado(precio, margen_recomendado_pb):
    """Costo de un producto inicial cuyo costo no publica la web.

    Decisión: se estima de modo que el precio de la web deje exactamente el margen recomendado
    de su categoría sobre el precio de venta. Se redondea hacia abajo al céntimo.
    """
    return precio * (10_000 - margen_recomendado_pb) // 10_000


def _sembrar_productos(con, productos, i=0):
    """Inserta recursivamente los productos iniciales con su marca y su compra de origen."""
    if i >= len(productos):
        return
    p = productos[i]
    cat = uno(con, "SELECT id, margen_recomendado_pb FROM v_categorias WHERE nombre = ?", p["categoria"])
    marca = uno(con, "SELECT id FROM marcas WHERE nombre = ?", p["marca"]) if p["marca"] else None
    costo = p["costo"] or _costo_estimado(p["precio"], cat["margen_recomendado_pb"])
    pid = con.execute("INSERT INTO productos (nombre, categoria_id, marca_id, descripcion, costo_centimos, "
                      "precio_centimos, precio_antes_centimos, stock, gamer) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (p["nombre"], cat["id"], marca["id"] if marca else None, p["descripcion"], costo,
                       p["precio"], p["antes"], p["stock"], int(p["gamer"]))).lastrowid
    con.execute("INSERT INTO compras (proveedor, producto_id, cantidad, costo_unitario_centimos, total_centimos) "
                "VALUES (?, ?, ?, ?, ?)", (datos_iniciales.PROVEEDOR_INICIAL, pid, p["stock"], costo, p["stock"] * costo))
    _sembrar_productos(con, productos, i + 1)


def inicializar(con):
    """Crea tablas, vistas e índices (si faltan) y carga los datos iniciales una sola vez.

    Datos iniciales (modelo/base_datos/datos_iniciales.py, tomados de nexusdigitalsrl.com):
    marcas, árbol de categorías, catálogo con su compra de origen y las cuentas del
    administrador y de los dos trabajadores.
    """
    from modelo.autenticacion import sembrar_usuarios_iniciales
    con.executescript(config.RUTA_ESQUEMA.read_text(encoding="utf-8"))
    con.execute(f"PRAGMA user_version = {int(config.VERSION_ESQUEMA)}")
    with con:
        con.executemany("INSERT OR IGNORE INTO marcas (nombre, aliada) VALUES (?, ?)", datos_iniciales.MARCAS)
        _sembrar_categorias(con, datos_iniciales.CATEGORIAS)
        if not uno(con, "SELECT 1 FROM productos LIMIT 1"):
            _sembrar_productos(con, datos_iniciales.PRODUCTOS)
    sembrar_usuarios_iniciales(con)
