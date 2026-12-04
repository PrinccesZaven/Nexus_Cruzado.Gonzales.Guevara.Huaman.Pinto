"""Controlador de Nexus Digital: une la vista con el modelo.

- controlador/consola: menús y flujos de la terminal (personal y clientes).
- controlador/web: aplicación Flask, seguridad y rutas del sitio web.

El controlador recibe lo que el usuario pide, llama al modelo para validarlo y guardarlo, y
elige qué pantalla o plantilla mostrar. No contiene SQL ni formato visual.
"""
