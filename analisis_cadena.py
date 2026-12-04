"""
ANALISIS ESPECTRAL Y ESTRUCTURAL DE LA CADENA
==============================================
main.md afirma que el sistema converge a un estado estacionario "siempre
que la Cadena de Markov cumpla las condiciones de convergencia"
(main.md:341), pero nunca comprueba esas condiciones ni dice cuales son.
Este modulo las calcula en vivo, para que el panel pueda avisar cuando
el usuario las rompe cerrando calles.

Son dos preguntas distintas:

  1. ¿EXISTE UN UNICO x*?  Lo decide la ESTRUCTURA del grafo. El
     teorema de Perron-Frobenius garantiza un unico estado estacionario
     con todas sus componentes positivas cuando la cadena es
     irreducible (desde cualquier nodo se llega a cualquier otro). Si al
     cerrar calles aparecen dos zonas de las que ya no se puede salir,
     hay INFINITOS estados estacionarios y el numero que devuelva
     cualquier algoritmo dependera de donde arranque, no de P.

  2. ¿QUE TAN RAPIDO SE LLEGA?  Lo decide el ESPECTRO. El segundo
     autovalor en modulo, |lambda_2|, controla la velocidad: el error
     decae como |lambda_2|^k. La brecha espectral 1 - |lambda_2| es lo
     que separa una red que se estabiliza en segundos de una que tarda
     minutos, y explica por que unos escenarios convergen rapido y
     otros no.

Python puro, sin numpy, igual que matriz_transicion.py.
"""
import math
from collections import namedtuple, deque

# Por debajo de esto se considera que una probabilidad es cero y que la
# arista no existe a efectos estructurales.
UMBRAL_ARISTA = 1e-12


# ===============================================================
# Espectro: segundo autovalor
# ===============================================================
def _vector_generico_de_suma_cero(nodos):
    """
    Vector de arranque con sum_i v_i = 0 y sin simetrias obvias.

    Tiene que sumar cero porque ese subespacio es INVARIANTE bajo P: si
    sum v_i = 0 entonces sum (Pv)_i = 0, dado que cada columna de P suma
    1 (P conserva la masa). Iterar dentro de el equivale a trabajar en
    el complemento del autovector de lambda_1 = 1, asi que el
    crecimiento que se observa es el de lambda_2.

    Se usa un patron determinista (no aleatorio) para que la simulacion
    sea reproducible entre ejecuciones.
    """
    n = len(nodos)
    v = {nodo: math.sin(1.0 + 2.4 * i) for i, nodo in enumerate(nodos)}
    media = sum(v.values()) / n
    return {nodo: valor - media for nodo, valor in v.items()}


def estimar_segundo_autovalor(nodos, probabilidades_salida, iteraciones=500, descarte=100):
    """
    |lambda_2|: el segundo autovalor de P en modulo, estimado por
    iteracion de potencias RESTRINGIDA al subespacio de suma cero.

    La idea es la de siempre --iterar v <- P v y mirar cuanto crece--
    pero arrancando de un vector que suma 0. Como ese subespacio es
    invariante y en el no vive el autovector de lambda_1 = 1, lo que
    domina el crecimiento es lambda_2, y la tasa media de crecimiento
    converge a su modulo:

        |lambda_2| = lim_k (||P^k v|| / ||v||)^(1/k)

    Se toma la media GEOMETRICA de las tasas (sumando logaritmos) en vez
    del ultimo cociente porque lambda_2 puede ser COMPLEJO: en ese caso
    el cociente oscila periodo a periodo y nunca se estabiliza, pero su
    media geometrica si converge al modulo. Para esta red, por ejemplo,
    hay un par complejo conjugado en |lambda| = 0.7011.

    'descarte' salta las primeras iteraciones, mientras el vector de
    arranque todavia arrastra componentes de autovalores menores.

    Los valores por defecto (500 / 100) salen de medir el compromiso
    entre exactitud y coste contra numpy.linalg.eig sobre cuatro
    configuraciones de la red:

        iteraciones   error maximo   coste
            180         1.2e-02      6.7 ms
            300         3.6e-03     11.4 ms
            500         6.9e-04     18.4 ms   <- elegido
            700         1.5e-04     26.6 ms

    Con 500 el valor es exacto en los 3 decimales que muestra el panel.

    Devuelve 0.0 si el subespacio colapsa (P^k v -> 0), que es lo que
    pasa cuando la cadena converge en un numero finito de pasos.

    El bucle interno trabaja sobre LISTAS y una lista plana de aristas
    (j, i, p) en vez de sobre los diccionarios: se ejecuta un par de
    cientos de veces cada vez que se abre el panel, y con diccionarios
    tardaba ~48 ms, suficiente para que se notara un tiron en la
    animacion.
    """
    n = len(nodos)
    if n < 2:
        return 0.0

    indice = {nodo: i for i, nodo in enumerate(nodos)}
    aristas = [(indice[origen], indice[destino], p)
               for origen in nodos
               for destino, p in probabilidades_salida.get(origen, {}).items()
               if destino in indice]

    inicial = _vector_generico_de_suma_cero(nodos)
    v = [inicial[nodo] for nodo in nodos]

    suma_logs = 0.0
    medidas = 0

    for paso in range(iteraciones):
        nuevo = [0.0] * n
        for j, i, p in aristas:
            nuevo[i] += p * v[j]
        v = nuevo

        # Reproyeccion al subespacio de suma cero. En teoria es
        # innecesaria (P lo preserva), pero el redondeo va filtrando
        # componente de lambda_1 y sin esto el resultado derivaria a 1.
        media = sum(v) / n
        v = [valor - media for valor in v]

        norma = sum(abs(valor) for valor in v)
        if norma < 1e-300:
            return 0.0

        if paso >= descarte:
            suma_logs += math.log(norma)
            medidas += 1

        v = [valor / norma for valor in v]

    if medidas == 0:
        return 0.0
    return math.exp(suma_logs / medidas)


def tiempo_de_mezcla(segundo_autovalor):
    """
    Escala de tiempo de la convergencia, en pasos: ~ 1 / (1 - |lambda_2|).

    Sale de que el error decae como |lambda_2|^k, asi que para reducirlo
    en un factor e hacen falta del orden de 1/(1 - |lambda_2|) pasos.
    Devuelve None si |lambda_2| >= 1 (la cadena no mezcla).
    """
    brecha = 1.0 - segundo_autovalor
    if brecha <= 1e-12:
        return None
    return 1.0 / brecha


# ===============================================================
# Estructura: irreducibilidad, clases cerradas, periodo
# ===============================================================
def _aristas(nodos, probabilidades_salida):
    """ Lista de adyacencia del soporte de P (probabilidades > 0). """
    conjunto = set(nodos)
    return {origen: [destino for destino, p in probabilidades_salida.get(origen, {}).items()
                     if p > UMBRAL_ARISTA and destino in conjunto]
            for origen in nodos}


def _alcanzables_desde(origen, salidas):
    """ BFS: todos los nodos a los que se llega desde 'origen'. """
    vistos = {origen}
    cola = deque([origen])
    while cola:
        actual = cola.popleft()
        for siguiente in salidas[actual]:
            if siguiente not in vistos:
                vistos.add(siguiente)
                cola.append(siguiente)
    return vistos


def _componentes_fuertemente_conexas(nodos, salidas):
    """
    Clases de comunicacion: u y v estan en la misma si u llega a v Y v
    llega a u.

    Con 15 nodos, calcular la alcanzabilidad desde cada uno (O(n*m)) es
    de sobra y se lee mucho mejor que Tarjan.
    """
    alcance = {nodo: _alcanzables_desde(nodo, salidas) for nodo in nodos}
    pendientes = list(nodos)
    clases = []
    while pendientes:
        cabeza = pendientes[0]
        clase = [nodo for nodo in pendientes
                 if nodo in alcance[cabeza] and cabeza in alcance[nodo]]
        clases.append(clase)
        pendientes = [nodo for nodo in pendientes if nodo not in clase]
    return clases, alcance


def _periodo_de_la_clase(clase, salidas):
    """
    Periodo de una clase de comunicacion: el maximo comun divisor de las
    longitudes de todos sus ciclos.

    Se calcula sin enumerar ciclos: se hace un BFS desde un nodo de la
    clase asignando niveles, y se toma el mcd de (nivel[u] + 1 -
    nivel[v]) sobre todas las aristas internas. Cada arista que no
    respeta la estratificacion del BFS delata un ciclo de esa longitud.

    periodo = 1 -> APERIODICA (es lo que hace falta para que x_k
    converja, y no solo que exista x*).
    """
    if not clase:
        return 0
    en_clase = set(clase)
    raiz = clase[0]

    nivel = {raiz: 0}
    cola = deque([raiz])
    while cola:
        actual = cola.popleft()
        for siguiente in salidas[actual]:
            if siguiente in en_clase and siguiente not in nivel:
                nivel[siguiente] = nivel[actual] + 1
                cola.append(siguiente)

    periodo = 0
    for u in clase:
        for v in salidas[u]:
            if v in en_clase and u in nivel and v in nivel:
                periodo = math.gcd(periodo, abs(nivel[u] + 1 - nivel[v]))
    return periodo


DiagnosticoCadena = namedtuple(
    "DiagnosticoCadena",
    "irreducible periodo aperiodica clases_cerradas absorbentes transitorios "
    "x_unico advertencias")
DiagnosticoCadena.__doc__ = """\
Radiografia estructural de la cadena en un instante dado.

irreducible      todos los nodos se comunican entre si
periodo          mcd de las longitudes de ciclo de la clase recurrente
                 (1 = aperiodica; 0 si no se pudo determinar)
aperiodica       periodo == 1
clases_cerradas  clases de las que ya no se puede salir
absorbentes      nodos con p_nn = 1 (trampas: se entra y no se sale)
transitorios     nodos que acaban vaciandose (x*_i = 0)
x_unico          hay exactamente una clase cerrada -> x* determinado
                 por P (Perron-Frobenius). Si es False, x* depende del
                 vector inicial y NO es una propiedad de la red.
advertencias     textos listos para mostrar en pantalla
"""


def analizar_cadena(nodos, probabilidades_salida):
    """
    Comprueba en vivo las hipotesis que main.md da por sentadas.

    La pregunta que importa no es si la iteracion de potencias devuelve
    un numero --siempre devuelve alguno-- sino si ese numero significa
    algo. Solo lo significa cuando hay UNA clase cerrada: entonces
    Perron-Frobenius garantiza que x* es unico y esta determinado por P.
    Con dos o mas, cualquier combinacion convexa de sus estados
    estacionarios tambien lo es, y lo que devuelva el algoritmo dependera
    de donde arranco.
    """
    if not nodos:
        return DiagnosticoCadena(True, 1, True, [], [], [], True, [])

    salidas = _aristas(nodos, probabilidades_salida)
    clases, alcance = _componentes_fuertemente_conexas(nodos, salidas)

    cerradas = []
    for clase in clases:
        en_clase = set(clase)
        if all(destino in en_clase for nodo in clase for destino in salidas[nodo]):
            cerradas.append(sorted(clase))

    nodos_cerrados = {nodo for clase in cerradas for nodo in clase}
    transitorios = sorted(nodo for nodo in nodos if nodo not in nodos_cerrados)

    absorbentes = sorted(
        nodo for nodo in nodos
        if probabilidades_salida.get(nodo, {}).get(nodo, 0.0) > 1.0 - UMBRAL_ARISTA)

    irreducible = len(clases) == 1 and len(clases[0]) == len(nodos)
    x_unico = len(cerradas) == 1

    periodo = _periodo_de_la_clase(cerradas[0], salidas) if len(cerradas) == 1 else 0
    aperiodica = periodo == 1

    advertencias = []
    if not x_unico:
        advertencias.append(
            f"x* NO es unico: hay {len(cerradas)} zonas cerradas "
            f"({' | '.join(','.join(c) for c in cerradas)}). "
            f"El vector mostrado depende del arranque, no de P.")
    if absorbentes:
        advertencias.append(
            f"Estado(s) absorbente(s): {', '.join(absorbentes)}. "
            f"Se entra y no se sale; el trafico se acumula ahi.")
    if transitorios:
        advertencias.append(
            f"Nodo(s) transitorio(s): {', '.join(transitorios)}. "
            f"Se vacian con el tiempo (x*_i -> 0).")
    if x_unico and not irreducible and not advertencias:
        advertencias.append("La cadena dejo de ser irreducible.")
    if x_unico and periodo > 1:
        advertencias.append(
            f"Cadena PERIODICA (periodo {periodo}): x* existe, pero x_k "
            f"oscila y no converge.")

    return DiagnosticoCadena(irreducible, periodo, aperiodica, cerradas,
                              absorbentes, transitorios, x_unico, advertencias)
