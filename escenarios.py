"""
ESCENARIOS (teclas 1-4): combinaciones de semaforos/cierres/accidentes
que se aplican de una sola vez, para demostrar rapido como reacciona el
modelo a un cambio operativo real. Reutilizan las MISMAS funciones que ya
usa el click del mouse (eventos.py), solo que aplicadas a varias
vias/nodos a la vez -- no hay logica matematica nueva aca.
"""
from matriz_transicion import construir_estados_vias
import eventos


def limpiar_estado(calles, estados_vias, semaforos_nodo):
    """ Vuelve estados_vias/semaforos_nodo a su estado por defecto, en el lugar (mismos dicts). """
    estados_vias.clear()
    estados_vias.update(construir_estados_vias(calles))
    semaforos_nodo.clear()


def _escenario_hora_pico(vecinos, calles_set, estados_vias, semaforos_nodo):
    """
    Semaforos muy desbalanceados en cuatro cruces: la via principal se
    queda con casi todo el ciclo (0.7 de 0.9) y las demas con las
    sobras. Se sube el reparto en vez de bajarlo porque lo que
    redistribuye el trafico es la ASIMETRIA del ciclo, no su magnitud
    (un reparto uniforme no cambiaria P en nada).
    """
    for nodo in ("B", "C", "H", "N"):
        eventos.alternar_semaforo_nodo(nodo, vecinos, estados_vias, semaforos_nodo)
        eventos.ajustar_factor_semaforo(nodo, vecinos, estados_vias, semaforos_nodo, +0.2)
    return "Hora pico: ciclos muy desbalanceados en B, C, H y N"


def _escenario_accidente_multiple(vecinos, calles_set, estados_vias, semaforos_nodo):
    for via in (("N", "F"), ("H", "M"), ("C", "J")):
        eventos.forzar_accidente(via, estados_vias)
    return "Accidente multiple: N->F, H->M y C->J"


def _escenario_obras_viales(vecinos, calles_set, estados_vias, semaforos_nodo):
    eventos.alternar_cierre_via_completa(("D", "M"), calles_set, estados_vias)
    eventos.alternar_cierre_calle(("K", "L"), estados_vias)
    eventos.alternar_cierre_calle(("I", "O"), estados_vias)
    return "Obras viales: D-M cerrada completa, K->L e I->O cerradas"


def _escenario_reset(vecinos, calles_set, estados_vias, semaforos_nodo):
    return "Red vial restablecida"


ESCENARIOS = {
    1: ("Hora pico", _escenario_hora_pico),
    2: ("Accidente multiple", _escenario_accidente_multiple),
    3: ("Obras viales", _escenario_obras_viales),
    4: ("Reset de la red", _escenario_reset),
}


def aplicar_escenario(numero, vecinos, calles, calles_set, estados_vias, semaforos_nodo):
    """
    Limpia el estado anterior (todo vuelve a s=1,c=1,a=1) y aplica el
    escenario 'numero' (1-4) sobre el, dejando SOLO esos cambios activos
    (asi cada escenario se puede probar de forma aislada). Devuelve el
    texto para la notificacion, o None si el numero no es valido.
    """
    if numero not in ESCENARIOS:
        return None
    limpiar_estado(calles, estados_vias, semaforos_nodo)
    _, funcion = ESCENARIOS[numero]
    return funcion(vecinos, calles_set, estados_vias, semaforos_nodo)
