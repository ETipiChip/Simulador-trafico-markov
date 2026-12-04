"""
MATRIZ DE TRANSICION: modelo de 4 factores de la seccion 1.3 del marco
teorico (main.md).

CONVENCION DE INDICES  (leer esto antes de tocar nada)
=======================================================
Hay DOS representaciones de lo mismo, y confundirlas es transponer la
matriz sin darse cuenta. Esta es la definicion canonica del proyecto;
cualquier otro archivo que hable de indices debe remitirse aqui.

1) EL DICCIONARIO -- probabilidades_salida[origen][destino]

   Lo que devuelve construir_probabilidades_salida(). Es una lista de
   adyacencia con probabilidades: para cada nodo, a donde puede ir y con
   que probabilidad. Cada entrada del PRIMER nivel suma 1.

   Es la forma comoda para los agentes, que razonan "estoy en j, ¿a
   donde voy?", y para el HUD.

2) LA MATRIZ -- M[i][j], la de main.md

   Lo que devuelve como_matriz(). Sigue main.md:249-263:

       M[i][j] = p_ij = probabilidad de ir DESDE j HACIA i
       fila = destino, columna = origen, cada COLUMNA suma 1

   con lo que la evolucion se escribe tal cual en el informe:
   x_(k+1) = M x_k. Es la forma comoda para el algebra lineal.

   M es la TRANSPUESTA del diccionario:
       M[i][j] == probabilidades_salida[j][i]

como_matriz() es el UNICO lugar del proyecto donde ocurre esa
transposicion. Por eso el diccionario no se llama "matriz_P": no es una
matriz, y llamarlo asi era lo que hacia que los docstrings hablaran de
P[destino][origen] mientras el codigo indexaba al reves.

Para cada calle (i<-j, un vehiculo que va del nodo j al nodo i) el peso
compuesto es

    w_ij = w_cong * s_ij * c_ij * a_ij

donde:
  w_cong = 1 / (n_destino + 1)   ->  congestion (menos concurrida = mas atractiva)
  s_ij   in [0,1]                ->  fraccion del ciclo de semaforo en verde
  c_ij   in {0,1}                ->  calle abierta (1) o cerrada (0)
  a_ij   in (0,1]                ->  capacidad tras un accidente (1 = normal)

y la probabilidad final se obtiene normalizando entre todas las salidas
del nodo j:  p_ij = w_ij / sum_k(w_kj).

El estado estacionario x* = P x* se calcula por DOS caminos
independientes, que deben coincidir:
  calcular_estado_estacionario()  -> iteracion de potencias
  resolver_estado_estacionario()  -> nucleo de (P - I) por Gauss

Todo el modulo es Python puro, sin numpy.
"""
from collections import namedtuple

DURACION_CICLO_SEMAFORO_MS = 12000

# Segmento EXTRA que se agrega al final del ciclo, en el que TODAS las
# vias del nodo estan en rojo a la vez, sin excepcion: la duracion del
# "semaforo en rojo" que se ve en pantalla es exactamente esta
# constante, sin depender de FRACCION_VERDE_TOTAL ni del reparto entre
# vias (ver fase_semaforo_valor). Es la forma limpia de poder pedir
# "quiero 5 segundos de rojo" sin tener que inflar el ciclo entero (y
# con el, todos los verdes) para conseguirlo.
DURACION_TODO_ROJO_MS = 5000

# Debe ser >= (1-FRACCION_VERDE_TOTAL)*DURACION_CICLO_SEMAFORO_MS (lo
# que sobra tras repartir el 90% de verde: 1200 ms con el ciclo
# actual). Asi el amarillo de la ULTIMA via de repartir_ciclo se come
# ese sobrante entero y no deja un rojo "extra" antes de
# DURACION_TODO_ROJO_MS: el rojo que se ve es SOLO el segmento de
# arriba, con su duracion exacta.
DURACION_AMARILLO_MS = 1200
FACTOR_ACCIDENTE_DEFECTO = 0.25
DURACION_ACCIDENTE_MS = 10000

# Fraccion del ciclo que un semaforo puede repartir como verde. El resto
# (10%) se pierde en amarillo y todo-rojo entre fases, como en un
# semaforo real. Ojo: al ser un factor COMUN a todas las salidas del
# nodo, este 0.9 no altera P (ver repartir_ciclo); solo afecta a la
# animacion.
FRACCION_VERDE_TOTAL = 0.9

# Verde que recibe la via principal al encender un semaforo. Se eligio
# 0.5 porque deja a la principal por encima del reparto uniforme
# (0.9/2 = 0.45 con dos salidas, 0.9/3 = 0.30 con tres), es decir, con
# efecto visible sobre P desde el primer clic.
FRACCION_VERDE_PRINCIPAL_DEFECTO = 0.5


def repartir_ciclo(n_salidas, fraccion_principal):
    """
    Reparte el ciclo del semaforo entre las 'n_salidas' vias que salen de
    una interseccion, en FASES SUCESIVAS: primero le toca el verde a una
    via, despues a la siguiente, etc.

    Devuelve una lista [(s, inicio), ...] con, para cada salida:
      s      = fraccion del ciclo en verde (el factor s_ij del modelo)
      inicio = instante del ciclo (en fraccion de 0 a 1) donde empieza su
               ventana de verde

    La via PRINCIPAL (la primera) recibe 'fraccion_principal'; el resto
    del verde disponible se reparte en partes iguales entre las demas.

    POR QUE UN REPARTO ASIMETRICO
    -----------------------------
    Si todas las salidas reciben la MISMA s, esa s es un factor comun y
    desaparece al normalizar:

        p_ij = (s w_ij) / sum_k (s w_kj) = w_ij / sum_k w_kj

    Ese es exactamente el motivo por el que la version anterior --que
    asignaba el mismo s a todas las salidas del nodo-- no cambiaba P en
    absoluto (hallazgo D3). Solo un reparto DESIGUAL redistribuye el
    trafico. El punto neutro es fraccion_principal = FRACCION_VERDE_TOTAL
    / n_salidas: ahi el reparto vuelve a ser uniforme y el semaforo deja
    de tener efecto sobre P, cosa que se puede comprobar en vivo movien-
    do las flechas ARRIBA/ABAJO hasta cruzarlo.
    """
    if n_salidas <= 0:
        return []
    if n_salidas == 1:
        # Con una sola salida no hay nada que repartir: p = 1 pase lo que
        # pase, porque la normalizacion divide el peso por si mismo.
        return [(FRACCION_VERDE_TOTAL, 0.0)]

    principal = max(0.0, min(FRACCION_VERDE_TOTAL, fraccion_principal))
    resto = (FRACCION_VERDE_TOTAL - principal) / (n_salidas - 1)

    reparto = []
    inicio = 0.0
    for indice in range(n_salidas):
        s = principal if indice == 0 else resto
        reparto.append((s, inicio))
        inicio += s
    return reparto


def fase_semaforo_valor(factor_verde, tiempo_actual_ms, inicio_verde=0.0):
    """
    Fase animada ('verde'/'amarillo'/'rojo') de UNA via en el instante
    dado.

    factor_verde  fraccion del ciclo en verde (None = sin semaforo =
                  siempre verde)
    inicio_verde  posicion (0 a 1) del ciclo donde arranca su ventana de
                  verde; es lo que escalona las fases para que no todas
                  las salidas del cruce esten en verde a la vez.

    El periodo completo (DURACION_CICLO_SEMAFORO_MS + DURACION_TODO_ROJO_MS)
    tiene dos partes: primero el reparto de fases entre vias (verde y
    amarillo, cada via a su turno), y despues DURACION_TODO_ROJO_MS
    donde esta funcion devuelve "rojo" sin mirar factor_verde ni
    inicio_verde -- es el mismo instante para TODAS las vias del nodo.
    """
    if factor_verde is None:
        return "verde"

    periodo = DURACION_CICLO_SEMAFORO_MS + DURACION_TODO_ROJO_MS
    momento_en_periodo = tiempo_actual_ms % periodo
    if momento_en_periodo >= DURACION_CICLO_SEMAFORO_MS:
        return "rojo"

    ciclo = DURACION_CICLO_SEMAFORO_MS
    momento = momento_en_periodo
    arranque = (inicio_verde % 1.0) * ciclo
    # Cuanto lleva transcurrido desde que empezo SU ventana de verde.
    transcurrido = (momento - arranque) % ciclo

    duracion_verde = ciclo * factor_verde
    if transcurrido < duracion_verde:
        return "verde"
    if transcurrido < duracion_verde + DURACION_AMARILLO_MS:
        return "amarillo"
    return "rojo"


class EstadoVia:
    """ Estado mutable de UNA calle (los 3 factores que no son congestion). """

    def __init__(self):
        self.semaforo = None          # None (s=1) o fraccion de verde s in [0,1]
        self.semaforo_inicio = 0.0    # posicion (0..1) del ciclo donde arranca su verde
        self.cerrada = False          # c=0 si True
        self.accidente_factor = 1.0   # a mientras dura el accidente
        self.accidente_restante_ms = 0

    def factor_semaforo(self):
        return 1.0 if self.semaforo is None else self.semaforo

    def factor_cierre(self):
        return 0.0 if self.cerrada else 1.0

    def factor_accidente(self):
        return self.accidente_factor if self.accidente_restante_ms > 0 else 1.0

    def fase_semaforo(self, tiempo_actual_ms):
        return fase_semaforo_valor(self.semaforo, tiempo_actual_ms, self.semaforo_inicio)

    def actualizar_accidente(self, dt_ms):
        if self.accidente_restante_ms > 0:
            self.accidente_restante_ms -= dt_ms
            if self.accidente_restante_ms <= 0:
                self.accidente_restante_ms = 0
                self.accidente_factor = 1.0

    def forzar_accidente(self, factor=FACTOR_ACCIDENTE_DEFECTO, duracion_ms=DURACION_ACCIDENTE_MS):
        self.accidente_factor = factor
        self.accidente_restante_ms = duracion_ms


def construir_estados_vias(calles):
    return {calle: EstadoVia() for calle in calles}


def calcular_pesos_salida(nodo, vecinos, conteo_por_nodo, estados_vias, incluir_semaforo=True):
    """
    Pesos w_ij de todas las calles que salen de 'nodo' (paso 1-3 del
    procedimiento de la seccion 1.3). n_destino sigue la misma convencion
    que el ejemplo numerico de main.md: la congestion se mide en el nodo
    de DESTINO, no en el de origen.

    incluir_semaforo=False  (hallazgo D2)
    ----------------------------------------
    construir_probabilidades_salida() SIEMPRE llama con el valor por
    defecto (True): la P del panel y del algebra lineal debe llevar los
    4 factores, tal como esta en main.md.

    vehiculo.py llama con False. La razon: el semaforo ya actua sobre el
    agente por OTRO camino, el bloqueo en tiempo real de
    Vehiculo.actualizar (si la via elegida esta en rojo en ESE instante,
    el vehiculo no sale y vuelve a intentar poco despues, con un sorteo
    nuevo). Si el sorteo tambien incluyera s en el peso, el semaforo
    penalizaria la via DOS veces: una al elegir destino, otra al
    intentar cruzar.

    Con reintentos frecuentes y sin memoria (cada intento vuelve a
    sortear entre TODAS las salidas, no insiste en la ya elegida), el
    intento se reparte en el tiempo de forma aproximadamente uniforme
    respecto del ciclo del semaforo. En ese regimen, "proponer j con
    peso w_j y aceptar solo si esta en verde (probabilidad s_j)" converge
    en promedio a la MISMA distribucion de destinos finales que
    "proponer j con peso w_j*s_j y aceptar siempre":

        w_j * s_j / sum_k(w_k * s_k)     -- semaforo en el peso
        w_j * P(verde_j) / sum_k(...)    -- semaforo en la compuerta, P(verde_j) ~= s_j

    Son dos formas de implementar el mismo efecto, no dos efectos que se
    suman. Por eso el agente usa solo el segundo camino (mas realista de
    ver en pantalla: nadie cruza en rojo) y dejar el primero tambien
    activo era el bug: la frecuencia real con la que los vehiculos usaban
    una via con semaforo quedaba muy por debajo de lo que P predecia
    (ver tests/test_semaforos.py, caso agregado en Fase 2D).
    """
    pesos = {}
    for destino in vecinos[nodo]:
        estado = estados_vias[(nodo, destino)]
        w_cong = 1.0 / (conteo_por_nodo[destino] + 1.0)
        factor_s = estado.factor_semaforo() if incluir_semaforo else 1.0
        w = w_cong * factor_s * estado.factor_cierre() * estado.factor_accidente()
        pesos[destino] = w
    return pesos


def normalizar(pesos):
    """
    p_ij = w_ij / sum_k(w_kj) (paso 4). Si todas las salidas pesan 0 (por
    ejemplo, todas las calles del nodo estan cerradas a la vez), no hay
    ninguna probabilidad valida de salir: se devuelve todo en 0 en vez de
    repartir parejo, para no sugerir un movimiento que en realidad no
    puede ocurrir.
    """
    total = sum(pesos.values())
    if total <= 0:
        return {destino: 0.0 for destino in pesos}
    return {destino: w / total for destino, w in pesos.items()}


def construir_probabilidades_salida(nodos, vecinos, conteo_por_nodo, estados_vias):
    """
    Matriz P completa como dict {origen: {destino: probabilidad}},
    recalculada en cada tick. Los vehiculos-agente la usan (via
    calcular_pesos_salida + normalizar) para elegir destino con un
    sorteo: cada decision individual es la version estocastica de
    x_(k+1) = P x_k. El HUD reutiliza esta misma matriz para mostrar
    las probabilidades en pantalla.

    NODOS SIN SALIDA VALIDA
    -----------------------
    Si todas las calles que salen de un nodo estan cerradas (o con s=0),
    sus pesos son todos cero y normalizar() no puede repartir nada. En
    ese caso se completa la columna con una AUTO-TRANSICION p_nn = 1:
    el vehiculo se queda donde esta, que es exactamente lo que hace el
    agente (ver vehiculo.actualizar, que lo deja esperando).

    Sin esa completacion la columna sumaria 0, P dejaria de ser
    estocastica y x_(k+1) = P x_k DESTRUIRIA masa de probabilidad. Antes
    el parche vivia dentro de calcular_estado_estacionario(), con lo que
    el panel dibujaba una matriz y el autovector se calculaba sobre otra
    distinta; ahora existe UNA sola P, estocastica siempre, compartida
    por agentes, heatmap y algebra lineal.

    Ojo con la lectura matematica: un nodo asi se vuelve un ESTADO
    ABSORBENTE, la cadena deja de ser irreducible y x* pierde la
    unicidad que garantiza Perron-Frobenius. analisis_cadena.py detecta
    esa situacion y el panel la advierte.
    """
    P = {}
    for nodo in nodos:
        pesos = calcular_pesos_salida(nodo, vecinos, conteo_por_nodo, estados_vias)
        probabilidades = normalizar(pesos)
        if sum(probabilidades.values()) <= 0.0:
            P[nodo] = {nodo: 1.0}
        else:
            P[nodo] = probabilidades
    return P


def como_matriz(probabilidades_salida, nodos):
    """
    Convierte el diccionario {origen: {destino: p}} en la matriz
    column-stochastic de main.md:

        M[i][j] = p_ij = probabilidad de ir DESDE j HACIA i

    de modo que cada COLUMNA suma 1 y la evolucion se escribe tal cual
    en el informe: x_(k+1) = M x_k.

    Este es el UNICO punto del proyecto donde ocurre la transposicion
    entre el diccionario (comodo para los agentes, indexado por origen)
    y la matriz (comoda para el algebra lineal, indexada por destino).
    """
    indice = {nodo: i for i, nodo in enumerate(nodos)}
    n = len(nodos)
    M = [[0.0] * n for _ in range(n)]
    for origen, salidas in probabilidades_salida.items():
        if origen not in indice:
            continue
        j = indice[origen]
        for destino, p in salidas.items():
            M[indice[destino]][j] = p
    return M


def aplicar_P(probabilidades_salida, x, nodos):
    """
    Un paso de x_(k+1) = P x_k: la masa de cada nodo se reparte entre sus
    destinos segun las probabilidades de salida. Python puro.
    """
    nuevo = {nodo: 0.0 for nodo in nodos}
    for origen in nodos:
        salidas = probabilidades_salida.get(origen)
        if not salidas:
            # P siempre trae auto-transicion (ver construir_probabilidades_salida);
            # esto solo cubre matrices armadas a mano.
            nuevo[origen] += x[origen]
            continue
        for destino, p in salidas.items():
            nuevo[destino] += p * x[origen]
    return nuevo


ResultadoEstacionario = namedtuple(
    "ResultadoEstacionario", "distribucion iteraciones convergio residual")
ResultadoEstacionario.__doc__ = """\
Salida de calcular_estado_estacionario().

distribucion  dict {nodo: proporcion}, suma 1
iteraciones   cuantos pasos hicieron falta
convergio     True si se alcanzo la tolerancia antes del tope
residual      ||P x* - x*||_inf, la verificacion que main.md:595-609
              hace a mano: cuanto se aparta x* de ser un punto fijo
"""

TOLERANCIA_ESTACIONARIO = 1e-12
MAX_ITERACIONES_ESTACIONARIO = 2000


def calcular_estado_estacionario(nodos, probabilidades_salida,
                                  tolerancia=TOLERANCIA_ESTACIONARIO,
                                  max_iteraciones=MAX_ITERACIONES_ESTACIONARIO):
    """
    METODO 1: x* tal que x* = P x*, por ITERACION DE POTENCIAS.

    Se arranca de la distribucion uniforme y se aplica x_(k+1) = P x_k
    --la misma ecuacion de la seccion "Evolucion del sistema" de
    main.md-- hasta que el vector deja de moverse:

        ||x_(k+1) - x_k||_1 < tolerancia

    Antes se hacian 150 iteraciones fijas sin comprobar nada. Alcanzaban
    para la P del paper (con |lambda_2| ~ 0.878 hacen falta ~107 pasos
    para 1e-6), pero el numero de pasos necesario depende de la brecha
    espectral, y esa brecha cambia cada vez que el usuario toca la red.
    Con un tope fijo, una red mas lenta habria devuelto un vector a
    medio converger sin avisar.

    Devuelve un ResultadoEstacionario, no solo el vector: quien lo use
    puede saber si de verdad convergio y con que residual.

    Python puro, sin numpy.
    """
    n = len(nodos)
    if n == 0:
        return ResultadoEstacionario({}, 0, True, 0.0)

    x = {nodo: 1.0 / n for nodo in nodos}
    convergio = False
    iteracion = 0

    for iteracion in range(1, max_iteraciones + 1):
        nuevo = aplicar_P(probabilidades_salida, x, nodos)
        cambio = sum(abs(nuevo[nodo] - x[nodo]) for nodo in nodos)
        x = nuevo
        if cambio < tolerancia:
            convergio = True
            break

    P_x = aplicar_P(probabilidades_salida, x, nodos)
    residual = max(abs(P_x[nodo] - x[nodo]) for nodo in nodos)
    return ResultadoEstacionario(x, iteracion, convergio, residual)


# ---------------------------------------------------------------
# Segundo metodo: nucleo de (P - I) por eliminacion gaussiana
# ---------------------------------------------------------------
def _resolver_sistema(A, b):
    """
    Resuelve A x = b por eliminacion de Gauss-Jordan con pivoteo
    parcial. Devuelve la lista solucion, o None si el sistema resulta
    singular (pivote despreciable), que es lo que ocurre cuando la
    cadena tiene mas de una clase cerrada y x* deja de ser unico.

    Python puro: A es una lista de listas.
    """
    n = len(A)
    # Matriz aumentada [A | b], copiada para no tocar la original.
    M = [list(A[i]) + [b[i]] for i in range(n)]

    for col in range(n):
        pivote = max(range(col, n), key=lambda fila: abs(M[fila][col]))
        if abs(M[pivote][col]) < 1e-12:
            return None
        M[col], M[pivote] = M[pivote], M[col]

        inverso = 1.0 / M[col][col]
        for c in range(col, n + 1):
            M[col][c] *= inverso

        for fila in range(n):
            if fila != col and M[fila][col] != 0.0:
                factor = M[fila][col]
                for c in range(col, n + 1):
                    M[fila][c] -= factor * M[col][c]

    return [M[i][n] for i in range(n)]


def resolver_estado_estacionario(nodos, probabilidades_salida):
    """
    METODO 2: x* como NUCLEO DE (P - I), por eliminacion gaussiana.

    Es el planteamiento que usa main.md:581 -- "Resolviendo (P-I)x* = 0
    (equivalentemente, calculando el autovector asociado a lambda = 1)".

    El sistema (P - I) x = 0 no determina x por si solo: si x es
    solucion, cualquier multiplo suyo tambien lo es. Ademas la matriz
    (P - I) es singular por construccion, porque al sumar todas sus
    filas se obtiene el vector nulo (cada columna de P suma 1, asi que
    cada columna de P - I suma 0). Esa dependencia lineal es justo lo
    que permite cerrar el sistema: se descarta una fila --sobra-- y se
    la reemplaza por la condicion de normalizacion

        x_1 + x_2 + ... + x_n = 1,

    con lo que la solucion pasa a ser unica.

    Devuelve un dict {nodo: proporcion}, o None si el sistema sale
    singular. Que salga singular NO es un fallo numerico: significa que
    (P - I) tiene nucleo de dimension mayor que 1, es decir, que la
    cadena tiene varias clases cerradas y hay INFINITOS estados
    estacionarios. Ver analisis_cadena.py.

    Sirve como verificacion independiente de la iteracion de potencias:
    dos metodos distintos que llegan al mismo vector.
    """
    n = len(nodos)
    if n == 0:
        return {}

    M = como_matriz(probabilidades_salida, nodos)
    A = [[M[i][j] - (1.0 if i == j else 0.0) for j in range(n)] for i in range(n)]
    b = [0.0] * n

    # Se sustituye la ultima fila (redundante) por sum_i x_i = 1.
    A[n - 1] = [1.0] * n
    b[n - 1] = 1.0

    solucion = _resolver_sistema(A, b)
    if solucion is None:
        return None
    return {nodos[i]: solucion[i] for i in range(n)}
