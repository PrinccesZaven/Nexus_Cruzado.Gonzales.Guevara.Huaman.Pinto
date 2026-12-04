"""Errores propios del sistema.

Propósito: distinguir qué salió mal para que el controlador reaccione de forma distinta
(mostrar un mensaje, cancelar, negar el acceso) sin depender de textos.
"""


class ErrorValidacion(ValueError):
    """El dato escrito no cumple el formato o los límites permitidos."""


class ErrorNegocio(Exception):
    """El dato es válido, pero la operación rompe una regla del negocio (por ejemplo, stock insuficiente)."""


class OperacionCancelada(Exception):
    """El usuario decidió cancelar o agotó los intentos para escribir un dato."""


class ErrorAutenticacion(Exception):
    """Usuario o contraseña incorrectos, o cuenta bloqueada."""


class ErrorPermiso(Exception):
    """El rol de la sesión no tiene permiso para la operación pedida."""


class ErrorPago(ErrorNegocio):
    """La pasarela de pago (simulada) rechazó el cobro. No se guarda la venta ni se descuenta stock."""
