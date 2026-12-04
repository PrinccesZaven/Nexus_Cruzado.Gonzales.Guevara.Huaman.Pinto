"""Catálogo: categorías en árbol, marcas, productos, compras al proveedor y precios recomendados.

Propósito: mantener el inventario con los mismos productos, marcas y secciones de la tienda web
de Nexus Digital, y sugerir precios de venta que siempre dejen ganancia.

Colecciones (como en la web): "gamers" (productos de la colección Gamers) y "ofertas"
(productos con precio anterior tachado).

Recursión en este módulo:
- La vista SQL v_categorias recorre el árbol de categorías con WITH RECURSIVE y hereda los
  márgenes del padre cuando una subcategoría no tiene los suyos.
- arbol_categorias arma el árbol en Python con construir_arbol (recursiva).
- ids_de_rama obtiene una categoría y todas sus descendientes con otra consulta recursiva.
- buscar_por_nombre usa búsqueda binaria recursiva sobre la lista ordenada por mezcla.
"""
from modelo import config, dinero, validaciones
from modelo.base_datos.conexion import consultar, ejecutar, uno
from modelo.errores import ErrorNegocio
from modelo.recursion import aplanar, buscar_binaria, construir_arbol, ordenar_mezcla, total_por_rama

_PRODUCTOS = ("SELECT p.id, p.nombre, p.descripcion, p.proveedor, p.costo_centimos, p.precio_centimos, p.precio_antes_centimos, "
              "p.stock, p.gamer, p.categoria_id, p.marca_id, m.nombre AS marca, c.nombre AS categoria, "
              "c.ruta AS ruta_categoria, c.margen_minimo_pb, c.seccion_web "
              "FROM productos p JOIN v_categorias c ON c.id = p.categoria_id LEFT JOIN marcas m ON m.id = p.marca_id")
_CATEGORIAS = ("SELECT id, nombre, padre_id, nivel, ruta, margen_minimo_pb, margen_recomendado_pb, margen_premium_pb, "
               "seccion_web FROM v_categorias")
_MARCAS = ("SELECT m.id, m.nombre, m.aliada, COUNT(p.id) AS productos FROM marcas m "
           "LEFT JOIN productos p ON p.marca_id = m.id GROUP BY m.id")
COLECCIONES = {"gamers": ("Gamers", "p.gamer = 1"), "ofertas": ("Ofertas", "p.precio_antes_centimos IS NOT NULL")}
_RAMA = ("WITH RECURSIVE rama (id, nivel) AS (SELECT id, 0 FROM categorias WHERE id = ? "
         "UNION ALL SELECT c.id, r.nivel + 1 FROM categorias c JOIN rama r ON c.padre_id = r.id WHERE r.nivel < 5) ")
_COMPRA = ("INSERT INTO compras (proveedor, producto_id, cantidad, costo_unitario_centimos, total_centimos, usuario_id) "
           "VALUES (?, ?, ?, ?, ?, ?)")
NIVELES_PRECIO = (("minimo", "Mínimo"), ("recomendado", "Recomendado"), ("premium", "Premium"))


def _por_nombre(filas):
    """Ordena filas por nombre sin distinguir mayúsculas (ordenamiento por mezcla recursivo)."""
    return ordenar_mezcla(filas, clave=lambda f: f["nombre"].casefold())


def arbol_categorias(con):
    """Árbol completo de categorías con márgenes efectivos y cantidad de productos por rama.

    Salidas: lista de nodos raíz; cada nodo tiene "hijos", "nivel", "productos" (propios) y
    "productos_rama" (propios más los de todas sus subcategorías, sumados recursivamente).
    """
    conteo = {f["categoria_id"]: f["n"] for f in consultar(
        con, "SELECT categoria_id, COUNT(*) AS n FROM productos GROUP BY categoria_id")}
    filas = [{**dict(f), "productos": conteo.get(f["id"], 0)} for f in consultar(con, _CATEGORIAS)]
    arbol = construir_arbol(filas)
    return _contar_rama(arbol)


def _contar_rama(nodos):
    """Agrega recursivamente a cada nodo el total de productos de su rama."""
    return [{**n, "hijos": _contar_rama(n["hijos"]), "productos_rama": total_por_rama(n, lambda x: x["productos"])}
            for n in nodos]


def listar_categorias(con):
    """Categorías en el orden del árbol (padre antes que sus hijos), cada una con su nivel.

    Salidas: lista plana, útil para listas desplegables con sangría.
    """
    return aplanar(arbol_categorias(con))


def obtener_categoria(con, categoria_id):
    """Una categoría con sus márgenes efectivos (heredados si no tiene propios), o None."""
    return uno(con, _CATEGORIAS + " WHERE id = ?", categoria_id)


def ids_de_rama(con, categoria_id):
    """Ids de una categoría y de todas sus descendientes (consulta recursiva).

    Salidas: lista de ids; vacía si la categoría no existe.
    """
    return [f["id"] for f in consultar(con, _RAMA + "SELECT id FROM rama", categoria_id)]


def listar_marcas(con, solo_aliadas=False):
    """Marcas ordenadas por nombre, con la cantidad de productos de cada una.

    Entradas: solo_aliadas=True deja solo las de «Marcas con las que trabajamos» de la web.
    """
    filas = consultar(con, _MARCAS + (" HAVING m.aliada = 1" if solo_aliadas else ""))
    return _por_nombre(filas)


def obtener_marca(con, marca_id):
    """Una marca por su id, o None."""
    return uno(con, "SELECT id, nombre, aliada FROM marcas WHERE id = ?", marca_id)


def listar_productos(con, categoria_id=None, texto="", marca_id=None, coleccion=None):
    """Productos ordenados por nombre, con filtros opcionales.

    Entradas: id de categoría (incluye sus subcategorías), texto a buscar en el nombre, la marca
    o la descripción, id de marca y colección ("gamers" u "ofertas", ver COLECCIONES).
    Salidas: lista de filas de productos.
    """
    sql, parametros = _PRODUCTOS, []
    filtros = []
    if categoria_id is not None:
        sql = _RAMA + sql
        filtros.append("p.categoria_id IN (SELECT id FROM rama)")
        parametros.append(categoria_id)
    if texto:
        patron = "%" + texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        filtros.append("(p.nombre LIKE ? ESCAPE '\\' OR m.nombre LIKE ? ESCAPE '\\' OR p.descripcion LIKE ? ESCAPE '\\')")
        parametros += [patron] * 3
    if marca_id is not None:
        filtros.append("p.marca_id = ?")
        parametros.append(marca_id)
    if coleccion in COLECCIONES:
        filtros.append(COLECCIONES[coleccion][1])
    if filtros:
        sql += " WHERE " + " AND ".join(filtros)
    return _por_nombre(consultar(con, sql, *parametros))


def obtener_producto(con, producto_id):
    """Un producto por su id, o None."""
    return uno(con, _PRODUCTOS + " WHERE p.id = ?", producto_id)


def buscar_por_nombre(con, nombre):
    """Busca un producto por su nombre exacto (sin distinguir mayúsculas) con búsqueda binaria recursiva.

    Salidas: la fila del producto, o None.
    """
    productos = listar_productos(con)
    posicion = buscar_binaria(productos, nombre.casefold(), clave=lambda p: p["nombre"].casefold())
    return productos[posicion] if posicion >= 0 else None


def existe_producto(con, nombre):
    """Indica si ya hay un producto con ese nombre (sin distinguir mayúsculas)."""
    return uno(con, "SELECT 1 FROM productos WHERE nombre = ? COLLATE NOCASE", nombre) is not None


def recomendar_precios(costo, categoria):
    """Calcula tres precios sugeridos (mínimo, recomendado y premium) según los márgenes de la categoría.

    Entradas: costo en céntimos y fila de la categoría con sus márgenes efectivos.
    Salidas: {"minimo": {...}, "recomendado": {...}, "premium": {...}} con precio, ganancia y margen.
    """
    sugerencias = {}
    for nivel, _ in NIVELES_PRECIO:
        pb = categoria[f"margen_{nivel}_pb"]
        precio = dinero.redondear_precio_comercial(dinero.precio_para_margen(costo, pb))
        sugerencias[nivel] = {"margen_objetivo_pb": pb, "precio": precio, "ganancia": precio - costo,
                              "margen": dinero.margen_real(costo, precio)}
    return sugerencias


def evaluar_precio(costo, precio, margen_minimo_pb):
    """Clasifica un precio: "perdida" (no cubre el costo), "bajo_minimo" o "ok"."""
    if precio <= costo:
        return "perdida"
    return "bajo_minimo" if precio < dinero.precio_para_margen(costo, margen_minimo_pb) else "ok"


def es_categoria_final(con, categoria_id):
    """Indica si la categoría existe y no tiene subcategorías (es la más específica de su rama)."""
    return (obtener_categoria(con, categoria_id) is not None
            and uno(con, "SELECT 1 FROM categorias WHERE padre_id = ? LIMIT 1", categoria_id) is None)


def admite_gamers(categoria):
    """Indica si una categoría puede tener productos de la colección Gamers (como en la tienda web)."""
    return categoria is not None and categoria["nombre"] in config.CATEGORIAS_GAMERS


def comprobar_precio_razonable(costo, precio):
    """Reglas del precio frente al costo: debe dejar ganancia y no pasar de 10 veces el costo.

    Errores: ErrorNegocio con el motivo.
    """
    if precio <= costo:
        raise ErrorNegocio("El precio de venta debe ser mayor que el costo.")
    if precio > costo * config.MAX_VECES_COSTO:
        raise ErrorNegocio(f"El precio no puede ser más de {config.MAX_VECES_COSTO} veces el costo "
                           f"(máximo S/ {costo * config.MAX_VECES_COSTO / 100:,.2f}). Revise si escribió un cero de más.")


def comprobar_reglas_de_producto(con, nombre, categoria_id, marca_id, gamer, excluir_id=None):
    """Reglas que dependen de otros datos guardados, comunes a registrar y editar un producto.

    - El nombre no se repite (sin distinguir mayúsculas), salvo con el mismo producto al editar.
    - La categoría existe y es final: «Impresoras de tinta», no «Impresoras, escáneres y …».
    - La marca existe y, si hay marca, el nombre la incluye.
    - Solo Monitores y «Mouse, teclados y audio» pueden ir a la colección Gamers.
    Salidas: (categoría, marca) como filas (la marca puede ser None).
    Errores: ErrorNegocio o ErrorValidacion con el motivo.
    """
    otro = uno(con, "SELECT id FROM productos WHERE nombre = ? COLLATE NOCASE", nombre)
    if otro is not None and otro["id"] != excluir_id:
        raise ErrorNegocio(f"Ya existe un producto llamado «{nombre}».")
    categoria = obtener_categoria(con, categoria_id)
    if categoria is None:
        raise ErrorNegocio("La categoría no existe.")
    if not es_categoria_final(con, categoria_id):
        raise ErrorNegocio(f"«{categoria['nombre']}» agrupa otras categorías: elija la más específica.")
    marca = obtener_marca(con, marca_id) if marca_id is not None else None
    if marca_id is not None and marca is None:
        raise ErrorNegocio("La marca no existe.")
    if marca is not None:
        validaciones.validar_nombre_producto(nombre, marca["nombre"])
    if gamer and not admite_gamers(categoria):
        raise ErrorNegocio("Solo Monitores y «Mouse, teclados y audio» pueden ir a la colección Gamers, "
                           "como en la tienda web.")
    return categoria, marca


def registrar_producto(con, nombre, categoria_id, costo, precio, stock, proveedor, usuario_id,
                       marca_id=None, descripcion=None, gamer=False):
    """Registra un producto nuevo y, si llegan unidades, su compra al proveedor.

    Entradas: datos ya validados (montos en céntimos); marca, descripción y colección Gamers
    son opcionales, como en la tienda web. El proveedor queda como proveedor habitual.
    Salidas: id del producto.
    Errores: ErrorNegocio o ErrorValidacion si se rompe una regla de comprobar_reglas_de_producto
    o de comprobar_precio_razonable.
    """
    comprobar_reglas_de_producto(con, nombre, categoria_id, marca_id, gamer)
    comprobar_precio_razonable(costo, precio)
    with con:
        pid = con.execute("INSERT INTO productos (nombre, categoria_id, marca_id, descripcion, proveedor, costo_centimos, "
                          "precio_centimos, stock, gamer) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          (nombre, categoria_id, marca_id, descripcion, proveedor, costo, precio, stock,
                           int(gamer))).lastrowid
        if stock > 0:
            con.execute(_COMPRA, (proveedor, pid, stock, costo, stock * costo, usuario_id))
    return pid


def editar_producto(con, producto_id, nombre, categoria_id, marca_id, proveedor, descripcion, gamer):
    """Cambia los datos de un producto ya registrado: nombre, categoría, marca, proveedor habitual,
    descripción y colección Gamers.

    No cambia precio, costo ni stock: el precio tiene su propia pantalla y el costo y el stock
    salen de las compras y ventas. Las ventas y compras pasadas siguen enlazadas al mismo producto,
    así que el historial mostrará el nombre nuevo.
    Entradas: datos ya validados campo por campo.
    Salidas: lista con los nombres de los campos que cambiaron (vacía si no cambió nada).
    Errores: ErrorNegocio si el producto no existe o se rompe una regla de comprobar_reglas_de_producto.
    """
    actual = obtener_producto(con, producto_id)
    if actual is None:
        raise ErrorNegocio("El producto no existe.")
    comprobar_reglas_de_producto(con, nombre, categoria_id, marca_id, gamer, excluir_id=producto_id)
    nuevos = {"nombre": nombre, "categoria_id": categoria_id, "marca_id": marca_id, "proveedor": proveedor,
              "descripcion": descripcion, "gamer": int(bool(gamer))}
    cambios = [campo for campo, valor in nuevos.items() if actual[campo] != valor]
    if cambios:
        ejecutar(con, "UPDATE productos SET nombre = ?, categoria_id = ?, marca_id = ?, proveedor = ?, descripcion = ?, "
                      "gamer = ?, actualizado_en = datetime('now', 'localtime') WHERE id = ?",
                 *nuevos.values(), producto_id)
    return cambios


def unidades_vendidas(con, producto_id):
    """Cantidad total de unidades vendidas de un producto (0 si nunca se vendió)."""
    return uno(con, "SELECT COALESCE(SUM(cantidad), 0) AS n FROM detalle_venta WHERE producto_id = ?",
               producto_id)["n"]


def eliminar_producto(con, producto_id):
    """Elimina un producto que se registró por error.

    Regla: solo si nunca se vendió, porque las boletas pasadas deben seguir mostrando qué se vendió.
    Se eliminan también sus compras al proveedor (el registro de entrada de ese producto).
    Salidas: la fila del producto eliminado.
    Errores: ErrorNegocio si no existe o ya tiene ventas.
    """
    p = obtener_producto(con, producto_id)
    if p is None:
        raise ErrorNegocio("El producto no existe.")
    vendidas = unidades_vendidas(con, producto_id)
    if vendidas:
        raise ErrorNegocio(f"No se puede eliminar «{p['nombre']}»: ya se vendieron {vendidas} unidades. "
                           "Puede editar sus datos o dejarlo sin stock.")
    with con:
        con.execute("DELETE FROM compras WHERE producto_id = ?", (producto_id,))
        con.execute("DELETE FROM productos WHERE id = ?", (producto_id,))
    return p


def calcular_costo_promedio(stock, costo, cantidad, costo_nuevo):
    """Costo promedio ponderado después de una compra, redondeado al céntimo más cercano."""
    unidades = stock + cantidad
    return (2 * (stock * costo + cantidad * costo_nuevo) + unidades) // (2 * unidades)


def reponer_stock(con, producto_id, cantidad, costo_unitario, proveedor, usuario_id):
    """Registra una compra al proveedor: suma stock y recalcula el costo promedio.

    Salidas: {"costo_anterior": int, "costo_nuevo": int}.
    Errores: ErrorNegocio si el producto no existe o se supera el stock máximo.
    """
    p = obtener_producto(con, producto_id)
    if p is None:
        raise ErrorNegocio("El producto no existe.")
    if p["stock"] + cantidad > config.MAX_STOCK_POR_PRODUCTO:
        raise ErrorNegocio(f"El stock no puede superar {config.MAX_STOCK_POR_PRODUCTO} unidades.")
    nuevo = calcular_costo_promedio(p["stock"], p["costo_centimos"], cantidad, costo_unitario)
    with con:
        con.execute("UPDATE productos SET stock = stock + ?, costo_centimos = ?, "
                    "actualizado_en = datetime('now', 'localtime') WHERE id = ?", (cantidad, nuevo, producto_id))
        con.execute(_COMPRA, (proveedor, producto_id, cantidad, costo_unitario, cantidad * costo_unitario, usuario_id))
    return {"costo_anterior": p["costo_centimos"], "costo_nuevo": nuevo}


def actualizar_precio(con, producto_id, precio, oferta=False):
    """Cambia el precio de venta de un producto (debe superar el costo).

    Entradas: oferta=True muestra el precio anterior tachado, como las «Ofertas Limitadas» de
    la web; solo vale si el precio nuevo es menor. Si ya había una oferta, se conserva el precio
    tachado más alto. Con oferta=False se quita el precio tachado.
    Reglas: el precio supera el costo y no pasa de 10 veces el costo; una oferta baja el precio,
    pero no más del 70 % del precio anterior.
    Errores: ErrorNegocio si el producto no existe o se rompe una de esas reglas.
    """
    p = obtener_producto(con, producto_id)
    if p is None:
        raise ErrorNegocio("El producto no existe.")
    comprobar_precio_razonable(p["costo_centimos"], precio)
    if oferta and precio >= p["precio_centimos"]:
        raise ErrorNegocio("Para mostrarlo como oferta, el precio nuevo debe ser menor que el actual.")
    antes = max(p["precio_centimos"], p["precio_antes_centimos"] or 0) if oferta else None
    if antes and precio * 100 < antes * (100 - config.MAX_DESCUENTO_OFERTA):
        raise ErrorNegocio(f"Una oferta no puede bajar el precio más del {config.MAX_DESCUENTO_OFERTA} %: "
                           f"con precio anterior S/ {antes / 100:,.2f}, el mínimo es "
                           f"S/ {-(-antes * (100 - config.MAX_DESCUENTO_OFERTA) // 100) / 100:,.2f}.")
    ejecutar(con, "UPDATE productos SET precio_centimos = ?, precio_antes_centimos = ?, "
                  "actualizado_en = datetime('now', 'localtime') WHERE id = ?", precio, antes, producto_id)
