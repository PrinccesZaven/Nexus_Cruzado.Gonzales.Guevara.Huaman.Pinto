"""Genera docs/API.md a partir de los docstrings del código.

Propósito: que la documentación de funciones nunca se desactualice. Se recorre de forma recursiva
cada paquete (modelo, vista y controlador) y sus subpaquetes, y se escribe el propósito, las
entradas y las salidas de cada función pública.

Uso en VS Code: abra este archivo y presione el triángulo de «Run Python File».
"""
import importlib
import inspect
import pkgutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
PAQUETES = ("modelo", "vista", "controlador")


def modulos(nombre):
    """Recorre recursivamente un paquete. Salidas: su nombre y el de todos sus submódulos, en orden."""
    paquete = importlib.import_module(nombre)
    if not hasattr(paquete, "__path__"):
        return [nombre]
    hijos = sorted(f"{nombre}.{m.name}" for m in pkgutil.iter_modules(paquete.__path__))
    return [nombre] + [submodulo for hijo in hijos for submodulo in modulos(hijo)]


def _publicos(modulo):
    """Funciones y clases públicas definidas en el propio módulo (no importadas de otro)."""
    return [(n, o) for n, o in vars(modulo).items()
            if not n.startswith("_") and (inspect.isfunction(o) or inspect.isclass(o)) and o.__module__ == modulo.__name__]


def documentar(nombre):
    """Texto Markdown de un módulo: su descripción y la de cada función o clase pública."""
    modulo = importlib.import_module(nombre)
    lineas = [f"## `{nombre}`", "", inspect.getdoc(modulo) or "(Sin descripción)", ""]
    for n, objeto in _publicos(modulo):
        firma = str(inspect.signature(objeto)) if inspect.isfunction(objeto) else ""
        lineas += [f"### `{n}{firma}`", "", inspect.getdoc(objeto) or "(Sin descripción)", ""]
    return lineas


def generar():
    """Escribe docs/API.md con todos los módulos de los tres paquetes MVC."""
    lineas = ["# API de Nexus Digital", "",
              "Documento generado automáticamente por `docs/generar_api.py` a partir de los docstrings.",
              "Cada función explica su propósito, sus entradas y sus salidas.", ""]
    for paquete in PAQUETES:
        try:
            for nombre in modulos(paquete):
                lineas += documentar(nombre)
        except ImportError as e:
            lineas += [f"## `{paquete}`", "", f"No se pudo leer: {e}. Instale las dependencias (requirements.txt).", ""]
    destino = RAIZ / "docs" / "API.md"
    destino.write_text("\n".join(lineas), encoding="utf-8")
    return destino


if __name__ == "__main__":
    print(f"Documentación escrita en {generar()}")
