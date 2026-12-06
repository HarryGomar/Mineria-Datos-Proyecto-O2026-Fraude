# Anexo: versión 2 del modelo

Escrito el 5 de diciembre de 2026, después de la prueba congelada y de los anexos de variables, de hiperparámetros y de
columnas de Vesta, y antes de correr `scripts/16_proceso.py`, `17_hiperparametros_semillas.py` y `18_version2.py`. No
cambia el protocolo (`docs/protocolo.md`) ni su veredicto: el resultado oficial sigue siendo XGBoost con F3.

## Por qué

- **El primer ajuste de hiperparámetros probablemente eligió suerte.** Se confirmó en 15 días (+6.0%) y no se repitió en
  la prueba (+0.1%). Cada combinación se midió con una sola semilla, y con la misma configuración la semilla sola mueve
  el dinero 5.4% en P1 y 4.1% en P2 (PR #3, diez semillas). La mejor combinación ganaba 3.4%: menos que ese ruido.
- **El reentrenamiento semanal nunca se midió.** El despliegue lo promete, pero en la prueba cada mes usa un modelo de
  31 a 61 días de edad.
- **El protocolo pesa igual un pago de hace cuatro meses que uno de hace uno**, aunque el fraude cambia con el tiempo.
- **La auditoría de las columnas de Vesta recomendó F4 para la versión 2** (`docs/anexo_columnas_vesta.md`).

## Las cuatro mejoras

1. **Promedio de semillas** (`16`). Se promedian las probabilidades de varios XGBoost que solo difieren en la semilla:
   cinco con F3 y tres con F4. Su valor esperado es la estabilidad, no necesariamente más dinero.
2. **Hiperparámetros con semillas promediadas** (`17 --conjunto F3`). Optuna (TPE, semilla 0), 25 combinaciones; cada
   combinación es el promedio de tres semillas. Solo se buscan los cuatro parámetros que se movieron en el primer ajuste:
   tasa de aprendizaje (0.03 a 0.1, log), profundidad (4 a 14), columnas por árbol (0.1 a 0.6) y L2 (1 a 300, log).
   Filas 0.8 y peso mínimo por hoja 1, como el protocolo. Árboles: 60 / tasa (entre 300 y 2,000), medidos en diez
   cortes; se queda el corte con más dólares.
3. **Hiperparámetros sobre F4** (`17 --conjunto F4`). Lo mismo, con dos semillas y 20 combinaciones, porque F4 es cuatro
   veces más lento.
4. **Proceso** (`16`). Peso por recencia (la mitad cada 30, 60 o 120 días hacia atrás) y reentrenamiento cada 7 días
   con los pagos de 30 días o más. Se corre con F3 y con F4.

## Reglas, fijadas antes de correr

**`16_proceso.py`** decide con los bloques de desarrollo del torneo, D1 (días 61–90) y D2 (91–120), en tres etapas,
cada una sobre la anterior:

1. El promedio de semillas se adopta si no pierde más de 1% en D1 + D2 contra la semilla 0, que es el protocolo.
2. La mejor vida media se adopta si sube al menos 1% en D1 + D2 y sube en los dos bloques.
3. El reentrenamiento semanal se adopta si sube al menos 1% en D1 + D2 y sube en los dos bloques.

**`17_hiperparametros_semillas.py`** busca en las ventanas internas del anexo de variables (días 61–75, 76–90 y 91–105).
Se adopta si sube al menos 1% sobre el protocolo, con las mismas semillas, y mejora en 2 de 3 ventanas. Queda confirmado
si en los días 106–120 la ventaja es positiva y el límite inferior de su IC 95% es mayor que cero.

**`18_version2.py`** arma la versión 2 sobre F4 con lo que cumpla:

- Promedio de semillas: se adoptó y en la prueba no pierde más de 1% en ningún mes.
- Recencia, semanal e hiperparámetros: se adoptaron (los hiperparámetros, además, confirmados) y su ventaja puntual en la
  prueba es positiva en P1 y en P2.

Después la mide en D1, D2, P1 y P2 contra el modelo oficial (XGBoost F3, semilla 0), contra F4 con el protocolo y contra
la mejor regla, todos entrenados en la misma máquina.

Cada script toma sus decisiones con días anteriores al 121 y solo después lee la prueba, una vez y sin cambiar nada.

## Advertencias declaradas antes de correr

- **Ningún día es nuevo.** D1 y D2 eligieron el modelo del torneo; los días 106–120 ya confirmaron dos estudios; la
  prueba se abrió el 23 de noviembre y ya se leyó en tres anexos. Ninguna lectura de la prueba es confirmatoria.
- **Muchas comparaciones.** Con cuatro mejoras y dos conjuntos, alguna puede salir positiva por azar. Por eso la versión 2
  exige que desarrollo y prueba apunten en la misma dirección.
- **Plataforma.** Se corre en macOS arm64 (Apple M2, 8 núcleos, 8 GB). Los dólares cambian con la máquina, así que toda
  comparación es contra el protocolo entrenado en la misma corrida.
- **Memoria.** Para que F4 quepa en 8 GB, `src/revisar/mejoras.py` arma la matriz del protocolo por tramos de 100,000
  filas y la guarda en 32 bits. Se comprobó antes de correr que da el mismo modelo: en los días 61–75 la diferencia
  máxima de probabilidad contra `Diseno.matriz` es 0.0 y los dólares son los mismos (106,077).

## Orden y tiempo esperado

`16 --conjunto F3` (unos 40 min), `17 --conjunto F3` (unas 2 h), `16 --conjunto F4` (unas 1.5 h), `17 --conjunto F4`
(de 2 a 3 h) y `18` (alrededor de 1 h). Los modos `--rapido` (días 61–76, modelos chicos, sin leer la prueba) solo
prueban el código.

## Huellas

Registradas en el mismo commit que este documento, antes de correr.

| Archivo | SHA-256 |
|---|---|
| `src/revisar/mejoras.py` | `17739b32eb7b60c8183868ce2dd99aa8ca70d1dfffb82b6a70744908ec0ce89f` |
| `scripts/16_proceso.py` | `900fe3849e073e1670894eca21d3cd587fa9aa0a6b0e940575523a1a056cd052` |
| `scripts/17_hiperparametros_semillas.py` | `247cf68f2cd8fcdee1c4df575ede5452dc8728c843d01502a681bbe4d66067b8` |
| `scripts/18_version2.py` | `f019da54ca39ecf011377f6a8373514195e5e2ce21809860e300cfe51a5747a2` |

## Resultado

Se agrega después de correr.
