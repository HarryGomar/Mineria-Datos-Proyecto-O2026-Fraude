# No hacer pull request de esta rama

Esta rama **no debe fusionarse** con el repositorio del equipo ni con ninguna de sus ramas. Existe solo como
**evidencia de la participación de Andre Gorostieta en el proyecto**, por si el profesor la pide.

## Qué contiene

Parte de la rama `mejoras-modelo-2` (versión 2 del modelo, de Regina Cabral) y agrega encima un anexo propio, corrido
del 29 de noviembre al 7 de diciembre de 2026:

| Archivo | Qué es |
|---|---|
| `docs/anexo_optimizacion.md` | Diseño registrado antes de correr, huellas y resultado del anexo |
| `scripts/20_optimizacion.py` | Regla afinada (14 llaves, suavizado, ventana), Ridge/Lasso/Elastic Net y búsqueda aleatoria de XGBoost, días 1–120 |
| `scripts/21_optimizacion_prueba.py` | Lectura única de la prueba (días 121–182) |
| `scripts/22_shap.py` | Explicaciones SHAP del modelo oficial en P2 |
| `src/revisar/optimizacion.py`, `src/revisar/svg_optimizacion.py` | Funciones del anexo y sus figuras (no conectadas a la presentación) |
| `resultados/optimizacion.json`, `optimizacion_prueba.json`, `shap.json` | Resultados |
| `evidencia_optuna/` | Búsqueda bayesiana de XGBoost con Optuna (diseño, plan, script y resultado); duplica `scripts/13_hiperparametros.py`, por eso queda aparte |

## Por qué no se fusiona

Ninguna parte mejora a la versión 2 en días nuevos: la regla afinada empata con la del protocolo en la prueba (+0.4%
en los dos meses), Lasso y Elastic Net empatan con Ridge y los hiperparámetros ajustados no suben. Fusionarla agregaría
scripts, resultados y un anexo que compiten con los entregables del equipo sin cambiar ninguna conclusión. El detalle
está en `docs/anexo_optimizacion.md`, secciones "Resultado" y "Relación con los anexos posteriores".
