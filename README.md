# Simulador de Tráfico Urbano con Cadenas de Markov

Simulador interactivo en **Python + Pygame** que modela el tráfico de una ciudad como una **cadena de Markov**. Permite probar cierres de calles, semáforos y accidentes, y ver en tiempo real cómo se redistribuye el tráfico.

Proyecto presentado en la **Feria de Ciencias ESPOL 2026** (materia de Álgebra Lineal, FCNM).

---

## ¿Qué hace?

- Una ciudad de **15 intersecciones (A–O)** y **35 calles de un solo sentido** por las que circulan **70 autos** en tiempo real.
- Cada auto, al llegar a un cruce, decide a dónde ir según las probabilidades de una **matriz de transición P**.
- P se recalcula en vivo con cuatro factores: **congestión, semáforo, calle cerrada y accidente**.
- Cada decisión es la versión estocástica de **x₍ₖ₊₁₎ = P·xₖ**.
- Con **TAB** se abre un panel de análisis con:
  - la matriz P como mapa de calor
  - el **estado estacionario x\* = P·x\***, calculado en vivo por iteración de potencias
  - la curva de convergencia
  - un diagnóstico que avisa, por ejemplo, cuando cerrar calles crea un **estado absorbente**

---

##  Descargar y usar

### Opción A: Programa listo (Windows)
1. Descarga `SimuladorTrafico.exe` desde **[Releases](../../releases/latest)**.
2. Ábrelo con doble clic. No necesitas instalar Python.

> Como el ejecutable no está firmado digitalmente, Windows puede mostrar *"Windows protegió tu PC"*. Toca **Más información → Ejecutar de todas formas**.

### Opción B: Desde el código (Windows, Mac o Linux)
```bash
pip install -r requirements.txt
python trafico_pygame.py
```
Requiere Python 3. Usa `pygame-ce`; si falla, prueba con `pip install pygame`.

---

## Controles

| Acción | Control |
|---|---|
| Activar/desactivar semáforo | Clic izquierdo en un cruce |
| Abrir/cerrar un carril | Clic izquierdo en una calle |
| Abrir/cerrar calle completa | Shift + clic en una calle |
| Provocar un accidente | Clic derecho en una calle |
| Ajustar semáforo | Flechas ↑ / ↓ |
| Zoom | Rueda del mouse |
| Mover el mapa | Clic central + arrastrar |
| Escenarios (hora pico, accidente múltiple, obras, reset) | 1, 2, 3, 4 |
| Panel de matriz P y estado estacionario | TAB |
| Pausa | ESPACIO |
| Reiniciar | R |
| Salir | ESC |

---

##  Estructura del código

| Archivo | Función |
|---|---|
| `trafico_pygame.py` | Programa principal |
| `matriz_transicion.py` | Construcción de la matriz P |
| `analisis_cadena.py` | Estado estacionario y convergencia |
| `red_vial.py` | Intersecciones y calles |
| `vehiculo.py` | Comportamiento de los autos |
| `eventos.py` | Semáforos, cierres y accidentes |
| `escenarios.py` | Escenarios predefinidos |
| `panel_analitica.py` | Panel de análisis (TAB) |
| `render.py` | Dibujo de la ciudad |
| `camara.py` | Zoom y desplazamiento |

---

##  Tecnologías
Python · Pygame · Álgebra lineal · Cadenas de Markov

---

##  Autor
**Jesús Baque Mera**: líder del proyecto y desarrollador principal
Estudiante de Ingeniería en Ciencia de Datos e IA, ESPOL

Proyecto de Álgebra Lineal, ESPOL 2026. Tutora: María Nela Pastuizaca.
Equipo: Vicente Guzmán, Nicolás Yunda, Andrés Cabrera, Steven Solís.
