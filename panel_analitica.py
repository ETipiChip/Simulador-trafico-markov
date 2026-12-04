"""
PANEL DE ANALITICA (tecla TAB): overlay que muestra en vivo la propia
matematica del modelo, no solo el resultado animado con autitos:

  - Heatmap de la matriz de transicion P actual (15x15), con la misma
    convencion que la matriz de main.md: columna = nodo de ORIGEN (cada
    columna suma 1), fila = nodo de DESTINO.
  - Barras comparando la distribucion ACTUAL de vehiculos contra el
    ESTADO ESTACIONARIO teorico x* = P x*
    (matriz_transicion.calcular_estado_estacionario), calculado en vivo
    a partir de la P de este instante.
  - Sparkline del error de convergencia sum(|actual_i - x*_i|) a lo
    largo del tiempo: si baja, el sistema se esta estabilizando; si un
    cambio del usuario (cerrar una calle, poner un semaforo) lo dispara
    hacia arriba, se ve inmediatamente.
  - Bloque de diagnostico: |lambda_2| y brecha espectral (velocidad de
    convergencia), como se calculo x* (iteraciones y residual), y si la
    cadena sigue cumpliendo las hipotesis que garantizan que x* sea
    unico. Cuando el usuario las rompe cerrando calles, ahi aparece la
    advertencia -- antes el panel mostraba un vector sin avisar de que
    habia dejado de estar determinado por P.

Paleta (dark mode) tomada de la skill dataviz: azul secuencial para el
heatmap, azul/verde para las barras comparadas, aqua para la linea de
convergencia -- son las mismas familias de color que la skill valida
para uso en superficies oscuras.

CADA GRAFICO TIENE QUE EXPLICARSE SOLO
======================================
Los tres graficos llevan rotulo de eje, marcas con su valor y unidad
dicha en el subtitulo, porque el panel se mira mientras alguien lo esta
explicando en voz alta y no puede depender de esa explicacion:

  heatmap       ejes ORIGEN j / DESTINO i, barra de color con marcas
                0.00 .. 1.00 y una muestra de "no hay calle j -> i"
                (celda gris), que no es lo mismo que probabilidad baja.
  barras        eje en % de la flota con rejilla en valores redondos y,
                a la derecha de cada fila, las dos cifras (actual y x*)
                del color de su barra.
  convergencia  eje vertical con el valor del error (0 = la flota ya
                esta en x*, 2 = la distancia maxima posible entre dos
                distribuciones) y eje horizontal en segundos de reloj.
"""
import math

import pygame

COLOR_FONDO_PANEL = (26, 26, 25)
COLOR_TEXTO_PRIMARIO = (255, 255, 255)
COLOR_TEXTO_SECUNDARIO = (195, 194, 183)
COLOR_TEXTO_MUTED = (137, 135, 129)
COLOR_EJE = (56, 56, 53)

HEATMAP_BAJO = (13, 54, 107)     # azul secuencial, paso 700 (cerca de la superficie oscura)
HEATMAP_ALTO = (158, 197, 244)   # azul secuencial, paso 200 (contraste alto sobre fondo oscuro)

COLOR_BARRA_ACTUAL = (57, 135, 229)        # azul, slot categorico 1 (dark)
COLOR_BARRA_ESTACIONARIO = (0, 131, 0)     # verde, slot categorico 2 (dark)
COLOR_LINEA_CONVERGENCIA = (25, 158, 112)  # aqua, slot categorico 5 (dark)

COLOR_OK = (106, 191, 137)        # verde suave: la hipotesis se cumple
COLOR_ALERTA = (233, 168, 79)     # ambar: hipotesis rota, x* sospechoso

COLOR_REJILLA = (44, 45, 42)          # lineas de referencia detras de las barras
COLOR_RELLENO_AREA = (14, 47, 40)     # area bajo la curva de convergencia
COLOR_SIN_CALLE = (36, 37, 34)        # celda del heatmap sin calle j -> i

# Distancia L1 maxima entre dos distribuciones de probabilidad: sirve de
# cota superior con sentido para el error de convergencia (todo el
# trafico en un nodo y todo x* en otro distinto).
ERROR_MAXIMO_POSIBLE = 2.0

# Lado de la celda del heatmap. Es la unica medida ELASTICA del panel: la
# columna izquierda (heatmap + leyenda + diagnostico) tiene que caber
# entera en la ventana, y en pantallas bajas no cabe con la celda grande.
# Con una ventana de 1366x768 el simulador abre a 678 px de alto (ver
# calcular_tamano_ventana en trafico_pygame.py) y sobran ~120 px menos
# que en la ventana de 800: si el heatmap se queda con todo, el bloque de
# diagnostico --el que avisa de estados absorbentes y nodos
# transitorios-- se dibuja por debajo del borde inferior y no se ve.
# Ahora el heatmap cede esos pixeles.
CELDA_MAX = 27
CELDA_MIN = 13

# Parte del ancho del panel que puede ocupar la columna izquierda. Sin
# este tope, en una ventana angosta el heatmap (fijo en 405 px) se comia
# el sitio de las barras y sus rotulos se salian del panel.
FRACCION_COLUMNA_IZQ = 0.42

# Del borde inferior del heatmap al inicio del texto de diagnostico:
# separacion (26) + barra de leyenda (12) + rotulos (16) + aire (18).
ALTO_LEYENDA_HEATMAP = 72

# Aire que se deja entre la ultima linea del diagnostico y el borde
# inferior del panel.
MARGEN_INFERIOR_PANEL = 16


def _interpolar(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


_FUENTES = {}


def _fuente_mini(tam=11):
    """
    Fuente chica para las cifras de los ejes, cacheada: los rotulos
    numericos se dibujan decenas de veces por frame y crear la fuente
    cada vez costaria mas que dibujarlos.
    """
    if tam not in _FUENTES:
        _FUENTES[tam] = pygame.font.SysFont("arial", tam)
    return _FUENTES[tam]


# Pasos "de reloj" para los ejes. Un maximo de 0.137 da un eje hasta
# 0.15 de 0.05 en 0.05, no cuatro numeros con tres decimales: los
# rotulos tienen que poder leerse de un vistazo mientras se mueven.
PASOS_ESCALA = (0.005, 0.01, 0.02, 0.025, 0.05, 0.1, 0.2, 0.25, 0.5, 1.0)


def escala_agradable(maximo, divisiones=4):
    """
    Devuelve (tope, paso) para un eje que llegue al menos hasta 'maximo'
    con marcas en valores redondos y como mucho 'divisiones' tramos.
    """
    if maximo <= 0:
        return PASOS_ESCALA[0], PASOS_ESCALA[0]
    for paso in PASOS_ESCALA:
        if maximo <= paso * divisiones:
            return round(math.ceil(maximo / paso) * paso, 10), paso
    tope = math.ceil(maximo)
    return float(tope), tope / divisiones


def _porcentaje(valor):
    """ 0.0863 -> '8.6%'. Un decimal: mas es ruido con 70 vehiculos. """
    return f"{valor * 100:.1f}%"


def calcular_error_convergencia(nodos, conteo_por_nodo, estado_estacionario):
    """ sum(|proporcion_actual_i - x*_i|): 0 = coincide exactamente con el equilibrio teorico. """
    total = sum(conteo_por_nodo.values()) or 1
    return sum(abs(conteo_por_nodo[n] / total - estado_estacionario.get(n, 0.0)) for n in nodos)


def _ajustar_texto(texto, fuente, ancho_max):
    """ Parte un texto largo en varias lineas que quepan en 'ancho_max'. """
    palabras = texto.split()
    lineas, actual = [], ""
    for palabra in palabras:
        prueba = f"{actual} {palabra}".strip()
        if fuente.size(prueba)[0] <= ancho_max or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    return lineas


def _lineas_diagnostico(fuente_chica, ancho, segundo_autovalor, mezcla,
                         resultado, diagnostico):
    """
    Bloque de texto con la matematica que main.md promete pero no
    comprueba --velocidad de convergencia (espectro) y validez de x*
    (estructura)-- devuelto como lista de (texto, color, salto), SIN
    dibujar nada.

    Se separa el "que se escribe" del "donde se escribe" porque la altura
    de este bloque hay que saberla ANTES de repartir el alto del panel:
    no es fija (crece con cada advertencia y con cada linea en que se
    parte), va al final de la columna izquierda y, si no se le reserva
    sitio, es lo primero que se sale de la ventana. Ver dibujar_panel_matriz.

    Una entrada con texto vacio es solo un espaciador.
    """
    lineas = [("CONVERGENCIA Y VALIDEZ DE x*", COLOR_TEXTO_PRIMARIO, 20)]

    if segundo_autovalor is not None:
        brecha = 1.0 - segundo_autovalor
        # 3 decimales: es la precision real del estimador (ver
        # analisis_cadena.estimar_segundo_autovalor).
        lineas.append((f"|lambda_2| = {segundo_autovalor:.3f}    brecha = {brecha:.3f}",
                       COLOR_TEXTO_SECUNDARIO, 16))
        if mezcla is not None:
            lineas.append((f"tiempo de mezcla ~ {mezcla:.0f} pasos  (1 / brecha)",
                           COLOR_TEXTO_SECUNDARIO, 16))
        else:
            lineas.append(("la cadena no mezcla (brecha nula)", COLOR_ALERTA, 16))

    if resultado is not None:
        estado = "converge" if resultado.convergio else "NO converge"
        color = COLOR_OK if resultado.convergio else COLOR_ALERTA
        lineas.append((f"x*: {estado} en {resultado.iteraciones} iteraciones", color, 16))
        lineas.append((f"residual ||P x* - x*||_inf = {resultado.residual:.2e}",
                       COLOR_TEXTO_SECUNDARIO, 16))

    if diagnostico is not None:
        lineas.append(("", None, 4))
        if diagnostico.advertencias:
            for advertencia in diagnostico.advertencias:
                for trozo in _ajustar_texto(advertencia, fuente_chica, ancho):
                    lineas.append((trozo, COLOR_ALERTA, 15))
        else:
            estructura = "irreducible" if diagnostico.irreducible else "una sola clase cerrada"
            periodo = "aperiodica" if diagnostico.aperiodica else f"periodo {diagnostico.periodo}"
            lineas.append((f"Cadena {estructura} y {periodo}:", COLOR_OK, 15))
            lineas.append(("x* existe, es unico y no depende del arranque.", COLOR_OK, 15))

    return lineas


def _alto_lineas(lineas):
    return sum(salto for _, _, salto in lineas)


def _dibujar_lineas(pantalla, fuente_chica, x, y, lineas):
    for texto, color, salto in lineas:
        if texto:
            pantalla.blit(fuente_chica.render(texto, True, color), (x, y))
        y += salto


def dibujar_panel_matriz(pantalla, fuente, fuente_chica, ancho_ventana, alto_ventana,
                          nodos, probabilidades_salida, estado_estacionario, conteo_por_nodo, historial_error,
                          segundo_autovalor=None, mezcla=None,
                          resultado_estacionario=None, diagnostico=None,
                          intervalo_muestreo_ms=200):
    overlay = pygame.Surface((ancho_ventana, alto_ventana), pygame.SRCALPHA)
    overlay.fill((5, 6, 9, 225))
    pantalla.blit(overlay, (0, 0))

    margen = 36
    panel = pygame.Rect(margen, margen, ancho_ventana - 2 * margen, alto_ventana - 2 * margen)
    pygame.draw.rect(pantalla, COLOR_FONDO_PANEL, panel, border_radius=10)
    pygame.draw.rect(pantalla, COLOR_EJE, panel, 1, border_radius=10)

    titulo = fuente.render("Matriz de transicion P (en vivo)  --  TAB para volver a la simulacion",
                            True, COLOR_TEXTO_PRIMARIO)
    pantalla.blit(titulo, (panel.left + 20, panel.top + 14))

    contenido_y = panel.top + 58

    # ------------------------------------------------------------
    # Heatmap 15x15
    # ------------------------------------------------------------
    n = len(nodos)
    hx = panel.left + 24 + 22
    # +36 y no +20: arriba de las letras de columna va el rotulo del eje
    # ("ORIGEN j"), que es lo que convierte el heatmap en un grafico que
    # se explica solo en vez de una cuadricula de colores.
    hy = contenido_y + 36

    # REPARTO VERTICAL DE LA COLUMNA IZQUIERDA (heatmap + leyenda + diagnostico)
    # -------------------------------------------------------------------------
    # El diagnostico se mide primero y se le reserva su alto entero; el
    # heatmap se queda con lo que sobre. Antes la celda era fija (27 px) y
    # el bloque de texto empezaba donde terminara el heatmap: en una
    # ventana de 800 px de alto entraba justo, pero en una de 678 (la que
    # abre el simulador en pantallas de 1366x768) las ultimas lineas --las
    # advertencias de estados absorbentes y nodos transitorios-- caian por
    # debajo del borde de la ventana y desaparecian sin dejar rastro.
    #
    # El ancho de la columna izquierda se fija PRIMERO (solo depende del
    # ancho del panel) y ya no se mueve: el texto del diagnostico se parte
    # siempre en las mismas lineas, con lo que medir su alto no depende
    # del tamano de celda que estamos calculando a partir de ese alto.
    celda_por_ancho = max(CELDA_MIN, min(
        CELDA_MAX, int((panel.width * FRACCION_COLUMNA_IZQ - 46) / n)))
    ancho_columna_izq = n * celda_por_ancho

    lineas_diagnostico = _lineas_diagnostico(
        fuente_chica, ancho_columna_izq + 20, segundo_autovalor, mezcla,
        resultado_estacionario, diagnostico)
    alto_diagnostico = _alto_lineas(lineas_diagnostico)

    espacio_heatmap = (panel.bottom - MARGEN_INFERIOR_PANEL - hy
                       - ALTO_LEYENDA_HEATMAP - alto_diagnostico)
    celda = max(CELDA_MIN, min(celda_por_ancho, int(espacio_heatmap / n)))

    # Se dibuja P en la convencion de main.md: fila = destino i,
    # columna = origen j, celda = p_ij = prob(j -> i), columnas que
    # suman 1. Ojo con el rotulo: describe la MATRIZ, no el diccionario
    # de Python que recibe esta funcion, que se indexa al reves
    # (probabilidades_salida[origen][destino]). La conversion entre
    # ambos vive en matriz_transicion.como_matriz().
    subtitulo_heatmap = fuente_chica.render(
        "p_ij = probabilidad de ir del cruce j al cruce i   (cada columna suma 1)",
        True, COLOR_TEXTO_SECUNDARIO)
    pantalla.blit(subtitulo_heatmap, (panel.left + 24, contenido_y - 14))

    heatmap_ancho = n * celda
    heatmap_alto = n * celda
    mini = _fuente_mini()

    # Rotulos de los ejes: sin ellos hay que leerse el subtitulo para
    # saber que se esta mirando.
    titulo_x = mini.render("ORIGEN  j  (de que cruce sale)", True, COLOR_TEXTO_SECUNDARIO)
    pantalla.blit(titulo_x, titulo_x.get_rect(center=(hx + heatmap_ancho / 2, hy - 26)))
    titulo_y = pygame.transform.rotate(
        mini.render("DESTINO  i  (a que cruce llega)", True, COLOR_TEXTO_SECUNDARIO), 90)
    pantalla.blit(titulo_y, titulo_y.get_rect(center=(hx - 30, hy + heatmap_alto / 2)))

    for j, origen in enumerate(nodos):
        txt = fuente_chica.render(origen, True, COLOR_TEXTO_MUTED)
        pantalla.blit(txt, txt.get_rect(center=(hx + j * celda + celda / 2, hy - 11)))

    for i, destino in enumerate(nodos):
        txt = fuente_chica.render(destino, True, COLOR_TEXTO_MUTED)
        pantalla.blit(txt, txt.get_rect(center=(hx - 12, hy + i * celda + celda / 2)))

        for j, origen in enumerate(nodos):
            fila_origen = probabilidades_salida.get(origen, {})
            existe = destino in fila_origen
            p = fila_origen.get(destino, 0.0)
            # Las celdas sin calle ya no se pintan del color del fondo
            # (invisibles, la matriz parecia flotar): con un gris propio
            # se ve que ahi la probabilidad no es baja, es que NO HAY
            # calle de j a i.
            color = _interpolar(HEATMAP_BAJO, HEATMAP_ALTO, p) if existe else COLOR_SIN_CALLE
            rect = pygame.Rect(hx + j * celda, hy + i * celda, celda - 1, celda - 1)
            pygame.draw.rect(pantalla, color, rect)

    pygame.draw.rect(pantalla, COLOR_EJE, (hx, hy, heatmap_ancho, heatmap_alto), 1)

    # Leyenda de color con marcas numericas, como la barra de color de
    # cualquier mapa de calor: sin ellas el degradado no dice cuanto vale.
    leyenda_y = hy + heatmap_alto + 26
    leyenda_ancho = 150
    for i in range(leyenda_ancho):
        color = _interpolar(HEATMAP_BAJO, HEATMAP_ALTO, i / leyenda_ancho)
        pygame.draw.line(pantalla, color, (hx + i, leyenda_y), (hx + i, leyenda_y + 12))
    pygame.draw.rect(pantalla, COLOR_EJE, (hx, leyenda_y, leyenda_ancho, 12), 1)

    for fraccion in (0.0, 0.25, 0.5, 0.75, 1.0):
        tick_x = hx + fraccion * leyenda_ancho
        pygame.draw.line(pantalla, COLOR_EJE, (tick_x, leyenda_y + 12), (tick_x, leyenda_y + 15))
        etiqueta = mini.render(f"{fraccion:.2f}", True, COLOR_TEXTO_MUTED)
        pantalla.blit(etiqueta, etiqueta.get_rect(midtop=(tick_x, leyenda_y + 16)))

    pantalla.blit(mini.render("p_ij", True, COLOR_TEXTO_SECUNDARIO),
                  (hx + leyenda_ancho + 8, leyenda_y))
    pygame.draw.rect(pantalla, COLOR_SIN_CALLE, (hx + leyenda_ancho + 44, leyenda_y, 12, 12))
    pygame.draw.rect(pantalla, COLOR_EJE, (hx + leyenda_ancho + 44, leyenda_y, 12, 12), 1)
    pantalla.blit(mini.render("no hay calle j -> i", True, COLOR_TEXTO_MUTED),
                  (hx + leyenda_ancho + 62, leyenda_y))

    # Diagnostico, debajo del heatmap (queda espacio libre a la izquierda).
    _dibujar_lineas(pantalla, fuente_chica, panel.left + 24, leyenda_y + 46,
                     lineas_diagnostico)

    # ------------------------------------------------------------
    # Barras: distribucion actual vs estado estacionario
    # ------------------------------------------------------------
    # Anclado al ancho de la columna izquierda, no al del heatmap: si la
    # celda se encogio, la columna derecha se queda donde estaba y el
    # texto del diagnostico sigue teniendo su sitio.
    panel_der_x = hx + ancho_columna_izq + 60
    panel_der_ancho = panel.right - 24 - panel_der_x

    total_actual = sum(conteo_por_nodo.values()) or 1

    # En ventanas angostas los rotulos largos no caben en la columna
    # derecha; se cambian por su version corta antes que dejar que se
    # salgan del panel a medio escribir.
    compacto = panel_der_ancho < 470

    subtitulo_barras = fuente_chica.render(
        f"Distribucion actual  vs.  x*   -- % de la flota ({total_actual} vehiculos)"
        if compacto else
        "Distribucion actual  vs.  estado estacionario x* = P x*   "
        f"-- % de la flota ({total_actual} vehiculos) en cada cruce",
        True, COLOR_TEXTO_SECUNDARIO)
    pantalla.blit(subtitulo_barras, (panel_der_x, contenido_y - 14))

    max_valor = max(
        max((conteo_por_nodo[n_] / total_actual for n_ in nodos), default=0.0),
        max(estado_estacionario.values(), default=0.0),
        0.001,
    )
    # El eje llega a un valor redondo, no al maximo exacto: asi las
    # marcas caen en 0%, 5%, 10%... y la longitud de una barra se puede
    # leer como una cifra, no solo comparar con la de al lado.
    tope_eje, paso_eje = escala_agradable(max_valor)
    decimales_tick = 0 if abs(paso_eje * 100 - round(paso_eje * 100)) < 1e-9 else 1

    ANCHO_ETIQUETA = 20      # letra del nodo
    ANCHO_CIFRA = 46         # una columna de numeros ("12.9%")
    fila_h = 20
    base_x = panel_der_x + ANCHO_ETIQUETA
    barra_max_ancho = panel_der_ancho - ANCHO_ETIQUETA - 2 * ANCHO_CIFRA - 12

    eje_y = contenido_y + 6
    by_inicial = eje_y + 16
    alto_rejilla = len(nodos) * fila_h

    # Rejilla + rotulos del eje x (arriba, donde se leen antes de recorrer
    # las barras).
    marca = 0.0
    while marca <= tope_eje + 1e-9:
        gx = base_x + int(barra_max_ancho * (marca / tope_eje))
        pygame.draw.line(pantalla, COLOR_REJILLA, (gx, by_inicial - 2),
                         (gx, by_inicial + alto_rejilla - 4))
        etiqueta = mini.render(f"{marca * 100:.{decimales_tick}f}%", True, COLOR_TEXTO_MUTED)
        pantalla.blit(etiqueta, etiqueta.get_rect(midbottom=(gx, by_inicial - 3)))
        marca = round(marca + paso_eje, 10)

    by = by_inicial
    for nodo in nodos:
        actual = conteo_por_nodo[nodo] / total_actual
        objetivo = estado_estacionario.get(nodo, 0.0)

        etiqueta = fuente_chica.render(nodo, True, COLOR_TEXTO_MUTED)
        pantalla.blit(etiqueta, (panel_der_x, by + 1))

        ancho_actual = int(barra_max_ancho * (actual / tope_eje))
        ancho_obj = int(barra_max_ancho * (objetivo / tope_eje))

        pygame.draw.rect(pantalla, COLOR_BARRA_ACTUAL, (base_x, by, max(ancho_actual, 1), 6))
        pygame.draw.rect(pantalla, COLOR_BARRA_ESTACIONARIO, (base_x, by + 8, max(ancho_obj, 1), 6))

        # Las dos cifras de la fila, cada una del color de su barra: el
        # grafico deja de ser "esta mas larga que la otra" y pasa a decir
        # cuanto vale cada cosa.
        cifra_actual = mini.render(_porcentaje(actual), True, COLOR_BARRA_ACTUAL)
        pantalla.blit(cifra_actual, cifra_actual.get_rect(
            midright=(base_x + barra_max_ancho + 8 + ANCHO_CIFRA, by + 7)))
        cifra_obj = mini.render(_porcentaje(objetivo), True, COLOR_BARRA_ESTACIONARIO)
        pantalla.blit(cifra_obj, cifra_obj.get_rect(
            midright=(base_x + barra_max_ancho + 8 + 2 * ANCHO_CIFRA, by + 7)))

        by += fila_h

    # Eje vertical en el 0%: da a las barras un punto de apoyo visible.
    pygame.draw.line(pantalla, COLOR_EJE, (base_x, by_inicial - 2), (base_x, by - 4))

    # Leyenda: la segunda entrada se coloca detras de la primera segun lo
    # que MIDE su texto, no a un offset fijo, para que no se solapen si
    # cambian las frases o la fuente del sistema.
    leyenda_barras_y = by + 6
    lx = panel_der_x
    entradas = (((COLOR_BARRA_ACTUAL, "actual (ahora)"),
                 (COLOR_BARRA_ESTACIONARIO, "x* (equilibrio)")) if compacto else
                ((COLOR_BARRA_ACTUAL, "actual: donde estan los autos ahora"),
                 (COLOR_BARRA_ESTACIONARIO, "x*: donde acabarian si P no cambiara")))
    for color, texto in entradas:
        pygame.draw.rect(pantalla, color, (lx, leyenda_barras_y, 12, 8))
        rotulo = fuente_chica.render(texto, True, COLOR_TEXTO_SECUNDARIO)
        pantalla.blit(rotulo, (lx + 18, leyenda_barras_y - 3))
        lx += 18 + rotulo.get_width() + 26

    # ------------------------------------------------------------
    # Sparkline del error de convergencia
    # ------------------------------------------------------------
    pantalla.blit(fuente_chica.render(
        "Convergencia: error = suma |actual_i - x*_i|   (0 = ya esta en x*)"
        if compacto else
        "Convergencia: error = suma |actual_i - x*_i|   "
        f"-- 0 = la flota YA esta en x*;  {ERROR_MAXIMO_POSIBLE:.0f} = lo mas lejos posible",
        True, COLOR_TEXTO_SECUNDARIO), (panel_der_x, leyenda_barras_y + 22))

    ANCHO_EJE_Y = 36     # sitio para los numeros del eje vertical
    ALTO_EJE_X = 16      # sitio para "hace N s" / "ahora"
    graf_y = leyenda_barras_y + 40
    graf_rect = pygame.Rect(panel_der_x + ANCHO_EJE_Y, graf_y,
                            panel_der_ancho - ANCHO_EJE_Y,
                            max(panel.bottom - 24 - ALTO_EJE_X - graf_y, 10))
    pygame.draw.rect(pantalla, (20, 21, 27), graf_rect)

    # Eje vertical con marcas: antes la curva subia y bajaba sin decir
    # entre que valores, con lo que solo se podia leer la forma.
    tope_error, paso_error = escala_agradable(max(historial_error or [0.0]), divisiones=3)
    marca = 0.0
    while marca <= tope_error + 1e-9:
        gy = graf_rect.bottom - (marca / tope_error) * graf_rect.height
        pygame.draw.line(pantalla, COLOR_REJILLA, (graf_rect.left, gy), (graf_rect.right, gy))
        etiqueta = mini.render(f"{marca:.2f}", True, COLOR_TEXTO_MUTED)
        pantalla.blit(etiqueta, etiqueta.get_rect(midright=(graf_rect.left - 6, gy)))
        marca = round(marca + paso_error, 10)

    pygame.draw.rect(pantalla, COLOR_EJE, graf_rect, 1)

    if len(historial_error) >= 2:
        n_muestras = len(historial_error)
        puntos = []
        for i, err in enumerate(historial_error):
            x = graf_rect.left + (i / (n_muestras - 1)) * graf_rect.width
            y = graf_rect.bottom - (err / tope_error) * graf_rect.height
            puntos.append((x, y))

        # Area bajo la curva: separa de un vistazo "lo que lleva de error"
        # del fondo, sin robarle protagonismo a la linea.
        pygame.draw.polygon(pantalla, COLOR_RELLENO_AREA,
                            [(puntos[0][0], graf_rect.bottom)] + puntos
                            + [(puntos[-1][0], graf_rect.bottom)])
        pygame.draw.lines(pantalla, COLOR_LINEA_CONVERGENCIA, False, puntos, 2)
        pygame.draw.circle(pantalla, COLOR_TEXTO_PRIMARIO, (int(puntos[-1][0]), int(puntos[-1][1])), 3)

        # El valor actual va sobre una placa opaca: la curva pasa por
        # detras cuando el error es alto y antes se leian encimados.
        ultimo = historial_error[-1]
        txt_ultimo = fuente_chica.render(f"error actual: {ultimo:.3f}", True, COLOR_TEXTO_PRIMARIO)
        placa = txt_ultimo.get_rect(topright=(graf_rect.right - 8, graf_rect.top + 6)).inflate(10, 6)
        pygame.draw.rect(pantalla, (20, 21, 27), placa, border_radius=3)
        pygame.draw.rect(pantalla, COLOR_EJE, placa, 1, border_radius=3)
        pantalla.blit(txt_ultimo, (graf_rect.right - txt_ultimo.get_width() - 8, graf_rect.top + 6))

        # Eje horizontal: la ventana de historial son segundos de reloj,
        # no "muestras". Decirlo es la diferencia entre saber si el
        # sistema tardo 5 s o 5 min en estabilizarse.
        segundos = (n_muestras - 1) * intervalo_muestreo_ms / 1000.0
        pantalla.blit(mini.render(f"hace {segundos:.0f} s", True, COLOR_TEXTO_MUTED),
                      (graf_rect.left, graf_rect.bottom + 3))
        txt_ahora = mini.render("ahora", True, COLOR_TEXTO_MUTED)
        pantalla.blit(txt_ahora, (graf_rect.right - txt_ahora.get_width(), graf_rect.bottom + 3))
    else:
        aviso = fuente_chica.render("recogiendo datos...", True, COLOR_TEXTO_MUTED)
        pantalla.blit(aviso, aviso.get_rect(center=graf_rect.center))
