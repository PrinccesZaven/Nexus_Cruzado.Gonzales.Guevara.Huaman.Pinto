"""Entradas de consola: preguntas al usuario con validación.

Propósito: pedir un dato, validarlo con el modelo y volver a preguntar si está mal.

Recursión: si el dato no es válido, la función se llama a sí misma con un intento menos.
Al agotar los intentos (config.MAX_INTENTOS_POR_DATO) la operación se cancela, así un error
repetido no deja al usuario atrapado y la recursión nunca pasa de 5 niveles.

Convención: dejar el dato vacío y presionar Enter cancela la operación.
"""
from modelo import config, validaciones
from modelo.errores import ErrorValidacion, OperacionCancelada
from vista.consola.pantallas import aviso, error

INTENTOS = config.MAX_INTENTOS_POR_DATO


def etiqueta(texto, rango):
    """Texto de una pregunta con su límite visible, por ejemplo "Nombre completo (5 a 50 caracteres con espacios): "."""
    return f"{texto} ({rango[0]} a {rango[1]} caracteres con espacios): "


def rango_soles(rango):
    """Texto de un rango en céntimos como soles, por ejemplo "S/ 1.00 a S/ 50,000.00"."""
    return f"{config.MONEDA} {rango[0] / 100:,.2f} a {config.MONEDA} {rango[1] / 100:,.2f}"


def limite_ceros(clave):
    """Texto del máximo de ceros de un campo numérico, por ejemplo "máximo 1 cero"."""
    maximo = config.MAX_CEROS[clave]
    return f"máximo {maximo} {'cero' if maximo == 1 else 'ceros'}"


def _otra_vez(mensaje_error, intentos):
    """Informa el error y decide si queda otro intento; si no, cancela la operación."""
    error(mensaje_error)
    if intentos <= 1:
        raise OperacionCancelada(f"Se agotaron los {INTENTOS} intentos para ese dato.")
    if intentos <= 3:
        aviso("Le queda 1 intento." if intentos == 2 else f"Le quedan {intentos - 1} intentos.")


def pedir(mensaje, validador, opcional=False, intentos=INTENTOS):
    """Pide un dato y lo valida, reintentando de forma recursiva.

    Entradas: texto de la pregunta, función validadora del modelo, si el dato es opcional y
    los intentos restantes.
    Salidas: el dato validado, o None si es opcional y se dejó vacío.
    Errores: OperacionCancelada si se deja vacío un dato obligatorio o se agotan los intentos.
    """
    texto = input(mensaje)
    if not texto.strip():
        if opcional:
            return None
        raise OperacionCancelada()
    try:
        return validador(texto)
    except ErrorValidacion as e:
        _otra_vez(e, intentos)
        return pedir(mensaje, validador, opcional, intentos - 1)


def pedir_opcional(mensaje, validador):
    """Pide un dato que se puede omitir presionando Enter."""
    return pedir(mensaje, validador, opcional=True)


def pedir_clave(mensaje="Contraseña: ", intentos=INTENTOS):
    """Pide una contraseña. Se muestra mientras se escribe, para que el usuario vea lo que digita.

    Una contraseña de más de 64 caracteres se rechaza antes de procesarla.
    """
    clave = input(mensaje)
    if not clave:
        raise OperacionCancelada()
    if len(clave) > config.CLAVE_LONGITUD[1]:
        _otra_vez(f"La contraseña no puede superar {config.CLAVE_LONGITUD[1]} caracteres.", intentos)
        return pedir_clave(mensaje, intentos - 1)
    return clave


def pedir_clave_nueva(usuario="", intentos=INTENTOS):
    """Pide una contraseña nueva dos veces y la valida; reintenta de forma recursiva.

    Salidas: la contraseña validada.
    """
    if intentos == INTENTOS:
        minimo, maximo = config.CLAVE_LONGITUD
        print(f"La contraseña debe tener de {minimo} a {maximo} caracteres, con minúsculas, mayúsculas y números.")
    clave = pedir_clave("Nueva contraseña: ")
    try:
        validaciones.validar_clave_nueva(clave, usuario)
    except ErrorValidacion as e:
        _otra_vez(e, intentos)
        return pedir_clave_nueva(usuario, intentos - 1)
    if pedir_clave("Repita la contraseña: ") != clave:
        _otra_vez("Las contraseñas no coinciden.", intentos)
        return pedir_clave_nueva(usuario, intentos - 1)
    return clave


def pedir_entero(mensaje, minimo, maximo, campo="El número"):
    """Pide un número entero dentro de un rango."""
    return pedir(mensaje, lambda t: validaciones.validar_entero(t, minimo, maximo, campo))


def pedir_monto(mensaje, campo="El monto", rango=config.MONTO_PRODUCTO):
    """Pide un monto en soles y lo devuelve en céntimos."""
    return pedir(mensaje, lambda t: validaciones.validar_monto(t, campo, rango))


def pedir_opcion(mensaje, opciones, intentos=INTENTOS):
    """Pide una opción de una lista cerrada; un Enter vacío cuenta como intento fallido.

    Salidas: la opción elegida en mayúsculas.
    """
    texto = input(mensaje)
    try:
        return validaciones.validar_opcion(texto, opciones)
    except ErrorValidacion as e:
        _otra_vez(e, intentos)
        return pedir_opcion(mensaje, opciones, intentos - 1)


def pedir_en_pagina(mensaje, pag, elegir=True):
    """Pide qué hacer en una página de una lista: S (siguiente), A (anterior), 0 (salir) o un N°.

    Entradas: el texto de la pregunta, la página (modelo.paginacion.paginar) y si se puede elegir
    un elemento por su número (solo los de esta página: del «desde» al «hasta»).
    Salidas: "S", "A", 0 o el número elegido.
    """
    pasos = tuple(texto for texto, ok in (("S", pag["pagina"] < pag["paginas"]), ("A", pag["pagina"] > 1)) if ok)

    def validar(texto):
        """Acepta un paso de página permitido, 0 o un número de la página."""
        t = validaciones.normalizar_texto(texto).upper()
        if t in pasos or t == "0":
            return t if t in pasos else 0
        if elegir and pag["total"]:
            return validaciones.validar_entero(t, pag["desde"], pag["hasta"], "El número")
        raise ErrorValidacion("Escriba " + ", ".join(pasos + ("0",)) + ".")
    return pedir(mensaje, validar)


def confirmar(mensaje):
    """Pregunta Sí o No. Salidas: True si responde S."""
    return pedir_opcion(f"{mensaje} (S/N): ", ("S", "N")) == "S"


def elegir_numero(cantidad, mensaje="Elija el número: "):
    """Pide un número de la lista mostrada (de 1 a cantidad)."""
    return pedir_entero(mensaje, 1, cantidad, "La opción")


def pedir_documento():
    """Pide el tipo (DNI o RUC) y el número de documento.

    Salidas: tupla (tipo, número validado).
    """
    print("Tipo de documento: 1. DNI (persona)   2. RUC (empresa)")
    tipo = "DNI" if pedir_opcion("Opción: ", ("1", "2")) == "1" else "RUC"
    digitos = 8 if tipo == "DNI" else 11
    return tipo, pedir(f"N° de {tipo} ({digitos} dígitos, {limite_ceros(tipo)}): ",
                       lambda t: validaciones.validar_documento(tipo, t))
