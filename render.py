"""
RENDER: todo el dibujo de la escena (calles, cruces, semaforos, autos y
el HUD superior). No contiene logica de simulacion, solo pintura.

COMO SE APILA UN FRAME
======================
El orden de las capas importa mas que cualquier color: es lo que decide
que se puede leer y que queda tapado.

  1. fondo de manzanas          (generado UNA vez, no en cada frame)
  2. asfalto de TODAS las calles en una sola pasada, para que los dos
     carriles de una via de doble sentido formen UNA carretera con su
     mediana y no dos palitos sueltos
  3. carril de cada calle: color por congestion + guiones que avanzan
     hacia el destino (asi el sentido de circulacion se VE, no se deduce
     de una flechita) y que van mas lentos cuanto mas cargada esta
  4. luces de semaforo, una por via
  5. vehiculos
  6. intersecciones: plato con cebras, anillo de ocupacion, disco
  7. chapas de CERRADO / accidente, arriba del todo para que no las tape
     un auto que pase por encima
  8. HUD

Los tamanos en pantalla NO dependen del zoom (ver camara.py): el zoom
solo separa las intersecciones, para que nada quede microscopico.
"""
import math
import random
import pygame

from red_vial import extremos_via
from camara import mundo_a_pantalla

RADIO_NODO = 24
ANCHO_CRUCE = 62

# Calzada: el asfalto va debajo del carril de color. El borde es un poco
# mas ancho y mas oscuro, que es lo que le da canto a la calle contra el
# fondo (sin el, las calles parecen lineas flotando).
ANCHO_ASFALTO = 11
ANCHO_CARRIL = 5

COLOR_FONDO = (24, 26, 34)
COLOR_ASFALTO = (48, 51, 62)
COLOR_ASFALTO_BORDE = (29, 31, 39)
COLOR_CALLE_CERRADA = (215, 70, 70)
COLOR_CRUCE = (60, 64, 76)
COLOR_CRUCE_BORDE = (36, 38, 48)
COLOR_CEBRA = (140, 146, 160)
COLOR_NODO_BORDE = (238, 240, 245)
COLOR_ANILLO_FONDO = (33, 35, 43)
COLOR_TEXTO = (236, 238, 243)
COLOR_TEXTO_APAGADO = (148, 154, 166)
COLOR_VEHICULO = (255, 200, 60)
COLOR_PARABRISAS = (60, 80, 120)
COLOR_FARO = (255, 244, 190)
COLOR_FARO_TRASERO = (215, 80, 60)
COLOR_PANEL = (28, 31, 40)
COLOR_PANEL_BORDE = (52, 56, 68)
COLOR_TARJETA = (36, 39, 50)
COLOR_TARJETA_BORDE = (54, 58, 72)
COLOR_ACENTO = (110, 175, 255)
COLOR_ACCIDENTE = (255, 130, 40)
COLOR_NOTIFICACION = (40, 44, 56)
COLOR_NOTIFICACION_BORDE = (90, 150, 230)

# Paleta de carrocerias: cada vehiculo toma un color de aca al nacer, para
# que el trafico se vea como trafico real y no como una flota de taxis.
# Todos son tonos claros/saturados para que se distingan sobre el fondo
# oscuro y sobre las calles (que ya usan verde/amarillo/rojo por congestion).
PALETA_VEHICULOS = [
    (255, 200, 60),    # amarillo taxi
    (235, 238, 245),   # blanco perla
    (175, 182, 195),   # plata
    (225, 75, 70),     # rojo
    (70, 130, 230),    # azul
    (95, 205, 230),    # celeste
    (95, 200, 120),    # verde
    (245, 140, 55),    # naranja
    (175, 125, 225),   # morado
    (215, 105, 155),   # rosa
    (110, 118, 135),   # grafito
    (200, 175, 130),   # arena
]

VERDE_VIA = (90, 190, 110)
AMARILLO_VIA = (230, 195, 60)
ROJO_VIA = (205, 60, 60)

VERDE_SEMAFORO = (70, 220, 100)
AMARILLO_SEMAFORO = (230, 195, 60)
ROJO_SEMAFORO = (220, 60, 60)
APAGADO_SEMAFORO = (70, 72, 80)

CONGESTION_BAJA = (255, 240, 150)
CONGESTION_ALTA = (210, 40, 40)


# ---------------------------------------------------------------
# Utilidades de color y de fuentes
# ---------------------------------------------------------------
def color_por_congestion(cantidad, maximo, paleta_inicio=CONGESTION_BAJA, paleta_fin=CONGESTION_ALTA):
    t = 0 if maximo == 0 else min(cantidad / maximo, 1.0)
    r = int(paleta_inicio[0] + (paleta_fin[0] - paleta_inicio[0]) * t)
    g = int(paleta_inicio[1] + (paleta_fin[1] - paleta_inicio[1]) * t)
    b = int(paleta_inicio[2] + (paleta_fin[2] - paleta_inicio[2]) * t)
    return (r, g, b)


def _interpolar(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def _oscurecer(color, factor=0.45):
    return tuple(int(c * factor) for c in color[:3])


def _aclarar(color, factor=0.35):
    return tuple(int(c + (255 - c) * factor) for c in color[:3])


def color_vehiculo_aleatorio():
    return random.choice(PALETA_VEHICULOS)


MAX_TEXTOS_CACHEADOS = 600


class _FuenteCacheada:
    """
    Envoltorio de pygame.font.Font que memoriza lo que ya rasterizo.

    render() es, con diferencia, lo mas caro de dibujar un frame: el HUD
    escribe ~50 textos (chips de cruces, estado, leyenda, teclas) y casi
    todos son IDENTICOS a los del frame anterior. Cachearlos baja el
    coste de la escena a la mitad y deja sitio de sobra para los 60 FPS.

    Expone la misma firma que pygame (render/size) para que los sitios de
    llamada no tengan que saber que hay un cache detras. El cache se
    vacia ENTERO al pasarse de tamano: las cadenas con numeros (el reloj,
    los conteos) crean entradas nuevas sin parar y llevar cuenta de cual
    es la mas vieja costaria mas de lo que ahorra.
    """
    __slots__ = ("_fuente", "_cache")

    def __init__(self, fuente):
        self._fuente = fuente
        self._cache = {}

    def render(self, cadena, antialias, color):
        clave = (cadena, color)
        superficie = self._cache.get(clave)
        if superficie is None:
            if len(self._cache) > MAX_TEXTOS_CACHEADOS:
                self._cache.clear()
            superficie = self._fuente.render(cadena, antialias, color)
            self._cache[clave] = superficie
        return superficie

    def size(self, cadena):
        return self._fuente.size(cadena)


_FUENTES = {}


def _fuente(tam, negrita=False):
    """ Fuentes del HUD, cacheadas: crearlas por frame cuesta mas que dibujar. """
    clave = (tam, negrita)
    if clave not in _FUENTES:
        _FUENTES[clave] = _FuenteCacheada(pygame.font.SysFont("arial", tam, bold=negrita))
    return _FUENTES[clave]


_HALOS = {}


def _halo(color, radio=11):
    """
    Disco con degradado hacia transparente, cacheado por color y radio.
    Es lo que hace que una luz de semaforo parezca encendida en vez de
    ser un punto de color.
    """
    clave = (color, radio)
    if clave not in _HALOS:
        superficie = pygame.Surface((radio * 2, radio * 2), pygame.SRCALPHA)
        for i in range(radio, 0, -1):
            alpha = int(110 * (1 - i / radio) ** 1.6)
            pygame.draw.circle(superficie, (*color, alpha), (radio, radio), i)
        _HALOS[clave] = superficie
    return _HALOS[clave]


# ---------------------------------------------------------------
# Fondo tipo "vista aerea de manzanas urbanas"
# ---------------------------------------------------------------
def generar_fondo_ciudad(ancho, alto, semilla=7):
    """
    Genera UNA VEZ (no en cada frame) una textura de fondo que simula una
    vista aerea de la ciudad: manzanas rectangulares en tonos oscuros
    separadas por "calles", algun parche verde de parque, y un marco que
    oscurece los bordes. Es una alternativa dibujada (no una foto real)
    para que el fondo no se vea plano/muerto detras de la red vial.
    """
    superficie = pygame.Surface((ancho, alto))
    rng = random.Random(semilla)

    color_arriba = (16, 18, 25)
    color_abajo = (27, 30, 40)
    for y in range(0, alto, 2):
        t = y / max(alto - 1, 1)
        color = _interpolar(color_arriba, color_abajo, t)
        pygame.draw.line(superficie, color, (0, y), (ancho, y), 2)

    tam_celda = 68
    calle = 9
    base_manzana = (33, 36, 46)
    color_parque = (26, 37, 29)

    for gy in range(-tam_celda, alto + tam_celda, tam_celda):
        for gx in range(-tam_celda, ancho + tam_celda, tam_celda):
            if rng.random() < 0.10:
                continue  # hueco ocasional (plaza / manzana vacia)

            if rng.random() < 0.06:
                color = color_parque
            else:
                jitter = rng.randint(-7, 7)
                color = tuple(max(0, min(255, c + jitter)) for c in base_manzana)

            ancho_b = tam_celda - calle - rng.randint(0, 8)
            alto_b = tam_celda - calle - rng.randint(0, 8)
            rect = pygame.Rect(
                gx + calle // 2 + rng.randint(-3, 3),
                gy + calle // 2 + rng.randint(-3, 3),
                ancho_b, alto_b,
            )
            pygame.draw.rect(superficie, color, rect, border_radius=4)
            # Filo iluminado arriba: da volumen a la manzana sin costar
            # nada por frame, porque esto se dibuja una sola vez.
            pygame.draw.line(superficie, _aclarar(color, 0.10),
                             (rect.left + 3, rect.top + 1), (rect.right - 3, rect.top + 1), 1)

            # Ventanas encendidas: puntos EN FILAS, no al azar por toda la
            # manzana -- sueltos parecian estrellas; alineados se leen
            # como un edificio. Cuesta cero por frame porque vive en esta
            # textura, que se genera una sola vez.
            # Muy apagadas a proposito (son fondo, no dato): compiten con
            # los autos si se les sube el brillo.
            if color is not color_parque and rng.random() < 0.45:
                for wy in range(rect.top + 5, rect.bottom - 4, 6):
                    for wx in range(rect.left + 5, rect.right - 4, 5):
                        if rng.random() < 0.22:
                            brillo = rng.choice(((116, 97, 62), (114, 110, 92), (70, 86, 110)))
                            pygame.draw.rect(superficie, brillo, (wx, wy, 2, 2))

    # marco que oscurece los bordes (vineta simple, sin costo por pixel)
    marco = pygame.Surface((ancho, alto), pygame.SRCALPHA)
    grosor_marco = 130
    for i in range(grosor_marco):
        alpha = int(70 * (1 - i / grosor_marco))
        pygame.draw.rect(marco, (0, 0, 0, alpha), (i, i, ancho - 2 * i, alto - 2 * i), 1)
    superficie.blit(marco, (0, 0))

    return superficie


def color_por_trafico_via(cantidad, maximo):
    t = 0 if maximo == 0 else min(cantidad / maximo, 1.0)
    if t < 0.5:
        return _interpolar(VERDE_VIA, AMARILLO_VIA, t / 0.5)
    return _interpolar(AMARILLO_VIA, ROJO_VIA, (t - 0.5) / 0.5)


# ---------------------------------------------------------------
# Calles
# ---------------------------------------------------------------
def _dibujar_linea_punteada(pantalla, color, inicio, fin, ancho, largo_trazo=8, hueco=6):
    xa, ya = inicio
    xb, yb = fin
    largo_total = math.hypot(xb - xa, yb - ya)
    if largo_total == 0:
        return
    ux, uy = (xb - xa) / largo_total, (yb - ya) / largo_total
    dist = 0.0
    while dist < largo_total:
        d2 = min(dist + largo_trazo, largo_total)
        p1 = (xa + ux * dist, ya + uy * dist)
        p2 = (xa + ux * d2, ya + uy * d2)
        pygame.draw.line(pantalla, color, p1, p2, ancho)
        dist += largo_trazo + hueco


# Guiones de flujo: largo y hueco en pixeles, y velocidad (px por ms) de
# la calle vacia y de la saturada. Que el guion AVANCE hacia el destino es
# lo que hace visible el sentido de circulacion de un vistazo; que vaya
# mas lento cuando hay mas autos es la misma informacion que el color,
# contada por segunda vez con otro canal (movimiento).
FLUJO_LARGO = 9
FLUJO_HUECO = 14
FLUJO_VEL_LIBRE = 0.055
FLUJO_VEL_SATURADA = 0.012


def _dibujar_flujo(pantalla, color, xa, ya, xb, yb, carga, tiempo_actual):
    largo_total = math.hypot(xb - xa, yb - ya)
    if largo_total <= 1:
        return
    ux, uy = (xb - xa) / largo_total, (yb - ya) / largo_total

    velocidad = FLUJO_VEL_LIBRE + (FLUJO_VEL_SATURADA - FLUJO_VEL_LIBRE) * carga
    periodo = FLUJO_LARGO + FLUJO_HUECO
    desfase = (tiempo_actual * velocidad) % periodo

    color_brillante = _aclarar(color, 0.32)
    dist = desfase - periodo
    while dist < largo_total:
        d1 = max(dist, 0.0)
        d2 = min(dist + FLUJO_LARGO, largo_total)
        if d2 > d1:
            pygame.draw.line(pantalla, color_brillante,
                             (xa + ux * d1, ya + uy * d1),
                             (xa + ux * d2, ya + uy * d2), ANCHO_CARRIL)
        dist += periodo


def _dibujar_icono_cerrado(pantalla, fuente_chica, x, y):
    fuente = _fuente(10, negrita=True)
    txt = fuente.render("CERRADO", True, (255, 220, 220))
    rect = txt.get_rect(center=(x, y)).inflate(16, 8)
    sombra = rect.move(0, 2)
    pygame.draw.rect(pantalla, (0, 0, 0), sombra, border_radius=5)
    pygame.draw.rect(pantalla, (58, 24, 26), rect, border_radius=5)
    pygame.draw.rect(pantalla, COLOR_CALLE_CERRADA, rect, 2, border_radius=5)
    pantalla.blit(txt, txt.get_rect(center=rect.center))


def _dibujar_icono_accidente(pantalla, x, y):
    puntos = [(x, y - 12), (x - 11, y + 8), (x + 11, y + 8)]
    sombra = [(px, py + 2) for px, py in puntos]
    pygame.draw.polygon(pantalla, (0, 0, 0), sombra)
    pygame.draw.polygon(pantalla, COLOR_ACCIDENTE, puntos)
    pygame.draw.polygon(pantalla, (70, 34, 0), puntos, 2)
    txt = _fuente(13, negrita=True).render("!", True, (50, 25, 0))
    pantalla.blit(txt, txt.get_rect(center=(x, y + 1)))


def _dibujar_luz_de_via(pantalla, xa, ya, xb, yb, fase):
    """
    Lucecita al inicio de la calle con la fase de ESA via.

    Hace falta una por via (y no una sola por cruce) porque desde que el
    ciclo se reparte en fases sucesivas, las salidas de una misma
    interseccion ya no estan en verde al mismo tiempo.
    """
    largo = math.hypot(xb - xa, yb - ya) or 1.0
    # 38 px: justo fuera del recuadro del cruce (ANCHO_CRUCE / 2 = 31).
    px = xa + (xb - xa) / largo * 38
    py = ya + (yb - ya) / largo * 38

    colores = {"verde": VERDE_SEMAFORO, "amarillo": AMARILLO_SEMAFORO, "rojo": ROJO_SEMAFORO}
    color = colores.get(fase, ROJO_SEMAFORO)

    halo = _halo(color)
    pantalla.blit(halo, (int(px) - halo.get_width() // 2, int(py) - halo.get_height() // 2))
    pygame.draw.circle(pantalla, (16, 16, 20), (int(px), int(py)), 5)
    pygame.draw.circle(pantalla, color, (int(px), int(py)), 3)


def dibujar_asfalto(pantalla, origen, destino, pixeles_nodos, calles_set):
    """
    Capa 2: la calzada, sin informacion. Va en su propia pasada para TODAS
    las calles porque los dos carriles de una via de doble sentido tienen
    que fundirse en una sola carretera; si cada calle se dibujara entera
    (asfalto + carril) de una vez, el asfalto del segundo carril taparia
    el color del primero.
    """
    (xa, ya), (xb, yb) = extremos_via(origen, destino, pixeles_nodos, calles_set)
    pygame.draw.line(pantalla, COLOR_ASFALTO_BORDE, (xa, ya), (xb, yb), ANCHO_ASFALTO + 4)
    pygame.draw.line(pantalla, COLOR_ASFALTO, (xa, ya), (xb, yb), ANCHO_ASFALTO)


def dibujar_calle(pantalla, fuente_chica, origen, destino, pixeles_nodos, estado_via,
                   n_en_via, max_en_via, calles_set, tiempo_actual=0):
    """ Capa 3: el carril de color con su flujo animado. """
    (xa, ya), (xb, yb) = extremos_via(origen, destino, pixeles_nodos, calles_set)

    accidente_activo = estado_via.accidente_restante_ms > 0
    carga = 0.0 if max_en_via == 0 else min(n_en_via / max_en_via, 1.0)

    if estado_via.cerrada:
        # Sin asfalto de fondo el corte se leia como "calle mas fina";
        # ahora se ve la calzada cortada por una linea de obra.
        _dibujar_linea_punteada(pantalla, COLOR_CALLE_CERRADA, (xa, ya), (xb, yb), ANCHO_CARRIL)
        return

    color = COLOR_ACCIDENTE if accidente_activo else color_por_trafico_via(n_en_via, max_en_via)

    # Base apagada + guiones brillantes encima: la base dice cuanto
    # trafico hay, los guiones hacia donde va.
    pygame.draw.line(pantalla, _interpolar(color, COLOR_ASFALTO, 0.55),
                     (xa, ya), (xb, yb), ANCHO_CARRIL)
    _dibujar_flujo(pantalla, color, xa, ya, xb, yb, carga, tiempo_actual)

    if estado_via.semaforo is not None:
        _dibujar_luz_de_via(pantalla, xa, ya, xb, yb, estado_via.fase_semaforo(tiempo_actual))


def dibujar_chapa_via(pantalla, fuente_chica, origen, destino, pixeles_nodos,
                       estado_via, calles_set):
    """ Capa 7: CERRADO / accidente, por encima de autos y cruces. """
    (xa, ya), (xb, yb) = extremos_via(origen, destino, pixeles_nodos, calles_set)
    mx, my = (xa + xb) / 2, (ya + yb) / 2
    if estado_via.cerrada:
        _dibujar_icono_cerrado(pantalla, fuente_chica, mx, my)
    elif estado_via.accidente_restante_ms > 0:
        _dibujar_icono_accidente(pantalla, mx, my)


# ---------------------------------------------------------------
# Intersecciones y semaforos
# ---------------------------------------------------------------
def _dibujar_semaforo(pantalla, x, y, fase):
    caja = pygame.Rect(0, 0, 16, 34)
    caja.center = (x, y)
    pygame.draw.rect(pantalla, (0, 0, 0), caja.move(0, 2), border_radius=3)
    pygame.draw.rect(pantalla, (25, 25, 30), caja, border_radius=3)
    pygame.draw.rect(pantalla, (10, 10, 12), caja, 1, border_radius=3)

    colores_por_fase = {
        "rojo": (ROJO_SEMAFORO, APAGADO_SEMAFORO, APAGADO_SEMAFORO),
        "amarillo": (APAGADO_SEMAFORO, AMARILLO_SEMAFORO, APAGADO_SEMAFORO),
        "verde": (APAGADO_SEMAFORO, APAGADO_SEMAFORO, VERDE_SEMAFORO),
    }
    c_rojo, c_amarillo, c_verde = colores_por_fase.get(fase, colores_por_fase["rojo"])
    cy = caja.top + 7
    for color_luz in (c_rojo, c_amarillo, c_verde):
        if color_luz is not APAGADO_SEMAFORO:
            halo = _halo(color_luz, 9)
            pantalla.blit(halo, (x - halo.get_width() // 2, cy - halo.get_height() // 2))
        pygame.draw.circle(pantalla, color_luz, (x, cy), 4)
        cy += 10


def _dibujar_esquinas(superficie, rect):
    """
    Escuadras en las cuatro esquinas del plato del cruce.

    Antes aca iban pasos de peatones sobre los cuatro accesos, pero el
    disco del nodo y su anillo de ocupacion (radio + 7) son mas anchos
    que el plato y los tapaban por completo: solo las esquinas quedan a
    la vista, asi que el detalle vive donde se puede ver.
    """
    largo, grosor = 11, 2
    for lado_x, lado_y in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        x = rect.centerx + lado_x * (rect.width // 2 - 5)
        y = rect.centery + lado_y * (rect.height // 2 - 5)
        pygame.draw.line(superficie, COLOR_CEBRA, (x, y), (x - lado_x * largo, y), grosor)
        pygame.draw.line(superficie, COLOR_CEBRA, (x, y), (x, y - lado_y * largo), grosor)


_PLATO_CRUCE = None


def _plato_cruce():
    """
    El plato del cruce (sombra + calzada + cebras) es identico en los 15
    nodos, asi que se rasteriza una vez: son ~15 primitivas que pasan a
    ser 1 blit por cruce.
    """
    global _PLATO_CRUCE
    if _PLATO_CRUCE is None:
        # +8 y centro exacto: asi el blit (que se centra con
        # get_width()//2) deja el plato justo sobre el nodo y la sombra
        # de abajo entra entera en la superficie.
        lado = ANCHO_CRUCE + 8
        _PLATO_CRUCE = pygame.Surface((lado, lado), pygame.SRCALPHA)
        rect = pygame.Rect(0, 0, ANCHO_CRUCE, ANCHO_CRUCE)
        rect.center = (lado // 2, lado // 2)
        pygame.draw.rect(_PLATO_CRUCE, (0, 0, 0, 150), rect.move(0, 3), border_radius=10)
        pygame.draw.rect(_PLATO_CRUCE, COLOR_CRUCE, rect, border_radius=10)
        pygame.draw.rect(_PLATO_CRUCE, COLOR_CRUCE_BORDE, rect, 1, border_radius=10)
        _dibujar_esquinas(_PLATO_CRUCE, rect)
    return _PLATO_CRUCE


_DISCOS_NODO = {}
PASOS_COLOR_CONGESTION = 16


def color_congestion_cuantizado(conteo, maximo):
    """
    Color de congestion redondeado a 16 escalones. Cuantizarlo es lo que
    permite cachear el disco del nodo (17 colores posibles en vez de uno
    distinto por cada conteo); a simple vista no se distingue del
    degradado continuo.
    """
    if maximo <= 0:
        return color_por_congestion(0, 1)
    escalon = round(min(conteo / maximo, 1.0) * PASOS_COLOR_CONGESTION)
    return color_por_congestion(escalon, PASOS_COLOR_CONGESTION)


def _disco_nodo(color, radio, grosor_borde):
    """ Disco del cruce con sombra, reflejo y borde, cacheado por color y radio. """
    clave = (color, radio, grosor_borde)
    disco = _DISCOS_NODO.get(clave)
    if disco is not None:
        return disco

    lado = radio * 2 + 8
    disco = pygame.Surface((lado, lado), pygame.SRCALPHA)
    c = lado // 2
    pygame.draw.circle(disco, (0, 0, 0, 120), (c, c + 2), radio)
    pygame.draw.circle(disco, color, (c, c), radio)
    # Reflejo arriba a la izquierda: convierte el disco plano en una
    # chapa con volumen, que es lo que lo separa del fondo.
    pygame.draw.circle(disco, _aclarar(color, 0.22), (c - radio // 4, c - radio // 3), radio // 2)
    pygame.draw.circle(disco, color, (c, c), radio - radio // 3)
    pygame.draw.circle(disco, COLOR_NODO_BORDE, (c, c), radio, grosor_borde)
    _DISCOS_NODO[clave] = disco
    return disco


def dibujar_interseccion(pantalla, fuente, fuente_chica, nodo, pos, conteo, maximo,
                          tiene_semaforo, fase_semaforo, resaltado=False, tiempo_actual=0):
    x, y = pos
    x, y = int(x), int(y)

    plato = _plato_cruce()
    pantalla.blit(plato, (x - plato.get_width() // 2, y - plato.get_height() // 2))

    if resaltado:
        pulso = (math.sin(tiempo_actual / 220.0) + 1) / 2  # oscila 0..1
        radio_pulso = int(RADIO_NODO + 10 + pulso * 6)
        alpha = int(70 + pulso * 60)
        tam_anillo = radio_pulso * 2 + 6
        anillo = pygame.Surface((tam_anillo, tam_anillo), pygame.SRCALPHA)
        pygame.draw.circle(anillo, (120, 190, 255, alpha), (tam_anillo // 2, tam_anillo // 2), radio_pulso, 3)
        pantalla.blit(anillo, (x - tam_anillo // 2, y - tam_anillo // 2))

    color = color_congestion_cuantizado(conteo, maximo)
    radio = RADIO_NODO + (4 if resaltado else 0)

    # Anillo de ocupacion: el mismo dato que el color, pero medible. El
    # color solo distingue "poco/mucho"; el arco dice que fraccion del
    # cruce mas cargado de la ciudad tiene este.
    fraccion = 0.0 if maximo <= 0 else min(conteo / maximo, 1.0)
    caja_anillo = pygame.Rect(0, 0, (radio + 7) * 2, (radio + 7) * 2)
    caja_anillo.center = (x, y)
    pygame.draw.circle(pantalla, COLOR_ANILLO_FONDO, (x, y), radio + 7, 3)
    if fraccion > 0:
        pygame.draw.arc(pantalla, _aclarar(color, 0.25), caja_anillo,
                        math.pi / 2 - 2 * math.pi * fraccion, math.pi / 2, 3)

    disco = _disco_nodo(color, radio, 3 if resaltado else 2)
    pantalla.blit(disco, (x - disco.get_width() // 2, y - disco.get_height() // 2))

    # Se usa la fuente cacheada del modulo y no la que llega por
    # parametro (misma arial 16 negrita) para no rasterizar 15 letras y
    # 15 numeros en cada frame.
    texto_nodo = _fuente(16, negrita=True).render(str(nodo), True, (22, 22, 26))
    pantalla.blit(texto_nodo, texto_nodo.get_rect(center=(x, y - 6)))
    texto_cantidad = _fuente(12, negrita=True).render(str(conteo), True, (30, 30, 34))
    pantalla.blit(texto_cantidad, texto_cantidad.get_rect(center=(x, y + 11)))

    if tiene_semaforo:
        _dibujar_semaforo(pantalla, x, y - RADIO_NODO - 26, fase_semaforo)


# ---------------------------------------------------------------
# Vehiculos (autos, no puntos)
# ---------------------------------------------------------------
# Un auto son ~10 primitivas (sombra, carroceria, contorno, parabrisas,
# faros, pilotos). Con 70 autos en pantalla eso son 700 llamadas de
# dibujo por frame, y era de lejos lo mas caro de la escena. Como todos
# los autos son iguales salvo COLOR y ANGULO, se rasteriza cada
# combinacion una sola vez y despues cada auto es UN blit.
#
# 12 colores x 36 angulos = 432 sprites de 26x26 px (~1 MB). El angulo
# queda cuantizado a 10 grados, indistinguible en un auto de 15 px.
ANGULOS_SPRITE = 36
LADO_SPRITE = 26

_SPRITES_VEHICULO = {}


def _sprite_vehiculo(color, indice_angulo):
    clave = (color, indice_angulo)
    sprite = _SPRITES_VEHICULO.get(clave)
    if sprite is not None:
        return sprite

    angulo = indice_angulo * 2 * math.pi / ANGULOS_SPRITE
    sprite = pygame.Surface((LADO_SPRITE, LADO_SPRITE), pygame.SRCALPHA)
    cx = cy = LADO_SPRITE / 2
    cos_a, sin_a = math.cos(angulo), math.sin(angulo)

    def rot(dx, dy):
        return (cx + dx * cos_a - dy * sin_a, cy + dx * sin_a + dy * cos_a)

    largo, ancho = 15, 8
    mitad_l, mitad_a = largo / 2, ancho / 2

    sombra = pygame.Rect(0, 0, 20, 12)
    sombra.center = (cx + 2, cy + 4)
    pygame.draw.ellipse(sprite, (0, 0, 0, 90), sombra)

    carroceria = [rot(-mitad_l, -mitad_a), rot(mitad_l, -mitad_a),
                  rot(mitad_l, mitad_a), rot(-mitad_l, mitad_a)]
    pygame.draw.polygon(sprite, color, carroceria)
    # el contorno es el mismo color pero oscurecido, asi cada auto se
    # perfila con su propio tono en vez de un borde marron generico
    pygame.draw.polygon(sprite, _oscurecer(color), carroceria, 1)

    parabrisas = [rot(mitad_l * 0.1, -mitad_a * 0.7), rot(mitad_l * 0.65, -mitad_a * 0.45),
                  rot(mitad_l * 0.65, mitad_a * 0.45), rot(mitad_l * 0.1, mitad_a * 0.7)]
    pygame.draw.polygon(sprite, COLOR_PARABRISAS, parabrisas)

    # Faros y pilotos: dicen hacia donde apunta el auto cuando esta
    # parado en un semaforo. Ahora salen gratis, porque van en el sprite.
    for dy in (-mitad_a * 0.55, mitad_a * 0.55):
        pygame.draw.circle(sprite, COLOR_FARO, rot(mitad_l * 0.95, dy), 1)
        pygame.draw.circle(sprite, COLOR_FARO_TRASERO, rot(-mitad_l * 0.95, dy), 1)

    _SPRITES_VEHICULO[clave] = sprite
    return sprite


def dibujar_vehiculo(pantalla, x, y, angulo, color=COLOR_VEHICULO):
    indice = int(round(angulo * ANGULOS_SPRITE / (2 * math.pi))) % ANGULOS_SPRITE
    sprite = _sprite_vehiculo(tuple(color), indice)
    pantalla.blit(sprite, (x - LADO_SPRITE / 2, y - LADO_SPRITE / 2))


# ---------------------------------------------------------------
# HUD superior
# ---------------------------------------------------------------
def _tarjeta(pantalla, rect, titulo=None):
    pygame.draw.rect(pantalla, COLOR_TARJETA, rect, border_radius=8)
    pygame.draw.rect(pantalla, COLOR_TARJETA_BORDE, rect, 1, border_radius=8)
    if titulo:
        txt = _fuente(10, negrita=True).render(titulo.upper(), True, COLOR_TEXTO_APAGADO)
        pantalla.blit(txt, (rect.left + 10, rect.top + 7))


def _tecla(pantalla, x, y, texto):
    """ Dibuja una tecla estilo keycap y devuelve donde termina. """
    txt = _fuente(10, negrita=True).render(texto, True, (225, 228, 236))
    rect = pygame.Rect(x, y, txt.get_width() + 12, 17)
    pygame.draw.rect(pantalla, (52, 56, 70), rect, border_radius=4)
    pygame.draw.rect(pantalla, (80, 86, 104), rect, 1, border_radius=4)
    pantalla.blit(txt, txt.get_rect(center=rect.center))
    return rect.right


def _barra_gradiente(pantalla, rect, color_inicio, color_fin):
    for i in range(rect.width):
        color = _interpolar(color_inicio, color_fin, i / max(rect.width - 1, 1))
        pygame.draw.line(pantalla, color, (rect.left + i, rect.top), (rect.left + i, rect.bottom))
    pygame.draw.rect(pantalla, COLOR_TARJETA_BORDE, rect, 1)


def _linea_estado(pantalla, x, y, color, etiquetas, cantidad, detalle, ancho_max):
    """
    Una fila del bloque de estado: punto de color + cuantos hay + cuales.
    El "cuantos" va en negrita y delante, porque es lo que se busca de un
    vistazo; los nombres van detras y en gris, y se recortan si no caben.

    'etiquetas' es (singular, plural): "1 accidente", no "1 accidentes".
    """
    apagado = cantidad == 0
    pygame.draw.circle(pantalla, (70, 74, 88) if apagado else color, (x + 4, y + 7), 4)

    singular, plural = etiquetas
    txt_etiqueta = _fuente(12, negrita=not apagado).render(
        f"{cantidad} {singular if cantidad == 1 else plural}", True,
        COLOR_TEXTO_APAGADO if apagado else COLOR_TEXTO)
    pantalla.blit(txt_etiqueta, (x + 14, y))

    if detalle:
        disponible = ancho_max - (14 + txt_etiqueta.get_width() + 8)
        fuente_detalle = _fuente(11)
        while detalle and fuente_detalle.size(detalle)[0] > disponible:
            detalle = detalle[:-2]
            if len(detalle) <= 3:
                break
        if detalle and disponible > 30:
            txt_detalle = fuente_detalle.render(detalle, True, COLOR_TEXTO_APAGADO)
            pantalla.blit(txt_detalle, (x + 14 + txt_etiqueta.get_width() + 8, y + 1))


def _dibujar_leyenda(pantalla, rect, maximo):
    """
    "Como leer el mapa": el mapa usa cinco codigos visuales (color del
    cruce, numero, anillo, calle punteada, triangulo) y ninguno es
    evidente si nadie te lo cuenta. Esto los cuenta, en cuatro filas que
    caben dentro de la tarjeta.
    """
    _tarjeta(pantalla, rect, "como leer el mapa")
    x = rect.left + 12
    y = rect.top + 24
    fuente_texto = _fuente(11)

    barra = pygame.Rect(x, y + 2, 70, 10)
    _barra_gradiente(pantalla, barra, CONGESTION_BAJA, CONGESTION_ALTA)
    pantalla.blit(fuente_texto.render(f"autos en el cruce: 0 -> {maximo}", True, COLOR_TEXTO_APAGADO),
                  (x + 80, y))
    y += 19

    pygame.draw.circle(pantalla, (245, 170, 90), (x + 9, y + 7), 9)
    pygame.draw.circle(pantalla, COLOR_NODO_BORDE, (x + 9, y + 7), 9, 2)
    txt = _fuente(9, negrita=True).render("5", True, (30, 30, 34))
    pantalla.blit(txt, txt.get_rect(center=(x + 9, y + 8)))
    pantalla.blit(fuente_texto.render("numero = autos ahi; anillo = su parte del maximo",
                                       True, COLOR_TEXTO_APAGADO), (x + 24, y))
    y += 19

    _dibujar_linea_punteada(pantalla, COLOR_CALLE_CERRADA, (x, y + 7), (x + 20, y + 7), 4, 5, 4)
    pantalla.blit(fuente_texto.render("calle cerrada", True, COLOR_TEXTO_APAGADO), (x + 26, y))
    puntos = [(x + 128, y + 1), (x + 120, y + 13), (x + 136, y + 13)]
    pygame.draw.polygon(pantalla, COLOR_ACCIDENTE, puntos)
    pantalla.blit(fuente_texto.render("accidente", True, COLOR_TEXTO_APAGADO), (x + 142, y))
    y += 19

    for i, color in enumerate((ROJO_SEMAFORO, AMARILLO_SEMAFORO, VERDE_SEMAFORO)):
        pygame.draw.circle(pantalla, color, (x + 5 + i * 11, y + 7), 4)
    pantalla.blit(fuente_texto.render("semaforo por carril", True, COLOR_TEXTO_APAGADO), (x + 42, y))
    for i in range(3):
        inicio = x + 170 + i * 12
        pygame.draw.line(pantalla, _aclarar(VERDE_VIA, 0.3), (inicio, y + 7), (inicio + 7, y + 7), 4)
    pantalla.blit(fuente_texto.render("sentido de la calle", True, COLOR_TEXTO_APAGADO), (x + 212, y))


def dibujar_hud_superior(pantalla, fuente, fuente_chica, alto_hud, ancho_ventana,
                          nodos, conteo_por_nodo, maximo, nodo_hover, probabilidades_salida,
                          semaforos_nodo, estados_vias, calles, pausado, tiempo_sim_s):
    panel = pygame.Rect(0, 0, ancho_ventana, alto_hud)
    pygame.draw.rect(pantalla, COLOR_PANEL, panel)
    pygame.draw.line(pantalla, COLOR_ACENTO, (0, alto_hud), (ancho_ventana, alto_hud), 1)
    pygame.draw.line(pantalla, COLOR_PANEL_BORDE, (0, alto_hud + 1), (ancho_ventana, alto_hud + 1), 2)

    titulo = _fuente(17, negrita=True).render("Simulador de trafico urbano", True, COLOR_TEXTO)
    pantalla.blit(titulo, (16, 8))
    subtitulo = _fuente(12).render("Cadena de Markov  ·  15 cruces  ·  35 calles dirigidas",
                                    True, COLOR_TEXTO_APAGADO)
    pantalla.blit(subtitulo, (20 + titulo.get_width(), 12))

    # Reloj / pausa: chip a la derecha, en ambar cuando esta pausado, para
    # que el estado de la simulacion se vea desde el otro lado del aula.
    estado_txt = "PAUSADO" if pausado else f"t = {tiempo_sim_s:.1f} s"
    color_estado = (240, 190, 90) if pausado else COLOR_TEXTO
    txt_estado = _fuente(13, negrita=True).render(estado_txt, True, color_estado)
    chip = txt_estado.get_rect(topright=(ancho_ventana - 16, 9)).inflate(20, 10)
    pygame.draw.rect(pantalla, (52, 42, 26) if pausado else COLOR_TARJETA, chip, border_radius=7)
    pygame.draw.rect(pantalla, color_estado if pausado else COLOR_TARJETA_BORDE, chip, 1, border_radius=7)
    pantalla.blit(txt_estado, txt_estado.get_rect(center=chip.center))

    # Reparto vertical del HUD: titulo (8..30), tarjetas (32..124) y la
    # barra de controles abajo. ALTO_TARJETA se calcula del contenido mas
    # alto (la grilla de 3 filas de cruces) para que ninguna tarjeta se
    # solape con los controles.
    fila_y = 40
    col_w, fila_h = 66, 22
    alto_tarjeta = 3 * fila_h + 26

    # --- Columna 1: conteo de vehiculos por cruce ---
    x0 = 16
    columnas = 5
    tarjeta_nodos = pygame.Rect(x0 - 8, fila_y - 8, columnas * col_w + 10, alto_tarjeta)
    _tarjeta(pantalla, tarjeta_nodos)
    for idx, nodo in enumerate(nodos):
        col = idx % columnas
        fila = idx // columnas
        cx = x0 + col * col_w
        cy = fila_y + fila * fila_h
        # Mismo cuantizado que los discos del mapa, para que el chip y su
        # cruce se vean exactamente del mismo color.
        color = color_congestion_cuantizado(conteo_por_nodo[nodo], maximo)
        rect = pygame.Rect(cx, cy, col_w - 6, fila_h - 4)
        pygame.draw.rect(pantalla, color, rect, border_radius=4)
        if nodo == nodo_hover:
            pygame.draw.rect(pantalla, (255, 255, 255), rect, 2, border_radius=4)
        else:
            pygame.draw.rect(pantalla, _oscurecer(color, 0.55), rect, 1, border_radius=4)
        txt = _fuente(12, negrita=True).render(f"{nodo} {conteo_por_nodo[nodo]}", True, (26, 26, 30))
        pantalla.blit(txt, txt.get_rect(center=rect.center))

    # --- Columna 2: probabilidades de salida + estado de la red ---
    px = x0 + columnas * col_w + 26
    leyenda_ancho = 352
    leyenda_x = ancho_ventana - 16 - leyenda_ancho
    hay_leyenda = leyenda_x >= px + 330
    ancho_col2 = (leyenda_x - 14 - px) if hay_leyenda else (ancho_ventana - 16 - px)

    tarjeta_col2 = pygame.Rect(px - 10, fila_y - 8, ancho_col2 + 10, alto_tarjeta)
    _tarjeta(pantalla, tarjeta_col2)

    if nodo_hover is not None:
        probs = probabilidades_salida.get(nodo_hover, {})
        titulo_probs = f"Salidas de {nodo_hover}  (p_ij = probabilidad de tomar esa calle)"
        color_titulo = COLOR_TEXTO
    else:
        titulo_probs = "Probabilidades de salida: pasa el mouse sobre un cruce"
        probs = {}
        color_titulo = COLOR_TEXTO_APAGADO
    pantalla.blit(_fuente(12).render(titulo_probs, True, color_titulo), (px, fila_y - 2))

    if nodo_hover is not None:
        bx = px
        by = fila_y + 16
        for destino, p in probs.items():
            texto = f"{nodo_hover}->{destino}  {p:.2f}"
            txt = _fuente(11, negrita=True).render(texto, True, (255, 226, 160))
            chip_p = pygame.Rect(bx, by, txt.get_width() + 14, 18)
            if chip_p.right > px + ancho_col2:
                break
            pygame.draw.rect(pantalla, (58, 50, 30), chip_p, border_radius=5)
            # Barra de relleno proporcional a p: la probabilidad se ve,
            # ademas de leerse.
            relleno = chip_p.copy()
            relleno.width = max(2, int(chip_p.width * p))
            pygame.draw.rect(pantalla, (92, 76, 36), relleno, border_radius=5)
            pygame.draw.rect(pantalla, (140, 116, 56), chip_p, 1, border_radius=5)
            pantalla.blit(txt, txt.get_rect(center=chip_p.center))
            bx = chip_p.right + 6
        if not probs:
            pantalla.blit(_fuente(11).render("(sin salidas disponibles)", True, COLOR_TEXTO_APAGADO),
                          (px, by))

    cerradas = [f"{a}{b}" for (a, b) in calles if estados_vias[(a, b)].cerrada]
    accidentes = [f"{a}{b}" for (a, b) in calles if estados_vias[(a, b)].accidente_restante_ms > 0]
    semaforos = [f"{n}({f:.1f})" for n, f in semaforos_nodo.items()]

    estado_y = fila_y + 38
    _linea_estado(pantalla, px, estado_y, VERDE_SEMAFORO, ("semaforo", "semaforos"),
                  len(semaforos), ", ".join(semaforos), ancho_col2)
    _linea_estado(pantalla, px, estado_y + 16, COLOR_CALLE_CERRADA, ("calle cerrada", "calles cerradas"),
                  len(cerradas), ", ".join(cerradas), ancho_col2)
    _linea_estado(pantalla, px, estado_y + 32, COLOR_ACCIDENTE, ("accidente", "accidentes"),
                  len(accidentes), ", ".join(accidentes), ancho_col2)

    # --- Columna 3: leyenda (solo si la ventana da el ancho) ---
    if hay_leyenda:
        _dibujar_leyenda(pantalla, pygame.Rect(leyenda_x, fila_y - 8, leyenda_ancho, alto_tarjeta),
                         maximo)

    # --- Barra de controles ---
    controles = [
        ("Click izq", "cruce: semaforo / calle: cerrar"),
        ("SHIFT+click", "cerrar ida y vuelta"),
        ("Click der", "accidente"),
        ("Rueda", "zoom"),
        ("Central+arrastrar", "mover"),
        ("TAB", "panel de matriz"),
        ("1-4", "escenarios"),
        ("ESPACIO", "pausa"),
        ("R", "reiniciar"),
    ]
    fuente_ayuda = _fuente(11)
    cx, cy = 16, fila_y - 8 + alto_tarjeta + 10
    for tecla, descripcion in controles:
        txt = fuente_ayuda.render(descripcion, True, COLOR_TEXTO_APAGADO)
        ancho_bloque = _fuente(10, negrita=True).size(tecla)[0] + 12 + 6 + txt.get_width()
        if cx + ancho_bloque > ancho_ventana - 16:
            cx, cy = 16, cy + 21
        fin = _tecla(pantalla, cx, cy, tecla)
        pantalla.blit(txt, (fin + 6, cy + 2))
        cx = fin + 6 + txt.get_width() + 16


def dibujar_notificacion(pantalla, fuente_chica, ancho_ventana, alto_hud, texto, fraccion_restante):
    """
    Mensaje tipo "toast" que confirma una accion (semaforo, cierre,
    accidente, escenario aplicado). 'fraccion_restante' va de 1.0 (recien
    mostrado) a 0.0 (a punto de desaparecer); se usa para un fundido leve.
    """
    if not texto or fraccion_restante <= 0:
        return

    alpha = int(255 * min(1.0, fraccion_restante * 3))
    txt = _fuente(13).render(texto, True, COLOR_TEXTO)
    ancho_caja = txt.get_width() + 34
    alto_caja = 32
    caja = pygame.Rect(0, 0, ancho_caja, alto_caja)
    caja.centerx = ancho_ventana // 2
    caja.top = alto_hud + 12

    superficie = pygame.Surface((ancho_caja, alto_caja), pygame.SRCALPHA)
    pygame.draw.rect(superficie, (*COLOR_NOTIFICACION, min(235, alpha)), (0, 0, ancho_caja, alto_caja),
                      border_radius=9)
    pygame.draw.rect(superficie, (*COLOR_NOTIFICACION_BORDE, alpha), (0, 0, ancho_caja, alto_caja), 2,
                      border_radius=9)
    pygame.draw.circle(superficie, (*COLOR_NOTIFICACION_BORDE, alpha), (17, alto_caja // 2), 4)
    superficie.blit(txt, (28, (alto_caja - txt.get_height()) // 2))
    pantalla.blit(superficie, caja.topleft)


# ---------------------------------------------------------------
# Escena completa
# ---------------------------------------------------------------
def _fase_de_la_interseccion(nodo, calles, estados_vias, tiempo_actual):
    """
    Fase que muestra el semaforo del cruce, resumiendo las de sus vias.

    Con el ciclo repartido en fases sucesivas, cada salida tiene su
    propia luz (las dibuja _dibujar_luz_de_via). La caja del cruce
    resume: verde si el cruce le esta dando paso a ALGUNA salida,
    amarillo en la transicion, y rojo durante el todo-rojo del final del
    ciclo, cuando no circula nadie.
    """
    fases = [estados_vias[(nodo, destino)].fase_semaforo(tiempo_actual)
             for (origen, destino) in calles if origen == nodo]
    if "verde" in fases:
        return "verde"
    if "amarillo" in fases:
        return "amarillo"
    return "rojo"


def dibujar_escena(pantalla, fuente, fuente_chica, pixeles_nodos, vehiculos,
                    conteo_por_nodo, conteo_en_via, estados_vias, calles, calles_set,
                    semaforos_nodo, probabilidades_salida, nodo_hover, pausado, tiempo_sim_s,
                    alto_hud, ancho_ventana, nodos, tiempo_actual, fondo=None,
                    camara=None, centro=None):
    if fondo is not None:
        pantalla.blit(fondo, (0, 0))
    else:
        pantalla.fill(COLOR_FONDO)

    # Las posiciones "mundo" (pixeles_nodos) no cambian; si hay camara
    # activa, se calculan las posiciones "pantalla" (con zoom/pan) SOLO
    # para dibujar la red vial. El HUD se dibuja aparte, siempre fijo.
    if camara is not None and centro is not None:
        pixeles_pantalla = {n: mundo_a_pantalla(p, camara, centro) for n, p in pixeles_nodos.items()}
    else:
        pixeles_pantalla = pixeles_nodos

    maximo_nodo = max(max(conteo_por_nodo.values()), 1)
    maximo_via = max(max(conteo_en_via.values(), default=0), 1)

    for (a, b) in calles:
        dibujar_asfalto(pantalla, a, b, pixeles_pantalla, calles_set)

    for (a, b) in calles:
        dibujar_calle(pantalla, fuente_chica, a, b, pixeles_pantalla, estados_vias[(a, b)],
                      conteo_en_via.get((a, b), 0), maximo_via, calles_set, tiempo_actual)

    for v in vehiculos:
        x, y = v.posicion_pixeles(pixeles_nodos, tiempo_actual)
        if camara is not None and centro is not None:
            x, y = mundo_a_pantalla((x, y), camara, centro)
        dibujar_vehiculo(pantalla, x, y, v.angulo, v.color or COLOR_VEHICULO)

    for nodo in nodos:
        tiene_semaforo = nodo in semaforos_nodo
        fase = _fase_de_la_interseccion(nodo, calles, estados_vias, tiempo_actual)
        dibujar_interseccion(pantalla, fuente, fuente_chica, nodo, pixeles_pantalla[nodo],
                              conteo_por_nodo[nodo], maximo_nodo, tiene_semaforo, fase,
                              resaltado=(nodo == nodo_hover), tiempo_actual=tiempo_actual)

    for (a, b) in calles:
        dibujar_chapa_via(pantalla, fuente_chica, a, b, pixeles_pantalla,
                          estados_vias[(a, b)], calles_set)

    dibujar_hud_superior(pantalla, fuente, fuente_chica, alto_hud, ancho_ventana,
                          nodos, conteo_por_nodo, maximo_nodo, nodo_hover, probabilidades_salida,
                          semaforos_nodo, estados_vias, calles, pausado, tiempo_sim_s)
