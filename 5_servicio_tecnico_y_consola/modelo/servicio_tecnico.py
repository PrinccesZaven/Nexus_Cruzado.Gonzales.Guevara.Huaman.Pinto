"""Servicio técnico: equipos que los clientes dejan para reparar.

Propósito: registrar cada equipo, asignarlo a un técnico y seguir su avance.

Ciclo de vida: PENDIENTE → EN_PROCESO → COMPLETADO → ENTREGADO, o CANCELADO.
Cada técnico solo puede cambiar los trabajos asignados a él (la condición "AND tecnico_id = ?"
de cada UPDATE lo garantiza) y cada cliente solo ve sus propios equipos.

Recursión: linea_de_tiempo arma recursivamente las etapas que ya pasó, la actual y las que faltan.
"""
from modelo.base_datos.conexion import consultar, ejecutar, uno
from modelo.errores import ErrorNegocio

ESTADOS_ABIERTOS = ("PENDIENTE", "EN_PROCESO")
ETAPAS = (("PENDIENTE", "Recibido en tienda"), ("EN_PROCESO", "En reparación"),
          ("COMPLETADO", "Listo para recoger"), ("ENTREGADO", "Entregado"))
_CONSULTA = ("SELECT o.id, o.fecha_ingreso, o.equipo, o.falla_reportada, o.estado, o.costo_estimado_centimos, "
             "o.trabajo_realizado, o.completado_en, o.actualizado_en, o.tecnico_id, o.cliente_id, "
             "c.nombre AS cliente, c.telefono AS telefono_cliente, t.nombre AS tecnico, u.usuario AS registrado_por "
             "FROM ordenes_servicio o JOIN clientes c ON c.id = o.cliente_id JOIN usuarios u ON u.id = o.usuario_id "
             "LEFT JOIN usuarios t ON t.id = o.tecnico_id")
_ACTUALIZADO = "actualizado_en = datetime('now', 'localtime')"


def linea_de_tiempo(estado, etapas=ETAPAS, alcanzada=False):
    """Arma recursivamente las etapas de un trabajo con su situación.

    Entradas: estado actual del trabajo.
    Salidas: lista de {"clave", "texto", "situacion"}, donde situación es "hecha", "actual" o
    "pendiente". Un trabajo cancelado muestra todas las etapas como pendientes.
    """
    if not etapas:
        return []
    clave, texto = etapas[0]
    es_actual = clave == estado
    situacion = "pendiente" if alcanzada else ("actual" if es_actual else "hecha")
    if estado not in dict(ETAPAS):
        situacion = "pendiente"
    return [{"clave": clave, "texto": texto, "situacion": situacion}] + linea_de_tiempo(
        estado, etapas[1:], alcanzada or es_actual)


def _cambiar(con, sql, parametros, error):
    """Ejecuta un UPDATE condicionado y falla si no se modificó exactamente un trabajo."""
    if ejecutar(con, f"UPDATE ordenes_servicio SET {sql}", *parametros).rowcount != 1:
        raise ErrorNegocio(error)


def _validar_trabajador(con, tecnico_id):
    """Comprueba que el id corresponda a un técnico activo."""
    if not uno(con, "SELECT 1 FROM usuarios WHERE id = ? AND rol = 'TRABAJADOR' AND activo = 1 "
                    "AND eliminado_en IS NULL", tecnico_id):
        raise ErrorNegocio("El trabajador elegido no existe o no está activo.")


def registrar_orden(con, cliente_id, equipo, falla, costo, usuario_id, tecnico_id=None):
    """Registra el ingreso de un equipo. Salidas: el número de trabajo."""
    if tecnico_id is not None:
        _validar_trabajador(con, tecnico_id)
    return ejecutar(con, "INSERT INTO ordenes_servicio (cliente_id, equipo, falla_reportada, costo_estimado_centimos, "
                         "usuario_id, tecnico_id) VALUES (?, ?, ?, ?, ?, ?)",
                    cliente_id, equipo, falla, costo, usuario_id, tecnico_id).lastrowid


def asignar_trabajador(con, orden_id, tecnico_id):
    """Asigna o reasigna un trabajo abierto a un técnico (vuelve a PENDIENTE)."""
    _validar_trabajador(con, tecnico_id)
    _cambiar(con, f"tecnico_id = ?, estado = 'PENDIENTE', {_ACTUALIZADO} WHERE id = ? "
                  "AND estado IN ('PENDIENTE', 'EN_PROCESO')",
             (tecnico_id, orden_id), "Solo se pueden asignar trabajos pendientes o en proceso.")


def entregar_al_cliente(con, orden_id):
    """Marca como entregado un trabajo completado."""
    _cambiar(con, f"estado = 'ENTREGADO', {_ACTUALIZADO} WHERE id = ? AND estado = 'COMPLETADO'",
             (orden_id,), "Solo se pueden entregar trabajos completados.")


def cancelar(con, orden_id):
    """Cancela un trabajo pendiente o en proceso."""
    _cambiar(con, f"estado = 'CANCELADO', {_ACTUALIZADO} WHERE id = ? AND estado IN ('PENDIENTE', 'EN_PROCESO')",
             (orden_id,), "Solo se pueden cancelar trabajos pendientes o en proceso.")


def listar_ordenes(con, estados=None, tecnico_id=None, cliente_id=None):
    """Lista trabajos, con filtros opcionales por estados, técnico o cliente, ordenados por número."""
    filtros, parametros = [], []
    if estados:
        filtros.append(f"o.estado IN ({', '.join('?' * len(estados))})")
        parametros += estados
    for campo, valor in (("o.tecnico_id", tecnico_id), ("o.cliente_id", cliente_id)):
        if valor is not None:
            filtros.append(f"{campo} = ?")
            parametros.append(valor)
    donde = " WHERE " + " AND ".join(filtros) if filtros else ""
    return consultar(con, _CONSULTA + donde + " ORDER BY o.id", *parametros)


def obtener_orden(con, orden_id):
    """Un trabajo por su número, o None."""
    return uno(con, _CONSULTA + " WHERE o.id = ?", orden_id)


def mis_trabajos(con, tecnico_id, abiertos=True):
    """Trabajos de un técnico: abiertos (por defecto) o ya completados y entregados."""
    return listar_ordenes(con, ESTADOS_ABIERTOS if abiertos else ("COMPLETADO", "ENTREGADO"), tecnico_id)


def equipos_del_cliente(con, cliente_id):
    """Equipos de un cliente, del más reciente al más antiguo, cada uno con su línea de tiempo."""
    return [{**dict(o), "etapas": linea_de_tiempo(o["estado"])}
            for o in reversed(listar_ordenes(con, cliente_id=cliente_id))]


def iniciar_trabajo(con, tecnico_id, orden_id):
    """El técnico empieza un trabajo suyo que estaba pendiente."""
    _cambiar(con, f"estado = 'EN_PROCESO', {_ACTUALIZADO} WHERE id = ? AND tecnico_id = ? AND estado = 'PENDIENTE'",
             (orden_id, tecnico_id), "Ese trabajo no está entre sus trabajos pendientes.")


def completar_trabajo(con, tecnico_id, orden_id, trabajo):
    """El técnico marca un trabajo suyo como completado, con la descripción de lo que hizo."""
    _cambiar(con, f"estado = 'COMPLETADO', trabajo_realizado = ?, completado_en = datetime('now', 'localtime'), "
                  f"{_ACTUALIZADO} WHERE id = ? AND tecnico_id = ? AND estado IN ('PENDIENTE', 'EN_PROCESO')",
             (trabajo, orden_id, tecnico_id), "Ese trabajo no está entre sus trabajos abiertos.")
