"""
VEHICULO: agente individual que se mueve por la red vial.

Misma idea que la version anterior de 6 nodos (estado "esperando" /
"viajando" + interpolacion de posicion para la animacion), pero ahora:
  - la decision de a donde ir usa el modelo de congestion+cierre+
    accidente (matriz_transicion.calcular_pesos_salida con
    incluir_semaforo=False); el semaforo NO entra en este sorteo;
  - si la calle elegida tiene el semaforo en rojo en este instante del
    ciclo animado, el vehiculo espera y vuelve a intentar poco despues
    (sorteando de nuevo entre TODAS las salidas). Este es el UNICO lugar
    donde el semaforo afecta al agente: incluirlo tambien en el sorteo
    de pesos lo penalizaria dos veces (hallazgo D2, ver el docstring de
    calcular_pesos_salida en matriz_transicion.py). La matriz P que ve
    el panel SI lleva los 4 factores: la construye
    construir_probabilidades_salida con incluir_semaforo=True por
    defecto, para no perder la relacion con main.md;
  - se guarda el angulo de desplazamiento para dibujar el auto orientado,
    y el color de carroceria que le toco al crearse;
  - cada vehiculo tiene su propio factor_velocidad, sorteado UNA vez al
    crearse y no en cada viaje: asi un auto lento se ve consistentemente
    mas lento que uno rapido durante toda la simulacion, en vez de
    cambiar de ritmo al azar cada vez que llega a un cruce.
"""
import random
import math

from matriz_transicion import calcular_pesos_salida, normalizar

DURACION_VIAJE_MS = 2400
INTERVALO_INTENTO_MS = 350
FACTOR_VELOCIDAD_MIN = 0.7
FACTOR_VELOCIDAD_MAX = 1.5


class Vehiculo:

    def __init__(self, nodo_inicial, tiempo_actual, color=None):
        self.color = color
        self.estado = "esperando"
        self.nodo_actual = nodo_inicial
        self.origen = nodo_inicial
        self.destino = nodo_inicial
        self.tiempo_inicio_viaje = 0
        self.factor_velocidad = random.uniform(FACTOR_VELOCIDAD_MIN, FACTOR_VELOCIDAD_MAX)
        self.duracion_viaje = DURACION_VIAJE_MS * self.factor_velocidad
        self.proximo_intento = tiempo_actual + random.randint(0, INTERVALO_INTENTO_MS)
        self.angulo = 0.0

    def _progreso(self, tiempo_actual):
        p = (tiempo_actual - self.tiempo_inicio_viaje) / self.duracion_viaje
        return max(0.0, min(1.0, p))

    def posicion_pixeles(self, pixeles_nodos, tiempo_actual):
        if self.estado == "esperando":
            return pixeles_nodos[self.nodo_actual]
        progreso = self._progreso(tiempo_actual)
        xa, ya = pixeles_nodos[self.origen]
        xb, yb = pixeles_nodos[self.destino]
        x = xa + (xb - xa) * progreso
        y = ya + (yb - ya) * progreso
        return x, y

    def actualizar(self, tiempo_actual, vecinos, conteo_por_nodo, estados_vias, pixeles_nodos):
        if self.estado == "viajando":
            if self._progreso(tiempo_actual) >= 1.0:
                self.estado = "esperando"
                self.nodo_actual = self.destino
                self.proximo_intento = tiempo_actual + random.randint(0, INTERVALO_INTENTO_MS)
            return

        if tiempo_actual < self.proximo_intento:
            return

        nodo = self.nodo_actual
        salidas = vecinos[nodo]
        if not salidas:
            self.proximo_intento = tiempo_actual + INTERVALO_INTENTO_MS
            return

        pesos = calcular_pesos_salida(nodo, vecinos, conteo_por_nodo, estados_vias, incluir_semaforo=False)
        if sum(pesos.values()) <= 0:
            # todas las salidas estan cerradas/bloqueadas
            self.proximo_intento = tiempo_actual + INTERVALO_INTENTO_MS
            return

        probabilidades = normalizar(pesos)
        destinos = list(probabilidades.keys())
        pesos_lista = list(probabilidades.values())
        destino_elegido = random.choices(destinos, weights=pesos_lista, k=1)[0]

        estado_via = estados_vias[(nodo, destino_elegido)]
        fase = estado_via.fase_semaforo(tiempo_actual)
        if fase == "rojo" or (fase == "amarillo" and random.random() < 0.5):
            self.proximo_intento = tiempo_actual + random.randint(150, 400)
            return

        xa, ya = pixeles_nodos[nodo]
        xb, yb = pixeles_nodos[destino_elegido]
        self.angulo = math.atan2(yb - ya, xb - xa)

        self.estado = "viajando"
        self.origen = nodo
        self.destino = destino_elegido
        self.tiempo_inicio_viaje = tiempo_actual
        self.duracion_viaje = DURACION_VIAJE_MS * self.factor_velocidad


def contar_por_nodo(nodos, vehiculos):
    """
    Distribucion empirica actual de la flota: cuantos vehiculos hay "en"
    cada nodo en este instante. Se usa para alimentar w_cong (la congestion
    del paso 1 de la seccion 1.3) y para comparar contra x_estacionario en
    el panel.

    hallazgo D5: un vehiculo "viajando" ya sorteo y acepto un destino (ver
    actualizar() mas arriba); para la cadena de Markov discreta ese paso
    YA ocurrio, la interpolacion de pantalla solo lo estira en el tiempo
    para que se vea. Contarlo en su destino (no en su origen, y no
    omitirlo) es lo que hace que sum(conteo.values()) sea la flota
    COMPLETA -- coherente con x_i(k) de main.md -- en vez de solo el
    ~11% de vehiculos que esta parado en un nodo en un instante dado.
    """
    conteo = {n: 0 for n in nodos}
    for v in vehiculos:
        if v.estado == "esperando":
            conteo[v.nodo_actual] += 1
        else:
            conteo[v.destino] += 1
    return conteo
