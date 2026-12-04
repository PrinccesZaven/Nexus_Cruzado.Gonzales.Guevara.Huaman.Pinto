-- Consultas listas para ejecutar desde VS Code (extensión SQLite: seleccione una y elija Run Selected Query).
-- Abra antes la base datos/nexus_digital.sqlite con Ctrl+Shift+P > SQLite: Open Database.

SELECT * FROM v_inventario ORDER BY categoria, nombre;

SELECT nombre, categoria, stock FROM v_inventario
WHERE estado_stock <> 'OK'
ORDER BY stock;

SELECT * FROM v_historial_compras ORDER BY fecha DESC;

SELECT * FROM v_historial_ventas ORDER BY fecha DESC, venta_id DESC;

SELECT * FROM v_ganancia_por_venta ORDER BY fecha DESC;

SELECT p.nombre, SUM(d.cantidad) AS unidades_vendidas
FROM detalle_venta d
JOIN productos p ON p.id = d.producto_id
GROUP BY p.id
ORDER BY unidades_vendidas DESC
LIMIT 5;

SELECT c.nombre AS categoria,
       printf('%.2f', SUM(d.subtotal_centimos) / 100.0) AS ventas_brutas_soles,
       printf('%.2f', SUM(d.cantidad * d.costo_unitario_centimos) / 100.0) AS costo_soles
FROM detalle_venta d
JOIN productos p  ON p.id = d.producto_id
JOIN categorias c ON c.id = p.categoria_id
GROUP BY c.id
ORDER BY SUM(d.subtotal_centimos) DESC;

SELECT cl.nombre, COUNT(v.id) AS compras,
       printf('%.2f', SUM(v.total_centimos) / 100.0) AS total_soles
FROM ventas v
JOIN clientes cl ON cl.id = v.cliente_id
GROUP BY cl.id
ORDER BY SUM(v.total_centimos) DESC;

SELECT * FROM v_trabajos_pendientes ORDER BY trabajador_asignado, fecha_ingreso;

SELECT nombre,
       margen_minimo_pb / 100.0      AS minimo_pct,
       margen_recomendado_pb / 100.0 AS recomendado_pct,
       margen_premium_pb / 100.0     AS premium_pct
FROM categorias
ORDER BY nombre;

SELECT u.usuario, u.nombre, COUNT(v.id) AS ventas,
       printf('%.2f', COALESCE(SUM(v.total_centimos), 0) / 100.0) AS total_soles
FROM usuarios u
LEFT JOIN ventas v ON v.usuario_id = u.id
GROUP BY u.id
ORDER BY SUM(v.total_centimos) DESC;

SELECT id, usuario, nombre, rol,
       CASE WHEN eliminado_en IS NOT NULL THEN 'ELIMINADO (con historial)' ELSE 'ACTIVO' END AS estado,
       intentos_fallidos, bloqueado_hasta, ultimo_acceso
FROM usuarios
ORDER BY rol, usuario;

SELECT t.nombre AS trabajador,
       SUM(o.estado IN ('COMPLETADO', 'ENTREGADO')) AS completados,
       SUM(o.estado IN ('PENDIENTE', 'EN_PROCESO'))  AS pendientes
FROM usuarios t
LEFT JOIN ordenes_servicio o ON o.tecnico_id = t.id
WHERE t.rol = 'TRABAJADOR' AND t.eliminado_en IS NULL
GROUP BY t.id
ORDER BY completados DESC;

SELECT ruta, margen_minimo_pb / 100 AS minimo_pct, margen_recomendado_pb / 100 AS recomendado_pct,
       margen_premium_pb / 100 AS premium_pct
FROM v_categorias ORDER BY ruta;

WITH RECURSIVE rama (id) AS (
    SELECT id FROM categorias WHERE nombre = 'Computadoras y monitores'
    UNION ALL
    SELECT c.id FROM categorias c JOIN rama r ON c.padre_id = r.id
)
SELECT p.nombre, p.stock FROM productos p WHERE p.categoria_id IN (SELECT id FROM rama) ORDER BY p.nombre;

SELECT c.tipo_documento, c.numero_documento, c.nombre, u.ultimo_acceso
FROM clientes c JOIN usuarios u ON u.cliente_id = c.id AND u.eliminado_en IS NULL
ORDER BY c.nombre;

SELECT v.id AS venta, v.fecha, v.canal, pa.metodo, pa.detalle, pa.codigo_operacion,
       printf('%.2f', pa.monto_centimos / 100.0) AS monto_soles
FROM ventas v JOIN pagos pa ON pa.venta_id = v.id
ORDER BY v.id DESC;

SELECT m.nombre AS marca, m.aliada, COUNT(p.id) AS productos
FROM marcas m LEFT JOIN productos p ON p.marca_id = m.id
GROUP BY m.id ORDER BY productos DESC, m.nombre;

SELECT p.nombre, printf('%.2f', p.precio_antes_centimos / 100.0) AS antes_soles,
       printf('%.2f', p.precio_centimos / 100.0) AS ahora_soles,
       printf('%.0f %%', (p.precio_antes_centimos - p.precio_centimos) * 100.0 / p.precio_antes_centimos) AS ahorro
FROM productos p WHERE p.precio_antes_centimos IS NOT NULL ORDER BY p.nombre;

SELECT p.nombre, m.nombre AS marca, 'https://www.nexusdigitalsrl.com/collections/' || c.seccion_web AS seccion_en_la_web
FROM productos p JOIN v_categorias c ON c.id = p.categoria_id LEFT JOIN marcas m ON m.id = p.marca_id
WHERE p.gamer = 1 ORDER BY p.nombre;
