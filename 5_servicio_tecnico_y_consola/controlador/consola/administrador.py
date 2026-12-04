"""Flujos de consola del administrador.

Propósito: catálogo, compras al proveedor, ventas, servicio técnico, historial, trabajadores
y clientes. Cada flujo pide datos a la vista, llama al modelo y registra el resultado.
"""
from controlador.consola.comun import CANCELAR, identificar_cliente, menu, paginas, registrar
from modelo import autenticacion as auth, catalogo, clientes, config, dinero, empresa, historial as hist, reportes
from modelo import servicio_tecnico as st
from modelo import validaciones as v, ventas
from modelo.errores import ErrorNegocio, ErrorValidacion, OperacionCancelada
from modelo.registro import registrar_evento
from vista import formato
from vista.consola import entradas as entrada, pantallas as pantalla


def menu_catalogo(con, sesion):
    """Submenú del catálogo y las compras al proveedor."""
    menu(con, sesion, "CATÁLOGO Y COMPRAS AL PROVEEDOR", [
        ("Registrar un producto nuevo (con precio recomendado)", flujo_nuevo_producto),
        ("Comprar artículos: reponer stock de un producto existente", flujo_reponer_stock),
        ("Cambiar precio o poner en oferta", flujo_cambiar_precio),
        ("Ver catálogo con costos y márgenes", lambda c, s: paginas(catalogo.listar_productos(c), _catalogo_con_costos)),
        ("Ver árbol de categorías", lambda c, s: (pantalla.titulo("CATEGORÍAS (productos por rama)"),
                                                  pantalla.mostrar_arbol_categorias(catalogo.arbol_categorias(c)))),
        ("Editar un producto (nombre, categoría, marca, proveedor...)", flujo_editar_producto),
        ("Eliminar un producto registrado por error", flujo_eliminar_producto),
        ("Ver reglas de validación de cada campo", flujo_ver_reglas),
    ], "catalogo")


def _catalogo_con_costos(lote, inicio):
    """Muestra una página del catálogo con costos y márgenes."""
    pantalla.mostrar_catalogo(lote, True, inicio)


def _elegir_producto(con, mensaje="N° del producto (0 = cancelar): "):
    """Catálogo de 15 en 15 para elegir un producto. Errores: OperacionCancelada si escribe 0."""
    if not (productos := catalogo.listar_productos(con)):
        raise ErrorNegocio("No hay productos. Registre uno nuevo primero.")
    pantalla.nota(CANCELAR)
    p = paginas(productos, _catalogo_con_costos, mensaje)
    if p is None:
        raise OperacionCancelada()
    return p


def _costo(texto):
    """Pide un costo de compra dentro del rango permitido para productos."""
    return entrada.pedir_monto(f"{texto} ({entrada.rango_soles(config.MONTO_PRODUCTO)}, IGV incluido): ", "El costo")


def _cantidad(mensaje, minimo=config.UNIDADES_POR_OPERACION[0], maximo=config.UNIDADES_POR_OPERACION[1]):
    """Pide una cantidad de unidades."""
    return entrada.pedir(mensaje, lambda t: v.validar_cantidad(t, maximo, minimo))


def _elegir_categoria(con, intentos=config.MAX_INTENTOS_POR_DATO):
    """Pide una categoría final (sin subcategorías); si elige una que agrupa otras, vuelve a preguntar (recursivo).

    Errores: OperacionCancelada si escribe 0 o se agotan los intentos.
    """
    elegida = paginas(catalogo.listar_categorias(con), pantalla.mostrar_categorias_numeradas, "Categoría (0 = cancelar): ")
    if elegida is None:
        raise OperacionCancelada()
    if not elegida["tiene_hijos"]:
        return catalogo.obtener_categoria(con, elegida["id"])
    pantalla.error(f"«{elegida['nombre']}» agrupa otras categorías: elija la más específica.")
    if intentos <= 1:
        raise OperacionCancelada("No se eligió una categoría válida.")
    return _elegir_categoria(con, intentos - 1)


def _elegir_marca(con):
    """Pide la marca de la lista de la tienda web. Salidas: la fila o None (0 = sin marca)."""
    titulo_marcas = f"Marcas de {empresa.EMPRESA['dominio']}:"
    return paginas(catalogo.listar_marcas(con),
                   lambda lote, inicio: pantalla.lista_numerada(titulo_marcas, [m["nombre"] for m in lote], inicio=inicio),
                   "Marca (0 = sin marca): ")


def _pedir_nombre(marca):
    """Pide el nombre con sus propias reglas; si hay marca, debe incluirla."""
    texto = "Nombre del producto" + (f" (debe incluir «{marca['nombre']}»)" if marca else "")
    return entrada.pedir(entrada.etiqueta(texto, config.PRODUCTO_LONGITUD),
                         lambda t: v.validar_nombre_producto(t, marca["nombre"] if marca else None))


def _pedir_descripcion(nombre):
    """Pide la descripción opcional con sus propias reglas (no puede repetir el nombre)."""
    return entrada.pedir_opcional(entrada.etiqueta("Descripción (opcional, Enter para omitir)", config.DESCRIPCION_LONGITUD),
                                  lambda t: v.validar_descripcion(t, nombre))


def _pedir_proveedor(texto="Proveedor o fabricante"):
    """Pide el proveedor con sus propias reglas."""
    return entrada.pedir(entrada.etiqueta(texto, config.PROVEEDOR_LONGITUD), v.validar_proveedor)


def _pedir_gamer(categoria):
    """Pregunta por la colección Gamers solo si la categoría la admite (Monitores y Mouse, teclados y audio)."""
    return catalogo.admite_gamers(categoria) and entrada.confirmar("¿Mostrarlo en la colección Gamers?")


def flujo_nuevo_producto(con, sesion):
    """Registra un producto nuevo eligiendo su precio entre tres sugerencias.

    Orden: categoría y marca primero, porque las reglas del nombre dependen de la marca.
    """
    pantalla.titulo("REGISTRAR PRODUCTO NUEVO")
    pantalla.nota(CANCELAR)
    categoria = _elegir_categoria(con)
    marca = _elegir_marca(con)
    nombre = _pedir_nombre(marca)
    if catalogo.existe_producto(con, nombre):
        raise ErrorNegocio(f"«{nombre}» ya existe. Use la opción «Comprar artículos».")
    descripcion = _pedir_descripcion(nombre)
    gamer = _pedir_gamer(categoria)
    proveedor = _pedir_proveedor()
    costo = _costo("Costo de adquisición por unidad")
    cantidad = _cantidad("Unidades compradas (0 si aún no llegan): ", minimo=0)
    precio = _elegir_precio(costo, categoria)
    pantalla.separador("-")
    pantalla.nota(f"Producto:  {nombre} ({categoria['ruta']})\nMarca:     {marca['nombre'] if marca else 'Sin marca'}"
                  f"{'   Colección Gamers' if gamer else ''}\nCosto:     {dinero.formatear(costo)}   "
                  f"Precio: {dinero.formatear(precio)}\nStock:     {cantidad} unidades   Proveedor: {proveedor}")
    if not entrada.confirmar("¿Guardar el producto?"):
        raise OperacionCancelada()
    pid = catalogo.registrar_producto(con, nombre, categoria["id"], costo, precio, cantidad, proveedor, sesion.usuario_id,
                                      marca["id"] if marca else None, descripcion, gamer)
    registrar(con, sesion, "PRODUCTO_NUEVO", f"id={pid} {nombre} costo={costo} precio={precio} stock={cantidad} "
                                             f"prov={proveedor}", f"Producto «{nombre}» registrado.")


def _texto_de(d):
    """Valores de un producto en edición convertidos a texto para la pantalla."""
    return {"nombre": d["nombre"], "categoria": d["categoria"]["ruta"],
            "marca": d["marca"]["nombre"] if d["marca"] else "Sin marca", "proveedor": d["proveedor"],
            "descripcion": d["descripcion"] or "(sin descripción)", "gamer": "Sí" if d["gamer"] else "No"}


def _cambiar_campo(con, d, campo):
    """Pide el valor nuevo de UN campo con el validador propio de ese campo y lo guarda en d.

    Si al cambiar la marca el nombre ya no la incluye, pide también un nombre nuevo; si al
    cambiar la categoría ya no admite Gamers, quita el producto de esa colección.
    """
    if campo == "nombre":
        d["nombre"] = _pedir_nombre(d["marca"])
    elif campo == "categoria":
        d["categoria"] = _elegir_categoria(con)
        if d["gamer"] and not catalogo.admite_gamers(d["categoria"]):
            d["gamer"] = False
            pantalla.aviso("Esa categoría no admite la colección Gamers: se quitó de Gamers.")
    elif campo == "marca":
        d["marca"] = _elegir_marca(con)
        try:
            v.validar_nombre_producto(d["nombre"], d["marca"]["nombre"] if d["marca"] else None)
        except ErrorValidacion as e:
            pantalla.aviso(str(e))
            d["nombre"] = _pedir_nombre(d["marca"])
    elif campo == "proveedor":
        d["proveedor"] = _pedir_proveedor("Proveedor habitual")
    elif campo == "descripcion":
        d["descripcion"] = _pedir_descripcion(d["nombre"])
    elif not catalogo.admite_gamers(d["categoria"]):
        pantalla.error("Solo Monitores y «Mouse, teclados y audio» pueden ir a la colección Gamers.")
    else:
        d["gamer"] = entrada.confirmar("¿Mostrarlo en la colección Gamers?")


def flujo_editar_producto(con, sesion):
    """Edita los datos de un producto campo por campo y guarda todo junto al final.

    Decisión: un ciclo (como los menús) porque el usuario puede cambiar varios campos y volver
    a cambiar el mismo; nada se guarda hasta elegir S.
    """
    p = _elegir_producto(con, "N° del producto a editar (0 = cancelar): ")
    original = {"nombre": p["nombre"], "categoria": catalogo.obtener_categoria(con, p["categoria_id"]),
                "marca": catalogo.obtener_marca(con, p["marca_id"]) if p["marca_id"] else None,
                "proveedor": p["proveedor"], "descripcion": p["descripcion"], "gamer": bool(p["gamer"])}
    d = dict(original)
    claves = [clave for clave, _ in pantalla.CAMPOS_EDITABLES]
    while True:
        cambiados = {k for k in claves if _texto_de(d)[k] != _texto_de(original)[k]}
        pantalla.mostrar_ficha_editable(_texto_de(d), cambiados)
        op = entrada.pedir_opcion("¿Qué desea cambiar? (1-6, S o 0): ", tuple(map(str, range(1, 7))) + ("S", "0"))
        if op == "0":
            raise OperacionCancelada("No se guardó ningún cambio.")
        if op == "S":
            break
        try:
            _cambiar_campo(con, d, claves[int(op) - 1])
        except OperacionCancelada:
            pantalla.aviso("Se dejó el valor anterior.")
    cambios = catalogo.editar_producto(con, p["id"], d["nombre"], d["categoria"]["id"],
                                       d["marca"]["id"] if d["marca"] else None, d["proveedor"], d["descripcion"],
                                       d["gamer"])
    if not cambios:
        return pantalla.aviso("No cambió ningún dato.")
    registrar(con, sesion, "PRODUCTO_EDITADO", f"id={p['id']} campos={','.join(cambios)}",
              f"Producto «{d['nombre']}» actualizado: {formato.lista_de_campos(cambios)}.")


def flujo_eliminar_producto(con, sesion):
    """Elimina un producto registrado por error (solo si nunca se vendió), con confirmación."""
    p = _elegir_producto(con, "N° del producto a eliminar (0 = cancelar): ")
    vendidas = catalogo.unidades_vendidas(con, p["id"])
    if vendidas:
        raise ErrorNegocio(f"No se puede eliminar «{p['nombre']}»: ya se vendieron {vendidas} unidades. "
                           "Puede editarlo o dejarlo sin stock.")
    pantalla.aviso(f"Se eliminará «{p['nombre']}» y sus compras al proveedor. No se puede deshacer.")
    if not entrada.confirmar("¿Eliminar este producto?"):
        raise OperacionCancelada()
    catalogo.eliminar_producto(con, p["id"])
    registrar(con, sesion, "PRODUCTO_ELIMINADO", f"id={p['id']} {p['nombre']}",
              f"Producto «{p['nombre']}» eliminado del catálogo.")


def flujo_ver_reglas(con, sesion):
    """Muestra las reglas de validación de un grupo de campos (producto, cliente, taller, pago...)."""
    grupos = v.grupos_de_reglas()
    pantalla.lista_numerada("Grupos de campos:", grupos, columnas=3)
    n = entrada.elegir_numero(len(grupos), "Grupo: ")
    pantalla.mostrar_reglas(grupos[n - 1], v.reglas_de(grupos[n - 1]))


def _pedir_precio_manual(costo, minimo, intentos=config.MAX_INTENTOS_POR_DATO):
    """Pide un precio escrito a mano y lo revisa; reintenta recursivamente si deja pérdida."""
    precio = entrada.pedir_monto(f"Precio de venta por unidad ({entrada.rango_soles(config.MONTO_PRODUCTO)}): ", "El precio")
    estado = catalogo.evaluar_precio(costo, precio, minimo)
    if estado == "ok":
        return precio
    if estado == "bajo_minimo":
        pantalla.aviso(f"El margen sería {formato.margen(costo, precio)}, menor que el mínimo de la categoría ({minimo / 100:.0f} %).")
        if entrada.confirmar("¿Usar este precio de todos modos?"):
            return precio
    else:
        pantalla.error("Ese precio no cubre el costo: vendería con pérdida.")
    if intentos <= 1:
        raise OperacionCancelada("No se eligió un precio válido.")
    return _pedir_precio_manual(costo, minimo, intentos - 1)


def _elegir_precio(costo, categoria):
    """Muestra los precios sugeridos y devuelve el elegido (o uno escrito a mano)."""
    sugerencias = catalogo.recomendar_precios(costo, categoria)
    pantalla.mostrar_recomendacion(costo, categoria, sugerencias)
    op = entrada.pedir_opcion("Elija una opción (1-4): ", ("1", "2", "3", "4"))
    if op != "4":
        return sugerencias[("minimo", "recomendado", "premium")[int(op) - 1]]["precio"]
    return _pedir_precio_manual(costo, categoria["margen_minimo_pb"])


def flujo_reponer_stock(con, sesion):
    """Registra una compra al proveedor de un producto existente y revisa si su precio sigue siendo rentable."""
    p = _elegir_producto(con)
    cantidad = _cantidad("Unidades que ingresan: ")
    costo = _costo("Costo por unidad en esta compra")
    proveedor = entrada.pedir(entrada.etiqueta("Proveedor o fabricante", config.PROVEEDOR_LONGITUD), v.validar_proveedor)
    if not entrada.confirmar(f"¿Registrar {cantidad} unidades de {p['nombre']} a {dinero.formatear(costo)} c/u?"):
        raise OperacionCancelada()
    r = catalogo.reponer_stock(con, p["id"], cantidad, costo, proveedor, sesion.usuario_id)
    registrar(con, sesion, "COMPRA_PROVEEDOR", f"producto={p['id']} {p['nombre']} cant={cantidad} costo={costo} "
                                               f"prov={proveedor}", f"Stock actualizado. Costo promedio: "
              f"{dinero.formatear(r['costo_anterior'])} -> {dinero.formatear(r['costo_nuevo'])}")
    categoria = catalogo.obtener_categoria(con, p["categoria_id"])
    estado = catalogo.evaluar_precio(r["costo_nuevo"], p["precio_centimos"], categoria["margen_minimo_pb"])
    if estado == "perdida":
        pantalla.aviso(f"Con el nuevo costo, el precio actual ({dinero.formatear(p['precio_centimos'])}) genera "
                       "pérdida. Debe actualizarlo.")
    elif estado == "bajo_minimo":
        pantalla.aviso("Con el nuevo costo, el precio actual queda por debajo del margen mínimo.")
    if estado == "perdida" or (estado == "bajo_minimo" and entrada.confirmar("¿Desea actualizar el precio de venta?")):
        precio = _elegir_precio(r["costo_nuevo"], categoria)
        catalogo.actualizar_precio(con, p["id"], precio)
        registrar(con, sesion, "PRECIO_ACTUALIZADO", f"producto={p['id']} precio={precio}",
                  f"Nuevo precio de {p['nombre']}: {dinero.formatear(precio)}")


def flujo_cambiar_precio(con, sesion):
    """Cambia el precio de un producto; si baja, puede mostrarse como oferta con el precio anterior tachado."""
    p = _elegir_producto(con)
    precio = _elegir_precio(p["costo_centimos"], catalogo.obtener_categoria(con, p["categoria_id"]))
    oferta = precio < p["precio_centimos"] and entrada.confirmar(
        f"¿Mostrarlo como oferta, con {dinero.formatear(p['precio_antes_centimos'] or p['precio_centimos'])} tachado?")
    catalogo.actualizar_precio(con, p["id"], precio, oferta)
    registrar(con, sesion, "PRECIO_ACTUALIZADO", f"producto={p['id']} precio={precio} oferta={int(oferta)}",
              f"Nuevo precio de {p['nombre']}: {dinero.formatear(precio)}" + (" (en oferta)." if oferta else "."))


def _agregar_al_carrito(con, carrito):
    """Muestra el carrito y el catálogo de 15 en 15, y agrega un producto. Salidas: False cuando el usuario termina."""
    if carrito:
        lineas = ventas.preparar_lineas(con, carrito)
        totales = ventas.calcular_totales(lineas)
        pantalla.mostrar_carrito(lineas, totales, ventas.falta_para_descuento(totales["subtotal"]))
    p = paginas(catalogo.listar_productos(con), lambda lote, inicio: pantalla.mostrar_catalogo(lote, False, inicio),
                "N° del producto a agregar (0 = terminar): ")
    if p is None:
        return False
    disponible = min(p["stock"] - carrito.get(p["id"], 0), config.UNIDADES_POR_OPERACION[1])
    if disponible <= 0:
        pantalla.error(f"No queda stock disponible de {p['nombre']}.")
    elif p["id"] not in carrito and len(carrito) >= config.MAX_PRODUCTOS_POR_VENTA:
        pantalla.error(f"Una venta admite hasta {config.MAX_PRODUCTOS_POR_VENTA} productos distintos.")
    else:
        carrito[p["id"]] = carrito.get(p["id"], 0) + _cantidad(f"Cantidad (1 a {disponible}): ", maximo=disponible)
    return True


def flujo_venta(con, sesion):
    """Venta completa: cliente, carrito, confirmación, boleta y alertas de stock."""
    pantalla.titulo("REGISTRAR VENTA")
    pantalla.nota(CANCELAR)
    cliente, carrito = identificar_cliente(con, sesion), {}
    while _agregar_al_carrito(con, carrito):
        pass
    if not carrito:
        return pantalla.aviso("No se agregó ningún producto. Venta anulada.")
    lineas = ventas.preparar_lineas(con, carrito)
    pantalla.mostrar_carrito(lineas, ventas.calcular_totales(lineas))
    if not entrada.confirmar("¿Confirmar la venta?"):
        return pantalla.aviso("Venta anulada. No se descontó stock.")
    venta = ventas.confirmar_venta(con, cliente["id"], carrito, sesion.usuario_id)
    pantalla.mostrar_boleta(ventas.obtener_venta(con, venta["venta_id"]), empresa.datos())
    registrar(con, sesion, "VENTA", f"id={venta['venta_id']} cliente={cliente['id']} total={venta['total']} "
                                    f"items={len(venta['lineas'])}", "Venta registrada con éxito.")
    for linea in venta["lineas"]:
        p = catalogo.obtener_producto(con, linea["producto_id"])
        if p["stock"] <= config.STOCK_MINIMO_ALERTA:
            pantalla.aviso(f"{p['nombre']} se agotó." if p["stock"] == 0 else f"Quedan {p['stock']} unidades de {p['nombre']}.")


def menu_servicio_tecnico(con, sesion):
    """Submenú del servicio técnico del administrador."""
    menu(con, sesion, "SERVICIO TÉCNICO (ADMINISTRADOR)", [
        ("Registrar ingreso de un equipo y asignarlo", flujo_nueva_orden),
        ("Ver trabajos pendientes de todos los trabajadores", flujo_ver_pendientes),
        ("Asignar o reasignar un trabajo", flujo_asignar_trabajo),
        ("Entregar equipo al cliente (trabajos completados)", flujo_entregar),
        ("Cancelar un trabajo", flujo_cancelar_trabajo),
        ("Ver todos los trabajos", lambda c, s: _ver_ordenes("TODOS LOS TRABAJOS", st.listar_ordenes(c))),
    ], "servicio_tecnico")


def _ver_ordenes(titulo, ordenes, vacio="No hay trabajos de mantenimiento."):
    """Muestra trabajos del taller de 15 en 15 con un título en cada página."""
    paginas(ordenes, lambda lote, inicio: (pantalla.titulo(titulo), pantalla.mostrar_ordenes(lote, vacio)))


def elegir_trabajador(con, sin_asignar=False):
    """Muestra los técnicos y devuelve el elegido (o None si se permite dejar sin asignar)."""
    trabajadores = auth.listar_trabajadores(con)
    if not trabajadores:
        if sin_asignar:
            return pantalla.aviso("No hay trabajadores registrados: el trabajo quedará SIN ASIGNAR.")
        raise ErrorNegocio("No hay trabajadores registrados.")
    t = paginas(trabajadores, pantalla.mostrar_trabajadores,
                "N° del trabajador (0 = dejar sin asignar): " if sin_asignar else "N° del trabajador (0 = cancelar): ")
    if t is None and not sin_asignar:
        raise OperacionCancelada()
    return t


def numero_trabajo():
    """Pide un número de trabajo."""
    pantalla.nota(CANCELAR)
    return entrada.pedir_entero("N° de trabajo: ", 1, 999_999_999, "El número de trabajo")


def flujo_nueva_orden(con, sesion):
    """Registra el ingreso de un equipo para reparar."""
    pantalla.titulo("INGRESO DE EQUIPO A SERVICIO TÉCNICO")
    pantalla.nota(CANCELAR)
    cliente = identificar_cliente(con, sesion)
    equipo = entrada.pedir(entrada.etiqueta("Equipo: tipo, marca y modelo", config.EQUIPO_LONGITUD),
                           v.validar_equipo)
    falla = entrada.pedir(entrada.etiqueta("Falla reportada por el cliente", config.FALLA_LONGITUD),
                          v.validar_falla)
    costo = entrada.pedir_monto(f"Costo estimado ({entrada.rango_soles(config.MONTO_REPARACION)}; 0 si aún no se sabe): ",
                                "El costo estimado", config.MONTO_REPARACION)
    tecnico = elegir_trabajador(con, True)
    tid = tecnico["id"] if tecnico else None
    oid = st.registrar_orden(con, cliente["id"], equipo, falla, costo, sesion.usuario_id, tid)
    registrar(con, sesion, "TRABAJO_REGISTRADO", f"id={oid} cliente={cliente['id']} tecnico={tid}",
              f"Trabajo N° {oid} registrado como PENDIENTE ({'asignado' if tid else 'sin asignar'}).")


def flujo_ver_pendientes(con, sesion):
    """Muestra los trabajos pendientes y en proceso de todos los técnicos."""
    _ver_ordenes("TRABAJOS PENDIENTES", st.listar_ordenes(con, st.ESTADOS_ABIERTOS), "No hay trabajos pendientes.")


def flujo_asignar_trabajo(con, sesion):
    """Asigna o reasigna un trabajo abierto."""
    flujo_ver_pendientes(con, sesion)
    oid = numero_trabajo()
    tecnico = elegir_trabajador(con)
    st.asignar_trabajador(con, oid, tecnico["id"])
    registrar(con, sesion, "TRABAJO_ASIGNADO", f"id={oid} tecnico={tecnico['id']}",
              f"Trabajo N° {oid} asignado a {tecnico['nombre']}.")


def flujo_entregar(con, sesion):
    """Entrega al cliente un equipo ya reparado."""
    _ver_ordenes("TRABAJOS LISTOS PARA ENTREGAR", st.listar_ordenes(con, ("COMPLETADO",)),
                 "No hay trabajos completados por entregar.")
    oid = numero_trabajo()
    st.entregar_al_cliente(con, oid)
    registrar(con, sesion, "TRABAJO_ENTREGADO", f"id={oid}", f"Trabajo N° {oid} entregado al cliente.")


def flujo_cancelar_trabajo(con, sesion):
    """Cancela un trabajo abierto, con confirmación."""
    flujo_ver_pendientes(con, sesion)
    oid = numero_trabajo()
    if not entrada.confirmar(f"¿Cancelar el trabajo N° {oid}?"):
        raise OperacionCancelada()
    st.cancelar(con, oid)
    registrar(con, sesion, "TRABAJO_CANCELADO", f"id={oid}", f"Trabajo N° {oid} cancelado.")


def menu_historial(con, sesion):
    """Submenú de historial e informes."""
    ruta = config.RUTA_HISTORIAL_JSON
    menu(con, sesion, "HISTORIAL E INFORMES", [
        ("Ver historial de ventas (de 15 en 15)",
         lambda c, s: paginas(reportes.historial_ventas(c), lambda lote, i: pantalla.mostrar_historial_ventas(lote, ruta))),
        ("Ver historial de compras al proveedor (de 15 en 15)",
         lambda c, s: paginas(reportes.historial_compras(c), lambda lote, i: pantalla.mostrar_historial_compras(lote, ruta))),
        ("Ver informe de gestión (ingresos, costos y ganancia)",
         lambda c, s: pantalla.mostrar_resumen(reportes.resumen_general(c), reportes.ultimas_ventas(c))),
        ("Ver historial de trabajos del taller (de 15 en 15)",
         lambda c, s: paginas(reportes.historial_trabajos(c)[::-1],
                              lambda lote, i: pantalla.mostrar_historial_trabajos(lote, ruta))),
        ("Eliminar un registro del historial (venta, compra o trabajo)", flujo_eliminar_del_historial),
    ], "historial")


ELIMINABLES = (
    ("ventas", "Venta", hist.obtener_venta_simple, hist.eliminar_venta, "VENTA_ELIMINADA",
     lambda c: reportes.historial_ventas(c), pantalla.mostrar_historial_ventas),
    ("compras", "Compra al proveedor", hist.obtener_compra, hist.eliminar_compra, "COMPRA_ELIMINADA",
     lambda c: reportes.historial_compras(c), pantalla.mostrar_historial_compras),
    ("trabajos", "Trabajo del taller", hist.obtener_trabajo, hist.eliminar_trabajo, "TRABAJO_ELIMINADO",
     lambda c: reportes.historial_trabajos(c)[::-1], pantalla.mostrar_historial_trabajos),
)


def flujo_eliminar_del_historial(con, sesion):
    """Elimina una venta, una compra o un trabajo: muestra la lista, pide el N°, explica qué se deshará y confirma."""
    pantalla.titulo("ELIMINAR DEL HISTORIAL")
    pantalla.lista_numerada("¿Qué desea eliminar?", [e[1].split(" ")[0] for e in ELIMINABLES], columnas=3)
    tipo, nombre, obtener, eliminar, evento, listar, mostrar = ELIMINABLES[entrada.elegir_numero(len(ELIMINABLES), "Tipo: ") - 1]
    registros = listar(con)
    if not registros:
        raise ErrorNegocio(f"No hay registros de tipo «{nombre}».")
    paginas(registros, lambda lote, i: mostrar(lote, config.RUTA_HISTORIAL_JSON))
    pantalla.nota(CANCELAR)
    rid = entrada.pedir_entero(f"N° de {nombre.lower()} a eliminar (el que aparece con #): ", 1, 2_000_000_000, "El N°")
    registro = obtener(con, rid)
    if registro is None:
        raise ErrorNegocio(f"No existe {nombre.lower()} con el N° {rid}.")
    motivo = pantalla.mostrar_eliminacion(tipo, registro, hist.ESTADOS_ELIMINABLES)
    if motivo:
        raise ErrorNegocio(motivo)
    if not entrada.confirmar(f"¿Eliminar {nombre.lower()} N° {rid}? No se puede deshacer"):
        raise OperacionCancelada()
    eliminar(con, rid)
    registrar(con, sesion, evento, f"{tipo} id={rid}", f"{nombre} N° {rid} eliminado del historial."
              if tipo == "trabajos" else f"{nombre} N° {rid} eliminada del historial.")


def menu_trabajadores(con, sesion):
    """Submenú de gestión de técnicos."""
    menu(con, sesion, "TRABAJADORES", [
        ("Ver trabajadores", lambda c, s: paginas(auth.listar_trabajadores(c), pantalla.mostrar_trabajadores)),
        ("Añadir trabajador", flujo_crear_trabajador),
        ("Eliminar trabajador", flujo_eliminar_trabajador),
        ("Cambiar contraseña de un trabajador o desbloquearlo", flujo_restablecer_clave),
    ], "trabajadores")


def flujo_crear_trabajador(con, sesion):
    """Crea la cuenta de un técnico con su contraseña definitiva."""
    pantalla.titulo("AÑADIR TRABAJADOR")
    pantalla.nota(CANCELAR)
    usuario = entrada.pedir(entrada.etiqueta("Usuario para el login, ej. ana.perez", config.USUARIO_LONGITUD),
                           v.validar_nombre_usuario)
    nombre = entrada.pedir(entrada.etiqueta("Nombre completo", config.NOMBRE_PERSONA_LONGITUD), v.validar_nombre_persona)
    auth.crear_trabajador(con, usuario, nombre, entrada.pedir_clave_nueva(usuario))
    registrar_evento("TRABAJADOR_CREADO", f"usuario={usuario}", sesion.usuario)
    pantalla.exito(f"Trabajador «{nombre}» creado (usuario: {usuario}).")


def flujo_eliminar_trabajador(con, sesion):
    """Elimina a un técnico; sus trabajos abiertos quedan sin asignar."""
    t = elegir_trabajador(con)
    if t["pendientes"]:
        pantalla.aviso(f"{t['nombre']} tiene {t['pendientes']} trabajo(s) pendiente(s): quedarán SIN ASIGNAR.")
    if not entrada.confirmar(f"¿Eliminar al trabajador {t['nombre']}?"):
        raise OperacionCancelada()
    r = auth.eliminar_trabajador(con, sesion, t["id"])
    registrar(con, sesion, "TRABAJADOR_ELIMINADO", f"usuario={t['usuario']} borrado={r['borrado']} "
                                                   f"liberados={r['trabajos_liberados']}",
              f"Trabajador {t['nombre']} eliminado." + ("" if r["borrado"] else " Su historial de trabajos se conserva."))
    if r["trabajos_liberados"]:
        pantalla.aviso(f"{r['trabajos_liberados']} trabajo(s) quedaron SIN ASIGNAR. Reasígnelos en Servicio técnico.")


def flujo_restablecer_clave(con, sesion):
    """Asigna una contraseña nueva a un técnico y desbloquea su cuenta."""
    t = elegir_trabajador(con)
    auth.restablecer_clave(con, t["id"], entrada.pedir_clave_nueva(t["usuario"]))
    registrar_evento("CLAVE_RESTABLECIDA", f"usuario={t['usuario']}", sesion.usuario)
    pantalla.exito(f"Nueva contraseña asignada a {t['nombre']} y cuenta desbloqueada.")


def menu_clientes(con, sesion):
    """Submenú de clientes del administrador."""
    menu(con, sesion, "CLIENTES", [
        ("Ver clientes", lambda c, s: paginas(clientes.listar_clientes(c), pantalla.mostrar_clientes)),
        ("Crear la cuenta de un cliente o cambiar su contraseña", flujo_acceso_cliente),
    ], "clientes")


def flujo_acceso_cliente(con, sesion):
    """Crea la cuenta de un cliente registrado, o le asigna una contraseña nueva si ya tiene cuenta."""
    lista = clientes.listar_clientes(con)
    if not lista:
        raise ErrorNegocio("No hay clientes registrados.")
    pantalla.nota(CANCELAR)
    cliente = paginas(lista, pantalla.mostrar_clientes, "N° del cliente (0 = cancelar): ")
    if cliente is None:
        raise OperacionCancelada()
    clave = entrada.pedir_clave_nueva(cliente["numero_documento"])
    if cliente["cuenta_id"]:
        auth.restablecer_clave(con, cliente["cuenta_id"], clave)
        mensaje = f"Nueva contraseña asignada a {cliente['nombre']}."
    else:
        auth.crear_cuenta_cliente(con, cliente, clave)
        mensaje = f"Cuenta creada. {cliente['nombre']} entra con su {cliente['tipo_documento']} y esa contraseña."
    registrar(con, sesion, "ACCESO_CLIENTE", f"cliente={cliente['id']}", mensaje)
