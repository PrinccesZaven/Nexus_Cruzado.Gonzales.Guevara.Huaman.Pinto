"""Piezas comunes de los menús de consola.

Propósito: ejecutar cada opción con el manejo de errores y permisos en un solo lugar, y
registrar cada operación en el log y en el historial JSON.
"""
import sqlite3

from modelo import clientes, config, empresa, paginacion, reportes, validaciones as v
from modelo.errores import ErrorAutenticacion, ErrorNegocio, ErrorPermiso, ErrorValidacion, OperacionCancelada
from modelo.registro import registrar_evento
from vista.consola import entradas as entrada, pantallas as pantalla

CANCELAR = "(Deje el dato vacío y presione Enter para cancelar)"


def protegido(accion, con, sesion, permiso=None):
    """Ejecuta una opción del menú controlando permisos y errores.

    Ningún error detiene el programa: se muestra un mensaje claro y se vuelve al menú.
    Los errores técnicos se guardan en el log sin mostrar detalles internos.
    """
    try:
        if permiso and not sesion.puede(permiso):
            raise ErrorPermiso()
        accion(con, sesion)
    except ErrorPermiso:
        pantalla.error("Su usuario no tiene permiso para esta opción.")
        registrar_evento("ACCESO_DENEGADO", f"permiso={permiso}", sesion.usuario)
    except OperacionCancelada as e:
        pantalla.aviso(f"Operación cancelada. {e}".strip())
    except (ErrorNegocio, ErrorAutenticacion, ErrorValidacion) as e:
        pantalla.error(e)
    except (sqlite3.Error, OSError) as e:
        pantalla.error("La base de datos rechazó los datos por una regla de integridad."
                       if isinstance(e, sqlite3.IntegrityError) else
                       "Ocurrió un error al guardar o leer los datos. Intente nuevamente.")
        registrar_evento("ERROR", e, sesion.usuario)


def ver_contacto(con, sesion=None):
    """Muestra el contacto, las tiendas, el horario y los servicios (datos de modelo/empresa.py)."""
    pantalla.mostrar_contacto(empresa.datos())


def paginas(elementos, mostrar, mensaje=None):
    """Muestra una lista de 15 en 15 y deja pasar de página con S (siguiente) y A (anterior).

    Entradas: la lista completa; mostrar(lote, inicio), que imprime los elementos de la página
    numerados desde inicio + 1; y, si el usuario debe elegir uno, el texto de la pregunta.
    Salidas: el elemento elegido, o None si escribe 0 (o si solo se estaba viendo la lista).
    Decisión: un ciclo y no recursión, como los menús, porque el usuario puede ir y volver entre
    páginas muchas veces.
    """
    numero = 1
    while True:
        pag = paginacion.paginar(elementos, numero)
        mostrar(pag["elementos"], pag["inicio"])
        pantalla.pie_de_pagina(pag, elegir=mensaje is not None)
        if mensaje is None and pag["paginas"] == 1:
            return None
        respuesta = entrada.pedir_en_pagina(mensaje or "S, A o 0 para volver: ", pag, elegir=mensaje is not None)
        if respuesta in ("S", "A"):
            numero += 1 if respuesta == "S" else -1
        else:
            return elementos[respuesta - 1] if respuesta else None


def elegir_opcion(cantidad, salidas):
    """Pide una opción de menú; si se agotan los intentos devuelve None para volver a mostrar el menú."""
    try:
        return entrada.pedir_opcion("Opción: ", tuple(map(str, range(1, cantidad + 1))) + tuple(salidas))
    except OperacionCancelada:
        return None


def menu(con, sesion, titulo, opciones, permiso):
    """Submenú genérico: muestra opciones (texto, función) hasta que el usuario elige 0.

    Decisión: los menús usan un ciclo y no recursión, porque una sesión larga podría
    acumular cientos de llamadas y superar el límite de recursión de Python.
    """
    while True:
        pantalla.menu(titulo, [texto for texto, _ in opciones], [("0", "Volver")])
        op = elegir_opcion(len(opciones), ("0",))
        if op == "0":
            return
        if op:
            protegido(opciones[int(op) - 1][1], con, sesion, permiso)


def actualizar_historial(con):
    """Reescribe el historial JSON; si falla, avisa sin deshacer la operación ya guardada."""
    try:
        reportes.actualizar_historial_json(con, config.RUTA_HISTORIAL_JSON)
    except OSError as e:
        pantalla.aviso(f"No se pudo actualizar el historial JSON ({e.strerror}). Se intentará en la próxima operación.")
        registrar_evento("ERROR_HISTORIAL", e)


def registrar(con, sesion, evento, detalle, mensaje):
    """Pasos que siguen a toda operación exitosa: log, historial JSON y mensaje al usuario."""
    registrar_evento(evento, detalle, sesion.usuario)
    actualizar_historial(con)
    pantalla.exito(mensaje)


def identificar_cliente(con, sesion):
    """Busca al cliente por su documento; si es nuevo, pide sus datos y lo registra.

    Salidas: la fila del cliente.
    """
    tipo, numero = entrada.pedir_documento()
    cliente = clientes.buscar_cliente(con, tipo, numero)
    if cliente:
        pantalla.exito(f"Cliente: {cliente['nombre']}")
        return cliente
    pantalla.aviso("Cliente nuevo: registre sus datos.")
    nombre = entrada.pedir(entrada.etiqueta("Nombre completo", config.NOMBRE_PERSONA_LONGITUD) if tipo == "DNI"
                           else entrada.etiqueta("Razón social", config.RAZON_SOCIAL_LONGITUD),
                           lambda t: v.validar_nombre_cliente(tipo, t, numero))
    telefono = entrada.pedir_opcional("Celular (opcional, Enter para omitir): ", v.validar_telefono)
    cliente = clientes.registrar_cliente(con, tipo, numero, nombre, telefono)
    registrar_evento("CLIENTE_NUEVO", f"id={cliente['id']} tipo={tipo}", sesion.usuario)
    pantalla.exito(f"Cliente {nombre} registrado.")
    return cliente
