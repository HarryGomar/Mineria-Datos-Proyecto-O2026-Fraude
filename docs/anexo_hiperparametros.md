# Anexo: ajuste de hiperparámetros con validación temporal

Escrito el 29 de noviembre de 2026, después de la prueba congelada y del anexo de variables, y antes de correr
`scripts/13_hiperparametros.py` y `scripts/14_hiperparametros_prueba.py`. Este anexo no cambia el protocolo
(`docs/protocolo.md`) ni su veredicto: el resultado principal sigue siendo XGBoost con F3 y los hiperparámetros del
protocolo.

## Por qué

El protocolo fijó los hiperparámetros antes del torneo y no los ajustó (`docs/criterio_desarrollo.md`: "No hay ajuste
fino"). La rejilla del anexo de variables se corrió sobre F3 más tres grupos de variables nuevos, no sobre F3, y solo
movió la profundidad y el peso mínimo por hoja. El modelo final nunca se ajustó, y el bosque y la red compitieron en
el torneo con valores fijos (la red, con 30 épocas).

## Preguntas

1. ¿Cuánto dinero adicional entra a la cola de 60 revisiones diarias si se ajustan los hiperparámetros de XGBoost con
   F3?
2. ¿Cambia el orden del torneo cuando el bosque y la red también se ajustan?

## Datos y validación

- **Variables:** F3, las del modelo congelado, con la matriz de diseño de `src/revisar/politicas.py` sin cambios.
- **Ventanas internas con origen móvil:** días 61–75, 76–90 y 91–105, las del anexo de variables. Cada una entrena
  con los días anteriores a su inicio menos 30.
- **Métrica:** dólares de fraude en la cola de 60 por día, ordenada por probabilidad × monto, sumados en las tres
  ventanas.
- **Base:** el XGBoost del protocolo (600 árboles), entrenado en la misma máquina que la búsqueda. Los dólares
  cambian con la plataforma (PR #3), así que toda comparación es contra el protocolo entrenado en la misma corrida.

## XGBoost

- **Búsqueda bayesiana** con Optuna (muestreador TPE, semilla 0): 60 combinaciones, la primera es la del protocolo.
  Poda por la mediana a partir de la combinación 10, después de la segunda ventana.
- **Espacio:** tasa de aprendizaje de 0.02 a 0.2 (escala log), profundidad de 3 a 12, peso mínimo por hoja de 1 a
  100 (log), submuestreo de filas de 0.5 a 1, submuestreo de columnas de 0.2 a 1 y regularización L2 de 0.1 a 100
  (log).
- **Número de árboles, elegido por dólares:** cada combinación entrena una vez con 60 / tasa árboles (entre 300 y
  3,000) y se mide en diez cortes del mismo modelo. Se queda el corte con más dólares en las tres ventanas. Sustituye
  a la parada temprana por pérdida logarítmica del anexo de variables: elige con la métrica de la decisión y, en una
  Mac M2, es unas 30 veces más rápida.
- **Regla de adopción**, la del anexo de variables: la mejor combinación debe subir el total de las tres ventanas al
  menos 1% sobre el protocolo y mejorar en al menos dos de ellas.

## Bosque aleatorio y red

- **Bosque:** `max_features` ∈ {0.1, 0.3, 0.5} × `min_samples_leaf` ∈ {1, 5, 20}, con 300 árboles. Incluye la
  configuración del protocolo (0.3, 5).
- **Red:** capas (64, 32) o (128, 64) × `alpha` ∈ {0.0001, 0.001, 0.01}, hasta 200 épocas con parada temprana. Se
  compara con la red del protocolo: (64, 32), 0.0001 y 30 épocas.
- **Sin regla de adopción:** sirven para saber si el orden del torneo cambia cuando todos los modelos se ajustan.

## Confirmación

Días 106–120, que la búsqueda no usa; entrenamiento con los días 1–75. Se comparan XGBoost del protocolo y
ajustado, bosque y red del protocolo y ajustados, la logística (C = 0.003) y la mejor regla, con un bootstrap
pareado de 1,000 réplicas que remuestrean días. El ajuste de XGBoost se declara **confirmado** si su ventaja sobre
el protocolo es positiva y el límite inferior de su IC 95% es mayor que cero.

## Lectura posterior de la prueba

`scripts/14_hiperparametros_prueba.py` corre una sola vez, después de `13` y sin importar su resultado: P1 (días
121–151, entrena con 1–90) y P2 (días 152–182, entrena con 1–121). Entrena aquí el modelo del protocolo y compara
contra él; reporta también la cifra publicada. No es una prueba confirmatoria, porque la prueba ya se había abierto.
Se niega a correr si su salida ya existe o si las huellas de abajo no coinciden.

## Qué no cambia

El modelo congelado, su veredicto y los archivos con huella del protocolo. Si el ajuste se confirma, queda como
propuesta para la siguiente versión del modelo, con el procedimiento de mantenimiento del reporte (sección 6).

## Antes de escribir este diseño

Para elegir un método que cupiera en una Mac M2 de 8 núcleos y 8 GB, se midió en la ventana 3 cuánto tarda un
XGBoost: 600 árboles en 6 s; con parada temprana por pérdida logarítmica, 5.5 min. También se vieron sus dólares en
diez cortes de árboles. Ninguna cifra de esa medición fija un valor de este diseño. El modo `--rapido` (días 61–76,
modelos chicos) solo prueba el código.

## Huellas

`scripts/14_hiperparametros_prueba.py` se niega a correr si alguna no coincide.

| Archivo | SHA-256 |
|---|---|
| `scripts/13_hiperparametros.py` | `3ce30eaf739b645b90581b5794825ae58e1a3b4d83ee476e2781bee27b110ff8` |
| `scripts/14_hiperparametros_prueba.py` | `5775a25ce37cbcc880e8d110fb649a333580bff36ecf0b9fc1caa6df15682428` |

## Resultado

Agregado después de correr `13` y `14` en macOS arm64 (Apple M2, 8 hilos), con xgboost 2.1.1 y optuna 5.1.0. Las
cifras están en `resultados/hiperparametros.json` y `resultados/hiperparametros_prueba.json`.

**Búsqueda (días 61–105).** El protocolo entrenado en esta máquina lleva 304,444 USD en las tres ventanas. Con sus
parámetros, el mejor corte por dólares es de 600 árboles, el mismo del protocolo. De las 60 combinaciones, 40
terminaron y 20 se podaron. La mejor (tasa 0.037, profundidad 12, peso mínimo por hoja 1.5, 60% de las filas, 22% de
las columnas, L2 = 96, 815 árboles) lleva 314,697 USD: +3.4%, con mejora en 2 de 3 ventanas, así que pasa la regla de
adopción. Las cinco mejores caen en la misma región: profundidad 11–12, 20–27% de las columnas y L2 de 64 a 100.
El bosque mejora con hojas de 20 pagos (269,716 contra 253,417 USD del protocolo) y la red con alpha 0.01 y hasta 200
épocas (218,110 contra 189,933).

**Confirmación (días 106–120).** XGBoost ajustado lleva 177,201 USD contra 167,159 del protocolo: +6.0%, IC 95% de
+2.1% a +10.6%, gana 10 de 15 días. Con la regla de este diseño, el ajuste queda **confirmado**. El bosque ajustado
no mejora de forma significativa (+2.7%, IC −3.0% a +8.5%) y queda 5.4% debajo de XGBoost ajustado. La red ajustada
cae 30.1% (IC −43.9% a −14.4%) aunque su AUC sube.

**Lectura posterior de la prueba.** El protocolo entrenado en esta máquina lleva 217,641 USD en P1 y 230,274 en P2
(publicados: 211,446 y 226,682; la diferencia es de plataforma y coincide con la del PR #3). XGBoost ajustado lleva
217,812 y 230,436: **+0.1% en cada mes**, con IC de −3.5% a +3.2% y de −4.5% a +4.7%. Gana 17 y 16 de 31 días. Su
AUC baja de 0.868 a 0.864 y de 0.876 a 0.869. El bosque ajustado sigue debajo de XGBoost (−7.9% y −6.7%) y la red,
muy abajo (−29%).

**Conclusión.** El ajuste se confirmó en 15 días y no se repite en los 62 días de la prueba. La lectura de la prueba no
es confirmatoria, pero tiene cuatro veces más días y no muestra ninguna ganancia, así que **no se recomienda cambiar
los hiperparámetros**: los del protocolo ya estaban cerca de su óptimo para la métrica de la decisión. Ajustar el
bosque y la red no cambia el orden del torneo. La palanca para mejorar el modelo son las variables
(`docs/anexo_columnas_vesta.md`), no los hiperparámetros.
