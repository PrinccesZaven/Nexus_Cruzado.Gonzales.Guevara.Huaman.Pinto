"""Pruebas automáticas de Nexus Digital (unittest). En VS Code: pestaña Testing, Run Tests.

Al cargar las pruebas, el log se redirige a la carpeta temporal del sistema para no mezclar
eventos de prueba con el log real de la tienda.
"""
import tempfile
from pathlib import Path

from modelo import config

config.RUTA_LOG = Path(tempfile.gettempdir()) / "nexus_digital_pruebas.log"
