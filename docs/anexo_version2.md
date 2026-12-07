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

Corrido el 5 y 6 de diciembre de 2026 en macOS arm64 (Apple M2, 8 GB), en unas 6 horas en total. Las huellas de los cuatro
archivos coinciden con las de arriba y los archivos congelados no cambiaron (`revisar.congelado.verificar()`). Los
números están en `resultados/proceso_F3.json`, `proceso_F4.json`, `hiperparametros_semillas_F3.json`,
`hiperparametros_semillas_F4.json` y `version2.json`. Los intervalos son IC 95% del bootstrap pareado por día.

### Qué entró a la versión 2

| Mejora (sobre F4) | Desarrollo (D1 + D2 o ventanas) | Prueba, P1 / P2 | ¿Entra? |
|---|---|---|---|
| Promedio de 3 semillas | +0.2% contra la semilla 0: se adopta | +0.5% / +1.2% | **Sí** |
| Recencia (mejor: vida media de 120 días) | −0.4%: no se adopta | (+0.4% / +2.3%) | No |
| Reentrenamiento semanal | +5.5%; sube en D1 (+8.2%) y en D2 (+3.5%): se adopta | +6.3% / +0.3% sobre el promedio de semillas | **Sí** |
| Hiperparámetros | +1.9%, mejor en 3 de 3 ventanas; confirmación +0.5% [−2.8, +5.7]: no confirmado | (+3.1% / +1.6%) | No |

La versión 2 es **F4, promedio de tres semillas y reentrenamiento cada 7 días**, con los hiperparámetros del protocolo
(600 árboles, profundidad 8, tasa 0.05). Entre paréntesis, lecturas de la prueba de mejoras que ya habían quedado fuera en
desarrollo: no se usaron para decidir.

### Versión 2 contra el modelo oficial

Dólares de fraude en la cola de 60 revisiones diarias, todos los modelos entrenados en la misma corrida:

| Bloque | Oficial (XGBoost F3) | F4 con el protocolo | **Versión 2** | Versión 2 vs oficial | Versión 2 vs F4 con el protocolo | Mejor regla |
|---|---:|---:|---:|---|---|---:|
| D1 (61–90) | 181,313 | 224,192 | **237,588** | +31.0% [+19.4, +45.0], 27 de 30 días | +6.0% [+0.9, +12.8] | 73,313 |
| D2 (91–120) | 276,921 | 296,605 | **318,029** | +14.8% [+10.4, +20.3], 27 de 30 días | +7.2% [+1.5, +13.3] | 201,473 |
| P1 (121–151) | 217,641 | 229,577 | **245,312** | +12.7% [+4.8, +21.3], 26 de 31 días | +6.9% [+3.4, +10.4] | 162,577 |
| P2 (152–182) | 230,274 | 246,934 | **250,710** | +8.9% [+3.7, +15.4], 24 de 31 días | +1.5% [−0.2, +3.7] | 138,721 |

En los dos meses de prueba, la versión 2 encuentra 496,022 dólares de fraude contra 447,915 del oficial: **+10.7%, unos
48,000 dólares más con las mismas 60 revisiones diarias**. Le gana al oficial en los cuatro bloques y el intervalo excluye
el cero en los cuatro. De esa ventaja, F4 aporta +5.5% y +7.2%, y el reentrenamiento semanal con semillas, +6.9% y +1.5%.
D1 y D2 eligieron las mejoras, así que la evidencia que cuenta es la de P1 y P2, con las advertencias de arriba.

### Lo que dijeron las demás pruebas

- **El reentrenamiento semanal es la mejora más consistente.** También con F3 sube en desarrollo (+3.6%, en los dos
  bloques) y en la prueba: +3.7% [−0.3, +8.4] en P1 y +1.3% [−1.6, +4.5] en P2 contra el protocolo. Es lo único que
  mejora en los dos conjuntos, en desarrollo y en los dos meses de prueba.
- **Los hiperparámetros del protocolo se quedan, ahora con más evidencia.** Con F3 y semillas promediadas, la mejor
  combinación ganaba 4.9% en la búsqueda (2 de 3 ventanas) y se encogió a +1.3% [−2.3, +5.0] en la confirmación; en la
  prueba dio −1.0% y +1.3%. En el primer ajuste, con una sola semilla, la confirmación había dado +6.0%: buena parte de
  esa ventaja era la semilla. Con F4 la mejor combinación (tasa 0.049, profundidad 9, columnas 0.26, 363 árboles) no se
  confirmó; en la prueba dio +3.1% [−0.8, +6.9] y +1.6% [−1.0, +4.8]. No entra porque la regla, fijada antes, pedía
  confirmarla, y cambiarla después de ver la prueba sería justo el error que este anexo quiere evitar. Queda como pista
  para días nuevos.
- **La recencia no sirve.** Con F3 la vida media de 30 días se adoptó en desarrollo (+1.3%) y en la prueba dio −1.8% y
  +0.5%; con F4 ninguna vida media pasó en desarrollo.
- **El promedio de semillas aporta estabilidad, no dinero.** Con F3 las cinco semillas van de 211,069 a 217,932 en P1
  (3.3% de rango) y la semilla 0, la del protocolo, fue de las mejores: el promedio de cinco quedó −0.2% debajo de ella en
  los dos meses. Con F4 el promedio de tres quedó +0.5% y +1.2% arriba. El promedio no depende de qué semilla tocó.

### Una diferencia numérica que no es fuga

En `18`, D1 y D2 dan de 1% a 3% distinto que los mismos modelos en `16` (el oficial en D1: 181,313 contra 183,102). `16`
carga los pagos hasta el día 120 para decidir sin ver la prueba; `18` carga hasta el día 182. Se compararon las dos cargas
en los días 1 a 120: mismas filas, mismo orden y 92 de 97 columnas idénticas. Las otras cinco, `h_*_razon_monto`,
difieren alrededor del undécimo decimal, porque `cargar` calcula la media previa con una suma acumulada sobre toda la
tabla y más filas cambian el redondeo. XGBoost corta sobre esos valores, y una diferencia así cambia los árboles como
los cambia una semilla. No es fuga: las variables solo usan pagos anteriores. Dentro de cada script todos los modelos
usan la misma carga, y P1 y P2, que en `16` y `18` usan la misma, coinciden al dólar. Es una razón más para no creer
diferencias de 1% a 3% de un solo modelo.

### Qué significa

- **El veredicto oficial no cambia.** El protocolo eligió XGBoost con F3 y la prueba congelada lo midió. La versión 2 es
  posterior a la prueba y ninguna de sus lecturas es confirmatoria.
- **La versión 2 es el modelo que entregamos:** F4, tres semillas y reentrenamiento semanal. Desarrollo y prueba
  apuntan en la misma dirección en los cuatro bloques, y la mejora más grande, el reentrenamiento semanal, es lo que el
  despliegue ya prometía. Queda implementada en `scripts/19_modelo_final.py` (sección siguiente).
- **Lo que la confirmaría:** días posteriores al 182, que este conjunto no tiene. El modelo que opera desde el día 183
  ya está entrenado; con días nuevos, sus dólares por noche se comparan contra los del modelo oficial.

## Implementación

`scripts/19_modelo_final.py` (con `src/revisar/operacion.py`) pone en operación la configuración que guardó `18` en
`resultados/version2.json`. No forma parte del diseño registrado: no elige nada y no lee la prueba para decidir.

- **Cada semana** entrena con todos los pagos de 30 días o más: un diseño de F4 y un XGBoost por semilla.
- **Guarda el modelo** en `modelos/version2/` (11 MB, fuera del repositorio) y comprueba que al abrirlo da las mismas
  probabilidades.
- **Cada noche** puntúa los pagos del día con el promedio de semillas y manda a la cola los 60 de mayor probabilidad ×
  monto, con la misma regla de selección que la evaluación.

Corrido el 7 de diciembre de 2026 en la misma Mac:

| Modelo | Aprende de | Pagos | Fraudes | Entrenamiento |
|---|---|---:|---:|---:|
| Opera los días 173 a 179, una de las semanas que midió `18` | Días 1–142 | 477,397 | 16,824 | 289 s |
| Opera desde el día 183, después de los datos | Días 1–152 | 505,110 | 17,669 | 254 s |

En la semana 173–179 las colas suman 420 pagos, 194 fraudes y 73,913 de los 124,814 dólares de fraude de la semana. Son
los mismos dólares, noche por noche, que `18` le midió a la versión 2 en esos días: el modelo en operación es el
evaluado. El resultado está en `resultados/modelo_final.json`.
