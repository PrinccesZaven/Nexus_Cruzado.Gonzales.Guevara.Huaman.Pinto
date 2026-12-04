"""Datos de la empresa Nexus Digital, tomados de su página web oficial.

Propósito: tener en un solo lugar del modelo el nombre, el eslogan, las tiendas, el horario,
los teléfonos, las redes y los enlaces de https://www.nexusdigitalsrl.com, para que la consola,
el sitio web y la boleta muestren siempre lo mismo.

Fuente: portada, página de contacto y políticas de envío de nexusdigitalsrl.com (revisadas el
26/11/2026). Si la empresa cambia un dato, se corrige aquí y se actualiza todo el sistema.

Decisiones:
- El RUC no aparece en la página, así que no se inventa: la boleta muestra la razón social.
- Cada producto enlaza a la búsqueda de la tienda web (/search?q=...), porque el sistema no
  guarda la dirección exacta de cada producto en la web y la búsqueda siempre lo encuentra.
- La vista no importa este módulo: el controlador le entrega los datos con datos().
"""
from pathlib import Path
from urllib.parse import quote_plus, urlencode

from modelo import config

SITIO_WEB = "https://www.nexusdigitalsrl.com"
WHATSAPP = "51944762847"

EMPRESA = {
    "nombre": "Nexus Digital",
    "razon_social": "NEXUS DIGITAL S.R.L.",
    "eslogan": "Lo mejor en tecnología",
    "lema": "Venta, Soporte y Soluciones",
    "ciudad": "Cajamarca, Perú",
    "sitio_web": SITIO_WEB,
    "dominio": "nexusdigitalsrl.com",
    "correo": "servicioalcliente@nexusdigitalsrl.com",
    "telefonos": ("967 312 229", "944 762 847"),
    "whatsapp": "944 762 847",
    "tiendas": ("Jr. Del Comercio 360, Cajamarca", "Av. Aurelio Pastor Cueva K-8, Cajamarca"),
    "horario": (("Lunes a viernes", "8:30 a. m. a 1:00 p. m. y 3:00 p. m. a 7:00 p. m."),
                ("Sábados", "8:30 a. m. a 1:00 p. m.")),
    "servicios": ("Venta de equipos nuevos y seminuevos", "Alquiler de impresoras",
                  "Suministros y consumibles", "Servicio técnico con garantía local"),
    "redes": (("Facebook", "https://www.facebook.com/nexusdigitalperu"),
              ("Instagram", "https://www.instagram.com/nexusdigitalperu"),
              ("TikTok", "https://www.tiktok.com/@nexusdigitalsrl")),
    "agencias_envio": ("Olva Courier", "Shalom", "Marvisur"),
    "requisitos_recojo": ("Espere el aviso «Listo para recoger».",
                          "Presente su DNI físico, el número de pedido y el comprobante.",
                          "Si recoge otra persona, necesita una carta poder simple o coordinarlo por WhatsApp."),
    "politicas": (("Políticas de envío", SITIO_WEB + "/pages/politicas-de-envio"),
                  ("Política de privacidad", SITIO_WEB + "/policies/privacy-policy"),
                  ("Aviso legal", SITIO_WEB + "/pages/terminos-y-condiciones"),
                  ("Libro de reclamaciones", SITIO_WEB + "/pages/libro-reclamaciones")),
    "coleccion_gamers": SITIO_WEB + "/collections/gamers",
    "tienda_web": SITIO_WEB + "/collections/all",
}
EXTENSIONES_LOGO = (".png", ".webp", ".jpg", ".jpeg", ".svg")


def enlace_whatsapp(mensaje=""):
    """Enlace para escribir a la empresa por WhatsApp, con un mensaje ya escrito si se indica."""
    return f"https://wa.me/{WHATSAPP}" + (f"?{urlencode({'text': mensaje})}" if mensaje else "")


def enlace_producto(nombre):
    """Enlace a la búsqueda del producto en la tienda web de la empresa."""
    return f"{SITIO_WEB}/search?q={quote_plus(nombre)}"


def enlace_coleccion(slug):
    """Enlace a una sección (colección) de la tienda web, o None si la categoría no tiene una."""
    return f"{SITIO_WEB}/collections/{slug}" if slug else None


def archivo_logo(carpeta=None):
    """Busca el logo oficial en vista/web/estaticos/img (logo_nexus.png, .webp, .jpg o .svg).

    Salidas: nombre del archivo (por ejemplo "logo_nexus.png") o None si aún no se copió;
    en ese caso la vista usa el ícono de respaldo.
    """
    carpeta = Path(carpeta or config.RUTA_ESTATICOS / "img")
    return next((f"logo_nexus{ext}" for ext in EXTENSIONES_LOGO if (carpeta / f"logo_nexus{ext}").is_file()), None)


def datos():
    """Todos los datos de la empresa, más los enlaces listos para usar (WhatsApp y tienda web)."""
    return {**EMPRESA, "enlace_whatsapp": enlace_whatsapp(),
            "telefonos_texto": " / ".join(EMPRESA["telefonos"]), "logo": archivo_logo()}
