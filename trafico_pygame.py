"""
SIMULADOR DE TRAFICO URBANO CON PYGAME (version en vivo, 15 nodos)
====================================================================
Proyecto de Algebra Lineal - Grupo de trabajo
Maria Nela Pastuizaca - Esteban Pulley

En vez de graficos estaticos, aca se ven carritos moviendose de verdad
por las calles de la ciudad, en tiempo real, mientras el usuario cierra
calles, pone semaforos y provoca accidentes con el mouse -- y puede
abrir un panel que muestra en vivo la propia matriz de transicion y su
convergencia hacia el estado estacionario.

RED VIAL: es la misma red de 15 intersecciones (nodos A..O, 35 calles
dirigidas) que ya se resolvio a mano en main.md, seccion "Ejemplo de
aplicacion numerica". Ver red_vial.py.

MATEMATICA: cada vehiculo, al llegar a un cruce, "decide" a donde ir
sorteando con las probabilidades p_ij de la matriz de transicion P,
calculada con el modelo de 4 factores (congestion, semaforo, cierre,
accidente) descrito en main.md seccion 1.3. Ver matriz_transicion.py.
Cada decision individual es la version estocastica de x_(k+1) = P x_k:
en vez de mover un vector de proporciones, aca se mueven agentes
individuales, pero con las mismas probabilidades. El panel de analitica
(TAB) muestra esa misma matriz P como heatmap, junto con el estado
estacionario x* = P x* (calculado en vivo por iteracion de potencias) y
un grafico de convergencia -- la matematica del modelo, visible.

MODULOS:
  red_vial.py           -> grafo, posiciones, conversion a pixeles
  matriz_transicion.py  -> modelo matematico (factores, matriz P, x*)
  vehiculo.py            -> agente individual (clase Vehiculo)
  camara.py              -> zoom (rueda) y paneo (arrastrar) del mapa
  escenarios.py          -> combinaciones predefinidas (teclas 1-4)
  panel_analitica.py     -> panel de matriz P + convergencia (TAB)
  render.py               -> todo el dibujo (calles, cruces, autos, HUD)
  eventos.py               -> clicks y teclado -> cambios de estado

CONTROLES:
  - Click IZQUIERDO en un nodo       -> activar/desactivar semaforo ahi
  - Click IZQUIERDO en una calle     -> cerrar/abrir SOLO ese carril
  - SHIFT + Click IZQUIERDO en calle -> cerrar/abrir la calle COMPLETA
                                         (ida y vuelta)
  - Click DERECHO en una calle       -> forzar un accidente temporal ahi
  - Rueda del mouse                  -> zoom (centrado en el cursor)
  - Click CENTRAL + arrastrar        -> mover el mapa (paneo)
  - Flechas ARRIBA/ABAJO             -> ajustar el factor del ultimo
                                         semaforo tocado
  - 1 / 2 / 3 / 4                    -> escenarios: hora pico, accidente
                                         multiple, obras viales, reset
  - TAB                              -> panel de matriz P y convergencia
  - ESPACIO                          -> pausar / reanudar
  - R                                -> reiniciar todo (tambien la camara)
  - ESC o cerrar ventana             -> salir

Requisitos: pip install pygame-ce (o pygame)
"""
import pygame
from collections import deque

from red_vial import NODOS, CALLES, POSICIONES_ABSTRACTAS, construir_vecinos, convertir_a_pixeles
from matriz_transicion import construir_estados_vias, construir_probabilidades_salida, calcular_estado_estacionario
from vehiculo import Vehiculo, contar_por_nodo
import eventos
import render
import camara as camara_mod
import escenarios
import panel_analitica
import analisis_cadena


# Tamano ideal de la ventana. Si la pantalla es mas chica (p.ej. laptops de
# 1366x768), calcular_tamano_ventana() lo achica para que la barra de titulo
# y los bordes de arriba queden visibles y no se salgan del escritorio.
ANCHO_IDEAL, ALTO_IDEAL = 1150, 760
ANCHO_MINIMO, ALTO_MINIMO = 900, 600
MARGEN_ESCRITORIO_X = 40    # bordes laterales
MARGEN_ESCRITORIO_Y = 90    # barra de titulo + barra de tareas de Windows

FPS = 60
N_VEHICULOS = 70
ALTO_HUD = 175

DURACION_NOTIFICACION_MS = 2600
INTERVALO_ANALITICA_MS = 200   # el estado estacionario/convergencia no hace falta recalcularlo cada frame
INTERVALO_ESPECTRO_MS = 1000   # |lambda_2| e irreducibilidad: mas caros y cambian mucho mas lento
HISTORIAL_MAX = 150


def calcular_tamano_ventana():
    """Devuelve el tamano de ventana mas grande que entra en esta pantalla.

    Se llama despues de pygame.init(), asi display.Info() ya sabe la
    resolucion real del monitor.
    """
    info = pygame.display.Info()
    ancho = min(ANCHO_IDEAL, info.current_w - MARGEN_ESCRITORIO_X)
    alto = min(ALTO_IDEAL, info.current_h - MARGEN_ESCRITORIO_Y)
    return max(ANCHO_MINIMO, ancho), max(ALTO_MINIMO, alto)


def main():
    pygame.init()
    ANCHO_VENTANA, ALTO_VENTANA = calcular_tamano_ventana()
    pantalla = pygame.display.set_mode((ANCHO_VENTANA, ALTO_VENTANA))
    pygame.display.set_caption("Simulador de Trafico Urbano - Algebra Lineal")
    reloj = pygame.time.Clock()

    fuente = pygame.font.SysFont("arial", 16, bold=True)
    fuente_chica = pygame.font.SysFont("arial", 13)

    vecinos = construir_vecinos(CALLES, NODOS)
    calles_set = set(CALLES)
    pixeles_nodos = convertir_a_pixeles(POSICIONES_ABSTRACTAS, ANCHO_VENTANA, ALTO_VENTANA,
                                         margen_top=ALTO_HUD + 95, margen_bottom=40)
    centro_mapa = camara_mod.centro_de(pixeles_nodos)
    fondo_ciudad = render.generar_fondo_ciudad(ANCHO_VENTANA, ALTO_VENTANA)

    def crear_vehiculos():
        tiempo_actual = pygame.time.get_ticks()
        # repartidos entre todos los nodos, no todos amontonados en uno solo,
        # y cada uno con su propio color de carroceria
        return [Vehiculo(NODOS[i % len(NODOS)], tiempo_actual,
                         color=render.color_vehiculo_aleatorio())
                for i in range(N_VEHICULOS)]

    vehiculos = crear_vehiculos()
    estados_vias = construir_estados_vias(CALLES)
    semaforos_nodo = {}
    ultimo_nodo_tocado = None
    pausado = False
    tiempo_inicio_sim = pygame.time.get_ticks()
    tiempo_acumulado_pausa = 0
    momento_pausa = None
    tiempo_anterior = pygame.time.get_ticks()

    camara = camara_mod.nueva_camara()
    arrastrando_mapa = False

    panel_matriz_visible = False
    historial_error = deque(maxlen=HISTORIAL_MAX)
    proxima_actualizacion_analitica = 0
    proxima_actualizacion_espectro = 0
    estado_estacionario = {n: 1.0 / len(NODOS) for n in NODOS}
    resultado_estacionario = None
    segundo_autovalor = None
    mezcla = None
    diagnostico = None

    notificacion_texto = ""
    notificacion_expira = 0

    def notificar(texto):
        nonlocal notificacion_texto, notificacion_expira
        notificacion_texto = texto
        notificacion_expira = pygame.time.get_ticks() + DURACION_NOTIFICACION_MS

    corriendo = True
    while corriendo:
        tiempo_actual = pygame.time.get_ticks()
        dt_ms = tiempo_actual - tiempo_anterior
        tiempo_anterior = tiempo_actual

        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                corriendo = False

            elif evento.type == pygame.KEYDOWN:
                if evento.key == pygame.K_ESCAPE:
                    corriendo = False

                elif evento.key == pygame.K_SPACE:
                    pausado = not pausado
                    if pausado:
                        momento_pausa = tiempo_actual
                    else:
                        tiempo_acumulado_pausa += tiempo_actual - momento_pausa

                elif evento.key == pygame.K_r:
                    vehiculos = crear_vehiculos()
                    estados_vias = construir_estados_vias(CALLES)
                    semaforos_nodo = {}
                    ultimo_nodo_tocado = None
                    tiempo_inicio_sim = pygame.time.get_ticks()
                    tiempo_acumulado_pausa = 0
                    camara_mod.resetear(camara)
                    historial_error.clear()
                    notificar("Simulacion reiniciada")

                elif evento.key == pygame.K_TAB:
                    panel_matriz_visible = not panel_matriz_visible

                elif evento.key in (pygame.K_UP, pygame.K_DOWN):
                    delta = 0.1 if evento.key == pygame.K_UP else -0.1
                    eventos.ajustar_factor_semaforo(ultimo_nodo_tocado, vecinos, estados_vias,
                                                     semaforos_nodo, delta)

                elif evento.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                    numero = evento.key - pygame.K_1 + 1
                    mensaje = escenarios.aplicar_escenario(numero, vecinos, CALLES, calles_set,
                                                            estados_vias, semaforos_nodo)
                    ultimo_nodo_tocado = None
                    if mensaje:
                        notificar(mensaje)

            elif evento.type == pygame.MOUSEBUTTONDOWN and not panel_matriz_visible:
                if evento.button == 1:
                    pos_mundo = camara_mod.pantalla_a_mundo(evento.pos, camara, centro_mapa)
                    nodo_click = eventos.nodo_bajo_el_mouse(pos_mundo, pixeles_nodos)
                    if nodo_click is not None:
                        ultimo_nodo_tocado = nodo_click
                        eventos.alternar_semaforo_nodo(nodo_click, vecinos, estados_vias, semaforos_nodo)
                        activo = nodo_click in semaforos_nodo
                        notificar(f"Semaforo en {nodo_click}: {'activado' if activo else 'apagado'}")
                    else:
                        calle_click = eventos.calle_bajo_el_mouse(pos_mundo, CALLES, pixeles_nodos, calles_set)
                        if calle_click is not None:
                            a, b = calle_click
                            if pygame.key.get_mods() & pygame.KMOD_SHIFT:
                                # SHIFT+click: cierra/abre la calle completa (ida y vuelta)
                                eventos.alternar_cierre_via_completa(calle_click, calles_set, estados_vias)
                                estado_txt = "cerrada" if estados_vias[calle_click].cerrada else "abierta"
                                notificar(f"Calle {a}-{b} (ida y vuelta): {estado_txt}")
                            else:
                                # click normal: cierra/abre solo ese carril
                                eventos.alternar_cierre_calle(calle_click, estados_vias)
                                estado_txt = "cerrado" if estados_vias[calle_click].cerrada else "abierto"
                                notificar(f"Carril {a}->{b}: {estado_txt}")

                elif evento.button == 2:
                    arrastrando_mapa = True

                elif evento.button == 3:
                    pos_mundo = camara_mod.pantalla_a_mundo(evento.pos, camara, centro_mapa)
                    calle_click = eventos.calle_bajo_el_mouse(pos_mundo, CALLES, pixeles_nodos, calles_set)
                    if calle_click is not None:
                        eventos.forzar_accidente(calle_click, estados_vias)
                        a, b = calle_click
                        notificar(f"Accidente forzado en {a}->{b}")

            elif evento.type == pygame.MOUSEBUTTONUP:
                if evento.button == 2:
                    arrastrando_mapa = False

            elif evento.type == pygame.MOUSEMOTION:
                if arrastrando_mapa and not panel_matriz_visible:
                    dx, dy = evento.rel
                    camara_mod.mover_pan(camara, dx, dy)

            elif evento.type == pygame.MOUSEWHEEL and not panel_matriz_visible:
                camara_mod.aplicar_zoom(camara, centro_mapa, pygame.mouse.get_pos(), evento.y)

        # Reloj de animacion: a diferencia de tiempo_actual (reloj de pared,
        # nunca se detiene), este se CONGELA mientras pausado=True. Todo lo
        # que se anima -- fase de los semaforos, interpolacion de posicion
        # de los vehiculos en transito, el pulso de hover -- debe leer este
        # reloj y no tiempo_actual, o seguiria avanzando durante la pausa
        # (antes pasaba: los autos seguian deslizandose y los semaforos
        # seguian cambiando de color con la simulacion "pausada").
        if pausado:
            tiempo_animacion = momento_pausa - tiempo_acumulado_pausa
        else:
            tiempo_animacion = tiempo_actual - tiempo_acumulado_pausa

        if not pausado:
            for estado in estados_vias.values():
                estado.actualizar_accidente(dt_ms)

            conteo_por_nodo = contar_por_nodo(NODOS, vehiculos)
            for v in vehiculos:
                v.actualizar(tiempo_animacion, vecinos, conteo_por_nodo, estados_vias, pixeles_nodos)
        else:
            conteo_por_nodo = contar_por_nodo(NODOS, vehiculos)

        probabilidades_salida = construir_probabilidades_salida(NODOS, vecinos, conteo_por_nodo, estados_vias)

        conteo_en_via = {calle: 0 for calle in CALLES}
        for v in vehiculos:
            if v.estado == "viajando":
                clave = (v.origen, v.destino)
                conteo_en_via[clave] = conteo_en_via.get(clave, 0) + 1

        pos_mouse_mundo = camara_mod.pantalla_a_mundo(pygame.mouse.get_pos(), camara, centro_mapa)
        nodo_hover = eventos.nodo_bajo_el_mouse(pos_mouse_mundo, pixeles_nodos)
        tiempo_sim_s = (tiempo_animacion - tiempo_inicio_sim) / 1000.0

        if panel_matriz_visible and tiempo_actual >= proxima_actualizacion_analitica:
            resultado_estacionario = calcular_estado_estacionario(NODOS, probabilidades_salida)
            estado_estacionario = resultado_estacionario.distribucion
            error = panel_analitica.calcular_error_convergencia(NODOS, conteo_por_nodo, estado_estacionario)
            historial_error.append(error)
            proxima_actualizacion_analitica = tiempo_actual + INTERVALO_ANALITICA_MS

        # Espectro (velocidad de convergencia) y estructura (validez de
        # x*) van en su propia cadencia, mas lenta: estimar |lambda_2|
        # cuesta ~18 ms y solo cambia cuando el usuario toca la red, asi
        # que recalcularlo 5 veces por segundo se notaria en la animacion.
        if panel_matriz_visible and tiempo_actual >= proxima_actualizacion_espectro:
            segundo_autovalor = analisis_cadena.estimar_segundo_autovalor(NODOS, probabilidades_salida)
            mezcla = analisis_cadena.tiempo_de_mezcla(segundo_autovalor)
            diagnostico = analisis_cadena.analizar_cadena(NODOS, probabilidades_salida)
            proxima_actualizacion_espectro = tiempo_actual + INTERVALO_ESPECTRO_MS

        render.dibujar_escena(
            pantalla, fuente, fuente_chica, pixeles_nodos, vehiculos,
            conteo_por_nodo, conteo_en_via, estados_vias, CALLES, calles_set,
            semaforos_nodo, probabilidades_salida, nodo_hover, pausado, tiempo_sim_s,
            ALTO_HUD, ANCHO_VENTANA, NODOS, tiempo_animacion, fondo=fondo_ciudad,
            camara=camara, centro=centro_mapa,
        )

        if tiempo_actual < notificacion_expira:
            restante_ms = notificacion_expira - tiempo_actual
            fraccion = min(1.0, restante_ms / DURACION_NOTIFICACION_MS)
            render.dibujar_notificacion(pantalla, fuente_chica, ANCHO_VENTANA, ALTO_HUD,
                                         notificacion_texto, fraccion)

        if panel_matriz_visible:
            panel_analitica.dibujar_panel_matriz(
                pantalla, fuente, fuente_chica, ANCHO_VENTANA, ALTO_VENTANA,
                NODOS, probabilidades_salida, estado_estacionario, conteo_por_nodo, list(historial_error),
                segundo_autovalor=segundo_autovalor, mezcla=mezcla,
                resultado_estacionario=resultado_estacionario, diagnostico=diagnostico,
                intervalo_muestreo_ms=INTERVALO_ANALITICA_MS,
            )

        pygame.display.flip()
        reloj.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()
