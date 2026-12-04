"""Rutas web del portal del cliente: su cuenta, la tienda, el carrito, el pago simulado, sus
compras con su recibo, sus equipos y su perfil.

Todo se consulta con el cliente_id de la sesión: un cliente nunca ve datos de otro.
"""
from flask import flash, g, redirect, render_template, request, session, url_for

from controlador.web.apoyo import campo, guardar_carrito, leer_carrito, o_404, pagina, sanear_carrito, volver
from controlador.web.plano import web
from controlador.web.seguridad import con, hecho, requiere
from modelo import catalogo, clientes, config, dinero, pagos, servicio_tecnico as st, validaciones as v, ventas
from modelo.errores import ErrorNegocio, ErrorValidacion

CARRITO = "carrito_cliente"
ID_MAXIMO = 2_000_000_000


@web.get("/mi-cuenta")
@requiere("portal_cliente")
def mi_cuenta():
    """Inicio del cliente: resumen, equipos en el taller y últimas compras."""
    cid = g.sesion.cliente_id
    equipos = [e for e in st.equipos_del_cliente(con(), cid) if e["estado"] not in ("ENTREGADO", "CANCELADO")]
    return render_template("cliente_inicio.html", r=clientes.resumen_cliente(con(), cid), equipos=equipos,
                           compras=clientes.mis_compras(con(), cid)[:5])


@web.get("/tienda")
@requiere("portal_cliente")
def tienda():
    """Catálogo para el cliente, con las mismas secciones, marcas y colecciones de la tienda web.

    Filtros (todos opcionales y validados): categoría (incluye sus subcategorías), texto (nombre,
    marca o descripción), marca y colección ("gamers" u "ofertas"). Sin costos ni stock exacto.
    """
    categoria = marca = None
    texto, coleccion = "", None
    try:
        texto = v.validar_busqueda(request.args.get("q", ""))
        if request.args.get("categoria"):
            categoria = catalogo.obtener_categoria(con(), v.validar_entero(request.args["categoria"], 1, ID_MAXIMO))
        if request.args.get("marca"):
            marca = catalogo.obtener_marca(con(), v.validar_entero(request.args["marca"], 1, ID_MAXIMO))
        if request.args.get("coleccion"):
            coleccion = v.validar_opcion(request.args["coleccion"], tuple(c.upper() for c in catalogo.COLECCIONES)).lower()
    except ErrorValidacion as e:
        flash(str(e), "error")
    productos = catalogo.listar_productos(con(), categoria["id"] if categoria else None, texto,
                                         marca["id"] if marca else None, coleccion)
    filtros = {"categoria": categoria["id"] if categoria else None, "marca": marca["id"] if marca else None,
               "coleccion": coleccion, "q": texto or None}
    return render_template("tienda.html", arbol=catalogo.arbol_categorias(con()), pag=pagina(productos),
                           categoria=categoria, marca=marca, coleccion=coleccion, texto=texto, filtros=filtros,
                           marcas=[m for m in catalogo.listar_marcas(con()) if m["productos"]],
                           aliadas=catalogo.listar_marcas(con(), solo_aliadas=True),
                           colecciones=catalogo.COLECCIONES, en_carrito=leer_carrito(CARRITO),
                           maximo=config.MAX_UNIDADES_POR_PRODUCTO_EN_LINEA,
                           tope_en_linea=config.MONTO_MAXIMO_COMPRA_EN_LINEA)


@web.get("/contacto")
def contacto():
    """Contacto, tiendas, horario, servicios, envíos y redes de la empresa (página pública).

    Los datos vienen de modelo/empresa.py (los mismos de nexusdigitalsrl.com) y llegan a la
    plantilla en la variable global "empresa".
    """
    return render_template("contacto.html")


@web.post("/tienda/agregar")
@requiere("portal_cliente")
def tienda_agregar():
    """Agrega unidades de un producto al carrito del cliente: hasta 10 por producto y sin superar el stock."""
    carrito = leer_carrito(CARRITO)
    p = catalogo.obtener_producto(con(), campo("producto", v.validar_entero, 1, ID_MAXIMO, "El producto"))
    if p is None:
        raise ErrorNegocio("Ese producto ya no existe.")
    tope = min(p["stock"], config.MAX_UNIDADES_POR_PRODUCTO_EN_LINEA) - carrito.get(p["id"], 0)
    if tope <= 0:
        raise ErrorNegocio(f"Ya tiene en el carrito todas las unidades que puede comprar de {p['nombre']}.")
    if not pagos.se_vende_en_linea(p):
        raise ErrorNegocio(f"{p['nombre']} se vende con asesoría: cotícelo por WhatsApp con un asesor.")
    if p["id"] not in carrito and len(carrito) >= config.MAX_PRODUCTOS_POR_VENTA:
        raise ErrorNegocio(f"El carrito admite hasta {config.MAX_PRODUCTOS_POR_VENTA} productos distintos.")
    cantidad = campo("cantidad", v.validar_cantidad, tope)
    carrito[p["id"]] = carrito.get(p["id"], 0) + cantidad
    guardar_carrito(CARRITO, carrito)
    flash(f"Agregó {cantidad} × {p['nombre']} al carrito.", "exito")
    return volver()


def _resumen_carrito():
    """Carrito del cliente ajustado al stock, con sus líneas y totales (vacíos si no hay productos)."""
    carrito = sanear_carrito(CARRITO, leer_carrito(CARRITO))
    if not carrito:
        return carrito, [], None
    lineas, totales = pagos.validar_carrito_en_linea(con(), carrito)
    return carrito, lineas, totales


@web.get("/mi-carrito")
@requiere("portal_cliente")
def mi_carrito():
    """Carrito del cliente con descuento, IGV y cuánto falta para el siguiente descuento."""
    carrito, lineas, totales = _resumen_carrito()
    return render_template("mi_carrito.html", lineas=lineas, t=totales,
                           falta=ventas.falta_para_descuento(totales["subtotal"]) if totales else None)


@web.post("/mi-carrito/quitar")
@requiere("portal_cliente")
def mi_carrito_quitar():
    """Quita un producto del carrito del cliente."""
    carrito = leer_carrito(CARRITO)
    carrito.pop(campo("producto", v.validar_entero, 1, ID_MAXIMO, "El producto"), None)
    guardar_carrito(CARRITO, carrito)
    return redirect(url_for(".mi_carrito"))


@web.post("/mi-carrito/vaciar")
@requiere("portal_cliente")
def mi_carrito_vaciar():
    """Vacía el carrito del cliente."""
    session.pop(CARRITO, None)
    flash("Carrito vaciado.", "aviso")
    return redirect(url_for(".mi_carrito"))


@web.route("/mi-carrito/pagar", methods=("GET", "POST"))
@requiere("portal_cliente")
def mi_carrito_pagar():
    """Pago simulado de la compra: tarjeta, Yape o Plin, o transferencia.

    Si el pago se aprueba, se guarda la venta y se muestra el recibo; si se rechaza, no se cobra
    ni se descuenta stock, y el cliente puede intentar con otro medio.
    """
    carrito, lineas, totales = _resumen_carrito()
    if not carrito:
        flash("Su carrito está vacío. Agregue productos desde la tienda.", "aviso")
        return redirect(url_for(".tienda"))
    if request.method == "GET":
        return render_template("pagar.html", lineas=lineas, t=totales, cliente=clientes.obtener_cliente(con(), g.sesion.cliente_id))
    venta = pagos.comprar_en_linea(con(), g.sesion, carrito, request.form.get("metodo", ""), request.form)
    session.pop(CARRITO, None)
    hecho("COMPRA_EN_LINEA", f"web venta={venta['venta_id']} total={venta['total']} operacion={venta['codigo_operacion']}",
          f"Pago aprobado por {dinero.formatear(venta['total'])}. Código de operación {venta['codigo_operacion']}.")
    return redirect(url_for(".mis_compras_boleta", vid=venta["venta_id"]))


@web.get("/mi-cuenta/compras")
@requiere("portal_cliente")
def mis_compras():
    """Todas las compras del cliente."""
    return render_template("mis_compras.html", pag=pagina(clientes.mis_compras(con(), g.sesion.cliente_id)))


@web.get("/mi-cuenta/compras/<int:vid>")
@requiere("portal_cliente")
def mis_compras_boleta(vid):
    """Boleta de una compra del cliente; si la venta no es suya responde 404."""
    return render_template("venta_boleta.html", b=o_404(ventas.obtener_venta(con(), vid, g.sesion.cliente_id)),
                           para_cliente=True)


@web.get("/mi-cuenta/equipos")
@requiere("portal_cliente")
def mis_equipos():
    """Todos los equipos del cliente con su línea de tiempo."""
    return render_template("mis_equipos.html", pag=pagina(st.equipos_del_cliente(con(), g.sesion.cliente_id)))


@web.route("/mi-cuenta/perfil", methods=("GET", "POST"))
@requiere("portal_cliente")
def mi_perfil():
    """Datos del cliente; solo puede cambiar su celular (el documento y el nombre los corrige la tienda)."""
    cliente = clientes.obtener_cliente(con(), g.sesion.cliente_id)
    if request.method == "POST":
        clientes.actualizar_telefono(con(), cliente["id"], campo("telefono", v.validar_telefono))
        hecho("CELULAR_ACTUALIZADO", f"web cliente={cliente['id']}", "Celular actualizado.")
        return redirect(url_for(".mi_perfil"))
    return render_template("mi_perfil.html", c=cliente)
