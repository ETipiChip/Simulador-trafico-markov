"""
RED VIAL: definicion del grafo dirigido de la ciudad (15 intersecciones)
==========================================================================
Es el MISMO grafo (nodos A..O, 35 calles dirigidas) que ya se resolvio a
mano en el marco teorico (main.md, seccion "Ejemplo de aplicacion
numerica"), para que esta version en vivo se pueda comparar directamente
contra esos calculos: por ejemplo, si se cierra D->M, se pone semaforo en
B->N y J->C, y se fuerza un accidente en N->F, deberiamos ver el mismo
efecto cualitativo que describe el paper (el nodo H concentrando la mayor
proporcion de trafico).
"""
import math

NODOS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N", "O"]

# Cada tupla es una calle DIRIGIDA (origen -> destino). A diferencia del
# grafo de 6 nodos anterior, aca el sentido importa: que exista A->B no
# implica que exista B->A.
CALLES = [
    ("A", "B"), ("A", "N"),
    ("B", "C"), ("B", "E"), ("B", "N"),
    ("C", "D"), ("C", "J"), ("C", "K"),
    ("D", "H"), ("D", "M"),
    ("E", "B"), ("E", "G"),
    ("F", "I"), ("F", "N"),
    ("G", "E"), ("G", "J"),
    ("H", "C"), ("H", "D"), ("H", "M"),
    ("I", "F"), ("I", "O"),
    ("J", "C"), ("J", "O"),
    ("K", "C"), ("K", "L"),
    ("L", "H"), ("L", "K"),
    ("M", "D"), ("M", "H"), ("M", "N"),
    ("N", "A"), ("N", "B"), ("N", "F"),
    ("O", "I"), ("O", "J"),
]

# Posiciones abstractas (sin unidades), solo para darle una forma de
# "mapa" a la red. Se convierten a pixeles con convertir_a_pixeles().
POSICIONES_ABSTRACTAS = {
    "A": (0.4, 4.7), "B": (2.1, 4.9), "C": (4.2, 4.6), "D": (6.3, 4.8),
    "E": (2.3, 3.3), "F": (0.3, 2.2), "G": (2.2, 2.0), "H": (6.2, 2.1),
    "I": (0.5, 0.5), "J": (4.1, 2.9), "K": (4.5, 1.1), "L": (5.8, 0.7),
    "M": (5.4, 3.4), "N": (1.1, 3.5), "O": (1.8, 0.8),
}


def construir_vecinos(calles, nodos):
    """
    Grafo DIRIGIDO: para cada nodo, solo las salidas reales (no se agrega
    el sentido inverso como se hacia con el grafo no dirigido de 6 nodos).
    """
    vecinos = {n: [] for n in nodos}
    for (origen, destino) in calles:
        vecinos[origen].append(destino)
    return vecinos


def convertir_a_pixeles(posiciones_abstractas, ancho, alto,
                         margen_x=90, margen_top=170, margen_bottom=40):
    """
    Estira las posiciones abstractas para que ocupen el area de dibujo,
    dejando espacio arriba para el HUD y abajo para la franja de ayuda.
    """
    area_ancho = ancho - 2 * margen_x
    area_alto = alto - margen_top - margen_bottom

    xs = [p[0] for p in posiciones_abstractas.values()]
    ys = [p[1] for p in posiciones_abstractas.values()]
    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)

    pixeles = {}
    for nodo, (x, y) in posiciones_abstractas.items():
        x_norm = (x - x_min) / (x_max - x_min) if x_max > x_min else 0.5
        y_norm = (y - y_min) / (y_max - y_min) if y_max > y_min else 0.5
        px = margen_x + x_norm * area_ancho
        py = margen_top + (1 - y_norm) * area_alto
        pixeles[nodo] = (px, py)
    return pixeles


def hay_reversa(origen, destino, calles_set):
    """ True si tambien existe la calle en sentido contrario (via de doble sentido). """
    return (destino, origen) in calles_set


def _offset_perpendicular(xa, ya, xb, yb, distancia):
    dx, dy = xb - xa, yb - ya
    largo = math.hypot(dx, dy) or 1.0
    px, py = -dy / largo, dx / largo
    return px * distancia, py * distancia


def extremos_via(origen, destino, pixeles_nodos, calles_set, distancia_offset=5):
    """
    Punto inicial y final (en pixeles) con los que se DIBUJA y se hace
    click sobre una calle. Cuando existe la calle en sentido contrario
    (via de doble sentido: ida y vuelta), cada direccion se desplaza un
    poco en paralelo para que las dos lineas no queden exactamente
    encimadas y se puedan seleccionar por separado con el mouse. Tanto
    render.py como eventos.py usan esta misma funcion para que lo que se
    ve en pantalla coincida exactamente con lo que responde al click.
    """
    xa, ya = pixeles_nodos[origen]
    xb, yb = pixeles_nodos[destino]
    if hay_reversa(origen, destino, calles_set):
        ox, oy = _offset_perpendicular(xa, ya, xb, yb, distancia_offset)
        xa, ya, xb, yb = xa + ox, ya + oy, xb + ox, yb + oy
    return (xa, ya), (xb, yb)
