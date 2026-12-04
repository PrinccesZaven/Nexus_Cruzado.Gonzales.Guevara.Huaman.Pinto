"""Flujos de consola del técnico del taller.

Propósito: que cada técnico vea solo sus trabajos asignados, los empiece y los marque como
completados. El id del técnico sale siempre de su sesión, nunca de lo que escribe.
"""
from controlador.consola.administrador import numero_trabajo
from controlador.consola.comun import menu, paginas, registrar
from modelo import config, servicio_tecnico as st, validaciones as v
from modelo.errores import OperacionCancelada
from vista.consola import entradas as entrada, pantallas as pantalla


def menu_mis_trabajos(con, sesion):
    """Submenú de trabajos del técnico."""
    menu(con, sesion, "MIS TRABAJOS DE MANTENIMIENTO", [
        ("Ver mis trabajos pendientes", flujo_mis_pendientes),
        ("Empezar un trabajo (pasa a EN PROCESO)", flujo_iniciar_trabajo),
        ("Marcar un trabajo como COMPLETADO", flujo_completar_trabajo),
        ("Ver mis trabajos completados", lambda c, s: _ver("MIS TRABAJOS COMPLETADOS", st.mis_trabajos(c, s.usuario_id, False),
                                                           "Aún no tiene trabajos completados.")),
    ], "mis_trabajos")


def _ver(titulo, ordenes, vacio):
    """Muestra trabajos de 15 en 15 con un título en cada página."""
    paginas(ordenes, lambda lote, inicio: (pantalla.titulo(titulo), pantalla.mostrar_ordenes(lote, vacio)))


def flujo_mis_pendientes(con, sesion):
    """Muestra los trabajos abiertos del técnico."""
    _ver(f"TRABAJOS ASIGNADOS A {sesion.nombre.upper()}", st.mis_trabajos(con, sesion.usuario_id),
         "No tiene trabajos pendientes.")


def flujo_iniciar_trabajo(con, sesion):
    """El técnico empieza un trabajo suyo."""
    flujo_mis_pendientes(con, sesion)
    oid = numero_trabajo()
    st.iniciar_trabajo(con, sesion.usuario_id, oid)
    registrar(con, sesion, "TRABAJO_INICIADO", f"id={oid}", f"Trabajo N° {oid}: EN PROCESO.")


def flujo_completar_trabajo(con, sesion):
    """El técnico describe lo que hizo y marca el trabajo como completado."""
    flujo_mis_pendientes(con, sesion)
    oid = numero_trabajo()
    trabajo = entrada.pedir(entrada.etiqueta("¿Qué trabajo realizó?", config.TRABAJO_LONGITUD),
                            v.validar_trabajo)
    if not entrada.confirmar(f"¿Marcar el trabajo N° {oid} como COMPLETADO?"):
        raise OperacionCancelada()
    st.completar_trabajo(con, sesion.usuario_id, oid, trabajo)
    registrar(con, sesion, "TRABAJO_COMPLETADO", f"id={oid}",
              f"Trabajo N° {oid} completado. El administrador coordinará la entrega con el cliente.")
