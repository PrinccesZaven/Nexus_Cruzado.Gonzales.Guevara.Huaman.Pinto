"""Rutas web del técnico del taller: ver sus trabajos, empezarlos y completarlos.

El id del técnico sale de su sesión; el modelo exige además "AND tecnico_id = ?", así que un
técnico no puede tocar trabajos de otro aunque cambie el número en la dirección.
"""
from flask import g, redirect, render_template, url_for

from controlador.web.apoyo import campo, pagina
from controlador.web.plano import web
from controlador.web.seguridad import con, hecho, requiere
from modelo import config, servicio_tecnico as st, validaciones as v


@web.get("/mis-trabajos")
@requiere("mis_trabajos")
def mis_trabajos():
    """Etiquetas de los trabajos abiertos del técnico y tabla de los que ya completó."""
    uid = g.sesion.usuario_id
    return render_template("mis_trabajos.html", abiertos=st.mis_trabajos(con(), uid),
                           pag=pagina(st.mis_trabajos(con(), uid, False)[::-1]))


@web.post("/mis-trabajos/<int:oid>/iniciar")
@requiere("mis_trabajos")
def mis_trabajos_iniciar(oid):
    """El técnico empieza la reparación."""
    st.iniciar_trabajo(con(), g.sesion.usuario_id, oid)
    hecho("TRABAJO_INICIADO", f"web id={oid}", f"Trabajo N° {oid} en proceso.")
    return redirect(url_for(".mis_trabajos"))


@web.post("/mis-trabajos/<int:oid>/completar")
@requiere("mis_trabajos")
def mis_trabajos_completar(oid):
    """El técnico describe lo que hizo y marca el trabajo como completado."""
    trabajo = campo("trabajo", v.validar_trabajo)
    st.completar_trabajo(con(), g.sesion.usuario_id, oid, trabajo)
    hecho("TRABAJO_COMPLETADO", f"web id={oid}", f"Trabajo N° {oid} completado. El administrador coordinará la entrega.")
    return redirect(url_for(".mis_trabajos"))
