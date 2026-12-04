"""Cuentas, contraseñas, inicio de sesión y permisos.

Propósito: decidir quién puede entrar y qué puede hacer. Hay tres roles:
ADMIN (Richard Soto), TRABAJADOR (técnicos del taller) y CLIENTE (compradores con cuenta).

Decisiones de seguridad:
- Solo se guarda la huella scrypt de cada contraseña, con una sal aleatoria.
- Usuario inexistente y contraseña incorrecta dan el mismo mensaje y tardan lo mismo.
- Tras 5 fallos seguidos la cuenta se bloquea 5 minutos.
"""
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from modelo import config
from modelo.base_datos import datos_iniciales
from modelo.base_datos.conexion import consultar, ejecutar, uno
from modelo.errores import ErrorAutenticacion, ErrorNegocio

MENSAJE_CREDENCIALES = "Usuario o contraseña incorrectos."
MENSAJE_CREDENCIALES_CLIENTE = "Documento o contraseña incorrectos."
_FORMATO_FECHA = "%Y-%m-%d %H:%M:%S"
PERMISOS = {
    "panel": ("ADMIN",), "catalogo": ("ADMIN",), "ventas": ("ADMIN",), "servicio_tecnico": ("ADMIN",),
    "historial": ("ADMIN",), "trabajadores": ("ADMIN",), "clientes": ("ADMIN",),
    "mis_trabajos": ("TRABAJADOR",), "portal_cliente": ("CLIENTE",),
    "contacto": ("ADMIN", "TRABAJADOR", "CLIENTE"),
}
_COLUMNAS = "id, usuario, nombre, rol, cliente_id, clave_hash, activo, eliminado_en, intentos_fallidos, bloqueado_hasta"


@dataclass(frozen=True)
class Sesion:
    """Datos de la persona que inició sesión. Es inmutable: nadie puede cambiar su rol a mitad de camino."""

    usuario_id: int
    usuario: str
    nombre: str
    rol: str
    cliente_id: int | None = None

    def puede(self, permiso):
        """Indica si el rol de la sesión tiene el permiso pedido (ver PERMISOS)."""
        return self.rol in PERMISOS.get(permiso, ())

    @property
    def nombre_rol(self):
        """Nombre del rol para mostrar en pantalla."""
        return config.ROLES[self.rol]


def generar_hash(clave, sal=None):
    """Calcula la huella scrypt de una contraseña.

    Entradas: contraseña y, opcionalmente, la sal (se genera una aleatoria de 16 bytes).
    Salidas: texto "scrypt$N$r$p$sal$huella" que se guarda en la base de datos.
    """
    sal = sal or secrets.token_bytes(16)
    huella = hashlib.scrypt(clave.encode(), salt=sal, n=config.SCRYPT_N, r=config.SCRYPT_R,
                            p=config.SCRYPT_P, dklen=32)
    return f"scrypt${config.SCRYPT_N}${config.SCRYPT_R}${config.SCRYPT_P}${sal.hex()}${huella.hex()}"


def verificar_clave(clave, clave_hash):
    """Compara una contraseña con su huella guardada, en tiempo constante.

    Salidas: True si coinciden; False si no coinciden o la huella está dañada.
    """
    try:
        algoritmo, n, r, p, sal, huella = clave_hash.split("$")
        esperada = bytes.fromhex(huella)
        calculada = hashlib.scrypt(clave.encode(), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p),
                                   dklen=len(esperada))
    except (ValueError, TypeError):
        return False
    return algoritmo == "scrypt" and hmac.compare_digest(calculada, esperada)


_HASH_FICTICIO = generar_hash(secrets.token_hex(16))


def ahora(minutos=0):
    """Fecha y hora actual (más los minutos indicados) en el formato que usa la base de datos."""
    return (datetime.now() + timedelta(minutes=minutos)).strftime(_FORMATO_FECHA)


def _insertar(con, usuario, nombre, rol, clave, cliente_id=None):
    """Inserta una cuenta (sin abrir transacción: la abre quien llama)."""
    return con.execute("INSERT INTO usuarios (usuario, nombre, rol, clave_hash, cliente_id) VALUES (?, ?, ?, ?, ?)",
                       (usuario, nombre, rol, generar_hash(clave), cliente_id)).lastrowid


def sembrar_usuarios_iniciales(con):
    """Crea las cuentas de datos_iniciales.USUARIOS si la tabla de usuarios está vacía."""
    if uno(con, "SELECT 1 FROM usuarios LIMIT 1") is None:
        with con:
            for usuario, nombre, rol, clave in datos_iniciales.USUARIOS:
                _insertar(con, usuario, nombre, rol, clave)


def crear_trabajador(con, usuario, nombre, clave):
    """Crea la cuenta de un técnico del taller con su contraseña definitiva.

    Entradas: usuario, nombre y contraseña ya validados.
    Salidas: id de la cuenta creada.
    Errores: ErrorNegocio si el usuario ya existe.
    """
    if uno(con, "SELECT 1 FROM usuarios WHERE usuario = ?", usuario):
        raise ErrorNegocio(f"El usuario «{usuario}» ya existe.")
    with con:
        return _insertar(con, usuario, nombre, "TRABAJADOR", clave)


def crear_cuenta_cliente(con, cliente, clave):
    """Crea la cuenta web y de consola de un cliente ya registrado en la tienda.

    El usuario de la cuenta es el número de documento del cliente.
    Entradas: fila del cliente y contraseña validada.
    Salidas: id de la cuenta creada.
    Errores: ErrorNegocio si el cliente ya tiene cuenta.
    """
    if cuenta_de_cliente(con, cliente["id"]):
        raise ErrorNegocio("Este cliente ya tiene una cuenta. Inicie sesión con su documento y contraseña.")
    with con:
        return _insertar(con, cliente["numero_documento"], cliente["nombre"], "CLIENTE", clave, cliente["id"])


def cuenta_de_cliente(con, cliente_id):
    """Devuelve la cuenta activa de un cliente, o None si no tiene."""
    return uno(con, "SELECT id, usuario, bloqueado_hasta, ultimo_acceso FROM usuarios "
                    "WHERE cliente_id = ? AND eliminado_en IS NULL", cliente_id)


def listar_usuarios(con):
    """Lista las cuentas activas del personal y de clientes, ordenadas por rol y nombre."""
    return consultar(con, "SELECT id, usuario, nombre, rol, bloqueado_hasta, ultimo_acceso "
                          "FROM usuarios WHERE eliminado_en IS NULL ORDER BY rol, nombre")


def listar_trabajadores(con):
    """Lista los técnicos activos con la cantidad de trabajos abiertos de cada uno."""
    return consultar(con, "SELECT u.id, u.usuario, u.nombre, u.bloqueado_hasta, u.ultimo_acceso, "
                          "(SELECT COUNT(*) FROM ordenes_servicio o WHERE o.tecnico_id = u.id "
                          "AND o.estado IN ('PENDIENTE', 'EN_PROCESO')) AS pendientes FROM usuarios u "
                          "WHERE u.rol = 'TRABAJADOR' AND u.eliminado_en IS NULL ORDER BY u.nombre")


def obtener_usuario(con, usuario_id):
    """Devuelve una cuenta por su id (incluida la huella, para verificar contraseñas), o None."""
    return uno(con, f"SELECT {_COLUMNAS} FROM usuarios WHERE id = ?", usuario_id)


def _autenticar(con, fila, clave, mensaje):
    """Reglas comunes del inicio de sesión para el personal y los clientes.

    Una contraseña vacía o de más de 64 caracteres se rechaza sin calcular su huella real, para
    que nadie pueda saturar el servidor enviando textos enormes.
    Entradas: fila de la cuenta (o None), contraseña escrita y mensaje genérico de error.
    Salidas: un objeto Sesion.
    Errores: ErrorAutenticacion con el mensaje genérico, o el aviso de bloqueo.
    """
    if not clave or len(clave) > config.CLAVE_LONGITUD[1] or fila is None or fila["eliminado_en"]:
        verificar_clave((clave or "")[:config.CLAVE_LONGITUD[1]], _HASH_FICTICIO)
        raise ErrorAutenticacion(mensaje)
    if fila["bloqueado_hasta"] and fila["bloqueado_hasta"] > ahora():
        raise ErrorAutenticacion(f"Cuenta bloqueada por intentos fallidos hasta las {fila['bloqueado_hasta'][11:16]}.")
    if not verificar_clave(clave, fila["clave_hash"]):
        intentos = fila["intentos_fallidos"] + 1
        bloqueo = ahora(config.MINUTOS_BLOQUEO) if intentos >= config.MAX_INTENTOS_FALLIDOS else None
        ejecutar(con, "UPDATE usuarios SET intentos_fallidos = ?, bloqueado_hasta = ? WHERE id = ?",
                 0 if bloqueo else intentos, bloqueo, fila["id"])
        raise ErrorAutenticacion(f"Demasiados intentos fallidos: cuenta bloqueada {config.MINUTOS_BLOQUEO} minutos."
                                 if bloqueo else mensaje)
    if not fila["activo"]:
        raise ErrorAutenticacion("La cuenta está desactivada. Consulte con el administrador.")
    ejecutar(con, "UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = NULL, ultimo_acceso = ? WHERE id = ?",
             ahora(), fila["id"])
    return Sesion(fila["id"], fila["usuario"], fila["nombre"], fila["rol"], fila["cliente_id"])


def iniciar_sesion(con, usuario, clave):
    """Inicio de sesión del personal (administrador y trabajadores).

    Entradas: usuario validado y contraseña.
    Salidas: Sesion. Un cliente no puede entrar por aquí.
    """
    fila = uno(con, f"SELECT {_COLUMNAS} FROM usuarios WHERE usuario = ? AND rol <> 'CLIENTE'", usuario)
    return _autenticar(con, fila, clave, MENSAJE_CREDENCIALES)


def iniciar_sesion_cliente(con, tipo, numero, clave):
    """Inicio de sesión de un cliente con su tipo y número de documento.

    Entradas: "DNI" o "RUC", número validado y contraseña.
    Salidas: Sesion con cliente_id.
    """
    fila = uno(con, f"SELECT u.{_COLUMNAS.replace(', ', ', u.')} FROM usuarios u JOIN clientes c ON c.id = u.cliente_id "
                    "WHERE u.rol = 'CLIENTE' AND c.tipo_documento = ? AND c.numero_documento = ?", tipo, numero)
    return _autenticar(con, fila, clave, MENSAJE_CREDENCIALES_CLIENTE)


def _guardar_clave(con, usuario_id, clave):
    """Reemplaza la huella de la contraseña y desbloquea la cuenta."""
    ejecutar(con, "UPDATE usuarios SET clave_hash = ?, intentos_fallidos = 0, bloqueado_hasta = NULL WHERE id = ?",
             generar_hash(clave), usuario_id)


def cambiar_clave(con, usuario_id, actual, nueva):
    """Cambia la contraseña propia, comprobando primero la actual.

    Errores: ErrorAutenticacion si la actual no coincide; ErrorNegocio si la nueva es igual.
    """
    fila = obtener_usuario(con, usuario_id)
    if fila is None or not actual or len(actual) > config.CLAVE_LONGITUD[1] or not verificar_clave(actual, fila["clave_hash"]):
        raise ErrorAutenticacion("La contraseña actual no es correcta.")
    if actual == nueva:
        raise ErrorNegocio("La nueva contraseña debe ser distinta de la actual.")
    _guardar_clave(con, usuario_id, nueva)


def restablecer_clave(con, usuario_id, clave):
    """El administrador asigna una contraseña nueva a una cuenta y la desbloquea."""
    fila = obtener_usuario(con, usuario_id)
    if fila is None or fila["eliminado_en"]:
        raise ErrorNegocio("La cuenta no existe.")
    _guardar_clave(con, usuario_id, clave)


def eliminar_trabajador(con, sesion, usuario_id):
    """Elimina a un técnico.

    Si tiene historial (ventas, compras o trabajos) se da de baja y se conserva su nombre en
    los registros; si no, se borra. Sus trabajos abiertos quedan sin asignar.
    Salidas: {"borrado": bool, "trabajos_liberados": int}.
    """
    fila = obtener_usuario(con, usuario_id)
    if fila is None or fila["eliminado_en"]:
        raise ErrorNegocio("El trabajador no existe.")
    if usuario_id == sesion.usuario_id or fila["rol"] != "TRABAJADOR":
        raise ErrorNegocio("Solo se pueden eliminar cuentas de trabajadores.")
    with con:
        liberados = con.execute("UPDATE ordenes_servicio SET tecnico_id = NULL, estado = 'PENDIENTE', "
                                "actualizado_en = datetime('now', 'localtime') WHERE tecnico_id = ? "
                                "AND estado IN ('PENDIENTE', 'EN_PROCESO')", (usuario_id,)).rowcount
        tiene_historial = con.execute(
            "SELECT 1 FROM ordenes_servicio WHERE ? IN (tecnico_id, usuario_id) "
            "UNION SELECT 1 FROM ventas WHERE usuario_id = ? UNION SELECT 1 FROM compras WHERE usuario_id = ? LIMIT 1",
            (usuario_id,) * 3).fetchone() is not None
        if tiene_historial:
            con.execute("UPDATE usuarios SET activo = 0, eliminado_en = ? WHERE id = ?", (ahora(), usuario_id))
        else:
            con.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
    return {"borrado": not tiene_historial, "trabajos_liberados": liberados}
