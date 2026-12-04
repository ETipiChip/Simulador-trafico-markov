"""
CAMARA: zoom (rueda del mouse) y paneo (arrastrar con el boton central) de
la red vial. No toca la logica de la simulacion: solo transforma
coordenadas "mundo" (las posiciones fijas de red_vial.convertir_a_pixeles,
que nunca cambian) a coordenadas "pantalla" (donde se dibuja) y viceversa
(para resolver clicks). El HUD superior no pasa por esta transformacion,
asi que siempre queda fijo en pantalla.

Los tamanos (radios de nodo, grosor de calles, fuentes) se mantienen
constantes en pantalla a proposito: el zoom solo cambia el ESPACIADO entre
intersecciones, no el tamano de cada elemento, para que las etiquetas
nunca se vean microscopicas ni gigantes.
"""

ZOOM_MIN = 0.6
ZOOM_MAX = 2.6
SENSIBILIDAD_RUEDA = 0.12


def nueva_camara():
    return {"zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0}


def resetear(camara):
    camara["zoom"] = 1.0
    camara["pan_x"] = 0.0
    camara["pan_y"] = 0.0


def mundo_a_pantalla(punto, camara, centro):
    x, y = punto
    cx, cy = centro
    zoom = camara["zoom"]
    return (
        (x - cx) * zoom + cx + camara["pan_x"],
        (y - cy) * zoom + cy + camara["pan_y"],
    )


def pantalla_a_mundo(punto, camara, centro):
    x, y = punto
    cx, cy = centro
    zoom = camara["zoom"]
    return (
        (x - camara["pan_x"] - cx) / zoom + cx,
        (y - camara["pan_y"] - cy) / zoom + cy,
    )


def aplicar_zoom(camara, centro, punto_pantalla, pasos_rueda):
    """
    Hace zoom in/out manteniendo fijo el punto del mundo que esta bajo el
    cursor (en vez de zoomear siempre hacia el centro del mapa), que es
    lo que se espera de un zoom con rueda de mouse.
    """
    mundo_antes = pantalla_a_mundo(punto_pantalla, camara, centro)

    factor = (1.0 + SENSIBILIDAD_RUEDA) ** pasos_rueda
    camara["zoom"] = max(ZOOM_MIN, min(ZOOM_MAX, camara["zoom"] * factor))

    px_despues, py_despues = mundo_a_pantalla(mundo_antes, camara, centro)
    mx, my = punto_pantalla
    camara["pan_x"] += mx - px_despues
    camara["pan_y"] += my - py_despues


def mover_pan(camara, dx, dy):
    camara["pan_x"] += dx
    camara["pan_y"] += dy


def centro_de(pixeles_nodos):
    """ Centroide de todas las posiciones "mundo": punto de referencia del zoom. """
    xs = [p[0] for p in pixeles_nodos.values()]
    ys = [p[1] for p in pixeles_nodos.values()]
    return sum(xs) / len(xs), sum(ys) / len(ys)
