"""
EVENTOS: traduce clicks del mouse y teclas en cambios sobre el estado de
la simulacion (semaforos por nodo, calles cerradas, accidentes).

Interacciones:
  - Click IZQUIERDO en un nodo         -> activa/desactiva el semaforo ahi
                                           (afecta a TODAS las calles que
                                           salen de ese nodo, con el mismo
                                           factor s).
  - Click IZQUIERDO en una calle       -> abre/cierra SOLO esa via/carril
                                           (c=0/1 de ese sentido).
  - SHIFT + Click IZQUIERDO en calle   -> abre/cierra AMBOS sentidos de
                                           esa calle a la vez (ida y
                                           vuelta), si la calle es de
                                           doble sentido. Si es de un
                                           solo sentido, se comporta
                                           igual que el click normal.
  - Click DERECHO en una calle         -> fuerza un accidente temporal
                                           ahi (a<1 durante unos segundos).
  - Flechas ARRIBA/ABAJO               -> ajustan el factor s del ultimo
                                           semaforo tocado.

Las calles de doble sentido se dibujan como dos lineas paralelas (una
por cada direccion, ver red_vial.extremos_via); el click se resuelve
contra esas mismas lineas para poder elegir un carril especifico.
"""
import math

from matriz_transicion import (FRACCION_VERDE_PRINCIPAL_DEFECTO, FRACCION_VERDE_TOTAL,
                                FACTOR_ACCIDENTE_DEFECTO, DURACION_ACCIDENTE_MS,
                                DURACION_CICLO_SEMAFORO_MS, repartir_ciclo)
from red_vial import extremos_via, hay_reversa, NODOS
from vehiculo import DURACION_VIAJE_MS

RADIO_CLICK_NODO = 34
RADIO_CLICK_CALLE = 10

# Razon aurea (sqrt(5)-1)/2: sus multiplos se reparten en [0,1) sin caer
# en patrones periodicos cortos (equidistribucion de Weyl). Se usa para
# desfasar el ciclo de cada cruce y evitar el efecto "discoteca" (todos
# los semaforos de la ciudad cambiando de color al mismo tiempo, que es
# lo que pasaba antes: repartir_ciclo siempre arranca en 0.0 y por
# defecto todos los cruces reciben el mismo 0.5 de via principal, asi
# que quedaban en fase identica).
_RAZON_AUREA = 0.6180339887498949

# Corredor con "ola verde": tecnica real de ingenieria de transito en la
# que los semaforos de un corredor se desfasan progresivamente segun el
# tiempo de viaje entre cruces consecutivos, para que un auto que sale
# con luz verde encuentre tambien en verde el siguiente cruce del
# corredor. N->B->C->D son calles reales de la red (red_vial.CALLES).
CORREDOR_OLA_VERDE = ("N", "B", "C", "D")


def _desfase_disperso_de_nodo(nodo):
    """ Desfase base (fraccion de ciclo, en [0,1)) de un cruce cualquiera. """
    indice = NODOS.index(nodo)
    return (indice * _RAZON_AUREA) % 1.0


def _siguiente_en_corredor(nodo):
    """ Nodo al que 'nodo' le da paso en CORREDOR_OLA_VERDE, o None. """
    if nodo in CORREDOR_OLA_VERDE[:-1]:
        return CORREDOR_OLA_VERDE[CORREDOR_OLA_VERDE.index(nodo) + 1]
    return None


def punto_cercano_a_segmento(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    largo2 = dx * dx + dy * dy
    if largo2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / largo2))
    proyx, proyy = x1 + t * dx, y1 + t * dy
    return math.hypot(px - proyx, py - proyy)


def nodo_bajo_el_mouse(pos, pixeles_nodos):
    mx, my = pos
    for nodo, (x, y) in pixeles_nodos.items():
        if math.hypot(mx - x, my - y) <= RADIO_CLICK_NODO:
            return nodo
    return None


def calle_bajo_el_mouse(pos, calles, pixeles_nodos, calles_set):
    """
    Devuelve la calle (direccion especifica) mas cercana al click, usando
    las MISMAS coordenadas (con el desplazamiento paralelo de las vias de
    doble sentido) con las que se dibuja en render.py. Asi, si una calle
    tiene ida y vuelta, cada carril se puede seleccionar por separado.
    """
    mx, my = pos
    mejor_calle = None
    mejor_dist = RADIO_CLICK_CALLE
    for (a, b) in calles:
        (xa, ya), (xb, yb) = extremos_via(a, b, pixeles_nodos, calles_set)
        dist = punto_cercano_a_segmento(mx, my, xa, ya, xb, yb)
        if dist <= mejor_dist:
            mejor_dist = dist
            mejor_calle = (a, b)
    return mejor_calle


def _aplicar_reparto_de_ciclo(nodo, vecinos, estados_vias, fraccion_principal):
    """
    Reparte el ciclo del semaforo del 'nodo' entre sus vias de salida en
    fases sucesivas (ver matriz_transicion.repartir_ciclo), y le suma a
    TODAS un desfase comun que decide cuando arranca el cruce completo
    dentro del ciclo global.

    El valor guardado en semaforos_nodo[nodo] es la fraccion de verde de
    la via PRINCIPAL, que es la primera de vecinos[nodo] -- es decir, la
    primera calle de ese nodo declarada en red_vial.CALLES. Es un
    criterio arbitrario pero determinista, para que la simulacion sea
    reproducible entre ejecuciones.

    El desfase (ver _desfase_disperso_de_nodo) es, por defecto, disperso
    y solo depende del nodo. Si 'nodo' pertenece a CORREDOR_OLA_VERDE y
    tiene entre sus salidas la que continua el corredor, el desfase se
    recalcula para que ESA via especifica (sea o no la principal del
    cruce) arranque su verde exactamente
    i * DURACION_VIAJE_MS despues del arranque del primer nodo del
    corredor (i = posicion de 'nodo' en el corredor), en vez de usar el
    desfase disperso generico. Nada de esto cambia semaforo (s), que es
    lo unico que entra en P: el desfase es puramente visual.
    """
    salidas = vecinos[nodo]
    reparto = repartir_ciclo(len(salidas), fraccion_principal)
    desfase = _desfase_disperso_de_nodo(nodo)

    destino_corredor = _siguiente_en_corredor(nodo)
    if destino_corredor is not None and destino_corredor in salidas:
        indice_en_corredor = CORREDOR_OLA_VERDE.index(nodo)
        avance = indice_en_corredor * DURACION_VIAJE_MS / DURACION_CICLO_SEMAFORO_MS
        objetivo = (_desfase_disperso_de_nodo(CORREDOR_OLA_VERDE[0]) + avance) % 1.0
        _, inicio_local_corredor = reparto[salidas.index(destino_corredor)]
        desfase = (objetivo - inicio_local_corredor) % 1.0

    for destino, (s, inicio) in zip(salidas, reparto):
        estado = estados_vias[(nodo, destino)]
        estado.semaforo = s
        estado.semaforo_inicio = (inicio + desfase) % 1.0


def alternar_semaforo_nodo(nodo, vecinos, estados_vias, semaforos_nodo):
    """
    Enciende/apaga el semaforo de una interseccion.

    Al encenderlo, el ciclo NO se aplica por igual a todas las salidas
    (eso seria un factor comun y no cambiaria P en absoluto): se reparte
    entre ellas, dandole mas verde a la via principal.
    """
    if nodo in semaforos_nodo:
        del semaforos_nodo[nodo]
        for destino in vecinos[nodo]:
            estado = estados_vias[(nodo, destino)]
            estado.semaforo = None
            estado.semaforo_inicio = 0.0
    else:
        semaforos_nodo[nodo] = FRACCION_VERDE_PRINCIPAL_DEFECTO
        _aplicar_reparto_de_ciclo(nodo, vecinos, estados_vias, FRACCION_VERDE_PRINCIPAL_DEFECTO)


def alternar_cierre_calle(calle, estados_vias):
    """ Abre/cierra SOLO ese carril (esa direccion puntual). """
    estado = estados_vias[calle]
    estado.cerrada = not estado.cerrada


def alternar_cierre_via_completa(calle, calles_set, estados_vias):
    """
    Abre/cierra la calle completa: si tiene ida y vuelta, afecta a AMBOS
    sentidos a la vez (como cerrar la calle entera, no solo un carril).
    Si la calle es de un solo sentido, equivale a alternar_cierre_calle.

    El nuevo estado se decide en base al estado actual: si alguno de los
    dos sentidos esta abierto, se cierran los dos; si ya estaban los dos
    cerrados, se abren los dos.
    """
    origen, destino = calle
    estados = [estados_vias[calle]]
    if hay_reversa(origen, destino, calles_set):
        estados.append(estados_vias[(destino, origen)])

    cerrar = not all(estado.cerrada for estado in estados)
    for estado in estados:
        estado.cerrada = cerrar


def forzar_accidente(calle, estados_vias):
    estados_vias[calle].forzar_accidente(FACTOR_ACCIDENTE_DEFECTO, DURACION_ACCIDENTE_MS)


def ajustar_factor_semaforo(nodo, vecinos, estados_vias, semaforos_nodo, delta):
    """
    Mueve el verde de la via principal y vuelve a repartir el resto.

    Cruzar el punto neutro (FRACCION_VERDE_TOTAL / n_salidas) invierte
    cual via queda favorecida, y justo en el el semaforo deja de afectar
    a P: es el teorema del factor comun, visible en vivo con las flechas.
    """
    if nodo is None or nodo not in semaforos_nodo:
        return
    nuevo = round(max(0.0, min(FRACCION_VERDE_TOTAL, semaforos_nodo[nodo] + delta)), 2)
    semaforos_nodo[nodo] = nuevo
    _aplicar_reparto_de_ciclo(nodo, vecinos, estados_vias, nuevo)
