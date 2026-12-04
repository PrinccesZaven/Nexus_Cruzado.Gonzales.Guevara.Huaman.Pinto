"""Único punto de entrada de Nexus Digital.

Propósito: arrancar el controlador de la interfaz elegida. La raíz del proyecto solo tiene este
archivo y las tres capas del MVC (modelo/, vista/ y controlador/).

Entradas: sin argumentos abre la consola; con el argumento «web» abre el sitio web en
http://127.0.0.1:5000. En VS Code: F5 y elegir «Nexus Digital: consola» o «Nexus Digital: sitio web».
"""
import sys


def iniciar(argumentos):
    """Arranca la consola o el sitio web según el primer argumento («web» o ninguno)."""
    if argumentos[:1] == ["web"]:
        from controlador.web import crear_app
        print("Nexus Digital: abra http://127.0.0.1:5000 en su navegador. Para detener el sitio, presione Ctrl+C.")
        crear_app().run(host="127.0.0.1", port=5000, debug=False)
    else:
        from controlador.consola.aplicacion import ejecutar
        ejecutar()


if __name__ == "__main__":
    iniciar(sys.argv[1:])
