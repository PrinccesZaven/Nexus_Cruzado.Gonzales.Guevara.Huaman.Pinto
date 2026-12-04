"""Validación de todo lo que escribe el usuario.

Propósito: aceptar solo datos con el formato y los límites correctos, y rechazar cualquier
intento de inyección. Se usa una lista blanca: cada campo define qué caracteres acepta, en
lugar de intentar adivinar qué caracteres son peligrosos.

Entradas de cada función: el texto tal como lo escribió el usuario.
Salidas: el dato limpio (sin espacios de sobra) o el número convertido.
La longitud máxima se mide sobre el texto tal como se escribió, contando todos los espacios.
Errores: ErrorValidacion con un mensaje que explica cómo corregirlo.

Los límites (longitudes, rangos, prefijos) se leen de config.py. Varias reglas se comprueban
con funciones recursivas: dígitos repetidos, secuencias, cantidad de ceros, dígito verificador
del RUC, palabras de un nombre y reglas de contraseña.
"""
import re
import unicodedata
from datetime import date
from decimal import Decimal

from modelo import config
from modelo.dinero import soles_a_centimos
from modelo.errores import ErrorValidacion
from modelo.recursion import alguno, contar, primera_falla, racha_maxima, todos

LETRAS = "A-Za-zÁÉÍÓÚÜÑáéíóúüñ"
PATRONES = {
    "palabra": re.compile(rf"[{LETRAS}]+(?:['\-][{LETRAS}]+)?"),
    "razon_social": re.compile(rf"[{LETRAS}0-9][{LETRAS}0-9 .,&'\-]*"),
    "proveedor": re.compile(rf"[{LETRAS}0-9][{LETRAS}0-9 .,&\-]*"),
    "producto": re.compile(rf"[{LETRAS}0-9][{LETRAS}0-9 .,/+#()\-]*"),
    "texto": re.compile(rf"[{LETRAS}0-9][{LETRAS}0-9 .,;:()/#%¿?¡!+°\-]*"),
    "dni": re.compile(r"[0-9]{8}"),
    "ruc": re.compile(r"[0-9]{11}"),
    "telefono": re.compile(r"9[0-9]{8}"),
    "entero": re.compile(r"0|[1-9][0-9]{0,8}"),
    "monto": re.compile(r"(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{1,2})?"),
    "usuario": re.compile(r"[a-z][a-z0-9]*(?:[._][a-z0-9]+)*"),
    "busqueda": re.compile(rf"[{LETRAS}0-9 .,/+#()\-]*"),
    "tarjeta": re.compile(r"[0-9]{13,19}"),
    "vencimiento": re.compile(r"(0[1-9]|1[0-2])/([0-9]{2})"),
    "cvv": re.compile(r"[0-9]{3,4}"),
    "codigo_aprobacion": re.compile(r"[0-9]{6}"),
    "operacion": re.compile(r"[0-9]{6,12}"),
}
PESOS_RUC = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


def tiene_control(texto):
    """Indica si el texto tiene caracteres de control o invisibles (categorías Unicode Cc y Cf)."""
    return alguno(texto, lambda c: unicodedata.category(c) in ("Cc", "Cf"))


def normalizar_texto(texto):
    """Limpia un texto antes de validarlo.

    Entradas: texto escrito por el usuario.
    Salidas: texto en forma Unicode NFC, sin espacios al inicio ni al final y con un solo
    espacio entre palabras.
    Errores: si está ausente, supera 300 caracteres o tiene caracteres de control.
    """
    if texto is None or len(texto) > config.LONGITUD_TEXTO_MAXIMA:
        raise ErrorValidacion("La entrada está vacía o es demasiado larga.")
    texto = unicodedata.normalize("NFC", texto)
    if tiene_control(texto):
        raise ErrorValidacion("La entrada contiene caracteres no permitidos.")
    return " ".join(texto.split())


def _exigir_patron(clave, texto, mensaje):
    """Devuelve el texto si cumple el patrón completo; si no, lanza ErrorValidacion."""
    if not PATRONES[clave].fullmatch(texto):
        raise ErrorValidacion(mensaje)
    return texto


def _exigir_longitud(texto, rango, campo):
    """Comprueba que la longitud del texto, contando los espacios, esté dentro de (mínimo, máximo)."""
    minimo, maximo = rango
    if not minimo <= len(texto) <= maximo:
        raise ErrorValidacion(f"{campo} debe tener entre {minimo} y {maximo} caracteres, "
                              f"contando los espacios (tiene {len(texto)}).")
    return texto


def _limpiar_y_medir(texto, rango, campo):
    """Mide el texto tal como se escribió y después lo limpia.

    Decisión: el máximo se cuenta sobre el texto original, con todos sus espacios (también los
    repetidos y los de los extremos), igual que el límite del navegador. Así "Ana      Pérez"
    cuenta 14 caracteres y no 9. El mínimo se cuenta sobre el texto ya limpio, para que unos
    espacios no completen un nombre demasiado corto.
    Entradas: texto escrito, rango (mínimo, máximo) y nombre del campo para el mensaje.
    Salidas: el texto limpio.
    """
    if texto is None:
        raise ErrorValidacion("La entrada está vacía o es demasiado larga.")
    crudo = unicodedata.normalize("NFC", texto)
    if len(crudo) > rango[1]:
        _exigir_longitud(crudo, rango, campo)
    return _exigir_longitud(normalizar_texto(crudo), rango, campo)


def _exigir_sin_repeticiones(texto, campo):
    """Rechaza textos con un mismo carácter repetido más veces de lo permitido (como "Aaaana")."""
    if racha_maxima(texto) > config.MAX_REPETICIONES_SEGUIDAS:
        raise ErrorValidacion(f"{campo} repite un mismo carácter más de {config.MAX_REPETICIONES_SEGUIDAS} veces seguidas.")
    return texto


def _exigir_letras(texto, campo, minimo=config.MINIMO_LETRAS_EN_TEXTO):
    """Exige un mínimo de letras, para rechazar textos hechos solo de números o signos."""
    if contar(texto, str.isalpha) < minimo:
        raise ErrorValidacion(f"{campo} debe contener al menos {minimo} letras.")
    return texto


def signos_seguidos(texto):
    """Indica recursivamente si hay dos signos seguidos (como "--" o "'-"), típicos de una inyección."""
    if len(texto) < 2:
        return False
    signo = lambda c: not (c.isalnum() or c.isspace())
    return (signo(texto[0]) and signo(texto[1])) or signos_seguidos(texto[1:])


def _sin_tildes(texto):
    """Texto en minúsculas y sin tildes, para comparar nombres ("Teléfono" y "TELEFONO" son iguales)."""
    return "".join(c for c in unicodedata.normalize("NFD", texto.casefold()) if unicodedata.category(c) != "Mn")


def _palabras_con_letras(texto):
    """Palabras que contienen al menos una letra (no cuentan "2.0", "+" ni "1TB" sin letras)."""
    return [p for p in texto.split(" ") if alguno(p, str.isalpha)]


def _exigir_palabra_real(texto, campo):
    """Exige al menos una palabra de 3 letras seguidas, para rechazar textos como "S.A.C." o "A-1 B-2"."""
    if not re.search(rf"[{LETRAS}]{{3}}", texto):
        raise ErrorValidacion(f"{campo} debe tener al menos una palabra de 3 letras o más.")
    return texto


def _exigir_sin_signos_seguidos(texto, campo):
    """Rechaza dos signos seguidos (como "--", "'-" o ".,"), típicos de una inyección."""
    if signos_seguidos(texto):
        raise ErrorValidacion(f"{campo} no puede tener dos signos seguidos.")
    return texto


def _palabras_invalidas(palabras):
    """Recorre recursivamente las palabras de un nombre y devuelve la primera que no es válida.

    Entradas: lista de palabras.
    Salidas: la palabra inválida, o None si todas son válidas.
    """
    if not palabras:
        return None
    palabra, minimo, maximo = palabras[0], *config.PALABRA_LONGITUD
    conector = palabra.casefold() in config.CONECTORES_NOMBRE
    valida = PATRONES["palabra"].fullmatch(palabra) and (conector or minimo <= len(palabra) <= maximo)
    return _palabras_invalidas(palabras[1:]) if valida else palabra


def validar_nombre_persona(texto):
    """Valida el nombre completo de una persona.

    Reglas: de 5 a 50 caracteres contando los espacios; de 2 a 6 palabras con al menos nombre y apellido; cada palabra
    de 2 a 20 letras (se permiten conectores como "de" o "la", apóstrofo y guion internos);
    sin números ni símbolos; sin un carácter repetido más de 3 veces seguidas.
    Salidas: el nombre limpio, por ejemplo "María Núñez".
    """
    t = _limpiar_y_medir(texto, config.NOMBRE_PERSONA_LONGITUD, "El nombre")
    palabras = t.split(" ")
    minimo, maximo = config.NOMBRE_PERSONA_PALABRAS
    principales = contar(palabras, lambda p: p.casefold() not in config.CONECTORES_NOMBRE)
    if not (minimo <= len(palabras) <= maximo and principales >= minimo):
        raise ErrorValidacion(f"Escriba nombre y apellido (de {minimo} a {maximo} palabras).")
    invalida = _palabras_invalidas(palabras)
    if invalida:
        raise ErrorValidacion(f"«{invalida}» no es válido: cada palabra debe tener de {config.PALABRA_LONGITUD[0]} "
                              f"a {config.PALABRA_LONGITUD[1]} letras, sin números ni símbolos.")
    return _exigir_sin_repeticiones(t, "El nombre")


def tiene_forma_societaria(texto):
    """Indica si una razón social termina en una forma societaria peruana (S.A.C., S.R.L., E.I.R.L., ...)."""
    ultima = texto.split(" ")[-1].replace(".", "").upper()
    return ultima in config.FORMAS_SOCIETARIAS


def validar_razon_social(texto, ruc=""):
    """Valida la razón social de una empresa (cliente con RUC).

    Reglas propias de este campo:
    - de 3 a 60 caracteres contando los espacios;
    - solo letras, números, espacio y . , & ' - (empieza con letra o número);
    - al menos 3 letras y una palabra de 3 letras o más;
    - sin dos signos seguidos ni un carácter repetido más de 3 veces;
    - si el RUC empieza con 20 (empresa), debe terminar en su forma societaria: S.A., S.A.C.,
      S.A.A., S.R.L., E.I.R.L. o S.C.R.L. (con o sin puntos).
    """
    campo = "La razón social"
    t = _limpiar_y_medir(texto, config.RAZON_SOCIAL_LONGITUD, campo)
    _exigir_patron("razon_social", t, f"{campo} solo admite letras, números, espacios y . , & ' -")
    _exigir_letras(t, campo)
    _exigir_palabra_real(t, campo)
    _exigir_sin_signos_seguidos(t, campo)
    _exigir_sin_repeticiones(t, campo)
    if str(ruc).startswith("20") and not tiene_forma_societaria(t):
        raise ErrorValidacion("Una empresa con RUC 20 debe terminar su razón social en su forma societaria: "
                              "S.A., S.A.C., S.A.A., S.R.L., E.I.R.L. o S.C.R.L.")
    return t


def validar_proveedor(texto):
    """Valida el nombre del proveedor de un producto.

    Reglas propias de este campo:
    - de 3 a 50 caracteres contando los espacios;
    - solo letras, números, espacio y . , & - (sin apóstrofos ni barras);
    - al menos 3 letras y una palabra de 3 letras o más (no vale solo "S.A.C.");
    - no puede ser solo números;
    - sin dos signos seguidos ni un carácter repetido más de 3 veces.
    """
    campo = "El proveedor"
    t = _limpiar_y_medir(texto, config.PROVEEDOR_LONGITUD, campo)
    _exigir_patron("proveedor", t, f"{campo} solo admite letras, números, espacios y . , & -")
    _exigir_letras(t, campo)
    _exigir_palabra_real(t, campo)
    _exigir_sin_signos_seguidos(t, campo)
    return _exigir_sin_repeticiones(t, campo)


def validar_nombre_producto(texto, marca=None):
    """Valida el nombre de un producto.

    Reglas propias de este campo:
    - de 3 a 50 caracteres contando los espacios;
    - solo letras, números, espacio y . , / + # ( ) - (empieza con letra o número);
    - al menos 3 letras y una palabra de 3 letras o más (no vale solo un código como "A-12");
    - sin dos signos seguidos ni un carácter repetido más de 3 veces;
    - si tiene marca, el nombre debe incluirla y decir algo más que la marca, como en la tienda
      web ("Mouse gamer Teros TE-1211G"). Se compara sin mayúsculas ni tildes.
    Entradas: el texto y, si se eligió, el nombre de la marca.
    """
    campo = "El nombre del producto"
    t = _limpiar_y_medir(texto, config.PRODUCTO_LONGITUD, campo)
    _exigir_patron("producto", t, f"{campo} solo admite letras, números, espacios y . , / + # ( ) -")
    _exigir_letras(t, campo)
    _exigir_palabra_real(t, campo)
    _exigir_sin_signos_seguidos(t, campo)
    _exigir_sin_repeticiones(t, campo)
    if marca:
        nombre, de_marca = _sin_tildes(t), _sin_tildes(marca)
        if de_marca not in nombre:
            raise ErrorValidacion(f"El nombre del producto debe incluir su marca ({marca}), "
                                  f"como en la tienda web: «{marca} …».")
        if nombre == de_marca:
            raise ErrorValidacion("El nombre del producto debe decir algo más que la marca (tipo o modelo).")
    return t


def validar_descripcion(texto, nombre_producto=None):
    """Valida la descripción opcional de un producto.

    Reglas propias de este campo:
    - vacía es válida (la descripción es opcional);
    - de 10 a 200 caracteres contando los espacios (cada salto de línea cuenta como uno);
    - letras, números y signos de puntuación comunes;
    - al menos 2 palabras y 3 letras;
    - sin enlaces (http, www): el enlace a la web lo pone el sistema;
    - sin un carácter repetido más de 3 veces;
    - distinta del nombre del producto (debe agregar información).
    Salidas: la descripción limpia, o None si se dejó vacía.
    """
    if texto is None or not texto.strip():
        return None
    campo = "La descripción"
    t = _limpiar_y_medir(re.sub(r"\r\n|[\r\n\t]", " ", texto), config.DESCRIPCION_LONGITUD, campo)
    _exigir_patron("texto", t, f"{campo} solo admite letras, números y signos de puntuación comunes.")
    if re.search(r"https?|www\.", t, re.I):
        raise ErrorValidacion("La descripción no puede tener enlaces: el enlace a la tienda web lo agrega el sistema.")
    if len(_palabras_con_letras(t)) < 2:
        raise ErrorValidacion("La descripción debe tener al menos 2 palabras.")
    _exigir_letras(t, campo)
    _exigir_sin_repeticiones(t, campo)
    if nombre_producto and _sin_tildes(t).rstrip(".") == _sin_tildes(nombre_producto):
        raise ErrorValidacion("La descripción debe agregar información, no repetir el nombre del producto.")
    return t


def validar_equipo(texto):
    """Valida el equipo que el cliente deja en el taller.

    Reglas propias de este campo:
    - de 3 a 60 caracteres contando los espacios;
    - solo letras, números, espacio y . , / + # ( ) - (como un nombre de producto);
    - al menos 3 letras y una palabra de 3 letras o más ("Laptop HP 15", no "HP 15");
    - sin dos signos seguidos ni un carácter repetido más de 3 veces.
    """
    campo = "El equipo"
    t = _limpiar_y_medir(texto, config.EQUIPO_LONGITUD, campo)
    _exigir_patron("producto", t, f"{campo} solo admite letras, números, espacios y . , / + # ( ) -")
    _exigir_letras(t, campo)
    _exigir_palabra_real(t, campo)
    _exigir_sin_signos_seguidos(t, campo)
    return _exigir_sin_repeticiones(t, campo)


def _texto_de_taller(texto, rango, campo):
    """Reglas de los textos largos del taller: saltos de línea, longitud, caracteres, 2 palabras y 3 letras."""
    t = _limpiar_y_medir(re.sub(r"\r\n|[\r\n\t]", " ", texto) if texto else texto, rango, campo)
    _exigir_patron("texto", t, f"{campo} solo admite letras, números y signos de puntuación comunes.")
    if len(_palabras_con_letras(t)) < config.MINIMO_PALABRAS_FALLA:
        raise ErrorValidacion(f"{campo} debe tener al menos {config.MINIMO_PALABRAS_FALLA} palabras.")
    _exigir_letras(t, campo)
    return _exigir_sin_repeticiones(t, campo)


def validar_falla(texto):
    """Valida la falla que reporta el cliente.

    Reglas propias de este campo: de 10 a 200 caracteres contando los espacios (cada salto de
    línea cuenta como uno); letras, números y signos de puntuación comunes; al menos 2 palabras
    y 3 letras; sin un carácter repetido más de 3 veces.
    """
    return _texto_de_taller(texto, config.FALLA_LONGITUD, "La falla")


def validar_trabajo(texto):
    """Valida el trabajo realizado que escribe el técnico al terminar.

    Reglas propias de este campo: las mismas de la falla, con su propio límite (de 10 a 200
    caracteres) y su propio mensaje, porque describe lo que se hizo, no lo que se reportó.
    """
    return _texto_de_taller(texto, config.TRABAJO_LONGITUD, "El trabajo realizado")


def contar_ceros(digitos):
    """Cuenta recursivamente los ceros de un texto de dígitos ("10203040" da 4)."""
    if not digitos:
        return 0
    return (digitos[0] == "0") + contar_ceros(digitos[1:])


def _exigir_ceros(digitos, clave, campo):
    """Rechaza un número con más ceros de los permitidos para su campo (config.MAX_CEROS).

    Decisión: se cuentan todos los ceros, no solo los del inicio, porque números como
    00000001 o 10000001 no corresponden a un documento ni a una tarjeta creíble.
    Entradas: los dígitos, la clave del límite en config.MAX_CEROS y el nombre del campo.
    Salidas: los mismos dígitos si cumplen.
    """
    maximo, ceros = config.MAX_CEROS[clave], contar_ceros(digitos)
    if ceros > maximo:
        raise ErrorValidacion(f"{campo} puede tener como máximo {maximo} {'cero' if maximo == 1 else 'ceros'} "
                              f"(tiene {ceros}).")
    return digitos


def digitos_iguales(digitos):
    """Indica recursivamente si todos los dígitos son iguales ("11111111")."""
    return len(digitos) <= 1 or (digitos[0] == digitos[1] and digitos_iguales(digitos[1:]))


def es_secuencia(digitos, paso):
    """Indica recursivamente si cada dígito es el anterior más el paso (1: "12345678"; -1: "87654321")."""
    if len(digitos) <= 1:
        return True
    return (int(digitos[1]) - int(digitos[0])) % 10 == paso % 10 and es_secuencia(digitos[1:], paso)


def _exigir_numero_creible(digitos, campo):
    """Rechaza números de documento o celular imposibles: todos iguales o en secuencia."""
    if digitos_iguales(digitos):
        raise ErrorValidacion(f"{campo} no puede tener todos sus dígitos iguales.")
    if es_secuencia(digitos, 1) or es_secuencia(digitos, -1):
        raise ErrorValidacion(f"{campo} no puede ser una secuencia como 12345678.")
    return digitos


def validar_dni(texto):
    """Valida un DNI peruano.

    Reglas: exactamente 8 dígitos; como máximo un cero en todo el número (00000001 y 10203040 se rechazan);
    no todos iguales (11111111) ni en secuencia (12345678, 87654321).
    Salidas: el DNI de 8 dígitos.
    """
    t = _exigir_patron("dni", normalizar_texto(texto), "El DNI debe tener exactamente 8 dígitos, sin letras ni espacios.")
    _exigir_ceros(t, "DNI", "El DNI")
    return _exigir_numero_creible(t, "El DNI")


def suma_ponderada(digitos, pesos):
    """Suma recursiva de cada dígito por su peso (base del dígito verificador del RUC)."""
    if not digitos:
        return 0
    return int(digitos[0]) * pesos[0] + suma_ponderada(digitos[1:], pesos[1:])


def digito_verificador_ruc(primeros_diez):
    """Calcula el dígito verificador del RUC con el método módulo 11 de SUNAT.

    Entradas: los 10 primeros dígitos.
    Salidas: el dígito (0 a 9) que debe ir en la posición 11.
    """
    resto = 11 - suma_ponderada(primeros_diez, PESOS_RUC) % 11
    return {10: 0, 11: 1}.get(resto, resto)


def validar_ruc(texto):
    """Valida un RUC peruano.

    Reglas: 11 dígitos; como máximo 2 ceros; empieza con 10, 15, 16, 17 o 20; dígito verificador correcto; si empieza
    con 10 (persona natural), los 8 dígitos siguientes deben ser un DNI válido.
    Salidas: el RUC de 11 dígitos.
    """
    t = _exigir_patron("ruc", normalizar_texto(texto), "El RUC debe tener exactamente 11 dígitos.")
    if t[:2] not in config.PREFIJOS_RUC:
        raise ErrorValidacion(f"El RUC debe empezar con {', '.join(config.PREFIJOS_RUC)}.")
    _exigir_ceros(t, "RUC", "El RUC")
    if t[:2] == "10":
        try:
            validar_dni(t[2:10])
        except ErrorValidacion:
            raise ErrorValidacion("Un RUC que empieza con 10 debe contener un DNI válido.") from None
    if digito_verificador_ruc(t[:10]) != int(t[10]):
        raise ErrorValidacion("El RUC no es válido: el dígito verificador no coincide.")
    return t


def validar_documento(tipo, numero):
    """Valida un documento según su tipo ("DNI" o "RUC")."""
    if tipo == "DNI":
        return validar_dni(numero)
    if tipo == "RUC":
        return validar_ruc(numero)
    raise ErrorValidacion("Tipo de documento no reconocido.")


def validar_nombre_cliente(tipo, texto, numero=""):
    """Valida el nombre de un cliente según su documento.

    - DNI o RUC que empieza con 10 (persona natural con negocio): reglas del nombre de persona.
    - Otro RUC: reglas de la razón social (el RUC 20 exige forma societaria).
    """
    if tipo == "DNI" or str(numero).startswith("10"):
        return validar_nombre_persona(texto)
    return validar_razon_social(texto, numero)


def validar_telefono(texto):
    """Valida un celular peruano: 9 dígitos que empiezan con 9, como máximo un cero, ni todos iguales ni en secuencia."""
    t = _exigir_patron("telefono", normalizar_texto(texto).replace(" ", ""),
                       "El celular debe tener 9 dígitos y empezar con 9.")
    return _exigir_numero_creible(_exigir_ceros(t, "celular", "El celular"), "El celular")


def validar_entero(texto, minimo, maximo, campo="El número"):
    """Valida un número entero dentro de un rango.

    Reglas: solo dígitos, sin signos, decimales ni ceros a la izquierda ("007" se rechaza).
    Salidas: el número como int.
    """
    t = _exigir_patron("entero", normalizar_texto(texto),
                       f"{campo} debe ser un número entero, sin signos, decimales ni ceros a la izquierda.")
    valor = int(t)
    if not minimo <= valor <= maximo:
        raise ErrorValidacion(f"{campo} debe estar entre {minimo} y {maximo}.")
    return valor


def validar_cantidad(texto, maximo=config.UNIDADES_POR_OPERACION[1], minimo=config.UNIDADES_POR_OPERACION[0]):
    """Valida una cantidad de unidades por operación (de 1 a 999 por defecto)."""
    return validar_entero(texto, minimo, maximo, "La cantidad")


def validar_monto(texto, campo="El monto", rango=config.MONTO_PRODUCTO):
    """Valida un monto en soles y lo convierte a céntimos.

    Reglas: formato 1500 o 1500.90 (punto decimal, hasta 2 decimales, sin ceros a la izquierda);
    se acepta el prefijo "S/"; debe estar en el rango indicado (en céntimos).
    Salidas: céntimos (int).
    """
    t = normalizar_texto(texto or "")
    t = t[2:].strip() if t.upper().startswith("S/") else t
    _exigir_patron("monto", t, f"{campo} debe escribirse como 1500 o 1500.90 (punto decimal).")
    centimos = soles_a_centimos(Decimal(t))
    minimo, maximo = rango
    if not minimo <= centimos <= maximo:
        raise ErrorValidacion(f"{campo} debe estar entre S/ {minimo / 100:,.2f} y S/ {maximo / 100:,.2f}.")
    return centimos


def validar_opcion(texto, opciones):
    """Valida que el texto sea una de las opciones permitidas (sin distinguir mayúsculas).

    Salidas: la opción en mayúsculas.
    """
    t = normalizar_texto(texto).upper()
    if t not in opciones:
        raise ErrorValidacion("Opción no válida. Elija una de: " + ", ".join(opciones))
    return t


def validar_nombre_usuario(texto):
    """Valida el usuario del personal.

    Reglas: de 4 a 20 caracteres; minúsculas y números; puede separar partes con un punto o un
    guion bajo (ana.perez); empieza con letra y no termina en punto ni guion bajo.
    """
    minimo, maximo = config.USUARIO_LONGITUD
    t = _limpiar_y_medir(texto, config.USUARIO_LONGITUD, "El usuario").lower()
    return _exigir_patron("usuario", t, f"El usuario debe tener de {minimo} a {maximo} caracteres: minúsculas, "
                                        "números y un punto o guion bajo entre partes (ej. ana.perez).")


def validar_clave_nueva(clave, usuario=""):
    """Valida una contraseña nueva con reglas comprobadas de forma recursiva.

    Reglas: de 8 a 64 caracteres; al menos una minúscula, una mayúscula y un número; sin espacios
    al inicio o al final; sin caracteres invisibles; sin repetir un carácter más de 3 veces
    seguidas; sin contener el usuario o el documento.
    Salidas: la contraseña sin cambios.
    """
    c = clave or ""
    minimo, maximo = config.CLAVE_LONGITUD
    mensaje = primera_falla((
        (not minimo <= len(c) <= maximo, f"La contraseña debe tener entre {minimo} y {maximo} caracteres."),
        (c != c.strip(), "La contraseña no puede empezar ni terminar con espacios."),
        (tiene_control(c), "La contraseña contiene caracteres no permitidos."),
        (not alguno(c, str.islower), "La contraseña debe tener al menos una letra minúscula."),
        (not alguno(c, str.isupper), "La contraseña debe tener al menos una letra mayúscula."),
        (not alguno(c, lambda x: x in "0123456789"), "La contraseña debe tener al menos un número."),
        (racha_maxima(c) > config.MAX_REPETICIONES_SEGUIDAS,
         f"La contraseña no puede repetir un carácter más de {config.MAX_REPETICIONES_SEGUIDAS} veces seguidas."),
        (len(usuario) >= 3 and usuario.lower() in c.lower(), "La contraseña no puede contener su usuario ni su documento."),
    ))
    if mensaje:
        raise ErrorValidacion(mensaje)
    return c


def solo_digitos(texto):
    """Indica recursivamente si un texto está formado solo por dígitos del 0 al 9."""
    return bool(texto) and todos(texto, lambda c: c in "0123456789")


def validar_busqueda(texto):
    """Valida el texto de una búsqueda de productos.

    Reglas: hasta 40 caracteres; solo letras, números, espacios y . , / + # ( ) -. Vacío es válido.
    Salidas: el texto limpio ("" si se dejó vacío).
    """
    t = _limpiar_y_medir(texto or "", config.BUSQUEDA_LONGITUD, "La búsqueda")
    return _exigir_patron("busqueda", t, "La búsqueda solo admite letras, números y . , / + # ( ) -")


def suma_luhn(digitos, doblar=False):
    """Suma de control de Luhn, recursiva de derecha a izquierda.

    Cada segundo dígito (contando desde la derecha) se duplica; si pasa de 9 se le resta 9.
    Entradas: texto de dígitos y si el último dígito del texto debe duplicarse.
    Salidas: la suma; un número de tarjeta es válido si la suma es múltiplo de 10.
    """
    if not digitos:
        return 0
    digito = int(digitos[-1]) * (2 if doblar else 1)
    return (digito - 9 if digito > 9 else digito) + suma_luhn(digitos[:-1], not doblar)


def marca_tarjeta(numero, marcas=config.MARCAS_TARJETA):
    """Busca recursivamente la marca de una tarjeta por el inicio de su número.

    Salidas: tupla (marca, cantidad de dígitos) o None si no es Visa, Mastercard ni American Express.
    """
    if not marcas:
        return None
    prefijo, nombre, longitud = marcas[0]
    return (nombre, longitud) if numero.startswith(prefijo) else marca_tarjeta(numero, marcas[1:])


def validar_numero_tarjeta(texto):
    """Valida un número de tarjeta (simulada).

    Reglas: se aceptan espacios entre grupos; Visa (16 dígitos, empieza con 4), Mastercard
    (16 dígitos, empieza con 51 a 55) o American Express (15 dígitos, empieza con 34 o 37);
    como máximo 2 ceros; suma de Luhn correcta; no todos los dígitos iguales.
    Salidas: tupla (número sin espacios, marca).
    """
    t = normalizar_texto(texto or "").replace(" ", "")
    _exigir_patron("tarjeta", t, "El número de tarjeta debe tener solo dígitos (puede separarlos con espacios).")
    marca = marca_tarjeta(t)
    if marca is None:
        raise ErrorValidacion("Solo se aceptan tarjetas Visa, Mastercard o American Express.")
    if len(t) != marca[1]:
        raise ErrorValidacion(f"Una tarjeta {marca[0]} tiene {marca[1]} dígitos.")
    _exigir_ceros(t, "tarjeta", "El número de tarjeta")
    if digitos_iguales(t) or suma_luhn(t) % 10:
        raise ErrorValidacion("El número de tarjeta no es válido. Revise que esté bien escrito.")
    return t, marca[0]


def validar_titular(texto):
    """Valida el nombre del titular tal como figura en la tarjeta (nombre y apellido, de 5 a 40 caracteres con espacios)."""
    _limpiar_y_medir(texto, config.TITULAR_TARJETA_LONGITUD, "El nombre del titular")
    return validar_nombre_persona(texto).upper()


def validar_vencimiento(texto, hoy=None):
    """Valida la fecha de vencimiento MM/AA de una tarjeta.

    Reglas: mes de 01 a 12; no vencida; como máximo 10 años en el futuro.
    Entradas: texto "MM/AA" y, para pruebas, la fecha de hoy.
    Salidas: tupla (mes, año completo).
    """
    t = normalizar_texto(texto or "").replace(" ", "")
    coincidencia = PATRONES["vencimiento"].fullmatch(t)
    if not coincidencia:
        raise ErrorValidacion("El vencimiento debe escribirse como MM/AA, por ejemplo 08/29.")
    hoy = hoy or date.today()
    mes, año = int(coincidencia.group(1)), 2000 + int(coincidencia.group(2))
    if (año, mes) < (hoy.year, hoy.month):
        raise ErrorValidacion("La tarjeta está vencida.")
    if año > hoy.year + config.AÑOS_MAXIMOS_VENCIMIENTO:
        raise ErrorValidacion("El año de vencimiento no es válido.")
    return mes, año


def validar_cvv(texto, marca):
    """Valida el código de seguridad: 3 dígitos (4 para American Express), como máximo un cero. Nunca se guarda."""
    longitud = 4 if marca == "American Express" else 3
    t = _exigir_patron("cvv", normalizar_texto(texto or ""), "El código de seguridad solo tiene dígitos.")
    if len(t) != longitud:
        raise ErrorValidacion(f"El código de seguridad de una tarjeta {marca} tiene {longitud} dígitos.")
    return _exigir_ceros(t, "código de seguridad", "El código de seguridad")


def validar_codigo_aprobacion(texto):
    """Valida el código de aprobación de Yape o Plin: 6 dígitos, como máximo un cero, ni todos iguales ni en secuencia."""
    t = _exigir_patron("codigo_aprobacion", normalizar_texto(texto or ""),
                       "El código de aprobación tiene exactamente 6 dígitos.")
    _exigir_ceros(t, "código de aprobación", "El código de aprobación")
    return _exigir_numero_creible(t, "El código de aprobación")


def validar_operacion_bancaria(texto):
    """Valida el número de operación de una transferencia: de 6 a 12 dígitos, como máximo 2 ceros, no todos iguales."""
    minimo, maximo = config.OPERACION_BANCARIA_LONGITUD
    t = _exigir_patron("operacion", normalizar_texto(texto or ""),
                       f"El número de operación tiene de {minimo} a {maximo} dígitos.")
    if digitos_iguales(t):
        raise ErrorValidacion("El número de operación no puede tener todos sus dígitos iguales.")
    return _exigir_ceros(t, "número de operación", "El número de operación")


def _rango(par):
    """Texto «de X a Y» para un rango de longitudes de config.py."""
    return f"de {par[0]} a {par[1]} caracteres contando los espacios"


def _soles(par):
    """Texto «de S/ X a S/ Y» para un rango de montos en céntimos."""
    return f"de S/ {par[0] / 100:,.2f} a S/ {par[1] / 100:,.2f}"


# Tabla de reglas por campo. Cada campo tiene SUS propias reglas: lo que vale para un nombre no
# vale para un DNI. La web la muestra en /reglas y bajo cada campo; la consola, en «Ver reglas».
# Cada fila: (grupo, campo, función que lo valida, reglas, ejemplo aceptado, ejemplo rechazado).
REGLAS = (
    ("Producto", "Nombre", "validar_nombre_producto", (
        _rango(config.PRODUCTO_LONGITUD).capitalize(),
        "Letras, números, espacio y . , / + # ( ) - ; empieza con letra o número",
        f"Al menos {config.MINIMO_LETRAS_EN_TEXTO} letras y una palabra de 3 letras o más",
        "Sin dos signos seguidos ni un carácter repetido más de 3 veces",
        "Si tiene marca, debe incluirla y decir algo más (tipo o modelo)",
        "No puede repetir el nombre de otro producto (sin importar mayúsculas)"),
     "Mouse gamer Teros TE-1211G", "Teros (con marca Teros) · A-12 · Mouse--X"),
    ("Producto", "Marca", "comprobar_reglas_de_producto", (
        "Opcional: «Sin marca» es válido", "Debe ser una de las marcas de la tienda web"),
     "Teros", "Una marca que no está en la lista"),
    ("Producto", "Categoría", "comprobar_reglas_de_producto", (
        "Obligatoria y de la lista", "Debe ser la categoría más específica (sin subcategorías)"),
     "Impresoras de tinta", "Impresoras, escáneres y fotocopiadoras (agrupa otras)"),
    ("Producto", "Colección Gamers", "comprobar_reglas_de_producto", (
        "Solo para " + " y ".join(f"«{c}»" for c in config.CATEGORIAS_GAMERS) + ", como en la tienda web",),
     "Un monitor en Gamers", "Un disco SSD en Gamers"),
    ("Producto", "Descripción", "validar_descripcion", (
        "Opcional", _rango(config.DESCRIPCION_LONGITUD).capitalize() + "; cada salto de línea cuenta como uno",
        "Al menos 2 palabras y 3 letras", "Sin enlaces (http, www): el enlace lo pone el sistema",
        "No puede ser igual al nombre del producto"),
     "Panel IPS de 165 Hz con HDMI.", "Ver www.x.com · Recomendado (una palabra)"),
    ("Producto", "Proveedor", "validar_proveedor", (
        _rango(config.PROVEEDOR_LONGITUD).capitalize(),
        "Letras, números, espacio y . , & - (sin apóstrofo ni barra)",
        "Al menos 3 letras y una palabra de 3 letras o más; no solo números",
        "Sin dos signos seguidos ni un carácter repetido más de 3 veces"),
     "Deltron Perú S.A.C.", "S.A.C. · 12345 · Prov/Norte"),
    ("Producto", "Costo por unidad", "validar_monto", (
        "Formato 1500 o 1500.90 (punto decimal, hasta 2 decimales)", _soles(config.MONTO_PRODUCTO).capitalize()),
     "45.90", "0.50 · 45,90 · 045"),
    ("Producto", "Precio de venta", "comprobar_precio_razonable", (
        "Mismo formato que el costo", "Mayor que el costo (nunca con pérdida)",
        f"Como máximo {config.MAX_VECES_COSTO} veces el costo (evita un cero de más)",
        "Si queda bajo el margen mínimo de la categoría, hay que confirmarlo"),
     "Costo 200 → precio 250", "Costo 200 → precio 2500"),
    ("Producto", "Oferta", "actualizar_precio", (
        "El precio nuevo debe ser menor que el actual",
        f"No puede bajar más del {config.MAX_DESCUENTO_OFERTA} % del precio anterior"),
     "De S/ 100 a S/ 80", "De S/ 100 a S/ 20"),
    ("Producto", "Unidades compradas", "validar_cantidad", (
        f"Entero de {config.UNIDADES_POR_OPERACION[0]} a {config.UNIDADES_POR_OPERACION[1]} "
        "(0 solo al registrar sin stock)", f"El stock total no pasa de {config.MAX_STOCK_POR_PRODUCTO}",
        "Sin signos, decimales ni ceros a la izquierda"),
     "12", "007 · 1.5 · -3"),
    ("Cliente", "DNI", "validar_dni", (
        "Exactamente 8 dígitos", f"Como máximo {config.MAX_CEROS['DNI']} cero",
        "Ni todos iguales ni en secuencia"),
     "45879632", "10203040 · 11111111 · 12345678"),
    ("Cliente", "RUC", "validar_ruc", (
        "11 dígitos que empiezan con " + ", ".join(config.PREFIJOS_RUC), f"Como máximo {config.MAX_CEROS['RUC']} ceros",
        "Dígito verificador correcto", "Si empieza con 10, contiene un DNI válido"),
     "20131312955", "20131312956 (verificador mal)"),
    ("Cliente", "Nombre completo (DNI o RUC 10)", "validar_nombre_persona", (
        _rango(config.NOMBRE_PERSONA_LONGITUD).capitalize(),
        f"De {config.NOMBRE_PERSONA_PALABRAS[0]} a {config.NOMBRE_PERSONA_PALABRAS[1]} palabras: nombre y apellido",
        f"Cada palabra de {config.PALABRA_LONGITUD[0]} a {config.PALABRA_LONGITUD[1]} letras (conectores como «de» valen)",
        "Sin números ni símbolos"),
     "María Núñez de la Cruz", "Ana · Juan2 Pérez"),
    ("Cliente", "Razón social (RUC 15, 16, 17 o 20)", "validar_razon_social", (
        _rango(config.RAZON_SOCIAL_LONGITUD).capitalize(), "Letras, números, espacio y . , & ' -",
        "Al menos una palabra de 3 letras o más",
        "Con RUC 20 termina en su forma societaria: S.A., S.A.C., S.A.A., S.R.L., E.I.R.L. o S.C.R.L."),
     "Minera Yanacocha S.R.L.", "SUNAT (con RUC 20) · S.A."),
    ("Cliente", "Celular", "validar_telefono", (
        "9 dígitos que empiezan con 9", f"Como máximo {config.MAX_CEROS['celular']} cero",
        "Ni todos iguales ni en secuencia"),
     "976543218", "900000001 · 999999999"),
    ("Taller", "Equipo", "validar_equipo", (
        _rango(config.EQUIPO_LONGITUD).capitalize(), "Letras, números, espacio y . , / + # ( ) -",
        "Al menos una palabra de 3 letras o más"),
     "Laptop HP 15-dw1001la", "HP 15"),
    ("Taller", "Falla reportada", "validar_falla", (
        _rango(config.FALLA_LONGITUD).capitalize(), f"Al menos {config.MINIMO_PALABRAS_FALLA} palabras y 3 letras",
        "Sin un carácter repetido más de 3 veces"),
     "No enciende después de la caída", "Noenciende · 1234567890"),
    ("Taller", "Trabajo realizado", "validar_trabajo", (
        _rango(config.TRABAJO_LONGITUD).capitalize(), f"Al menos {config.MINIMO_PALABRAS_FALLA} palabras y 3 letras"),
     "Cambio de pantalla y limpieza interna", "Listo"),
    ("Taller", "Costo estimado", "validar_monto", ("Formato 150 o 150.50", _soles(config.MONTO_REPARACION).capitalize()),
     "150", "6000"),
    ("Pago", "Número de tarjeta", "validar_numero_tarjeta", (
        "Visa (16, empieza con 4), Mastercard (16, 51 a 55) o American Express (15, 34 o 37)",
        f"Como máximo {config.MAX_CEROS['tarjeta']} ceros", "Suma de Luhn correcta"),
     "4111 1111 1111 1111", "4222222222222220 (3 ceros)"),
    ("Pago", "Titular", "validar_titular", (_rango(config.TITULAR_TARJETA_LONGITUD).capitalize(),
                                            "Mismas reglas del nombre completo"),
     "MARIA NUÑEZ", "M N"),
    ("Pago", "Vencimiento", "validar_vencimiento", ("Formato MM/AA", "No vencida y como máximo 10 años adelante"),
     "08/29", "13/27 · 01/20"),
    ("Pago", "Código de seguridad", "validar_cvv", (
        "3 dígitos (4 en American Express)", f"Como máximo {config.MAX_CEROS['código de seguridad']} cero",
        "Nunca se guarda"), "123", "100"),
    ("Pago", "Código de aprobación Yape o Plin", "validar_codigo_aprobacion", (
        "6 dígitos", f"Como máximo {config.MAX_CEROS['código de aprobación']} cero", "Ni todos iguales ni en secuencia"),
     "482913", "405062 · 123456"),
    ("Pago", "Número de operación", "validar_operacion_bancaria", (
        f"De {config.OPERACION_BANCARIA_LONGITUD[0]} a {config.OPERACION_BANCARIA_LONGITUD[1]} dígitos",
        f"Como máximo {config.MAX_CEROS['número de operación']} ceros", "No todos iguales"),
     "87654321", "12340005 (3 ceros)"),
    ("Cuenta", "Usuario del personal", "validar_nombre_usuario", (
        f"De {config.USUARIO_LONGITUD[0]} a {config.USUARIO_LONGITUD[1]} caracteres",
        "Minúsculas y números; partes separadas por un punto o guion bajo; empieza con letra"),
     "ana.perez", "Ana · ana..perez"),
    ("Cuenta", "Contraseña", "validar_clave_nueva", (
        f"De {config.CLAVE_LONGITUD[0]} a {config.CLAVE_LONGITUD[1]} caracteres",
        "Una minúscula, una mayúscula y un número", "Sin repetir un carácter más de 3 veces seguidas",
        "No puede contener el usuario ni el documento"),
     "Nexus2026", "nexus2026 · Aaaa1234"),
    ("Búsqueda", "Texto a buscar", "validar_busqueda", (
        f"Hasta {config.BUSQUEDA_LONGITUD[1]} caracteres", "Letras, números y . , / + # ( ) -"),
     "ssd 1TB", "<script> · %_%"),
)


def reglas_de(grupo):
    """Filas de REGLAS de un grupo («Producto», «Cliente», ...), en orden."""
    return [r for r in REGLAS if r[0] == grupo]


def grupos_de_reglas():
    """Nombres de los grupos de REGLAS sin repetir, en el orden en que aparecen."""
    return list(dict.fromkeys(r[0] for r in REGLAS))


def regla(campo):
    """Fila de REGLAS de un campo por su nombre visible («DNI», «Nombre», ...), o None."""
    return next((r for r in REGLAS if r[1] == campo), None)
