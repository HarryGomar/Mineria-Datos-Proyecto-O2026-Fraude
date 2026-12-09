# Búsqueda Optuna de XGBoost: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `scripts/13_optuna.py` busca hiperparámetros de XGBoost con TPE en las ventanas internas, confirma en 106–120
y guarda `resultados/optuna.json`.

**Architecture:** Un script, con la misma estructura que `scripts/10_optimizacion.py` (clase `Ventana`, `--rapido`,
`log`). Reutiliza `optimizacion.parada_temprana` y `evaluacion.{dinero, auc, bootstrap, contraste}` sin tocarlos.
El estudio vive en SQLite para poder reanudar.

**Tech Stack:** Python 3.12, xgboost 2.1.1, optuna 5.1.0.

**Spec:** `docs/anexo_optuna.md`

## Global Constraints

- No editar `src/revisar/optimizacion.py`, `scripts/10_optimizacion.py` ni `scripts/11_optimizacion_prueba.py`
  (huellas en `docs/anexo_optimizacion.md`).
- Nada lee días ≥ 121: `cargar(PRIMER_DIA_PRUEBA)` con `assert df["dia"].max() < PRIMER_DIA_PRUEBA`.
- Ventanas: internas `{"V1": (61, 75), "V2": (76, 90), "V3": (91, 105)}`, confirmación `(106, 120)`. En `--rapido`,
  las del 10: `{"V1": (61, 64), "V2": (65, 68), "V3": (69, 72)}`, `(73, 76)`, último día 77.
- K = 60. Parada temprana: tope 3000, paciencia 150, validación 10 días (rápido: 60, 10).
- Barra: ganancia ≥ 0.01 y mejora en ≥ 2 ventanas contra el protocolo (`XGB` de `politicas`).
- TPE: `optuna.samplers.TPESampler(seed=0, multivariate=True)`, 60 pruebas nuevas (rápido: 3). `--pruebas N`
  limita la sesión a N nuevas.
- Top 3 por total interno (sembradas incluidas). Reemplaza al protocolo solo si: pasa la barra interna, sube ≥ 1% en
  confirmación y `segundos / segundos_protocolo ≤ 1.75` (medidos en la confirmación).
- Rangos y escalas exactamente como la tabla "Espacio" del spec.
- Salidas: `resultados/optuna.json` (rápido: `optuna_rapido.json`), estudio en `PROCESADOS / "optuna.db"`
  (rápido: `optuna_rapido.db`).

## Review Focus

1. Corrida cortada a la mitad (búsqueda o confirmación) y relanzada: no repite pruebas ni candidatas terminadas, no
   vuelve a sembrar las 24 y completa hasta 60 nuevas. Una prueba cortada queda RUNNING en SQLite: al arrancar se
   marca FAIL para que no cuente.
2. Combinación sembrada fuera del espacio (por ejemplo, `reg_lambda` = 1 está dentro; `reg_alpha` = 0 está en el
   borde): `add_trial` debe aceptarlas; si alguna cae fuera, el script falla al sembrar, no en silencio.
3. Prueba que falla (excepción de xgboost): Optuna la marca FAIL, no se cuenta como terminada y el script sigue.
4. `--rapido` no debe tocar `optuna.db` ni `optuna.json` de la corrida completa.
5. Total del protocolo recalculado aquí: debe coincidir con `optimizacion.json["xgboost"]["base"]["total"]`
   (303,385.11) en esta máquina; si no, el arranque con las 24 compara con otra base.

---

### Task 1: Dependencia y esqueleto con siembra

**Files:**
- Modify: `pyproject.toml` (grupo opcional `busqueda = ["optuna==5.1.0"]`)
- Create: `scripts/13_optuna.py`

**Interfaces:**
- Produces: `espacio(trial) -> dict` (sugiere los 8 hiperparámetros con los rangos del spec; enteros para
  `max_depth`, floats para los demás); `DISTRIBUCIONES: dict[str, optuna.distributions.BaseDistribution]` con los
  mismos rangos (para `add_trial`); `sembrar(study, busqueda: list[dict]) -> int` (agrega como COMPLETE cada
  combinación de `optimizacion.json["xgboost"]["busqueda"]` con `value=total` y `user_attrs` `usd`, `arboles`,
  `auc`, `origen="aleatoria_10"`; no siembra si el estudio ya tiene pruebas con `origen="aleatoria_10"`; devuelve
  cuántas sembró).

- [ ] **Step 1:** `.venv/bin/pip install -e ".[entregables,busqueda]"`. Esperado: `python -c "import optuna;
  print(optuna.__version__)"` imprime `5.1.0`.
- [ ] **Step 2:** Escribir encabezado, argumentos (`--rapido`), constantes de Global Constraints, carga de datos,
  `Ventana` (copiar de `scripts/10_optimizacion.py:75-96` solo lo de matrices y `usd`), `espacio`, `DISTRIBUCIONES`,
  `sembrar`. Crear el estudio con `optuna.create_study(direction="maximize", sampler=..., storage=f"sqlite:///{db}",
  study_name="xgb", load_if_exists=True)`. En `--rapido`, sembrar desde `optimizacion_rapido.json` si existe, si no,
  nada.
- [ ] **Step 3:** Verificar siembra completa sin entrenar: `python scripts/13_optuna.py --solo-siembra` (bandera
  de diagnóstico que sale después de sembrar). Esperado: log `sembradas 24`; segunda corrida: `sembradas 0`, y
  `len(study.trials) == 24`. Borrar `optuna.db` después.

### Task 2: Objetivo, búsqueda y confirmación

**Files:**
- Modify: `scripts/13_optuna.py`

**Interfaces:**
- Consumes: `espacio`, `sembrar`, `Ventana` de la tarea 1; `parada_temprana(A, y, dias_tr, B, params, tope,
  paciencia, dias_validacion) -> (prob, mejor)`.
- Produces: `resultados/optuna.json` con llaves `rapido, internas, confirmacion, regla_adopcion, base` (`usd`,
  `total`, `segundos`), `pruebas` (lista: `numero, origen, params, usd, total, arboles, auc, segundos, ganancia,
  suben, adopta`; `segundos` es null en las sembradas), `top3` (números de prueba), `confirmacion_resultados`:
  `modelos` dict `xgb`, `xgb_ajustado`, `optuna_1..3` → `{usd, segundos, arboles}`; `contrastes`
  `<modelo>_vs_xgb` para los otros cuatro; `ranking` lista de las tres con `ganancia_interna, suben,
  ganancia_confirmacion, ic95, costo (múltiplo), cumple_barra, cumple_confirmacion, cumple_costo, reemplaza`.

- [ ] **Step 1:** Objetivo: para cada ventana, `parada_temprana` con `{**XGB, **espacio(trial)}` cronometrada con
  `time.perf_counter`; guardar `usd`, `arboles`, `auc`, `segundos` como `user_attrs`, `origen="optuna"`; devolver
  el total. Al arrancar, toda prueba RUNNING del estudio se pasa a FAIL. Base del protocolo calculada una vez y
  comparada con `optimizacion.json` (assert de igualdad relativa < 1e-6 en la corrida completa, Review Focus 5).
- [ ] **Step 2:** `study.optimize(objetivo, n_trials=min(faltan, args.pruebas), catch=(xgb.core.XGBoostError,
  ValueError))`, con `faltan = N - #pruebas COMPLETE con origen "optuna"`. Escribir `optuna.json` al terminar. Si
  aún faltan pruebas, log `faltan X: relanza para seguir` y salir sin confirmar.
- [ ] **Step 3:** Confirmación en 106–120 cuando ya no faltan pruebas: un modelo a la vez (`xgb`, `xgb_ajustado`,
  `optuna_1..3`), cronometrado, guardando sus puntajes en `PROCESADOS / "optuna_confirmacion.parquet"` y su entrada
  en `optuna.json` al terminar cada uno; al relanzar se salta los ya guardados. `xgb` es `XGBClassifier(**XGB)`;
  los demás, `parada_temprana`. Con los cinco: `bootstrap(S, d, yt, m, K, 1000, semilla=106)` (rápido: 50, 73),
  `contraste` y `ranking` con las tres condiciones del spec.
- [ ] **Step 4:** `python scripts/13_optuna.py --rapido`. Esperado: termina, `resultados/optuna_rapido.json` con
  `len(pruebas) == 3 + sembradas`, `confirmacion_resultados` presente.
- [ ] **Step 5:** Reanudación (Review Focus 1): borrar `optuna_rapido.*`; `--rapido --pruebas 1` → log `faltan 2`
  sin confirmación; `--rapido` → corre 2 y confirma; matar con Ctrl+C a mitad de la confirmación y relanzar →
  se salta los modelos guardados y termina con `ranking` de 3 filas.
- [ ] **Step 6:** Registrar huella: `python -c "from revisar.congelado import huella;
  print(huella('scripts/13_optuna.py'))"` y agregar la fila a la tabla de huellas de `docs/anexo_optuna.md`.

### Task 3: Corrida completa

- [ ] **Step 1:** En segundo plano, por sesiones: `python scripts/13_optuna.py [--pruebas N] >>
  datos/procesados/optuna.log 2>&1`. Total esperado: 4–5 horas más ~25 min de confirmación; log `listo optuna.json`.
- [ ] **Step 2:** Reportar al usuario la tabla de ranking (ganancia interna, confirmación con IC, costo, si
  reemplaza). Si alguna reemplaza, la ampliación del 11 es una tarea nueva (con actualización de huellas).
