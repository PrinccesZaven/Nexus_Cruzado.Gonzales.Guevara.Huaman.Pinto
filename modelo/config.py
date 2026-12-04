"""Configuración central de Nexus Digital (parte del modelo).

Propósito: reunir en un solo lugar las rutas, las reglas del negocio y todos los límites de
validación. Está en el modelo porque las reglas y los límites son parte del negocio; la vista y
el controlador solo los leen.
Los archivos que el sistema crea al ejecutarse (base de datos, log, historial JSON y la clave
del sitio web) se guardan en modelo/datos/, porque son los datos del modelo. Un cambio aquí se
aplica igual en la consola y en el sitio web.

Los montos se guardan en céntimos (enteros) y los márgenes en puntos básicos
(10 000 = 100 %), para no perder precisión con decimales.
"""
from decimal import Decimal
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RUTA_DATOS = BASE / "modelo" / "datos"
RUTA_BASE_DATOS = RUTA_DATOS / "nexus_digital.sqlite"
RUTA_LOG = RUTA_DATOS / "nexus_digital_operaciones.log"
RUTA_HISTORIAL_JSON = RUTA_DATOS / "nexus_digital_historial.json"
RUTA_ESQUEMA = BASE / "modelo" / "base_datos" / "esquema.sql"
RUTA_PLANTILLAS = BASE / "vista" / "web" / "plantillas"
RUTA_ESTATICOS = BASE / "vista" / "web" / "estaticos"
VERSION_ESQUEMA = 9

MONEDA = "S/"
TASA_IGV = Decimal("0.18")
TRAMOS_DESCUENTO = ((1_000_000, Decimal("0.12")), (500_000, Decimal("0.07")))

ROLES = {"ADMIN": "Administrador", "TRABAJADOR": "Técnico del taller", "CLIENTE": "Cliente"}

MAX_INTENTOS_FALLIDOS = 5
MINUTOS_BLOQUEO = 5
SEGUNDOS_ESPERA_TRAS_FALLO = 1
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1
MAX_INTENTOS_POR_DATO = 5

MAX_CAMPOS_POR_FORMULARIO = 40
LONGITUD_NOMBRE_CAMPO = 30
LONGITUD_VALOR_CAMPO = 300

LONGITUD_TEXTO_MAXIMA = 300
NOMBRE_PERSONA_LONGITUD = (5, 50)
NOMBRE_PERSONA_PALABRAS = (2, 6)
PALABRA_LONGITUD = (2, 20)
CONECTORES_NOMBRE = ("de", "del", "la", "las", "los", "y", "e", "da", "san")
RAZON_SOCIAL_LONGITUD = (3, 60)
PRODUCTO_LONGITUD = (3, 50)
DESCRIPCION_LONGITUD = (10, 200)
PROVEEDOR_LONGITUD = (3, 50)
EQUIPO_LONGITUD = (3, 60)
FALLA_LONGITUD = (10, 200)
TRABAJO_LONGITUD = (10, 200)
MINIMO_LETRAS_EN_TEXTO = 3
MINIMO_PALABRAS_FALLA = 2
FORMAS_SOCIETARIAS = ("SA", "SAA", "SAC", "SACS", "SRL", "EIRL", "SCRL")
MAX_VECES_COSTO = 10
MAX_DESCUENTO_OFERTA = 70
CATEGORIAS_GAMERS = ("Monitores", "Mouse, teclados y audio")
MAX_REPETICIONES_SEGUIDAS = 3
USUARIO_LONGITUD = (4, 20)
BUSQUEDA_LONGITUD = (0, 40)
ELEMENTOS_POR_PAGINA = 15
MAX_PAGINAS = 10_000
TITULAR_TARJETA_LONGITUD = (5, 40)
CLAVE_LONGITUD = (8, 64)
MAX_CEROS = {"DNI": 1, "RUC": 2, "celular": 1, "tarjeta": 2, "código de seguridad": 1,
             "código de aprobación": 1, "número de operación": 2}
PREFIJOS_RUC = ("10", "15", "16", "17", "20")

MONTO_PRODUCTO = (100, 10_000_000)
MONTO_REPARACION = (0, 500_000)
UNIDADES_POR_OPERACION = (1, 999)
MAX_PRODUCTOS_POR_VENTA = 20
MAX_STOCK_POR_PRODUCTO = 9_999
STOCK_MINIMO_ALERTA = 3
MAX_NIVELES_CATEGORIA = 3

MAX_UNIDADES_POR_PRODUCTO_EN_LINEA = 10
MONTO_MAXIMO_COMPRA_EN_LINEA = 2_000_000
METODOS_PAGO = {"TARJETA": "Tarjeta de crédito o débito", "YAPE": "Yape o Plin", "TRANSFERENCIA": "Transferencia bancaria"}
BANCOS = {"BCP": "BCP", "BBVA": "BBVA", "INTERBANK": "Interbank", "SCOTIABANK": "Scotiabank", "BANBIF": "BanBif"}
MARCAS_TARJETA = (("34", "American Express", 15), ("37", "American Express", 15), ("4", "Visa", 16),
                  ("51", "Mastercard", 16), ("52", "Mastercard", 16), ("53", "Mastercard", 16),
                  ("54", "Mastercard", 16), ("55", "Mastercard", 16))
OPERACION_BANCARIA_LONGITUD = (6, 12)
AÑOS_MAXIMOS_VENCIMIENTO = 10
TARJETAS_RECHAZADAS = {"4222222222222220": "Fondos insuficientes.",
                       "4333333333333339": "La tarjeta está bloqueada por el banco.",
                       "5222222222222227": "El banco rechazó la operación."}
CODIGOS_YAPE_RECHAZADOS = {"405162": "El código de aprobación ya fue usado."}
OPERACIONES_RECHAZADAS = {"12340056": "El banco no encontró esa operación."}
