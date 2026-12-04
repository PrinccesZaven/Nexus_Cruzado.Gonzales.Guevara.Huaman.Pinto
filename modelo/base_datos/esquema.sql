PRAGMA foreign_keys = ON;

-- Esquema de Nexus Digital (versión 8).
-- Las restricciones CHECK repiten las reglas de validación del modelo como segunda defensa:
-- aunque alguien edite la base a mano, no acepta datos imposibles.
-- Montos en céntimos y márgenes en puntos básicos (10 000 = 100 %).
-- v_categorias recorre el árbol de categorías con una consulta recursiva (WITH RECURSIVE)
-- y hereda los márgenes del padre cuando una subcategoría no tiene los suyos.
-- Ningún producto cuesta menos de S/ 1.00 ni más de S/ 100,000.00 (de 100 a 10 000 000 céntimos).
-- marcas, la descripción, el precio anterior de las ofertas, la colección Gamers y la sección de la web
-- de cada categoría vienen de la tienda web de la empresa (modelo/base_datos/datos_iniciales.py).
-- Los ceros se cuentan como length(x) - length(replace(x, '0', '')): DNI 1, RUC 2, celular 1.
-- La tabla pagos nunca guarda el número completo de una tarjeta: su CHECK rechaza 13 o más dígitos seguidos.

CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY,
    usuario TEXT NOT NULL UNIQUE CHECK (length(usuario) BETWEEN 4 AND 20),
    nombre TEXT NOT NULL CHECK (length(nombre) BETWEEN 3 AND 60),
    rol TEXT NOT NULL CHECK (rol IN ('ADMIN', 'TRABAJADOR', 'CLIENTE')),
    cliente_id INTEGER UNIQUE REFERENCES clientes (id),
    clave_hash TEXT NOT NULL,
    activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    eliminado_en TEXT,
    intentos_fallidos INTEGER NOT NULL DEFAULT 0 CHECK (intentos_fallidos >= 0),
    bloqueado_hasta TEXT,
    ultimo_acceso TEXT,
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK ((rol = 'CLIENTE') = (cliente_id IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS categorias (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE CHECK (length(nombre) BETWEEN 3 AND 40),
    padre_id INTEGER REFERENCES categorias (id) CHECK (padre_id IS NULL OR padre_id <> id),
    margen_minimo_pb INTEGER CHECK (margen_minimo_pb BETWEEN 0 AND 9000),
    margen_recomendado_pb INTEGER CHECK (margen_recomendado_pb BETWEEN 0 AND 9000),
    margen_premium_pb INTEGER CHECK (margen_premium_pb BETWEEN 0 AND 9000),
    seccion_web TEXT CHECK (seccion_web IS NULL OR (length(seccion_web) BETWEEN 3 AND 60
                                                    AND seccion_web NOT GLOB '*[^a-z0-9-]*')),
    CHECK ((margen_minimo_pb IS NULL) = (margen_recomendado_pb IS NULL)
       AND (margen_minimo_pb IS NULL) = (margen_premium_pb IS NULL)),
    CHECK (margen_minimo_pb IS NULL OR (margen_minimo_pb <= margen_recomendado_pb
                                        AND margen_recomendado_pb <= margen_premium_pb)),
    CHECK (padre_id IS NOT NULL OR margen_minimo_pb IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS marcas (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(nombre) BETWEEN 2 AND 30),
    aliada INTEGER NOT NULL DEFAULT 0 CHECK (aliada IN (0, 1))
);

CREATE TABLE IF NOT EXISTS productos (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(nombre) BETWEEN 3 AND 50),
    categoria_id INTEGER NOT NULL REFERENCES categorias (id),
    marca_id INTEGER REFERENCES marcas (id),
    descripcion TEXT CHECK (descripcion IS NULL OR length(descripcion) BETWEEN 10 AND 200),
    proveedor TEXT NOT NULL DEFAULT 'Inventario inicial' CHECK (length(proveedor) BETWEEN 3 AND 50),
    costo_centimos INTEGER NOT NULL CHECK (costo_centimos BETWEEN 100 AND 10000000),
    precio_centimos INTEGER NOT NULL CHECK (precio_centimos BETWEEN 100 AND 10000000),
    precio_antes_centimos INTEGER CHECK (precio_antes_centimos IS NULL
                                         OR precio_antes_centimos BETWEEN precio_centimos + 1 AND 10000000),
    gamer INTEGER NOT NULL DEFAULT 0 CHECK (gamer IN (0, 1)),
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock BETWEEN 0 AND 9999),
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    actualizado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY,
    tipo_documento TEXT NOT NULL CHECK (tipo_documento IN ('DNI', 'RUC')),
    numero_documento TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL CHECK (length(nombre) BETWEEN 3 AND 60),
    telefono TEXT CHECK (telefono IS NULL OR (length(telefono) = 9 AND telefono GLOB '9[0-9]*'
                                              AND length(telefono) - length(replace(telefono, '0', '')) <= 1)),
    creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK ((tipo_documento = 'DNI' AND length(numero_documento) = 8)
        OR (tipo_documento = 'RUC' AND length(numero_documento) = 11)),
    CHECK (numero_documento NOT GLOB '*[^0-9]*'),
    CHECK (length(numero_documento) - length(replace(numero_documento, '0', ''))
           <= CASE tipo_documento WHEN 'DNI' THEN 1 ELSE 2 END)
);

CREATE TABLE IF NOT EXISTS compras (
    id INTEGER PRIMARY KEY,
    fecha TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    proveedor TEXT NOT NULL,
    producto_id INTEGER NOT NULL REFERENCES productos (id),
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    costo_unitario_centimos INTEGER NOT NULL CHECK (costo_unitario_centimos >= 100),
    total_centimos INTEGER NOT NULL CHECK (total_centimos = cantidad * costo_unitario_centimos),
    usuario_id INTEGER REFERENCES usuarios (id)
);

CREATE TABLE IF NOT EXISTS ventas (
    id INTEGER PRIMARY KEY,
    fecha TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    cliente_id INTEGER NOT NULL REFERENCES clientes (id),
    subtotal_centimos INTEGER NOT NULL CHECK (subtotal_centimos > 0),
    descuento_centimos INTEGER NOT NULL DEFAULT 0 CHECK (descuento_centimos >= 0),
    total_centimos INTEGER NOT NULL CHECK (total_centimos = subtotal_centimos - descuento_centimos),
    igv_centimos INTEGER NOT NULL CHECK (igv_centimos >= 0),
    usuario_id INTEGER NOT NULL REFERENCES usuarios (id),
    canal TEXT NOT NULL DEFAULT 'TIENDA' CHECK (canal IN ('TIENDA', 'EN_LINEA'))
);

CREATE TABLE IF NOT EXISTS pagos (
    id INTEGER PRIMARY KEY,
    venta_id INTEGER NOT NULL UNIQUE REFERENCES ventas (id),
    metodo TEXT NOT NULL CHECK (metodo IN ('EFECTIVO', 'TARJETA', 'YAPE', 'TRANSFERENCIA')),
    detalle TEXT NOT NULL CHECK (length(detalle) BETWEEN 3 AND 80
                                 AND detalle NOT GLOB '*[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]*'),
    codigo_operacion TEXT NOT NULL UNIQUE CHECK (length(codigo_operacion) BETWEEN 8 AND 30),
    monto_centimos INTEGER NOT NULL CHECK (monto_centimos > 0),
    estado TEXT NOT NULL DEFAULT 'APROBADO' CHECK (estado = 'APROBADO'),
    fecha TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS detalle_venta (
    id INTEGER PRIMARY KEY,
    venta_id INTEGER NOT NULL REFERENCES ventas (id),
    producto_id INTEGER NOT NULL REFERENCES productos (id),
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unitario_centimos INTEGER NOT NULL CHECK (precio_unitario_centimos >= 100),
    costo_unitario_centimos INTEGER NOT NULL CHECK (costo_unitario_centimos >= 100),
    subtotal_centimos INTEGER NOT NULL CHECK (subtotal_centimos = cantidad * precio_unitario_centimos)
);

CREATE TABLE IF NOT EXISTS ordenes_servicio (
    id INTEGER PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes (id),
    equipo TEXT NOT NULL CHECK (length(equipo) BETWEEN 3 AND 60),
    falla_reportada TEXT NOT NULL CHECK (length(falla_reportada) BETWEEN 10 AND 200),
    costo_estimado_centimos INTEGER NOT NULL CHECK (costo_estimado_centimos BETWEEN 0 AND 500000),
    estado TEXT NOT NULL DEFAULT 'PENDIENTE'
        CHECK (estado IN ('PENDIENTE', 'EN_PROCESO', 'COMPLETADO', 'ENTREGADO', 'CANCELADO')),
    tecnico_id INTEGER REFERENCES usuarios (id),
    trabajo_realizado TEXT,
    fecha_ingreso TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    completado_en TEXT,
    actualizado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    usuario_id INTEGER NOT NULL REFERENCES usuarios (id),
    CHECK (estado NOT IN ('COMPLETADO', 'ENTREGADO') OR (trabajo_realizado IS NOT NULL AND completado_en IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS idx_compras_producto ON compras (producto_id);
CREATE INDEX IF NOT EXISTS idx_ventas_cliente ON ventas (cliente_id);
CREATE INDEX IF NOT EXISTS idx_ventas_usuario ON ventas (usuario_id);
CREATE INDEX IF NOT EXISTS idx_detalle_venta_venta ON detalle_venta (venta_id);
CREATE INDEX IF NOT EXISTS idx_ordenes_estado ON ordenes_servicio (estado);
CREATE INDEX IF NOT EXISTS idx_ordenes_tecnico ON ordenes_servicio (tecnico_id);
CREATE INDEX IF NOT EXISTS idx_ordenes_cliente ON ordenes_servicio (cliente_id);
CREATE INDEX IF NOT EXISTS idx_categorias_padre ON categorias (padre_id);
CREATE INDEX IF NOT EXISTS idx_productos_marca ON productos (marca_id);

CREATE VIEW IF NOT EXISTS v_categorias AS
WITH RECURSIVE arbol (id, nombre, padre_id, nivel, ruta, minimo, recomendado, premium, seccion) AS (
    SELECT id, nombre, padre_id, 0, nombre, margen_minimo_pb, margen_recomendado_pb, margen_premium_pb, seccion_web
    FROM categorias WHERE padre_id IS NULL
    UNION ALL
    SELECT c.id, c.nombre, c.padre_id, a.nivel + 1, a.ruta || ' > ' || c.nombre,
           COALESCE(c.margen_minimo_pb, a.minimo), COALESCE(c.margen_recomendado_pb, a.recomendado),
           COALESCE(c.margen_premium_pb, a.premium), COALESCE(c.seccion_web, a.seccion)
    FROM categorias c JOIN arbol a ON c.padre_id = a.id
    WHERE a.nivel < 5
)
SELECT id, nombre, padre_id, nivel, ruta, minimo AS margen_minimo_pb, recomendado AS margen_recomendado_pb,
       premium AS margen_premium_pb, seccion AS seccion_web
FROM arbol;

CREATE VIEW IF NOT EXISTS v_inventario AS
SELECT p.id, p.nombre, c.ruta AS categoria, m.nombre AS marca, p.stock,
       printf('%.2f', p.costo_centimos / 100.0) AS costo_soles,
       printf('%.2f', p.precio_centimos / 100.0) AS precio_soles,
       printf('%.1f %%', (p.precio_centimos - p.costo_centimos) * 100.0 / p.precio_centimos) AS margen,
       CASE WHEN p.stock = 0 THEN 'AGOTADO' WHEN p.stock <= 3 THEN 'STOCK BAJO' ELSE 'OK' END AS estado_stock
FROM productos p JOIN v_categorias c ON c.id = p.categoria_id LEFT JOIN marcas m ON m.id = p.marca_id;

CREATE VIEW IF NOT EXISTS v_historial_compras AS
SELECT co.id AS compra_id, co.fecha, co.proveedor, p.nombre AS producto, co.cantidad,
       printf('%.2f', co.costo_unitario_centimos / 100.0) AS costo_unitario_soles,
       printf('%.2f', co.total_centimos / 100.0) AS total_soles,
       COALESCE(u.usuario, 'sistema') AS registrado_por
FROM compras co JOIN productos p ON p.id = co.producto_id LEFT JOIN usuarios u ON u.id = co.usuario_id;

CREATE VIEW IF NOT EXISTS v_historial_ventas AS
SELECT v.id AS venta_id, v.fecha, cl.tipo_documento || ' ' || cl.numero_documento AS documento,
       cl.nombre AS cliente, p.nombre AS producto, d.cantidad,
       printf('%.2f', d.precio_unitario_centimos / 100.0) AS precio_unitario_soles,
       printf('%.2f', d.subtotal_centimos / 100.0) AS subtotal_linea_soles,
       printf('%.2f', v.total_centimos / 100.0) AS total_venta_soles, u.usuario AS vendedor
FROM ventas v JOIN usuarios u ON u.id = v.usuario_id JOIN clientes cl ON cl.id = v.cliente_id
JOIN detalle_venta d ON d.venta_id = v.id JOIN productos p ON p.id = d.producto_id;

CREATE VIEW IF NOT EXISTS v_ganancia_por_venta AS
SELECT v.id AS venta_id, v.fecha, printf('%.2f', v.total_centimos / 100.0) AS total_soles,
       printf('%.2f', SUM(d.cantidad * d.costo_unitario_centimos) / 100.0) AS costo_soles,
       printf('%.2f', (v.total_centimos - SUM(d.cantidad * d.costo_unitario_centimos)) / 100.0) AS ganancia_soles
FROM ventas v JOIN detalle_venta d ON d.venta_id = v.id GROUP BY v.id;

CREATE VIEW IF NOT EXISTS v_trabajos_mantenimiento AS
SELECT o.id, o.fecha_ingreso, cl.nombre AS cliente, o.equipo, o.falla_reportada, o.estado,
       COALESCE(t.nombre, 'SIN ASIGNAR') AS trabajador_asignado, o.trabajo_realizado, o.completado_en,
       printf('%.2f', o.costo_estimado_centimos / 100.0) AS costo_estimado_soles, u.usuario AS registrado_por
FROM ordenes_servicio o JOIN clientes cl ON cl.id = o.cliente_id JOIN usuarios u ON u.id = o.usuario_id
LEFT JOIN usuarios t ON t.id = o.tecnico_id;

CREATE VIEW IF NOT EXISTS v_trabajos_pendientes AS
SELECT * FROM v_trabajos_mantenimiento WHERE estado IN ('PENDIENTE', 'EN_PROCESO');
