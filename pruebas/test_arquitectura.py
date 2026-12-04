"""Pruebas de la arquitectura MVC: revisan el código fuente (con el módulo ast) para comprobar que
cada capa hace solo lo suyo.

Reglas:
- Modelo: no conoce a la vista ni al controlador (no los importa, no usa Flask) y no imprime ni
  lee del teclado.
- Vista: no importa al controlador ni usa Flask; del modelo solo lee la configuración y usa
  funciones puras sin acceso a datos (dinero, validaciones, errores y recursion). Nunca consulta
  la base de datos.
- Controlador: no escribe SQL ni ejecuta consultas, no arma HTML y, en la consola, no imprime ni
  lee directamente: todo pasa por la vista.
- Raíz del proyecto: solo las tres capas, el punto de entrada main.py, las pruebas y la
  documentación. Nada del programa queda suelto fuera de modelo/, vista/ y controlador/.
"""
import ast
import re
import unittest
from pathlib import Path

from modelo import config

RAIZ = config.BASE
MODELO_PURO = {"modelo.config", "modelo.dinero", "modelo.validaciones", "modelo.errores", "modelo.recursion"}
RAIZ_PERMITIDA = {"modelo", "vista", "controlador", "main.py", "pruebas", "docs", "README.md", "requirements.txt",
                  ".vscode", ".gitignore", ".venv", ".git"}
SQL = re.compile(r"\b(SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|CREATE\s+TABLE)\b", re.I | re.S)
HTML = re.compile(r"<(html|body|div|p|table|form|ul|li|a|span|h[1-6])[\s>]", re.I)


def archivos(carpeta):
    """Archivos .py de una capa."""
    return sorted((RAIZ / carpeta).rglob("*.py"))


def arbol(ruta):
    """Árbol sintáctico de un archivo."""
    return ast.parse(Path(ruta).read_text(encoding="utf-8"), filename=str(ruta))


def importaciones(ruta):
    """Módulos que importa un archivo, con su nombre completo (from modelo import dinero da modelo.dinero)."""
    nombres = set()
    for nodo in ast.walk(arbol(ruta)):
        if isinstance(nodo, ast.Import):
            nombres.update(a.name for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            nombres.add(nodo.module)
            nombres.update(f"{nodo.module}.{a.name}" for a in nodo.names if nodo.module in ("modelo", "vista", "controlador"))
    return nombres


def llamadas(ruta, funciones):
    """Líneas donde se llama directamente a alguna de las funciones indicadas (por ejemplo print)."""
    return [n.lineno for n in ast.walk(arbol(ruta))
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in funciones]


def textos(ruta):
    """Textos literales del archivo, sin contar las docstrings."""
    t = arbol(ruta)
    docstrings = {id(n.body[0].value) for n in ast.walk(t)
                  if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
                  and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(t) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docstrings]


class PruebasArquitecturaMVC(unittest.TestCase):
    def test_la_raiz_solo_muestra_el_mvc(self):
        sobrantes = {r.name for r in RAIZ.iterdir() if r.name not in RAIZ_PERMITIDA and r.name != "__pycache__"}
        self.assertEqual(sobrantes, set(), "Todo el programa debe estar dentro de modelo/, vista/ o controlador/.")
        programa = {r.name for r in RAIZ.glob("*.py")}
        self.assertEqual(programa, {"main.py"})

    def test_main_solo_llama_al_controlador(self):
        usadas = {m.split(".")[0] for m in importaciones(RAIZ / "main.py")}
        self.assertEqual(usadas - {"sys"}, {"controlador"})

    def test_existen_las_tres_capas(self):
        for carpeta in ("modelo", "vista", "controlador"):
            with self.subTest(carpeta=carpeta):
                self.assertTrue(archivos(carpeta), f"La capa {carpeta} no tiene archivos.")

    def test_el_modelo_no_conoce_a_la_vista_ni_al_controlador(self):
        for ruta in archivos("modelo"):
            prohibidas = {m for m in importaciones(ruta)
                          if m.split(".")[0] in ("vista", "controlador", "flask", "jinja2", "werkzeug")}
            with self.subTest(archivo=ruta.name):
                self.assertEqual(prohibidas, set())
                self.assertEqual(llamadas(ruta, {"print", "input"}), [], "El modelo no imprime ni lee del teclado.")

    def test_la_vista_no_consulta_datos_ni_conoce_al_controlador(self):
        for ruta in archivos("vista"):
            usadas = importaciones(ruta)
            with self.subTest(archivo=ruta.name):
                self.assertEqual({m for m in usadas if m.split(".")[0] in ("controlador", "flask")}, set())
                del_modelo = {m for m in usadas if m.startswith("modelo.") and m.count(".") == 1}
                self.assertLessEqual(del_modelo, MODELO_PURO, "La vista solo usa funciones puras del modelo.")
                self.assertFalse(any(SQL.search(t) for t in textos(ruta)))

    def test_el_controlador_no_escribe_sql_ni_html(self):
        for ruta in archivos("controlador"):
            with self.subTest(archivo=ruta.name):
                self.assertFalse([t for t in textos(ruta) if SQL.search(t)], "El SQL va en el modelo.")
                self.assertFalse([t for t in textos(ruta) if HTML.search(t)], "El HTML va en las plantillas.")
                ejecuta = [n.lineno for n in ast.walk(arbol(ruta)) if isinstance(n, ast.Attribute)
                           and n.attr in ("execute", "executemany", "executescript")]
                self.assertEqual(ejecuta, [], "Las consultas las ejecuta el modelo.")

    def test_la_consola_imprime_solo_desde_la_vista(self):
        for ruta in archivos("controlador/consola"):
            with self.subTest(archivo=ruta.name):
                self.assertEqual(llamadas(ruta, {"print", "input"}), [])

    def test_los_datos_de_la_empresa_y_del_catalogo_estan_en_el_modelo(self):
        self.assertEqual(Path(config.__file__).parent.name, "modelo")
        self.assertEqual(config.RUTA_DATOS, RAIZ / "modelo" / "datos")
        for nombre in ("NOMBRE_EMPRESA", "CATEGORIAS", "INVENTARIO_INICIAL", "USUARIOS_INICIALES"):
            with self.subTest(nombre=nombre):
                self.assertFalse(hasattr(config, nombre), f"{nombre} debe estar en el modelo, no en config.py.")
        self.assertTrue((RAIZ / "modelo" / "empresa.py").is_file())
        self.assertTrue((RAIZ / "modelo" / "base_datos" / "datos_iniciales.py").is_file())

    def test_las_plantillas_no_tienen_sql(self):
        for ruta in sorted((RAIZ / "vista" / "web" / "plantillas").glob("*.html")):
            with self.subTest(plantilla=ruta.name):
                self.assertIsNone(SQL.search(ruta.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
