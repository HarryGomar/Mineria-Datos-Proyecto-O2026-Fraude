# Anexo: búsqueda bayesiana de hiperparámetros de XGBoost (Optuna)

Escrito el 7 de diciembre de 2026, antes de correr `scripts/13_optuna.py` y antes de la lectura de
`scripts/11_optimizacion_prueba.py` sobre los días 121–182.

## Por qué

La búsqueda aleatoria de `docs/anexo_optimizacion.md` probó 24 de 1,944 combinaciones. La mejor subió +1.3% en las
ventanas internas y bajó −2.1% en la confirmación. Las 10 combinaciones con tasa 0.1 salieron negativas y la
regularización alta apareció en 3 de las 4 mejores. Una búsqueda bayesiana aprovecha esas pruebas, explora valores
continuos y se concentra en las zonas prometedoras.

Este anexo no cambia el veredicto de `docs/protocolo.md`.

## Diseño

- **Ventanas.** Las de `docs/anexo_optimizacion.md`: internas 61–75, 76–90 y 91–105 (30 días de margen), confirmación
  106–120, que la búsqueda no usa.
- **Variables.** F3 con `politicas.Diseno`, igual que el modelo congelado.
- **Objetivo.** Maximizar la suma de dólares de fraude en la cola de 60 pagos por día, ordenada por probabilidad ×
  monto, en las tres ventanas.
- **Árboles.** `optimizacion.parada_temprana` sin cambios: hasta 3,000 árboles, paciencia 150, validación con los
  últimos 10 días del entrenamiento, reentrena con 10% más de árboles.
- **Barra de adopción.** La del anexo: +1% sobre el protocolo en el total de las tres ventanas y mejora en al menos
  dos de ellas.

### Espacio

| Hiperparámetro | Rango |
|---|---|
| `learning_rate` | 0.02 – 0.1, escala logarítmica |
| `max_depth` | 4 – 12, entero |
| `min_child_weight` | 1 – 100, escala logarítmica |
| `subsample` | 0.5 – 1.0 |
| `colsample_bytree` | 0.1 – 0.8 |
| `reg_lambda` | 0.1 – 200, escala logarítmica |
| `reg_alpha` | 0 – 10 |
| `gamma` | 0 – 5 |

### Búsqueda

- **Muestreador.** TPE multivariado de Optuna. Semilla = número de pruebas ya guardadas al abrir la sesión (0 en un estudio nuevo), para que una sesión retomada no repita la propuesta de la anterior.
- **Arranque.** Las 24 combinaciones de `resultados/optimizacion.json` entran como pruebas ya terminadas, con su
  total en dólares. Todas caen dentro del espacio.
- **Pruebas nuevas.** 60.
- **Por sesiones.** El estudio se guarda en `datos/procesados/optuna.db` (SQLite) al terminar cada prueba. Se puede
  cortar en cualquier momento (Ctrl+C o apagar): solo se pierde la prueba en curso, unos 5 minutos. Al relanzar,
  sigue desde la última prueba guardada hasta completar 60. `--pruebas N` limita la sesión a N pruebas nuevas.
- **Costo.** Cada prueba guarda los segundos de entrenamiento y los árboles de cada ventana. Se mide también el
  protocolo (600 árboles, sin parada temprana) con el mismo reloj.
- **Dependencia.** `optuna==5.1.0`, grupo opcional `busqueda` de `pyproject.toml`.

### Ranking y confirmación

Se confirman las **tres mejores** pruebas por total en las ventanas internas, sembradas incluidas, no solo la
primera. En los días 106–120 se miden el protocolo (`xgb`), la mejor del anexo de optimización (`xgb_ajustado`) y
las tres (`optuna_1`, `optuna_2`, `optuna_3`). Cada una se compara contra el protocolo con contrastes pareados por
bootstrap (1,000 réplicas de días, semilla 106). La confirmación de cada candidata se guarda al terminar, así que
también se puede retomar.

Para cada candidata se reporta:

| Columna | Qué es |
|---|---|
| Ganancia interna | Total de las tres ventanas contra el protocolo, y en cuántas sube |
| Ganancia en confirmación | Contra el protocolo en 106–120, con IC 95% |
| Costo | Segundos de entrenamiento en la confirmación (parada temprana + reentrenamiento) y árboles, como múltiplo del protocolo medido en la misma corrida. Las 24 sembradas no tienen tiempo propio; por eso el costo que decide es el de la confirmación. Se reporta aparte el costo del modelo final (un entrenamiento con sus árboles fijos) |

### Cuándo una mejora vale la pena

Una candidata reemplaza al protocolo solo si cumple las tres:

1. Pasa la barra de adopción en las ventanas internas.
2. Sube al menos 1% en la confirmación.
3. Su modelo final (un entrenamiento con sus árboles fijos) cuesta como máximo 1.75 veces el del protocolo. Decidido
   el 7 de diciembre, con la búsqueda ya en curso y antes de la confirmación: el costo con parada temprana entrena dos
   veces y en la corrida rápida dejaba a toda candidata en ~3×. Se sigue reportando.

Si ninguna cumple, se queda el protocolo y se reporta el ranking como evidencia de que el ajuste fino no paga.

### Prueba

Solo si alguna candidata cumple las tres condiciones, `scripts/11_optimizacion_prueba.py` agrega la mejor de ellas a
la lectura y se actualizan sus huellas en `docs/anexo_optimizacion.md`, antes de correrlo. Si ninguna cumple, el 11
corre sin cambios.

## Advertencia

Entre más combinaciones se prueban, más probable es que la mejor gane por azar. La barra y la confirmación son el
filtro. Se reporta tal como salga.

## Huellas

Registradas antes de la corrida completa. La de `scripts/13_optuna.py` se actualizó durante la búsqueda solo por el
cambio de la condición 3 (costo del modelo final); la búsqueda y la confirmación no cambian.

| Archivo | SHA-256 |
|---|---|
| `scripts/13_optuna.py` | `2144e03b2666747b1e47ffa1eb073a1177874853f606704f4927391a316f5bc1` |
