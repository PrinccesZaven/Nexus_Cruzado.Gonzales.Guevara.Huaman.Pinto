"""Pantallas de consola: todo lo que se imprime en la terminal.

Propósito: dar formato a los datos que entrega el controlador (catálogo, carrito, boleta,
trabajos, informes, portal del cliente). Estas funciones no piden datos ni consultan la base.

Recursión: el árbol de categorías y la línea de tiempo de un equipo se imprimen con funciones
que se llaman a sí mismas, un nivel o una etapa por llamada.
"""
from datetime import datetime
from decimal import Decimal

from modelo import config, dinero
from vista.formato import ESTADOS, ahorro, disponibilidad, soles as S

ANCHO = 70
MARCAS_ETAPA = {"hecha": "[x]", "actual": "[>]", "pendiente": "[ ]"}


def separador(caracter="="):
    """Imprime una línea del ancho de la pantalla."""
    print(caracter * ANCHO)


def titulo(texto):
    """Imprime un título centrado entre dos líneas."""
    print()
    separador()
    print(texto.center(ANCHO))
    separador()


def encabezado_empresa(empresa, subtitulo=None):
    """Imprime el nombre, el eslogan, el lema y la ciudad de la empresa, y opcionalmente un subtítulo.

    Entradas: datos de la empresa (los entrega el controlador desde modelo/empresa.py).
    """
    print()
    separador()
    for texto in (empresa["nombre"].upper(), empresa["eslogan"], empresa["lema"], empresa["ciudad"]):
        print(texto.center(ANCHO))
    if subtitulo:
        print(subtitulo.center(ANCHO))
    separador()


def menu_acceso():
    """Opciones de la primera pantalla: personal, cliente, crear cuenta y contacto."""
    print("1. Soy del personal de Nexus Digital\n2. Soy cliente: iniciar sesión\n"
          "3. Soy cliente: crear mi cuenta\n4. Contacto, tiendas y horario\n0. Salir")


def nota(texto):
    """Texto de ayuda sin marca (indicaciones antes de pedir datos)."""
    print(texto)


def lista_numerada(titulo_lista, textos, columnas=3, inicio=0):
    """Imprime un título y una lista numerada repartida en columnas (para listas como las marcas)."""
    print(titulo_lista)
    celdas = [f"{n:>3}. {recorte(texto, 18):<18}" for n, texto in enumerate(textos, inicio + 1)]
    for i in range(0, len(celdas), columnas):
        print("  ".join(celdas[i:i + columnas]).rstrip())


def mostrar_contacto(empresa):
    """Contacto, tiendas, horario, servicios, recojo, envíos, redes y políticas de la empresa."""
    titulo("CONTACTO Y TIENDAS")
    print(f"{empresa['razon_social']}: {empresa['eslogan']}. {empresa['lema']}.")
    separador("-")
    print("Tiendas:")
    for direccion in empresa["tiendas"]:
        print(f"  - {direccion}")
    print("Horario:")
    for dias, horas in empresa["horario"]:
        print(f"  - {dias}: {horas}")
    print(f"Teléfonos: {empresa['telefonos_texto']}   WhatsApp: {empresa['whatsapp']}")
    print(f"Correo:    {empresa['correo']}")
    print(f"Web:       {empresa['sitio_web']}")
    separador("-")
    print("Servicios:")
    for servicio in empresa["servicios"]:
        print(f"  - {servicio}")
    print("Recojo sin costo en tienda:")
    for n, requisito in enumerate(empresa["requisitos_recojo"], 1):
        print(f"  {n}. {requisito}")
    print(f"Envíos a todo el Perú con {', '.join(empresa['agencias_envio'])} (el envío lo paga el cliente).")
    print("Redes:")
    for red, url in empresa["redes"]:
        print(f"  - {red}: {url}")
    separador()


def despedida():
    """Mensaje al cerrar el programa."""
    print("Hasta luego.")


def exito(texto):
    """Mensaje de operación exitosa."""
    print(f"[OK] {texto}")


def error(texto):
    """Mensaje de error que explica qué corregir."""
    print(f"[!] {texto}")


def aviso(texto):
    """Mensaje informativo o de advertencia."""
    print(f"[Aviso] {texto}")


def menu(titulo_menu, opciones, salidas):
    """Imprime un menú numerado.

    Entradas: título, lista de textos de opciones y lista de pares (tecla, texto) para salir o volver.
    """
    titulo(titulo_menu)
    for n, texto in enumerate(opciones, 1):
        print(f"{n}. {texto}")
    for tecla, texto in salidas:
        print(f"{tecla}. {texto}")


def recorte(texto, ancho):
    """Recorta un texto largo y le agrega puntos suspensivos."""
    return texto if len(texto) <= ancho else texto[:ancho - 1] + "…"


def porcentaje(margen):
    """Muestra un margen Decimal con un decimal como máximo ("18.1 %")."""
    return dinero.formatear_porcentaje(margen.quantize(Decimal("0.001")))


def mostrar_arbol_categorias(arbol, prefijo=""):
    """Imprime recursivamente el árbol de categorías con líneas de conexión.

    Entradas: lista de nodos con "hijos" y "productos_rama".
    """
    for i, nodo in enumerate(arbol):
        ultimo = i == len(arbol) - 1
        print(f"{prefijo}{'└── ' if ultimo else '├── '}{nodo['nombre']} ({nodo['productos_rama']})")
        mostrar_arbol_categorias(nodo["hijos"], prefijo + ("    " if ultimo else "│   "))


def pie_de_pagina(pag, elegir=False):
    """Línea con la posición en la lista y cómo cambiar de página (listas de 15 en 15).

    Entradas: la página de modelo.paginacion.paginar y si el usuario elige un número de la lista.
    """
    if not pag["total"]:
        return
    print(f"Mostrando {pag['desde']} a {pag['hasta']} de {pag['total']}"
          + (f" · página {pag['pagina']} de {pag['paginas']}" if pag["paginas"] > 1 else ""))
    if pag["paginas"] > 1:
        pasos = [texto for texto, ok in (("S = página siguiente", pag["pagina"] < pag["paginas"]),
                                         ("A = página anterior", pag["pagina"] > 1)) if ok]
        print(", ".join(pasos) + (f". Elija un N° del {pag['desde']} al {pag['hasta']}." if elegir else "."))


def mostrar_categorias_numeradas(categorias, inicio=0):
    """Lista numerada de categorías con sangría según su nivel, para elegir una."""
    print()
    for n, c in enumerate(categorias, inicio + 1):
        detalle = "agrupa otras: elija una de abajo" if c.get("tiene_hijos") else \
            f"margen sugerido {c['margen_recomendado_pb'] / 100:.0f} %"
        print(f"{n:>3}. {'   ' * c['nivel']}{c['nombre']:<24} ({detalle})")


def mostrar_catalogo(productos, con_costos=False, inicio=0):
    """Catálogo numerado del personal; con costos y márgenes si se pide."""
    titulo("CATÁLOGO DE PRODUCTOS")
    if not productos:
        return print("No hay productos registrados.")
    print(f"{'N°':>3}  {'Producto':<26} {'Marca':<14} {'Precio':>12}  Stock")
    separador("-")
    for n, p in enumerate(productos, inicio + 1):
        print(f"{n:>3}  {recorte(p['nombre'], 26):<26} {recorte(p['marca'] or '-', 14):<14} "
              f"{S(p['precio_centimos']):>12}  {p['stock'] or 'AGOTADO'}")
        if con_costos:
            print(f"{'':>5}costo {S(p['costo_centimos'])}, margen "
                  f"{porcentaje(dinero.margen_real(p['costo_centimos'], p['precio_centimos']))}")
    separador()


def _sellos(p):
    """Oferta y colección Gamers de un producto en una línea corta (vacía si no tiene)."""
    partes = []
    if p["precio_antes_centimos"]:
        partes.append(f"OFERTA {ahorro(p['precio_antes_centimos'], p['precio_centimos'])}, antes {S(p['precio_antes_centimos'])}")
    if p["gamer"]:
        partes.append("GAMERS")
    return " | ".join(partes)


def mostrar_tienda(productos, categoria=None, enlace=None):
    """Catálogo para el cliente: marca, precio, ofertas y disponibilidad, sin costos ni stock exacto.

    Entradas: productos, nombre de la categoría elegida y enlace a esa sección de la tienda web.
    """
    titulo(f"TIENDA: {categoria.upper()}" if categoria else "TIENDA NEXUS DIGITAL")
    if not productos:
        return print("No hay productos en esta categoría.")
    print(f"{'Producto':<30} {'Marca':<14} {'Precio':>12}  Disponibilidad")
    separador("-")
    for p in productos:
        print(f"{recorte(p['nombre'], 30):<30} {recorte(p['marca'] or '-', 14):<14} {S(p['precio_centimos']):>12}  "
              f"{disponibilidad(p['stock'])}")
        if _sellos(p):
            print(f"{'':>4}{_sellos(p)}")
    separador()
    if enlace:
        print(f"Vea esta sección en la tienda web: {enlace}")


def mostrar_tienda_numerada(productos, carrito, inicio=0):
    """Productos disponibles numerados para que el cliente elija qué comprar (sin costos)."""
    titulo("PRODUCTOS DISPONIBLES")
    print(f"{'N°':>3}  {'Producto':<34} {'Precio':>12}  {'Disponibilidad':<17} Carrito")
    separador("-")
    for n, p in enumerate(productos, inicio + 1):
        oferta = "*" if p["precio_antes_centimos"] else " "
        print(f"{n:>3}  {recorte(p['nombre'], 34):<34} {S(p['precio_centimos']):>12}{oferta} {disponibilidad(p['stock']):<17} "
              f"{carrito.get(p['id'], '')}")
    print("* Oferta: precio rebajado, como en «Ofertas Limitadas» de la tienda web.")
    separador()


def mostrar_recomendacion(costo, categoria, sugerencias):
    """Muestra los tres precios sugeridos y la opción de escribir otro."""
    titulo("RECOMENDACIÓN DE PRECIO DE VENTA")
    print(f"Costo de adquisición por unidad: {S(costo)}\nCategoría: {categoria['ruta']}\n"
          "Margen = ganancia / precio de venta. Precios con IGV incluido,\n"
          "redondeados a un precio comercial terminado en .90.")
    separador("-")
    for n, (clave, etiqueta) in enumerate((("minimo", "Mínimo"), ("recomendado", "Recomendado"), ("premium", "Premium")), 1):
        d = sugerencias[clave]
        print(f"{f'{n}. {etiqueta}':<16} {S(d['precio']):>14}   gana {S(d['ganancia']):>12} por unidad ({porcentaje(d['margen'])})")
    print("4. Escribir otro precio")
    separador("-")


def _lineas(lineas):
    """Imprime las líneas de un carrito o boleta."""
    for l in lineas:
        print(f"{recorte(l['nombre'], 30):<30} {l['cantidad']:>4} x {S(l['precio_unitario']):>12} = {S(l['subtotal']):>13}")
    separador("-")


def _filas_totales(filas):
    """Imprime pares (texto, monto) alineados."""
    for texto, valor in filas:
        print(f"{texto:<44}{valor:>26}")


def mostrar_carrito(lineas, totales, falta=None):
    """Carrito con subtotal, descuento, total e IGV, y cuánto falta para el siguiente descuento."""
    titulo("CARRITO")
    _lineas(lineas)
    filas = [("Subtotal:", S(totales["subtotal"]))]
    if totales["descuento"]:
        texto = ("Descuento (limitado para no vender bajo costo):" if totales["descuento_limitado"]
                 else f"Descuento ({dinero.formatear_porcentaje(totales['porcentaje_descuento'])}):")
        filas.append((texto, "-" + S(totales["descuento"])))
    filas += [("TOTAL A PAGAR:", S(totales["total"])), ("  IGV (18 %) incluido:", S(totales["igv"]))]
    _filas_totales(filas)
    if falta:
        aviso(f"Faltan {S(falta[0])} para un descuento del {dinero.formatear_porcentaje(falta[1])}.")


def mostrar_boleta(boleta, empresa):
    """Boleta de venta con desglose de IGV (datos de ventas.obtener_venta y de la empresa)."""
    print()
    separador("*")
    for texto in (empresa["razon_social"], f"{empresa['eslogan']} - {empresa['lema']}", empresa["tiendas"][0],
                  f"Tel. {empresa['telefonos_texto']} - {empresa['dominio']}",
                  f"BOLETA DE VENTA N° {boleta['venta_id']:06d}"):
        print(texto.center(ANCHO))
    separador("*")
    atendido = "compra en línea del cliente" if boleta.get("canal") == "EN_LINEA" else boleta["vendedor"]
    print(f"Fecha:        {boleta['fecha']}\nCliente:      {boleta['cliente']}\n"
          f"{boleta['tipo_documento']}:          {boleta['numero_documento']}\nAtendido por: {atendido}")
    separador("-")
    _lineas(boleta["lineas"])
    filas = [("Subtotal:", S(boleta["subtotal"]))]
    if boleta["descuento"]:
        filas.append(("Descuento:", "-" + S(boleta["descuento"])))
    filas += [("TOTAL:", S(boleta["total"])), ("  Op. gravada:", S(boleta["base_imponible"])),
              ("  IGV (18 %):", S(boleta["igv"]))]
    _filas_totales(filas)
    if boleta.get("codigo_operacion"):
        separador("-")
        print("PAGO APROBADO".center(ANCHO))
        for texto, valor in (("Canal:", "Compra en línea" if boleta["canal"] == "EN_LINEA" else "Compra en tienda"),
                             ("Medio de pago:", boleta["detalle_pago"]), ("Operación:", boleta["codigo_operacion"])):
            print(f"{texto:<16}{valor:>{ANCHO - 16}}")
        if boleta["canal"] == "EN_LINEA":
            print("Pago simulado con fines académicos: no se cobró dinero real.".center(ANCHO))
            print("Recójala con su DNI físico, el número de pedido y esta boleta en:".center(ANCHO))
            for direccion in empresa["tiendas"]:
                print(direccion.center(ANCHO))
    separador("*")


def mostrar_linea_tiempo(etapas):
    """Imprime recursivamente las etapas de un equipo: [x] hecha, [>] actual, [ ] pendiente."""
    if not etapas:
        return
    etapa = etapas[0]
    print(f"     {MARCAS_ETAPA[etapa['situacion']]} {etapa['texto']}")
    mostrar_linea_tiempo(etapas[1:])


def mostrar_ordenes(ordenes, vacio="No hay trabajos de mantenimiento."):
    """Lista de trabajos del taller con cliente, equipo, falla, técnico y trabajo realizado."""
    if not ordenes:
        return print(vacio)
    for o in ordenes:
        celular = f"  (cel. {o['telefono_cliente']})" if o["telefono_cliente"] else ""
        print(f"Trabajo N° {o['id']:<5} {ESTADOS[o['estado']]:<20} Ingreso: {o['fecha_ingreso'][:16]}\n"
              f"   Cliente:     {o['cliente']}{celular}\n   Equipo:      {o['equipo']}\n"
              f"   Falla:       {o['falla_reportada']}\n"
              f"   Asignado a:  {o['tecnico'] or 'SIN ASIGNAR'}   Costo estimado: {S(o['costo_estimado_centimos'])}")
        if o["trabajo_realizado"]:
            print(f"   Realizado:   {o['trabajo_realizado']}  ({o['completado_en'][:16]})")
        separador("-")


def mostrar_equipos_cliente(equipos):
    """Equipos de un cliente con su línea de tiempo."""
    titulo("MIS EQUIPOS EN EL TALLER")
    if not equipos:
        return print("No ha dejado equipos para reparar.")
    for e in equipos:
        print(f"Trabajo N° {e['id']}: {e['equipo']}  (ingresó {e['fecha_ingreso'][:10]})\n   Falla: {e['falla_reportada']}")
        if e["estado"] == "CANCELADO":
            print("     Trabajo cancelado.")
        else:
            mostrar_linea_tiempo(e["etapas"])
        if e["trabajo_realizado"]:
            print(f"   Se hizo: {e['trabajo_realizado']}")
        separador("-")


def mostrar_resumen_cliente(nombre, r):
    """Resumen del portal del cliente."""
    titulo(f"MI CUENTA: {nombre.upper()}")
    for texto, valor in (("Compras realizadas", r["compras"]), ("Total comprado", S(r["total"])),
                         ("Ahorro por descuentos", S(r["ahorro"])), ("Equipos en el taller", r["equipos_en_taller"])):
        print(f"{texto + ':':<40}{valor:>30}")
    separador()


def mostrar_mis_compras(compras, inicio=0):
    """Compras de un cliente, numeradas para elegir una boleta."""
    titulo("MIS COMPRAS")
    if not compras:
        return print("Aún no tiene compras registradas.")
    for n, c in enumerate(compras, inicio + 1):
        print(f"{n:>3}. Boleta N° {c['id']:06d}   {c['fecha'][:16]}   {c['unidades']:>3} unid.   {S(c['total_centimos']):>14}")
    separador()


def mostrar_clientes(clientes, inicio=0):
    """Lista numerada de clientes para el administrador."""
    titulo("CLIENTES")
    if not clientes:
        return print("No hay clientes registrados.")
    for n, c in enumerate(clientes, inicio + 1):
        cuenta = "con cuenta" if c["cuenta_id"] else "sin cuenta"
        print(f"{n:>3}. {recorte(c['nombre'], 28):<28} {c['tipo_documento']} {c['numero_documento']:<11} "
              f"{c['compras']:>3} compras {S(c['total']):>14}  {cuenta}")
    separador()


def mostrar_resumen(r, ultimas):
    """Informe de gestión del administrador."""
    titulo("INFORME DE GESTIÓN")
    for texto, valor in (("Ventas registradas", r["ventas_registradas"]), ("Ingresos (con IGV)", S(r["ingresos"])),
                         ("Descuentos otorgados", S(r["descuentos_otorgados"])),
                         ("Costo de lo vendido", S(r["costo_de_lo_vendido"])), ("Ganancia bruta", S(r["ganancia_bruta"])),
                         ("Compras a proveedores", r["compras_registradas"]),
                         ("Invertido en compras", S(r["invertido_en_compras"])), ("Clientes registrados", r["clientes"]),
                         ("Clientes con cuenta", r["clientes_con_cuenta"]),
                         ("Trabajos de mantenimiento abiertos", r["ordenes_servicio_abiertas"])):
        print(f"{texto + ':':<40}{valor:>30}")
    separador("-")
    print("Más vendidos:")
    for nombre, unidades in r["mas_vendidos"] or [("Aún no hay ventas", "-")]:
        print(f"  - {nombre}: {unidades}")
    print(f"Stock bajo (hasta {config.STOCK_MINIMO_ALERTA} unidades):")
    for nombre, stock in r["stock_bajo"] or [("Ninguno", "-")]:
        print(f"  - {nombre}: {stock or 'AGOTADO'}")
    separador("-")
    print("Últimas ventas:")
    for v in ultimas:
        print(f"  #{v['id']:06d}  {v['fecha']}  {recorte(v['cliente'], 20):<20} {S(v['total_centimos']):>14}")
    if not ultimas:
        print("  Aún no hay ventas.")
    separador()


def _soles(monto):
    """Muestra un monto que ya viene en soles (float) desde el historial."""
    return f"{config.MONEDA} {monto:,.2f}"


def _cabecera_historial(texto, ruta, vacio, hay_datos):
    """Título del historial con la ruta del JSON."""
    titulo(texto)
    print(f"Historial completo, actualizado automáticamente en:\n  {ruta}")
    separador("-")
    if not hay_datos:
        print(vacio)


def mostrar_historial_ventas(ventas, ruta):
    """Historial de ventas, las más recientes primero (una página de 15)."""
    _cabecera_historial("HISTORIAL DE VENTAS (más recientes primero)", ruta, "Aún no hay ventas registradas.", ventas)
    for v in ventas:
        c = v["cliente"]
        print(f"#{v['venta_id']:06d}  {v['fecha']}  Vendedor: {v['vendedor']}\n"
              f"   Cliente: {c['nombre']} ({c['tipo_documento']} {c['numero_documento']})")
        for l in v["productos"]:
            print(f"     - {recorte(l['producto'], 28):<28} {l['cantidad']:>3} x {_soles(l['precio_unitario']):>12}")
        print(f"   Total: {_soles(v['total'])}   Ganancia: {_soles(v['ganancia'])}"
              + (f"   (descuento {_soles(v['descuento'])})" if v["descuento"] else ""))
        separador("-")


def mostrar_historial_compras(compras, ruta):
    """Historial de compras al proveedor, las más recientes primero."""
    _cabecera_historial("HISTORIAL DE COMPRAS AL PROVEEDOR (más recientes primero)", ruta,
                        "Aún no hay compras registradas.", compras)
    for c in compras:
        print(f"#{c['compra_id']:<5} {c['fecha']}  {recorte(c['proveedor'], 22)}  (por {c['registrado_por']})\n"
              f"       {recorte(c['producto'], 28):<28} {c['cantidad']:>4} x {_soles(c['costo_unitario']):>12} = "
              f"{_soles(c['total']):>14}")
    separador()


def mostrar_trabajadores(trabajadores, inicio=0):
    """Lista numerada de técnicos con su estado de cuenta."""
    titulo("TRABAJADORES DE NEXUS DIGITAL")
    if not trabajadores:
        print("No hay trabajadores registrados.")
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for n, t in enumerate(trabajadores, inicio + 1):
        estado = f"BLOQUEADO hasta {t['bloqueado_hasta'][11:16]}" if (t["bloqueado_hasta"] or "") > ahora else "activa"
        print(f"{n:>3}. {t['nombre']:<26} usuario: {t['usuario']:<16} pendientes: {t['pendientes']}\n"
              f"      Cuenta {estado}, último acceso: {t['ultimo_acceso'] or 'nunca'}")
    separador()


CAMPOS_EDITABLES = (("nombre", "Nombre"), ("categoria", "Categoría"), ("marca", "Marca"),
                    ("proveedor", "Proveedor habitual"), ("descripcion", "Descripción"), ("gamer", "Colección Gamers"))


def mostrar_ficha_editable(datos, cambiados):
    """Datos actuales de un producto en edición, numerados para elegir cuál cambiar.

    Entradas: diccionario con los valores a mostrar (textos) y el conjunto de campos ya cambiados,
    que se marcan con un asterisco.
    """
    titulo("EDITAR PRODUCTO")
    for n, (clave, nombre) in enumerate(CAMPOS_EDITABLES, 1):
        marca = "*" if clave in cambiados else " "
        print(f"{n:>3}.{marca}{nombre:<20} {datos[clave]}")
    separador("-")
    print("  S. Guardar cambios    0. Salir sin guardar" + ("    (* = cambiado)" if cambiados else ""))


def mostrar_eliminacion(tipo, r, estados_cerrados):
    """Explica qué se deshará al eliminar un registro del historial, antes de confirmar.

    Entradas: tipo ("ventas", "compras" o "trabajos"), la fila del registro y los estados de
    trabajo que se pueden eliminar.
    Salidas: el motivo por el que no se puede eliminar, o None si se puede.
    """
    separador("-")
    if tipo == "ventas":
        print(f"Venta N° {r['id']}  {r['fecha'][:16]}  Cliente: {r['cliente']}  Total: {S(r['total_centimos'])}")
        print("Al eliminarla:")
        for l in r["lineas"]:
            print(f"  - vuelven {l['cantidad']} u. de {recorte(l['producto'], 30)} (stock {l['stock']} -> {l['stock'] + l['cantidad']})")
        print("  - se borran también su pago y su boleta")
        return None
    if tipo == "compras":
        print(f"Compra N° {r['id']}  {r['fecha'][:16]}  {r['producto']}\n"
              f"  Proveedor: {r['proveedor']}   {r['cantidad']} u. a {S(r['costo_unitario_centimos'])}")
        if r["stock"] < r["cantidad"]:
            return (f"Solo quedan {r['stock']} unidades y esta compra trajo {r['cantidad']}: "
                    "el resto ya se vendió, así que no se puede eliminar.")
        print(f"Al eliminarla: stock {r['stock']} -> {r['stock'] - r['cantidad']} y el costo promedio se recalcula.")
        return None
    print(f"Trabajo N° {r['id']}  {ESTADOS[r['estado']]}  Cliente: {r['cliente']}  Equipo: {r['equipo']}")
    if r["estado"] not in estados_cerrados:
        return "El trabajo sigue abierto: cancélelo o entréguelo primero en Servicio técnico."
    return None


def mostrar_historial_trabajos(trabajos, ruta):
    """Historial de trabajos del taller, los más recientes primero."""
    _cabecera_historial("HISTORIAL DE TRABAJOS DEL TALLER (más recientes primero)", ruta,
                        "Aún no se recibieron equipos en el taller.", trabajos)
    for t in trabajos:
        print(f"#{t['trabajo_id']:<5} {t['fecha_ingreso'][:16]}  {ESTADOS[t['estado']]:<20} {recorte(t['cliente'], 24)}\n"
              f"       {recorte(t['equipo'], 40)}  (técnico: {t['trabajador']})")
    separador()


def mostrar_reglas(grupo, filas):
    """Reglas de validación de un grupo de campos: cada campo con sus propias reglas y ejemplos."""
    titulo(f"REGLAS DE VALIDACIÓN: {grupo.upper()}")
    for _, campo, funcion, reglas, acepta, rechaza in filas:
        print(f"{campo}  ({funcion})")
        for regla in reglas:
            print(f"   - {regla}")
        print(f"   Se acepta: {acepta}\n   Se rechaza: {rechaza}")
        separador("-")
