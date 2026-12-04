"""Rutas web del administrador: catálogo, compras, precios, ventas, servicio técnico,
historial, trabajadores y clientes.
"""
from flask import abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file, session, url_for

from controlador.web.apoyo import (busqueda, campo, clave_doble, cliente_del_formulario, guardar_carrito, ir,
                                   leer_carrito, o_404, pagina, sanear_carrito)
from controlador.web.plano import web
from controlador.web.rutas_cuenta import tablero
from controlador.web.seguridad import con, hecho, requiere
from modelo import autenticacion as auth, catalogo, clientes, config, dinero, historial as hist, reportes
from modelo import servicio_tecnico as st, ventas
from modelo import validaciones as v
from modelo.errores import ErrorNegocio, ErrorValidacion
from modelo.registro import registrar_evento
from vista import formato
from vista.formato import margen

ID_MAXIMO = 2_000_000_000
OPCIONES_PRECIO = ("MINIMO", "RECOMENDADO", "PREMIUM", "MANUAL")


def _categoria(texto):
    """Valida el id de categoría del formulario y devuelve la categoría con sus márgenes efectivos."""
    categoria = catalogo.obtener_categoria(con(), v.validar_entero(texto, 1, ID_MAXIMO, "La categoría"))
    if categoria is None:
        raise ErrorValidacion("Elija una categoría de la lista.")
    return categoria


def _marca(texto):
    """Valida la marca elegida en el formulario (opcional: vacío es «sin marca»). Salidas: la fila o None."""
    if not texto:
        return None
    marca = catalogo.obtener_marca(con(), v.validar_entero(texto, 1, ID_MAXIMO, "La marca"))
    if marca is None:
        raise ErrorValidacion("Elija una marca de la lista.")
    return marca


def _datos_del_producto():
    """Lee y valida los datos propios del producto, cada campo con su propio validador.

    Orden: primero categoría y marca (de listas), luego el nombre (debe incluir la marca elegida)
    y por último la descripción (no puede repetir el nombre). Las reglas que dependen de otros
    productos (nombre repetido, categoría final, Gamers) las comprueba el modelo al guardar.
    """
    categoria = _categoria(request.form.get("categoria", ""))
    marca = _marca(request.form.get("marca", ""))
    nombre = campo("nombre", v.validar_nombre_producto, marca["nombre"] if marca else None)
    return {"nombre": nombre, "categoria": categoria, "marca_id": marca["id"] if marca else None,
            "descripcion": campo("descripcion", v.validar_descripcion, nombre),
            "gamer": bool(request.form.get("gamer"))}


def _precio_elegido(costo, categoria):
    """Lee la opción de precio del formulario: una sugerencia o un precio manual revisado."""
    if not request.form.get("opcion"):
        raise ErrorValidacion("Elija uno de los precios sugeridos o escriba otro precio.")
    opcion = campo("opcion", v.validar_opcion, OPCIONES_PRECIO)
    if opcion != "MANUAL":
        return catalogo.recomendar_precios(costo, categoria)[opcion.lower()]["precio"]
    precio = campo("precio", v.validar_monto, "El precio")
    estado = catalogo.evaluar_precio(costo, precio, categoria["margen_minimo_pb"])
    if estado == "perdida":
        raise ErrorNegocio("Ese precio no cubre el costo: vendería con pérdida.")
    if estado == "bajo_minimo" and not request.form.get("acepto_margen"):
        raise ErrorNegocio(f"Con ese precio el margen sería {margen(costo, precio)}, menor que el mínimo de "
                           f"{categoria['margen_minimo_pb'] // 100} % de la categoría. Marque «Usar este precio de "
                           "todos modos» si es intencional.")
    return precio


def _sugerencias(costo_texto, categoria_texto):
    """Precios sugeridos para un costo y una categoría escritos en el formulario (None si aún no son válidos)."""
    try:
        return catalogo.recomendar_precios(v.validar_monto(costo_texto, "El costo"), _categoria(categoria_texto))
    except ErrorValidacion:
        return None


@web.get("/catalogo", endpoint="catalogo")
@requiere("catalogo")
def catalogo_ver():
    """Catálogo del personal con marca, costos, márgenes y ofertas, de 15 en 15.

    Filtros de la dirección (validados): texto (?q=), categoría con sus subcategorías y marca.
    """
    texto = busqueda()
    categoria = marca = None
    try:
        if request.args.get("categoria"):
            categoria = catalogo.obtener_categoria(con(), v.validar_entero(request.args["categoria"], 1, ID_MAXIMO))
        if request.args.get("marca"):
            marca = catalogo.obtener_marca(con(), v.validar_entero(request.args["marca"], 1, ID_MAXIMO))
    except ErrorValidacion as e:
        flash(str(e), "error")
    filtros = {"q": texto or None, "categoria": categoria["id"] if categoria else None,
               "marca": marca["id"] if marca else None}
    productos = catalogo.listar_productos(con(), filtros["categoria"], texto, filtros["marca"])
    return render_template("catalogo.html", pag=pagina(productos), filtros=filtros, texto=texto,
                           categorias=catalogo.listar_categorias(con()), marcas=catalogo.listar_marcas(con()),
                           alerta=config.STOCK_MINIMO_ALERTA)



@web.route("/catalogo/nuevo", methods=("GET", "POST"))
@requiere("catalogo")
def catalogo_nuevo():
    """Registrar un producto nuevo con sus tres precios sugeridos."""
    if request.method == "POST":
        if request.form.get("accion") == "calcular":
            session["previo"] = {k: x for k, x in request.form.items() if k != "csrf"}
            return redirect(url_for(".catalogo_nuevo"))
        d = _datos_del_producto()
        if catalogo.existe_producto(con(), d["nombre"]):
            raise ErrorNegocio(f"«{d['nombre']}» ya existe en el catálogo. Use «Comprar más» en su fila.")
        proveedor = campo("proveedor", v.validar_proveedor)
        costo = campo("costo", v.validar_monto, "El costo")
        cantidad = campo("cantidad", v.validar_cantidad, config.UNIDADES_POR_OPERACION[1], 0)
        precio = _precio_elegido(costo, d["categoria"])
        pid = catalogo.registrar_producto(con(), d["nombre"], d["categoria"]["id"], costo, precio, cantidad, proveedor,
                                          g.sesion.usuario_id, d["marca_id"], d["descripcion"], d["gamer"])
        hecho("PRODUCTO_NUEVO", f"web id={pid} {d['nombre']} costo={costo} precio={precio} stock={cantidad}",
              f"Producto «{d['nombre']}» registrado a {dinero.formatear(precio)}.")
        return redirect(url_for(".catalogo"))
    previo = session.get("previo", {})
    return render_template("catalogo_nuevo.html", categorias=catalogo.listar_categorias(con()),
                           marcas=catalogo.listar_marcas(con()),
                           sugerencias=_sugerencias(previo.get("costo", ""), previo.get("categoria", "")))


@web.route("/catalogo/<int:pid>/editar", methods=("GET", "POST"))
@requiere("catalogo")
def catalogo_editar(pid):
    """Cambiar nombre, categoría, marca, proveedor habitual, descripción o colección de un producto."""
    p = o_404(catalogo.obtener_producto(con(), pid))
    if request.method == "POST":
        d = _datos_del_producto()
        proveedor = campo("proveedor", v.validar_proveedor)
        cambios = catalogo.editar_producto(con(), pid, d["nombre"], d["categoria"]["id"], d["marca_id"], proveedor,
                                           d["descripcion"], d["gamer"])
        if not cambios:
            flash("No cambió ningún dato.", "aviso")
            return redirect(url_for(".catalogo_editar", pid=pid))
        hecho("PRODUCTO_EDITADO", f"web id={pid} campos={','.join(cambios)}",
              f"Producto «{d['nombre']}» actualizado: {formato.lista_de_campos(cambios)}.")
        return redirect(url_for(".catalogo", q=d["nombre"]))
    return render_template("catalogo_editar.html", p=p, categorias=catalogo.listar_categorias(con()),
                           marcas=catalogo.listar_marcas(con()), vendidas=catalogo.unidades_vendidas(con(), pid))


@web.post("/catalogo/<int:pid>/eliminar")
@requiere("catalogo")
def catalogo_eliminar(pid):
    """Eliminar un producto registrado por error (solo si nunca se vendió). Pide marcar la casilla de confirmación."""
    o_404(catalogo.obtener_producto(con(), pid))
    if not request.form.get("confirmo"):
        raise ErrorValidacion("Marque la casilla «Sí, eliminar este producto» para confirmar.")
    p = catalogo.eliminar_producto(con(), pid)
    hecho("PRODUCTO_ELIMINADO", f"web id={pid} {p['nombre']}", f"Producto «{p['nombre']}» eliminado del catálogo.")
    return redirect(url_for(".catalogo"))


@web.get("/reglas")
@requiere("catalogo")
def reglas():
    """Tabla de reglas de validación de cada campo, agrupadas (producto, cliente, taller, pago...)."""
    return render_template("reglas.html", grupos=v.grupos_de_reglas())


@web.get("/catalogo/precios")
@requiere("catalogo")
def catalogo_precios():
    """Fragmento HTML con los precios sugeridos; lo pide el JavaScript mientras se escribe el costo."""
    return render_template("_precios.html", elegido=request.args.get("opcion", ""),
                           sugerencias=_sugerencias(request.args.get("costo", ""), request.args.get("categoria", "")))


@web.route("/catalogo/<int:pid>/reponer", methods=("GET", "POST"))
@requiere("catalogo")
def catalogo_reponer(pid):
    """Compra al proveedor de un producto existente; si el precio deja de ser rentable, lleva a cambiarlo."""
    p = o_404(catalogo.obtener_producto(con(), pid))
    if request.method == "GET":
        return render_template("catalogo_reponer.html", p=p)
    cantidad = campo("cantidad", v.validar_cantidad)
    costo = campo("costo", v.validar_monto, "El costo")
    proveedor = campo("proveedor", v.validar_proveedor)
    r = catalogo.reponer_stock(con(), pid, cantidad, costo, proveedor, g.sesion.usuario_id)
    hecho("COMPRA_PROVEEDOR", f"web producto={pid} cant={cantidad} costo={costo}",
          f"Ingresaron {cantidad} unidades de {p['nombre']}. Costo promedio: {dinero.formatear(r['costo_anterior'])} "
          f"a {dinero.formatear(r['costo_nuevo'])}.")
    estado = catalogo.evaluar_precio(r["costo_nuevo"], p["precio_centimos"], p["margen_minimo_pb"])
    if estado == "ok":
        return redirect(url_for(".catalogo"))
    flash("Con el nuevo costo, el precio actual genera pérdida. Elija un precio nuevo." if estado == "perdida" else
          "Con el nuevo costo, el precio actual queda por debajo del margen mínimo. Le recomendamos actualizarlo.", "aviso")
    return redirect(url_for(".catalogo_precio", pid=pid))


@web.route("/catalogo/<int:pid>/precio", methods=("GET", "POST"))
@requiere("catalogo")
def catalogo_precio(pid):
    """Cambiar el precio de un producto con las sugerencias según su costo actual."""
    p = o_404(catalogo.obtener_producto(con(), pid))
    categoria = catalogo.obtener_categoria(con(), p["categoria_id"])
    if request.method == "POST":
        precio = _precio_elegido(p["costo_centimos"], categoria)
        oferta = bool(request.form.get("oferta"))
        catalogo.actualizar_precio(con(), pid, precio, oferta)
        hecho("PRECIO_ACTUALIZADO", f"web producto={pid} precio={precio} oferta={int(oferta)}",
              f"Nuevo precio de {p['nombre']}: {dinero.formatear(precio)}" +
              (f", en oferta (antes {dinero.formatear(p['precio_centimos'])})." if oferta else "."))
        return redirect(url_for(".catalogo"))
    return render_template("catalogo_precio.html", p=p,
                           sugerencias=catalogo.recomendar_precios(p["costo_centimos"], categoria),
                           estado=catalogo.evaluar_precio(p["costo_centimos"], p["precio_centimos"],
                                                          categoria["margen_minimo_pb"]))


@web.get("/clientes/buscar")
@requiere("ventas")
def buscar_cliente():
    """JSON para el formulario: indica si el documento es válido y si el cliente ya existe."""
    try:
        tipo = v.validar_opcion(request.args.get("tipo", ""), ("DNI", "RUC"))
        numero = v.validar_documento(tipo, request.args.get("numero", ""))
    except ErrorValidacion as e:
        return jsonify(valido=False, mensaje=str(e))
    fila = clientes.buscar_cliente(con(), tipo, numero)
    return jsonify(valido=True, encontrado=fila is not None, nombre=fila["nombre"] if fila else None)


@web.get("/vender")
@requiere("ventas")
def venta():
    """Punto de venta: primero el cliente; luego productos, carrito y totales."""
    cliente = clientes.obtener_cliente(con(), session["venta_cliente"]) if "venta_cliente" in session else None
    if cliente is None:
        return render_template("venta_cliente.html")
    carrito, lineas, totales = sanear_carrito("carrito", leer_carrito("carrito")), [], None
    if carrito:
        try:
            lineas = ventas.preparar_lineas(con(), carrito)
            totales = ventas.calcular_totales(lineas)
        except ErrorNegocio as e:
            flash(str(e), "error")
    texto = busqueda()
    return render_template("venta.html", cliente=cliente, pag=pagina(catalogo.listar_productos(con(), texto=texto)),
                           texto=texto, carrito=carrito,
                           lineas=lineas, t=totales,
                           falta=ventas.falta_para_descuento(totales["subtotal"]) if totales else None)


@web.post("/vender/cliente")
@requiere("ventas")
def venta_cliente():
    """Elige (o registra) al cliente de la venta y empieza un carrito vacío."""
    cliente = cliente_del_formulario()
    session.update(venta_cliente=cliente["id"], carrito={})
    flash(f"Venta para {cliente['nombre']}. Agregue los productos.", "exito")
    return redirect(url_for(".venta"))


@web.post("/vender/agregar")
@requiere("ventas")
def venta_agregar():
    """Agrega unidades de un producto al carrito, sin superar el stock ni el máximo por venta."""
    carrito = leer_carrito("carrito")
    p = catalogo.obtener_producto(con(), campo("producto", v.validar_entero, 1, ID_MAXIMO, "El producto"))
    if p is None:
        raise ErrorNegocio("Ese producto ya no existe.")
    disponible = min(p["stock"] - carrito.get(p["id"], 0), config.UNIDADES_POR_OPERACION[1])
    if disponible <= 0:
        raise ErrorNegocio(f"No queda stock disponible de {p['nombre']}.")
    if p["id"] not in carrito and len(carrito) >= config.MAX_PRODUCTOS_POR_VENTA:
        raise ErrorNegocio(f"Una venta admite hasta {config.MAX_PRODUCTOS_POR_VENTA} productos distintos.")
    carrito[p["id"]] = carrito.get(p["id"], 0) + campo("cantidad", v.validar_cantidad, disponible)
    guardar_carrito("carrito", carrito)
    return redirect(url_for(".venta") + "#carrito")


@web.post("/vender/quitar")
@requiere("ventas")
def venta_quitar():
    """Quita un producto del carrito."""
    carrito = leer_carrito("carrito")
    carrito.pop(campo("producto", v.validar_entero, 1, ID_MAXIMO, "El producto"), None)
    guardar_carrito("carrito", carrito)
    return redirect(url_for(".venta") + "#carrito")


@web.post("/vender/anular")
@requiere("ventas")
def venta_anular():
    """Anula la venta en curso sin tocar el stock."""
    session.pop("venta_cliente", None)
    session.pop("carrito", None)
    flash("Venta anulada. No se descontó stock.", "aviso")
    return redirect(url_for(".venta"))


@web.post("/vender/confirmar")
@requiere("ventas")
def venta_confirmar():
    """Guarda la venta (transacción completa) y muestra la boleta con alertas de stock bajo."""
    carrito = leer_carrito("carrito")
    if "venta_cliente" not in session or not carrito:
        raise ErrorNegocio("Agregue al menos un producto antes de confirmar.")
    venta_hecha = ventas.confirmar_venta(con(), session["venta_cliente"], carrito, g.sesion.usuario_id)
    session.pop("venta_cliente")
    session.pop("carrito")
    hecho("VENTA", f"web id={venta_hecha['venta_id']} total={venta_hecha['total']}",
          f"Venta N° {venta_hecha['venta_id']} registrada por {dinero.formatear(venta_hecha['total'])}.")
    for linea in venta_hecha["lineas"]:
        p = catalogo.obtener_producto(con(), linea["producto_id"])
        if p["stock"] <= config.STOCK_MINIMO_ALERTA:
            flash(f"{p['nombre']} se agotó." if p["stock"] == 0 else f"Quedan {p['stock']} unidades de {p['nombre']}.",
                  "aviso")
    return redirect(url_for(".venta_boleta", vid=venta_hecha["venta_id"]))


@web.get("/vender/boleta/<int:vid>")
@requiere("ventas")
def venta_boleta(vid):
    """Boleta de cualquier venta (vista del administrador)."""
    return render_template("venta_boleta.html", b=o_404(ventas.obtener_venta(con(), vid)), para_cliente=False)


@web.get("/servicio")
@requiere("servicio_tecnico")
def servicio():
    """Tablero del taller con acciones y lista de trabajos cerrados recientes."""
    cerrados = st.listar_ordenes(con(), ("ENTREGADO", "CANCELADO"))[::-1]
    return render_template("servicio.html", tablero=tablero(con()), trabajadores=auth.listar_trabajadores(con()),
                           pag=pagina(cerrados))


@web.route("/servicio/nuevo", methods=("GET", "POST"))
@requiere("servicio_tecnico")
def servicio_nuevo():
    """Registrar el ingreso de un equipo para reparar."""
    if request.method == "GET":
        return render_template("servicio_nuevo.html", trabajadores=auth.listar_trabajadores(con()))
    cliente = cliente_del_formulario()
    equipo = campo("equipo", v.validar_equipo)
    falla = campo("falla", v.validar_falla)
    costo = v.validar_monto(request.form.get("costo", "").strip() or "0", "El costo estimado", config.MONTO_REPARACION)
    tecnico = request.form.get("tecnico", "")
    tid = v.validar_entero(tecnico, 1, ID_MAXIMO, "El trabajador") if tecnico not in ("", "0") else None
    oid = st.registrar_orden(con(), cliente["id"], equipo, falla, costo, g.sesion.usuario_id, tid)
    hecho("TRABAJO_REGISTRADO", f"web id={oid} cliente={cliente['id']} tecnico={tid}",
          f"Trabajo N° {oid} registrado como pendiente{'' if tid else ', sin técnico asignado'}.")
    return redirect(url_for(".servicio"))


@web.post("/servicio/<int:oid>/asignar")
@requiere("servicio_tecnico")
def servicio_asignar(oid):
    """Asigna o reasigna un trabajo a un técnico."""
    tid = campo("tecnico", v.validar_entero, 1, ID_MAXIMO, "El trabajador")
    st.asignar_trabajador(con(), oid, tid)
    hecho("TRABAJO_ASIGNADO", f"web id={oid} tecnico={tid}",
          f"Trabajo N° {oid} asignado a {st.obtener_orden(con(), oid)['tecnico']}.")
    return ir("web.servicio")


@web.post("/servicio/<int:oid>/entregar")
@requiere("servicio_tecnico")
def servicio_entregar(oid):
    """Entrega al cliente un equipo ya reparado."""
    st.entregar_al_cliente(con(), oid)
    hecho("TRABAJO_ENTREGADO", f"web id={oid}", f"Trabajo N° {oid} entregado al cliente.")
    return ir("web.servicio")


@web.post("/servicio/<int:oid>/cancelar")
@requiere("servicio_tecnico")
def servicio_cancelar(oid):
    """Cancela un trabajo abierto."""
    st.cancelar(con(), oid)
    hecho("TRABAJO_CANCELADO", f"web id={oid}", f"Trabajo N° {oid} cancelado.")
    return ir("web.servicio")


@web.get("/historial")
@requiere("historial")
def historial():
    """Historial de ventas, compras, trabajos o informe de gestión (?ver=...)."""
    ver = request.args.get("ver", "ventas")
    datos = {"ventas": lambda: reportes.historial_ventas(con()), "compras": lambda: reportes.historial_compras(con()),
             "trabajos": lambda: reportes.historial_trabajos(con())[::-1], "informe": lambda: reportes.resumen_general(con())}
    if ver not in datos:
        abort(404)
    resultado = datos[ver]()
    return render_template("historial.html", ver=ver, datos=resultado, ruta=current_app.config["HISTORIAL"],
                           pag=pagina(resultado) if ver != "informe" else None)


ELIMINABLES = {
    "ventas": (hist.obtener_venta_simple, hist.eliminar_venta, "VENTA_ELIMINADA", "Venta"),
    "compras": (hist.obtener_compra, hist.eliminar_compra, "COMPRA_ELIMINADA", "Compra al proveedor"),
    "trabajos": (hist.obtener_trabajo, hist.eliminar_trabajo, "TRABAJO_ELIMINADO", "Trabajo del taller"),
}


@web.route("/historial/<tipo>/<int:rid>/eliminar", methods=("GET", "POST"))
@requiere("historial")
def historial_eliminar(tipo, rid):
    """Eliminar un registro del historial: primero muestra qué se deshará y pide confirmar con una casilla."""
    if tipo not in ELIMINABLES:
        abort(404)
    obtener, eliminar, evento, nombre = ELIMINABLES[tipo]
    registro = o_404(obtener(con(), rid))
    if request.method == "GET":
        return render_template("historial_eliminar.html", tipo=tipo, r=registro, nombre=nombre,
                               cerrable=hist.ESTADOS_ELIMINABLES)
    if not request.form.get("confirmo"):
        raise ErrorValidacion("Marque la casilla de confirmación para eliminar el registro.")
    eliminar(con(), rid)
    hecho(evento, f"web {tipo} id={rid}", f"{nombre} N° {rid} eliminada del historial." if tipo != "trabajos"
          else f"{nombre} N° {rid} eliminado del historial.")
    return redirect(url_for(".historial", ver=tipo))


@web.get("/historial/descargar")
@requiere("historial")
def historial_descargar():
    """Descarga el historial JSON actualizado."""
    ruta = reportes.actualizar_historial_json(con(), current_app.config["HISTORIAL"])
    registrar_evento("HISTORIAL_DESCARGADO", "web", g.sesion.usuario)
    return send_file(ruta, mimetype="application/json", as_attachment=True, download_name=ruta.name)


@web.route("/trabajadores", methods=("GET", "POST"))
@requiere("trabajadores")
def trabajadores():
    """Lista de técnicos y formulario para añadir uno con su contraseña definitiva."""
    if request.method == "POST":
        usuario = campo("usuario", v.validar_nombre_usuario)
        nombre = campo("nombre", v.validar_nombre_persona)
        auth.crear_trabajador(con(), usuario, nombre, clave_doble(usuario))
        hecho("TRABAJADOR_CREADO", f"web usuario={usuario}", f"{nombre} ya puede entrar con el usuario «{usuario}».")
        return redirect(url_for(".trabajadores"))
    return render_template("trabajadores.html", pag=pagina(auth.listar_trabajadores(con())), ahora=auth.ahora())


def _trabajador(uid):
    """Devuelve un técnico activo o responde 404."""
    t = auth.obtener_usuario(con(), uid)
    return t if t and t["rol"] == "TRABAJADOR" and not t["eliminado_en"] else abort(404)


@web.post("/trabajadores/<int:uid>/eliminar")
@requiere("trabajadores")
def trabajadores_eliminar(uid):
    """Elimina a un técnico (baja si tiene historial)."""
    t = _trabajador(uid)
    r = auth.eliminar_trabajador(con(), g.sesion, uid)
    hecho("TRABAJADOR_ELIMINADO", f"web usuario={t['usuario']} borrado={r['borrado']}",
          f"{t['nombre']} fue eliminado." + ("" if r["borrado"] else " Su historial de trabajos se conserva."))
    if r["trabajos_liberados"]:
        flash(f"{r['trabajos_liberados']} trabajo(s) quedaron sin técnico. Reasígnelos en Servicio técnico.", "aviso")
    return redirect(url_for(".trabajadores"))


@web.route("/trabajadores/<int:uid>/clave", methods=("GET", "POST"))
@requiere("trabajadores")
def trabajadores_clave(uid):
    """Asigna una contraseña nueva a un técnico y desbloquea su cuenta."""
    t = _trabajador(uid)
    if request.method == "POST":
        auth.restablecer_clave(con(), uid, clave_doble(t["usuario"]))
        hecho("CLAVE_RESTABLECIDA", f"web usuario={t['usuario']}",
              f"Nueva contraseña asignada a {t['nombre']}. Su cuenta quedó desbloqueada.")
        return redirect(url_for(".trabajadores"))
    return render_template("trabajadores_clave.html", t=t)


@web.get("/clientes", endpoint="clientes")
@requiere("clientes")
def clientes_ver():
    """Lista de clientes con compras, total comprado y estado de su cuenta, de 15 en 15 y con búsqueda."""
    texto = busqueda()
    return render_template("clientes.html", pag=pagina(clientes.listar_clientes(con(), texto)), texto=texto)



@web.route("/clientes/<int:cid>/acceso", methods=("GET", "POST"))
@requiere("clientes")
def clientes_acceso(cid):
    """Crea la cuenta de un cliente o le asigna una contraseña nueva si ya tiene cuenta."""
    cliente = o_404(clientes.obtener_cliente(con(), cid))
    cuenta = auth.cuenta_de_cliente(con(), cid)
    if request.method == "GET":
        return render_template("clientes_acceso.html", c=cliente, cuenta=cuenta)
    clave = clave_doble(cliente["numero_documento"])
    if cuenta:
        auth.restablecer_clave(con(), cuenta["id"], clave)
        mensaje = f"Nueva contraseña asignada a {cliente['nombre']}."
    else:
        auth.crear_cuenta_cliente(con(), cliente, clave)
        mensaje = f"Cuenta creada: {cliente['nombre']} ya puede entrar con su {cliente['tipo_documento']}."
    hecho("ACCESO_CLIENTE", f"web cliente={cid}", mensaje)
    return redirect(url_for(".clientes"))
