"""Flujos de consola del cliente: registro, tienda, compra con pago simulado, compras, equipos y perfil.

Propósito: mostrar la perspectiva del cliente. Todo se consulta con el cliente_id de la
sesión, de modo que un cliente nunca ve datos de otro.
"""
from controlador.consola.comun import CANCELAR, actualizar_historial, paginas, registrar
from modelo import catalogo, clientes, config, dinero, empresa, pagos, servicio_tecnico as st, validaciones as v, ventas
from modelo.errores import ErrorPago, OperacionCancelada
from modelo.registro import registrar_evento
from vista.consola import entradas as entrada, pantallas as pantalla


def flujo_registrarse(con):
    """Crea la cuenta de un cliente desde la pantalla de acceso.

    Salidas: la fila del cliente registrado.
    """
    pantalla.titulo("CREAR MI CUENTA DE CLIENTE")
    pantalla.nota(CANCELAR)
    pantalla.nota("Si ya compró en la tienda, escriba el mismo celular que dejó al comprar.")
    tipo, numero = entrada.pedir_documento()
    existente = clientes.buscar_cliente(con, tipo, numero)
    nombre = existente["nombre"] if existente else entrada.pedir(
        entrada.etiqueta("Nombre completo", config.NOMBRE_PERSONA_LONGITUD) if tipo == "DNI"
        else entrada.etiqueta("Razón social", config.RAZON_SOCIAL_LONGITUD), lambda t: v.validar_nombre_cliente(tipo, t, numero))
    telefono = entrada.pedir(f"Celular (9 dígitos, empieza con 9, {entrada.limite_ceros('celular')}): ", v.validar_telefono)
    cliente = clientes.registrarse(con, tipo, numero, nombre, telefono, entrada.pedir_clave_nueva(numero))
    registrar_evento("CUENTA_CLIENTE_CREADA", f"cliente={cliente['id']}", numero)
    actualizar_historial(con)
    pantalla.exito(f"Cuenta creada, {nombre}. Ya puede iniciar sesión con su {tipo}.")
    return cliente


def ver_resumen(con, sesion):
    """Resumen de la cuenta y equipos en el taller."""
    pantalla.mostrar_resumen_cliente(sesion.nombre, clientes.resumen_cliente(con, sesion.cliente_id))


def ver_tienda(con, sesion):
    """Árbol de categorías y productos de la rama elegida, con marca, ofertas, disponibilidad y el
    enlace a la misma sección de la tienda web; sin costos."""
    pantalla.titulo("CATEGORÍAS")
    pantalla.mostrar_arbol_categorias(catalogo.arbol_categorias(con))
    categoria = paginas(catalogo.listar_categorias(con), pantalla.mostrar_categorias_numeradas,
                        "Categoría (0 = ver todos los productos): ")
    enlace = empresa.enlace_coleccion(categoria["seccion_web"]) if categoria else empresa.EMPRESA["tienda_web"]
    paginas(catalogo.listar_productos(con, categoria["id"] if categoria else None),
            lambda lote, inicio: pantalla.mostrar_tienda(lote, categoria["nombre"] if categoria else None, enlace))


def ver_mis_compras(con, sesion):
    """Lista las compras del cliente y muestra la boleta que elija."""
    compras = clientes.mis_compras(con, sesion.cliente_id)
    if not compras:
        return pantalla.mostrar_mis_compras(compras)
    compra = paginas(compras, pantalla.mostrar_mis_compras, "N° de la compra para ver su boleta (0 = volver): ")
    if compra:
        pantalla.mostrar_boleta(ventas.obtener_venta(con, compra["id"], sesion.cliente_id), empresa.datos())


def ver_mis_equipos(con, sesion):
    """Estado de los equipos del cliente con su línea de tiempo."""
    paginas(st.equipos_del_cliente(con, sesion.cliente_id), lambda lote, inicio: pantalla.mostrar_equipos_cliente(lote))


def actualizar_celular(con, sesion):
    """El cliente cambia su número de celular."""
    pantalla.nota(CANCELAR)
    telefono = entrada.pedir(f"Nuevo celular (9 dígitos, empieza con 9, {entrada.limite_ceros('celular')}): ",
                             v.validar_telefono)
    clientes.actualizar_telefono(con, sesion.cliente_id, telefono)
    registrar_evento("CELULAR_ACTUALIZADO", f"cliente={sesion.cliente_id}", sesion.usuario)
    pantalla.exito("Celular actualizado.")


def _agregar_producto(con, carrito):
    """Muestra los productos disponibles y agrega uno al carrito. Salidas: False cuando el cliente termina."""
    disponibles = [p for p in catalogo.listar_productos(con) if p["stock"] > 0 and pagos.se_vende_en_linea(p)]
    if carrito:
        lineas, totales = pagos.validar_carrito_en_linea(con, carrito)
        pantalla.mostrar_carrito(lineas, totales, ventas.falta_para_descuento(totales["subtotal"]))
    p = paginas(disponibles, lambda lote, inicio: pantalla.mostrar_tienda_numerada(lote, carrito, inicio),
                "N° del producto a agregar (0 = ir a pagar o salir): ")
    if p is None:
        return False
    tope = min(p["stock"], config.MAX_UNIDADES_POR_PRODUCTO_EN_LINEA) - carrito.get(p["id"], 0)
    if tope <= 0:
        pantalla.error(f"Ya tiene en el carrito el máximo que puede comprar de {p['nombre']}.")
    elif p["id"] not in carrito and len(carrito) >= config.MAX_PRODUCTOS_POR_VENTA:
        pantalla.error(f"El carrito admite hasta {config.MAX_PRODUCTOS_POR_VENTA} productos distintos.")
    else:
        carrito[p["id"]] = carrito.get(p["id"], 0) + entrada.pedir(
            f"Cantidad (1 a {tope}): ", lambda t: v.validar_cantidad(t, tope))
    return True


def _datos_de_pago(metodo):
    """Pide los datos del medio de pago elegido, validando cada uno. Salidas: diccionario de campos."""
    if metodo == "TARJETA":
        numero, marca = entrada.pedir(f"Número de tarjeta (15 o 16 dígitos, {entrada.limite_ceros('tarjeta')}): ",
                                     v.validar_numero_tarjeta)
        return {"numero_tarjeta": numero,
                "titular": entrada.pedir(entrada.etiqueta("Nombre como figura en la tarjeta", config.TITULAR_TARJETA_LONGITUD),
                                         v.validar_titular),
                "vencimiento": entrada.pedir("Vencimiento (MM/AA): ", lambda t: v.validar_vencimiento(t) and t),
                "cvv": entrada.pedir(f"Código de seguridad ({4 if marca == 'American Express' else 3} dígitos, "
                                     f"{entrada.limite_ceros('código de seguridad')}): ",
                                     lambda t: v.validar_cvv(t, marca))}
    if metodo == "YAPE":
        return {"celular_pago": entrada.pedir(f"Celular de Yape o Plin (9 dígitos, {entrada.limite_ceros('celular')}): ",
                                              v.validar_telefono),
                "codigo_aprobacion": entrada.pedir(f"Código de aprobación (6 dígitos, {entrada.limite_ceros('código de aprobación')}): ",
                                                    v.validar_codigo_aprobacion)}
    bancos = list(config.BANCOS)
    pantalla.nota("Bancos: " + "   ".join(f"{n}. {config.BANCOS[b]}" for n, b in enumerate(bancos, 1)))
    minimo, maximo = config.OPERACION_BANCARIA_LONGITUD
    return {"banco": bancos[entrada.elegir_numero(len(bancos), "Banco: ") - 1],
            "operacion": entrada.pedir(f"Número de operación ({minimo} a {maximo} dígitos, "
                                       f"{entrada.limite_ceros('número de operación')}): ", v.validar_operacion_bancaria)}


def _pagar(con, sesion, carrito, intentos=3):
    """Elige el medio de pago y cobra (simulado). Si el pago se rechaza, ofrece otro intento (recursivo, máximo 3).

    Salidas: la venta registrada.
    """
    metodos = list(config.METODOS_PAGO)
    pantalla.nota("\nMedio de pago (simulado, no se cobra dinero real):")
    for n, clave in enumerate(metodos, 1):
        pantalla.nota(f"{n}. {config.METODOS_PAGO[clave]}")
    metodo = metodos[entrada.elegir_numero(len(metodos), "Medio de pago: ") - 1]
    try:
        return pagos.comprar_en_linea(con, sesion, carrito, metodo, _datos_de_pago(metodo))
    except ErrorPago as e:
        pantalla.error(e)
        if intentos <= 1 or not entrada.confirmar("¿Intentar con otro medio de pago?"):
            raise OperacionCancelada("No se registró la compra ni se descontó stock.") from None
        return _pagar(con, sesion, carrito, intentos - 1)


def comprar(con, sesion):
    """Compra en línea desde la consola: elegir productos, revisar el carrito, pagar y ver el recibo."""
    pantalla.titulo("COMPRAR EN LA TIENDA")
    pantalla.nota(CANCELAR)
    pantalla.nota(f"Puede comprar hasta {config.MAX_UNIDADES_POR_PRODUCTO_EN_LINEA} unidades de cada producto. Los equipos de "
                  f"más de {dinero.formatear(config.MONTO_MAXIMO_COMPRA_EN_LINEA)} se cotizan por WhatsApp "
                  f"({empresa.EMPRESA['whatsapp']}).")
    carrito = {}
    while _agregar_producto(con, carrito):
        pass
    if not carrito:
        return pantalla.aviso("No agregó productos.")
    lineas, totales = pagos.validar_carrito_en_linea(con, carrito)
    pantalla.mostrar_carrito(lineas, totales)
    if not entrada.confirmar(f"¿Pagar {dinero.formatear(totales['total'])} ahora?"):
        raise OperacionCancelada("Su carrito no se guardó.")
    venta = _pagar(con, sesion, carrito)
    pantalla.mostrar_boleta(ventas.obtener_venta(con, venta["venta_id"], sesion.cliente_id), empresa.datos())
    registrar(con, sesion, "COMPRA_EN_LINEA", f"venta={venta['venta_id']} total={venta['total']} "
                                              f"operacion={venta['codigo_operacion']}",
              f"Pago aprobado. Código de operación {venta['codigo_operacion']}.")
