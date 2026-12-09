# Anexo: optimización de hiperparámetros con validación cruzada temporal

> **Evidencia de participación, no para fusionar.** Este anexo vive en la rama `evidencia-participacion-no-pr`; ver `NO_HACER_PR.md`.

Escrito el 29 de noviembre de 2026, antes de correr `scripts/20_optimizacion.py` sobre los días 1–120 y antes de la
lectura de `scripts/21_optimizacion_prueba.py` sobre los días 121–182.

## Por qué

El protocolo fijó los hiperparámetros antes del torneo de desarrollo y no los ajustó. Así se evita elegir con la
prueba, pero quedaron sin explorar tres cosas:

1. **La regla.** La práctica actual se representa con una tasa de fraude suavizada por grupo × monto, con
   suavizado 50, todo el historial y una llave fija. Si una regla mejor afinada se acerca al modelo, la ventaja de
   la prueba (H1) estaría inflada.
2. **La logística.** Solo Ridge (L2) con cinco valores de C. Faltan Lasso (L1) y Elastic Net.
3. **XGBoost.** Solo profundidad y peso mínimo por hoja, en el anexo de variables. Faltan la tasa de aprendizaje,
   el submuestreo, la regularización y la poda.

Este anexo no cambia el veredicto de `docs/protocolo.md`: las hipótesis se juzgaron con el modelo, la regla y la
logística congelados.

## Diseño

- **Ventanas.** Las mismas del anexo de variables: tres ventanas internas con origen móvil (días 61–75, 76–90 y
  91–105), cada una entrenada con los días anteriores a su inicio menos 30. Confirmación en los días 106–120, que la
  búsqueda no usa.
- **Variables.** Las del modelo congelado (F3) con la misma matriz de diseño (`politicas.Diseno`). Así se mide solo
  el efecto de los hiperparámetros.
- **Métrica.** Dólares de fraude en la cola de 60 por día, ordenada por probabilidad × monto.
- **Barra de adopción.** Una configuración reemplaza a la del protocolo solo si sube el dinero total de las tres
  ventanas al menos 1% y sube en al menos dos de ellas.

### A. Regla

Puntaje: monto × tasa suavizada del grupo, con `tasa = (fraudes + s · tasa global) / (pagos + s)`.

| Hiperparámetro | Valores |
|---|---|
| Llave | 14: las cinco del protocolo (tarjeta, segmento, correo, producto × decil de monto, velocidad) y nueve nuevas (producto × tipo, producto × red × tipo, segmento × correo, tarjeta × producto, tarjeta × dirección, tarjeta completa, producto × hora en tramos de 3 horas, producto × dispositivo, producto × antigüedad de la tarjeta) |
| Suavizado s | 1, 5, 10, 25, 50, 100, 250, 1000 |
| Ventana de entrenamiento | Todo el historial, últimos 60 días, últimos 30 días |

Se elige la mejor llave simple y después se combinan llaves hacia adelante: el puntaje multiplica las razones
`tasa / tasa global` de cada llave (Bayes ingenuo), cada una con su mejor suavizado y ventana, y una llave entra si
cumple la barra de adopción.

**Dos familias.** Las llaves con identidad de tarjeta (tarjeta, tarjeta × dirección, tarjeta × producto, tarjeta
completa) en realidad son el historial de contracargos de la tarjeta. En estos datos ese historial está inflado
porque Vesta propaga la etiqueta de fraude a la cuenta, igual que el grupo "etiquetas" del anexo de variables. Por
eso la búsqueda corre dos veces: **de segmento**, sin llaves de identidad, y **todas**. Las dos se reportan. Ninguna
reemplaza a `R_segmento` en el protocolo.

Control: con suavizado 50 y todo el historial, la regla generalizada reproduce exactamente las cinco reglas del
protocolo (el script lo verifica con `assert`).

### B. Logística: Ridge, Elastic Net y Lasso

| Hiperparámetro | Valores |
|---|---|
| Penalización | Ridge (L2, `lbfgs`, igual que el protocolo), Elastic Net (`l1_ratio` 0.5, `saga`), Lasso (L1, `saga`) |
| C = 1/λ | 0.001, 0.003, 0.01, 0.03, 0.1, 0.3 |

`saga` corre hasta 300 épocas con tolerancia 1e-4. Se reporta si convergió, cuántas columnas quedan con
coeficiente distinto de cero y qué variables originales sobreviven. La base es Ridge con C = 0.003 (la mejor
logística del protocolo).

### C. XGBoost: búsqueda aleatoria

24 combinaciones al azar (semilla 0) del espacio:

| Hiperparámetro | Valores |
|---|---|
| `learning_rate` | 0.03, 0.05, 0.1 |
| `max_depth` | 4, 6, 8, 10 |
| `min_child_weight` | 1, 5, 20 |
| `subsample` | 0.6, 0.8, 1.0 |
| `colsample_bytree` | 0.3, 0.5, 0.8 |
| `reg_lambda` | 1, 5, 20 |
| `reg_alpha` | 0, 1 |
| `gamma` | 0, 1 |

El número de árboles se elige con parada temprana: hasta 3,000 árboles, se detiene tras 150 sin mejorar la pérdida
logarítmica en los últimos 10 días del entrenamiento y reentrena con todo el entrenamiento y 10% más de árboles. Es
la misma lógica del anexo de variables, con `xgb.train` y un `DMatrix` de validación porque la API de sklearn es
unas 30 veces más lenta con matrices dispersas. La base es el protocolo: 600 árboles de profundidad 8, tasa 0.05.

## Lectura de la prueba

`scripts/21_optimizacion_prueba.py` corre una vez sobre P1 (121–151) y P2 (152–182) con el diseño de la prueba.
Primero reproduce los dólares congelados del modelo, la regla y la logística. Después mide la regla de segmento y la
de todas las llaves, la mejor logística de cada penalización y el mejor XGBoost, con contrastes pareados por bootstrap
(1,000 réplicas de días).

La pregunta principal: **¿el modelo congelado sigue superando por 20% o más (con límite inferior del IC 95% > 0) a la
regla afinada?** Es la barra de H1, aplicada a una regla más fuerte. Se reporta tal como salga en cada mes y en cada
familia.

## Explicabilidad

`scripts/22_shap.py` calcula las contribuciones SHAP exactas del modelo congelado (`pred_contribs` de XGBoost),
sumadas por variable original, sobre los pagos de P2. No elige nada.

## Huellas

Registradas antes de correr la búsqueda completa. `scripts/21_optimizacion_prueba.py` no corre si alguna cambió.
La huella de `scripts/20_optimizacion.py` se actualizó durante la búsqueda, antes de leer la prueba, solo para
hacerlo reanudable (guarda cada etapa y sigue desde lo último guardado). El diseño y los resultados no cambian: una
corrida cortada y reanudada da los mismos números que una sin cortes.

| Archivo | SHA-256 |
|---|---|
| `src/revisar/optimizacion.py` | `3015d0f4d1f852956b8df555fa82841cf5c8786cc5a0ef8e489e2531727ba156` |
| `scripts/10_optimizacion.py` | `13d1c1732766942c2d12feffaf56da6762d31e1fe6f374d4aabdb55b099d07a0` |
| `scripts/11_optimizacion_prueba.py` | `d17aededcd28c44b76e29493af559284e3d40f9490160e5d046d81baab7f2d84` |

### Renombre

El 9 de diciembre de 2026, después de correr los tres scripts, se renumeraron para seguir a los anexos de
`docs/anexo_hiperparametros.md` y `docs/anexo_version2.md` (scripts 13 a 19): `10_optimizacion.py` pasó a
`20_optimizacion.py`, `11_optimizacion_prueba.py` a `21_optimizacion_prueba.py` y `12_shap.py` a `22_shap.py`. Dentro
del código solo cambiaron las rutas de esos archivos, en comentarios, en el uso y en la lista de huellas de `21`; nada
más. La tabla de arriba son las huellas registradas antes de correr, con los nombres de entonces. Estas son las de los
archivos renombrados, que `21` comprueba:

| Archivo | SHA-256 |
|---|---|
| `src/revisar/optimizacion.py` | `bbf11963ec65cef2120f3f61634250fc91dabbfb4e2e4b843b819a9a4ae2cd9d` |
| `scripts/20_optimizacion.py` | `adaf8caa1f8a017bd8d1c8d56c533044b3081d53bfce3e0ccbc168a465a1ee93` |
| `scripts/21_optimizacion_prueba.py` | `84dba3ac57c5ab25d9450d86fd894db31cfb8960bbf98032bdb4ee7393669ff9` |

## Resultado

Agregado después de correr `20` (búsqueda y confirmación, días 1–120), `21` (una sola lectura de la prueba) y `22`, en
Linux x86_64 (WSL2, 22 hilos) con xgboost 2.1.1. Las huellas de arriba coinciden y los archivos congelados no cambiaron
(`revisar.congelado.verificar()`). Las cifras están en `resultados/optimizacion.json`, `optimizacion_prueba.json` y
`shap.json`. Los intervalos son IC 95% del bootstrap pareado por día.

**Reproducción.** Las reglas dan los mismos dólares, al dólar, que `resultados/prueba.json` y que la corrida de
`docs/anexo_version2.md` en macOS (162,577 en P1 y 138,721 en P2). XGBoost da +0.5% en P1 y +1.6% en P2 contra la cifra
publicada, y la logística, +0.1% y +0.7%: la misma diferencia de plataforma del PR #3. Toda comparación de abajo es
contra modelos entrenados en esta misma corrida.

| Pregunta | Búsqueda (días 61–105) | Confirmación (106–120) | Prueba P1 | Prueba P2 |
|---|---|---|---|---|
| **A. ¿Una regla afinada se acerca al modelo?** Producto × antigüedad de la tarjeta (D1), suavizado 1, últimos 30 días; la misma en las dos familias | +30.1% sobre la regla del protocolo, sube en 3 de 3: se adopta | −1.2% | −5.7% [−18.1, +7.1] | +7.5% [−8.1, +25.7] |
| XGBoost congelado contra la regla afinada | — | +26.0% [+15.2, +39.0] | **+38.7% [+21.8, +62.3]**, gana 29 de 31 días | **+54.5% [+29.4, +88.3]**, gana 26 de 31 días |
| **B. ¿Lasso o Elastic Net mejoran a Ridge?** Mejor: Elastic Net, C = 0.03 | +0.3%: no se adopta | −7.1% | Lasso +0.8% [−2.8, +4.5]; Elastic −1.4% [−4.9, +2.3] | Lasso −2.7% [−6.4, +1.2]; Elastic −3.0% [−8.1, +1.9] |
| **C. ¿XGBoost con búsqueda aleatoria mejora?** 24 combinaciones | +1.3%, sube en 2 de 3: se adopta por poco | −2.1% | −0.4% [−5.9, +4.1] | +0.7% [−2.4, +4.3] |

- **La regla afinada no es más fuerte que la del protocolo.** Ganaba 30% en la búsqueda y se borró en días nuevos: en
  los dos meses de prueba suma 302,361 USD contra 301,299 de la regla del protocolo (+0.4%). La barra de H1 se mantiene
  con cualquiera de las dos: el modelo congelado le gana a la regla afinada por 39% y 55%, con IC lejos de cero.
- **Lasso deja el 5% de las columnas con el mismo dinero.** Con C = 0.01 conserva 89 de 1,792 columnas en P1 y 107 de
  2,113 en P2, y empata con Ridge (IC que cruzan cero), aunque `saga` no terminó de converger en 300 épocas. XGBoost le sigue ganando a la logística por 14% y 23%: regularizar
  distinto no cambia el orden del torneo.
- **La búsqueda aleatoria de XGBoost no mejora en días nuevos**, igual que la búsqueda bayesiana de
  `docs/anexo_hiperparametros.md`.

**Explicabilidad (`22`).** Contribuciones SHAP del modelo congelado entrenado con los días 1–121, en P2. En una muestra
de 3,000 pagos pesan más `centavos`, `D1`, `card6`, `card3` y el monto; dentro de la cola de 60 domina el monto
(0.45 de contribución media en escala logit, contra 0.31 de `card6`), como se espera de una cola ordenada por
probabilidad × monto. También explica los dos fraudes del día 166 de la lámina 4 y da los tres motivos principales de
cada pago de la cola de ese día. Explica al **modelo oficial**, el del veredicto y la lámina 4, no a la versión 2.

## Relación con los anexos posteriores

Este anexo corrió en paralelo a `docs/anexo_hiperparametros.md` y `docs/anexo_version2.md`, sin conocerlos.

- **Hiperparámetros de XGBoost: replicado.** Las mismas ventanas y la misma barra de adopción, con otro método (búsqueda
  aleatoria con parada temprana por pérdida logarítmica, en lugar de Optuna con el número de árboles elegido por
  dólares) y en otra plataforma, llegan a la misma conclusión: los hiperparámetros del protocolo se quedan. Una búsqueda
  bayesiana adicional, sembrada con estas 24 combinaciones y 60 pruebas nuevas, también se corrió: su top 3 ganaba
  +2.2% a +2.5% en las ventanas internas y en la confirmación dio −0.3%, −6.0% y −6.2%, así que no llegó a la prueba. No
  se incluye en el repositorio porque duplica `scripts/13_hiperparametros.py`.
- **La versión 2 contra la regla afinada.** Con las reglas iguales al dólar en las dos plataformas, la versión 2
  (`resultados/version2.json`, medida en macOS) lleva 245,312 USD en P1 y 250,710 en P2: **+60.0% y +68.2% sobre la
  regla afinada**, contra +50.9% y +80.7% sobre la regla del protocolo. Son cifras puntuales de dos corridas: no hay
  intervalo pareado porque las probabilidades diarias de la versión 2 no están en el repositorio.
- **Nada de este anexo entra a la versión 2.** Ni la regla, ni la logística, ni los hiperparámetros mejoran al modelo en
  días nuevos. Lo que aporta es evidencia: la referencia de H1 no era una regla débil, la regularización no cambia el
  torneo y el modelo oficial se puede explicar pago por pago.
