"""Datos iniciales del catálogo, tomados de la tienda web de Nexus Digital.

Propósito: cargar la primera vez el mismo catálogo que publica https://www.nexusdigitalsrl.com:
sus marcas, sus secciones (como árbol de categorías) y sus productos con nombre, marca y precio.

Fuente: colecciones de la tienda web revisadas el 26/11/2026 (Impresoras, Computadoras y
Monitores, Periféricos, Consumibles/Repuestos, Teléfonos, Gamers y Ofertas Limitadas).

Decisiones:
- Los nombres se acortan a 50 caracteres como máximo (regla del sistema). Lo que sobra del
  nombre de la web (compatibilidades, especificaciones) pasa a la descripción.
- Se usan "pulgadas" en lugar del símbolo " y letras sin tilde nasal (Facao), porque la
  validación de nombres no admite esos caracteres.
- Precios en céntimos. "antes" es el precio tachado que la web muestra en sus ofertas.
- La web no publica costos ni stock confiable (muestra "Agotado" y a la vez "En existencia").
  Por eso el stock inicial es simulado y, si un producto no trae costo, se estima con el
  margen recomendado de su categoría (ver conexion._costo_estimado).
- "gamer" marca los productos de la colección Gamers de la web.
- Cada categoría raíz guarda la sección de la web a la que corresponde (slug de /collections/).
  Las subcategorías la heredan en la vista recursiva v_categorias.
- «Insumos» y «Repuestos» agrupan los consumibles en un tercer nivel, como la sección «Insumos»
  de la portada; así se ve la herencia de márgenes en más de un nivel.
"""
PROVEEDOR_INICIAL = "Inventario inicial"

USUARIOS = (  # (usuario, nombre, rol, contraseña inicial) del personal
    ("richard.soto", "Richard Soto", "ADMIN", "NexusAdmin2026"),
    ("trabajador1", "Trabajador Uno", "TRABAJADOR", "Taller2026uno"),
    ("trabajador2", "Trabajador Dos", "TRABAJADOR", "Taller2026dos"),
)

MARCAS = (  # (nombre, aparece en «Marcas con las que trabajamos» de la portada)
    ("Advance", False), ("Brother", True), ("Epson", True), ("Facao", False), ("Gallo", False), ("HP", True),
    ("Kaspersky", False), ("Kingston", False), ("Konica Minolta", True), ("Kyocera", True), ("Lenovo", True),
    ("LG", True), ("Microsoft", False), ("Oukitel", True), ("Report", False), ("Ricoh", True), ("RugOne", False),
    ("Seagate", False), ("Teros", True), ("Toshiba", True), ("Ulefone", False), ("WD", False),
)

CATEGORIAS = (  # (nombre, padre, márgenes (mínimo, recomendado, premium) en puntos básicos, sección de la web)
    ("Impresoras, escáneres y fotocopiadoras", None, (1000, 1500, 2000), "impresoras-cajamarca"),
    ("Impresoras de tinta", "Impresoras, escáneres y fotocopiadoras", None, None),
    ("Impresoras y multifuncionales láser", "Impresoras, escáneres y fotocopiadoras", None, None),
    ("Fotocopiadoras y producción", "Impresoras, escáneres y fotocopiadoras", (800, 1200, 1800), None),
    ("Plotters", "Impresoras, escáneres y fotocopiadoras", None, None),
    ("Computadoras y monitores", None, (1000, 1500, 2000), "impresoras-fotocopiadoras-scaners-copia"),
    ("Laptops y PC", "Computadoras y monitores", None, None),
    ("Monitores", "Computadoras y monitores", (1200, 1800, 2500), None),
    ("Almacenamiento", "Computadoras y monitores", (800, 1200, 1800), None),
    ("Periféricos", None, (2500, 3500, 4500), "computadoras-y-monitores-copia"),
    ("Mouse, teclados y audio", "Periféricos", None, None),
    ("Proyectores y accesorios", "Periféricos", (1500, 2500, 3500), None),
    ("Consumibles y repuestos", None, (2000, 3000, 4000), "perifericos-copia"),
    ("Insumos", "Consumibles y repuestos", None, None),
    ("Tintas originales", "Insumos", None, None),
    ("Etiquetas y cintas", "Insumos", None, None),
    ("Papel y oficina", "Insumos", (1200, 1800, 2500), None),
    ("Repuestos", "Consumibles y repuestos", None, None),
    ("Cabezales y mantenimiento", "Repuestos", None, None),
    ("Repuestos Konica Minolta", "Repuestos", None, None),
    ("Teléfonos", None, (1000, 1500, 2000), "consumibles-repuestos-copia"),
    ("Smartphones resistentes", "Teléfonos", None, None),
    ("Tablets", "Teléfonos", None, None),
    ("Accesorios para celular", "Teléfonos", (2500, 3500, 4500), None),
    ("Software y licencias", None, (1500, 2500, 3500), "impresoras-fotocopiadoras-scaners-copia"),
)


def _p(nombre, categoria, marca, precio, stock, descripcion=None, costo=None, antes=None, gamer=False):
    """Arma la ficha de un producto inicial (montos en céntimos; costo None = estimado por margen)."""
    return {"nombre": nombre, "categoria": categoria, "marca": marca, "precio": precio, "stock": stock,
            "descripcion": descripcion, "costo": costo, "antes": antes, "gamer": gamer}


PRODUCTOS = (
    # Impresoras de tinta
    _p("Brother DCP-T530DW", "Impresoras de tinta", "Brother", 75_000, 6,
       "Multifuncional de tinta continua con Wi-Fi e impresión dúplex."),
    _p("Brother DCP-T730DW", "Impresoras de tinta", "Brother", 85_000, 5,
       "Multifuncional de tinta continua con Wi-Fi, dúplex y alimentador automático (ADF).", costo=69_700),
    _p("Brother MFC-T930DW", "Impresoras de tinta", "Brother", 133_500, 4,
       "Multifuncional con Wi-Fi, Ethernet, dúplex y ADF. Oferta limitada en la web.", antes=140_000),
    _p("Brother MFC-T4500DW A3", "Impresoras de tinta", "Brother", 280_000, 2,
       "Multifuncional de formato A3 con Wi-Fi, Ethernet, dúplex y ADF."),
    _p("Epson EcoTank L4260", "Impresoras de tinta", "Epson", 93_000, 6, "Multifuncional EcoTank con Wi-Fi y dúplex."),
    _p("Epson EcoTank L5590", "Impresoras de tinta", "Epson", 115_000, 4, "Multifuncional EcoTank con Wi-Fi y dúplex."),
    _p("Epson WorkForce Pro EM-C8100", "Impresoras de tinta", "Epson", 850_000, 1,
       "Multifuncional EcoTank de oficina con Wi-Fi y dúplex."),
    # Impresoras y multifuncionales láser
    _p("Brother HL-1212W", "Impresoras y multifuncionales láser", "Brother", 40_000, 8,
       "Impresora láser blanco y negro con Wi-Fi."),
    _p("Brother MFC-L5915DW", "Impresoras y multifuncionales láser", "Brother", 245_000, 2,
       "Multifuncional láser blanco y negro."),
    _p("Ricoh IM 430F", "Impresoras y multifuncionales láser", "Ricoh", 430_000, 2,
       "Multifuncional láser blanco y negro."),
    _p("Ricoh IM 460F", "Impresoras y multifuncionales láser", "Ricoh", 550_000, 2,
       "Multifuncional láser blanco y negro, 220 V."),
    _p("Ricoh IM 550F", "Impresoras y multifuncionales láser", "Ricoh", 670_000, 1,
       "Multifuncional láser blanco y negro."),
    _p("Ricoh IM 600SRF", "Impresoras y multifuncionales láser", "Ricoh", 810_000, 1,
       "Multifuncional láser blanco y negro (IM 600SRF o IM 600F)."),
    _p("Ricoh IM C300F", "Impresoras y multifuncionales láser", "Ricoh", 770_000, 1, "Multifuncional láser color."),
    _p("Ricoh IM C320F", "Impresoras y multifuncionales láser", "Ricoh", 830_000, 1, "Multifuncional láser color."),
    # Fotocopiadoras y producción
    _p("Ricoh IM 2500", "Fotocopiadoras y producción", "Ricoh", 1_350_000, 1, "Multifuncional láser blanco y negro."),
    _p("Ricoh IM 5000", "Fotocopiadoras y producción", "Ricoh", 2_720_000, 1, "Multifuncional láser blanco y negro."),
    _p("Ricoh IM C2010 ARDF", "Fotocopiadoras y producción", "Ricoh", 1_870_000, 1,
       "Multifuncional láser color con alimentador ARDF."),
    _p("Ricoh Pro C5300S", "Fotocopiadoras y producción", "Ricoh", 9_900_000, 1,
       "Equipo de producción color, nuevo. Se vende con asesoría: cotícelo por WhatsApp."),
    _p("Konica Minolta bizhub C266i", "Fotocopiadoras y producción", "Konica Minolta", 2_080_000, 1,
       "Multifuncional color nueva, 220 V."),
    _p("Konica Minolta bizhub 368 seminueva", "Fotocopiadoras y producción", "Konica Minolta", 570_000, 2,
       "Multifuncional láser blanco y negro, seminueva."),
    _p("Konica Minolta bizhub 654e seminueva", "Fotocopiadoras y producción", "Konica Minolta", 700_000, 1,
       "Multifuncional láser blanco y negro, seminueva."),
    _p("Konica Minolta bizhub C658 remanufacturada", "Fotocopiadoras y producción", "Konica Minolta", 960_000, 1,
       "Multifuncional color remanufacturada."),
    _p("Konica Minolta bizhub C659 remanufacturada", "Fotocopiadoras y producción", "Konica Minolta", 1_050_000, 1,
       "Multifuncional color remanufacturada."),
    # Plotters
    _p("Plotter HP DesignJet T250 A1", "Plotters", "HP", 322_000, 2, "Plotter de formato A1."),
    # Computadoras y monitores
    _p("Notebook Advance ADV-NV9857", "Laptops y PC", "Advance", 160_000, 5, "8 GB de RAM y SSD de 256 GB.",
       costo=136_000),
    _p("Notebook Lenovo V15 Core i7-13620H", "Laptops y PC", "Lenovo", 335_000, 3,
       "Intel Core i7-13620H, 16 GB de RAM y SSD de 512 GB.", costo=284_700),
    _p("Notebook HP 15-FC0012la Ryzen 7", "Laptops y PC", "HP", 215_000, 4, "AMD Ryzen 7, 16 GB DDR4 y 512 GB."),
    _p("CPU Lenovo Core i7-10700", "Laptops y PC", "Lenovo", 550_000, 2,
       "Intel Core i7-10700 de 2.90 a 4.80 GHz, 16 GB DDR4 y SSD M.2 de 1 TB."),
    _p("Monitor Lenovo L27-4E 27 pulgadas", "Monitores", "Lenovo", 65_000, 10, "Full HD, HDMI y VGA.",
       costo=53_300),
    _p("Monitor Teros TE-2417S 24 pulgadas", "Monitores", "Teros", 52_500, 8, "Monitor de 24 pulgadas.",
       costo=43_000),
    _p("Monitor Teros TE-2471G 23.8 pulgadas", "Monitores", "Teros", 48_000, 6, "Monitor de 23.8 pulgadas.",
       gamer=True),
    _p("Monitor LG 24BK550Y-B 23.8 pulgadas", "Monitores", "LG", 79_000, 5, "Panel IPS, línea B2B.", gamer=True),
    _p("Monitor LG 24BR650 24 pulgadas", "Monitores", "LG", 120_000, 3, "Panel IPS, línea B2B, Pivot y USB.",
       gamer=True),
    _p("Disco duro externo Toshiba 1 TB", "Almacenamiento", "Toshiba", 25_000, 10, "Disco duro portátil de 1 TB."),
    _p("Disco duro WD 2 TB 7200 rpm", "Almacenamiento", "WD", 49_000, 6,
       "SATA 6 Gb/s, 3.5 pulgadas, 7200 rpm y caché de 256 MB."),
    _p("Disco duro Seagate 500 GB", "Almacenamiento", "Seagate", 20_000, 8, "Disco duro mecánico de 500 GB."),
    _p("SSD Kingston A400 240 GB", "Almacenamiento", "Kingston", 26_000, 12, "SATA 6 Gb/s, 2.5 pulgadas, 7 mm, TLC."),
    # Periféricos
    _p("Mouse inalámbrico Teros TE-1230CS", "Mouse, teclados y audio", "Teros", 3_500, 30,
       "Mouse inalámbrico dual, 3 botones, 1200 DPI.", costo=2_300, gamer=True),
    _p("Mouse gamer Teros TE-1211G", "Mouse, teclados y audio", "Teros", 4_500, 20,
       "7 botones, iluminación RGB, color negro.", antes=6_000, gamer=True),
    _p("Audífono inalámbrico Teros TE-8033N", "Mouse, teclados y audio", "Teros", 9_990, 15, "Color negro.",
       costo=6_500),
    _p("Teclado y mouse Microsoft Desktop 600", "Mouse, teclados y audio", "Microsoft", 15_000, 10,
       "Combo de teclado y mouse USB."),
    _p("Proyector Epson PowerLite E20", "Proyectores y accesorios", "Epson", 199_000, 2,
       "3400 lúmenes, resolución XGA de 1024 x 768."),
    _p("Tomacorriente inteligente Teros TE9102W", "Proyectores y accesorios", "Teros", 9_000, 12,
       "2 tomas, 2 puertos USB y Wi-Fi."),
    _p("Cable USB 2.0 para impresora", "Proyectores y accesorios", None, 1_500, 40, "Cable USB 2.0 de alta velocidad."),
    # Consumibles: tintas
    _p("Tinta Epson T664 Negro", "Tintas originales", "Epson", 4_000, 40,
       "Original. Para L110, L120, L200, L210, L300, L355 y L365.", costo=2_800),
    _p("Tinta Epson T664 Cian", "Tintas originales", "Epson", 4_000, 30,
       "Original. Para L110, L120, L200, L210, L300, L355 y L365."),
    _p("Tinta Epson T664 Magenta", "Tintas originales", "Epson", 4_000, 30,
       "Original. Para L110, L120, L200, L210, L300, L355 y L365."),
    _p("Tinta Epson T664 Amarillo", "Tintas originales", "Epson", 4_000, 30,
       "Original. Para L110, L120, L200, L210, L300, L355 y L365."),
    _p("Tinta Epson T504 Negro", "Tintas originales", "Epson", 4_500, 25,
       "Original. Para L4150, L4160, L4260, L6171 y L14150."),
    _p("Tinta Epson T504 Cian", "Tintas originales", "Epson", 4_300, 20,
       "Original. Para L4150, L4160, L4260, L6171 y L14150."),
    _p("Tinta Epson T504 Magenta", "Tintas originales", "Epson", 4_300, 20,
       "Original. Para L4150, L4160, L4260, L6171 y L14150."),
    _p("Tinta Epson T504 Amarillo", "Tintas originales", "Epson", 4_300, 20,
       "Original. Para L4150, L4160, L4260, L6171 y L14150."),
    _p("Tripack Brother BT5001 C/M/Y", "Tintas originales", "Brother", 10_500, 15,
       "Original. Para DCP-T220, DCP-T420W, DCP-T520W, DCP-T720DW, DCP-T820DW y MFC-T920DW."),
    _p("Tripack Brother D100 C/M/Y", "Tintas originales", "Brother", 10_500, 15,
       "Original. Para T530, T730, T830 y T930."),
    # Consumibles: cabezales y mantenimiento
    _p("Cabezal Brother LKB109001", "Cabezales y mantenimiento", "Brother", 42_000, 3,
       "Para DCP T220, T420, T426, T310, T510 y T520."),
    _p("Cabezal Brother LK9025001", "Cabezales y mantenimiento", "Brother", 49_000, 3,
       "Para DCP-T710W, T720W, T820W y MFC T910, T920."),
    _p("Cabezal Brother D00STP001", "Cabezales y mantenimiento", "Brother", 60_000, 2, "Para MFC-T4500DW."),
    _p("Caja de mantenimiento Epson T04D100", "Cabezales y mantenimiento", "Epson", 22_000, 6,
       "Para L6171, L6161, L14150, M2170 y M3170."),
    # Consumibles: repuestos Konica Minolta
    _p("Banda de transferencia Konica Minolta C224", "Repuestos Konica Minolta", "Konica Minolta", 69_000, 2,
       "Para bizhub C224, C284, C364, C454 y C554."),
    _p("Banda de transferencia Konica Minolta C452", "Repuestos Konica Minolta", "Konica Minolta", 75_000, 2,
       "Para bizhub C452, C552, C652, C654 y C754."),
    _p("Bandeja receptora Konica Minolta C284", "Repuestos Konica Minolta", "Konica Minolta", 18_000, 4,
       "Para bizhub C284 y C364."),
    _p("Bocina original Konica Minolta 250", "Repuestos Konica Minolta", "Konica Minolta", 6_500, 8,
       "Para bizhub 250, di2510, 163, 211, 162 y 152."),
    _p("Bocina shaft developing Konica Minolta 751", "Repuestos Konica Minolta", "Konica Minolta", 4_500, 8,
       "Original. Para bizhub 751 y 600."),
    _p("Botella de tóner residual Konica Minolta WX-103", "Repuestos Konica Minolta", "Konica Minolta", 19_000, 6,
       "Para bizhub 224, 368, 454e, 458, 554e y C558."),
    _p("Clutch original Konica Minolta Di 3510", "Repuestos Konica Minolta", "Konica Minolta", 19_000, 4,
       "Para Di 3510 y bizhub 250, 350 y 362."),
    # Consumibles: etiquetas, papel y oficina
    _p("Cinta Brother TZe-S231 12 mm", "Etiquetas y cintas", "Brother", 8_800, 10, "Negro sobre blanco."),
    _p("Etiquetas Brother DK-2205 rollo continuo", "Etiquetas y cintas", "Brother", 29_500, 5,
       "Rollo continuo de etiquetas."),
    _p("Papel bond Gallo Copy A4 75 g", "Papel y oficina", "Gallo", 12_500, 20, "Caja de 5 millares."),
    _p("Papel bond Report A4 75 g", "Papel y oficina", "Report", 12_700, 20, "Caja de 5 millares."),
    _p("Papel bond Gallo A3 75 g", "Papel y oficina", "Gallo", 17_500, 10, "Caja de 2.5 millares."),
    _p("Rollo papel plotter Gallo 90 g A0", "Papel y oficina", "Gallo", 12_000, 8,
       "Bond de 36 pulgadas por 45 m, caja de 4 rollos."),
    _p("Rollo papel plotter Gallo 90 g A1", "Papel y oficina", "Gallo", 12_200, 8,
       "Bond de 24 pulgadas por 45 m, caja de 4 rollos."),
    _p("Fólder manila Gallo A4", "Papel y oficina", "Gallo", 13_250, 10, "Caja de 500 unidades."),
    _p("Guillotina Facao 46 cm A3", "Papel y oficina", "Facao", 31_000, 3, "Guillotina para formato A3."),
    # Teléfonos
    _p("Ulefone Armor 28 Ultra 5G 16GB + 1TB", "Smartphones resistentes", "Ulefone", 435_000, 5,
       "Smartphone resistente 5G.", costo=369_700),
    _p("Ulefone Armor 29 Ultra 5G 16GB + 1TB", "Smartphones resistentes", "Ulefone", 370_000, 4,
       "Smartphone resistente 5G."),
    _p("Ulefone Armor 34 Pro+ 16GB + 512GB", "Smartphones resistentes", "Ulefone", 275_000, 4,
       "Smartphone resistente."),
    _p("RugOne Xever 7 Pro 5G 12GB + 512GB", "Smartphones resistentes", "RugOne", 265_000, 3,
       "Smartphone resistente 5G."),
    _p("RugOne Xever 7 5G 12GB + 512GB", "Smartphones resistentes", "RugOne", 215_000, 3,
       "Smartphone resistente 5G."),
    _p("Ulefone Armor 27T Pro 5G 12GB + 256GB", "Smartphones resistentes", "Ulefone", 215_000, 4,
       "Smartphone resistente 5G."),
    _p("Ulefone Armor 25T Pro 8GB + 256GB", "Smartphones resistentes", "Ulefone", 175_000, 4,
       "Smartphone resistente."),
    _p("Oukitel WP33 Pro 5G 24GB + 256GB", "Smartphones resistentes", "Oukitel", 170_000, 7,
       "Batería de 22 000 mAh, pantalla FHD de 6.6 pulgadas y cámara de 64 MP.", costo=144_500),
    _p("Oukitel WP30 Pro 5G 24GB + 512GB", "Smartphones resistentes", "Oukitel", 165_000, 4,
       "Pantalla dual, batería de 11 000 mAh, carga de 120 W y cámara de 108 MP."),
    _p("Oukitel WP35 5G 24GB + 256GB", "Smartphones resistentes", "Oukitel", 135_000, 5,
       "Batería de 11 000 mAh y doble SIM.", antes=150_000),
    _p("Ulefone Armor X16 Pro 5G 8GB + 256GB", "Smartphones resistentes", "Ulefone", 142_000, 4,
       "Smartphone resistente 5G."),
    _p("Ulefone Armor X31 Pro 5G 8GB + 256GB", "Smartphones resistentes", "Ulefone", 135_000, 4,
       "Smartphone resistente 5G."),
    _p("Ulefone RugKing 3 Pro 4G 8GB + 128GB", "Smartphones resistentes", "Ulefone", 80_000, 6,
       "Smartphone resistente 4G."),
    _p("Ulefone RugKing 2 Pro 4G 4GB + 64GB", "Smartphones resistentes", "Ulefone", 70_000, 6,
       "Smartphone resistente 4G."),
    _p("Ulefone Armor Pad 3 Pro 4G 8GB + 256GB", "Tablets", "Ulefone", 160_000, 3, "Tablet resistente 4G."),
    _p("Ulefone RugKing Pad Pro 4G 8GB + 128GB", "Tablets", "Ulefone", 90_000, 3, "Tablet resistente 4G."),
    _p("Endoscopio Ulefone uSmart E03", "Accesorios para celular", "Ulefone", 49_500, 3,
       "Cámara de inspección para celular."),
    _p("Endoscopio Ulefone uSmart E02", "Accesorios para celular", "Ulefone", 20_000, 4,
       "Cámara de inspección para celular."),
    _p("Cargador inalámbrico Ulefone 50W", "Accesorios para celular", "Ulefone", 20_000, 6,
       "Con soporte, color negro."),
    _p("Microscopio digital Ulefone uSmart C01", "Accesorios para celular", "Ulefone", 17_000, 4,
       "Microscopio para celular."),
    _p("Pantalla Oukitel WP35", "Accesorios para celular", "Oukitel", 16_500, 3, "Pantalla de repuesto."),
    _p("Pantalla Oukitel WP33 Pro", "Accesorios para celular", "Oukitel", 16_500, 3, "Pantalla de repuesto."),
    _p("Funda Ulefone RugKing serie 2", "Accesorios para celular", "Ulefone", 7_000, 8, "Color negro."),
    _p("Funda Ulefone Armor serie 28", "Accesorios para celular", "Ulefone", 7_000, 8, "Color negro."),
    _p("Cable USB tipo C Oukitel WP33 Pro", "Accesorios para celular", "Oukitel", 3_500, 10, "Cable original."),
    # Software
    _p("Antivirus Kaspersky Standard 1 PC 1 año", "Software y licencias", "Kaspersky", 9_000, 20,
       "Licencia para 1 PC durante 1 año.", costo=6_700),
)
