"""Plano (Blueprint) único del sitio web.

Propósito: que las rutas repartidas en varios archivos (cuenta, administrador, taller y cliente)
compartan el mismo prefijo de nombres ("web.") y las plantillas no dependan de cómo se reparten.
"""
from flask import Blueprint

web = Blueprint("web", __name__)
