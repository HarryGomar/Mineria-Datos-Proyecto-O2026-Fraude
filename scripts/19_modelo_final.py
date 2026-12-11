"""Modelo final: la versión 2 en operación.

Cada semana se entrena con todos los pagos que ya tienen etiqueta (30 días o más de antigüedad) y cada noche manda a
revisión los 60 pagos con mayor fraude esperado (probabilidad × monto). La configuración es la que adoptó la versión 2
con las reglas registradas en docs/anexo_version2.md (resultados/version2.json): F4, promedio de tres semillas y
reentrenamiento semanal, con los hiperparámetros del protocolo.

1. Una semana de operación con los datos: el modelo que opera desde el día 173 arma la cola de las noches 173 a 179.
   No es una evaluación nueva: es una de las semanas que ya midió 18_version2.py (reentrena los días 152, 159, 166,
   173 y 180), y el script comprueba que la cola atrapa exactamente los mismos dólares que esa evaluación.
2. El modelo para operar después de los datos: el que opera desde el día 183, con los pagos de los días 1 a 152.
   Se guarda en modelos/version2/ (no va al repositorio) y se comprueba que al abrirlo da las mismas probabilidades.

Uso: python scripts/19_modelo_final.py [--rapido]   (--rapido: días 1 a 76 y 50 árboles; solo prueba el código)
"""
from __future__ import annotations

import argparse
import json
import platform
import time

import numpy as np
import pandas as pd
import xgboost as xgb

from revisar.datos import cargar, verificar_fuente
from revisar.evaluacion import por_dia
from revisar.mejoras import HILOS, K
from revisar.operacion import ModeloFinal
from revisar.rutas import PROCESADOS, RAIZ, RESULTADOS

ap = argparse.ArgumentParser()
ap.add_argument("--rapido", action="store_true")
RAPIDO = ap.parse_args().rapido
SEMANA, DESPUES = (173, 179), 183
if RAPIDO:
    SEMANA, DESPUES = (70, 76), 77
SUF = "_rapido" if RAPIDO else ""
CARPETA = RAIZ / "modelos" / f"version2{SUF}"
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


V2 = json.loads((RESULTADOS / "version2.json").read_text(encoding="utf-8"))["version2"]
if not V2["semanal"]:
    raise SystemExit("La versión 2 adoptada no reentrena cada semana; este script supone que sí.")
if RAPIDO:
    V2 = {**V2, "arboles": 50}
log("configuración de la versión 2:", V2)

verificar_fuente()
df = cargar(DESPUES, vesta=True)
ini, fin = SEMANA

# 1. Una semana de operación: el modelo del día `ini` arma la cola de cada noche de la semana
t = time.time()
m = ModeloFinal.version2(V2).entrenar(df, ini)
seg_semana = time.time() - t
log("modelo que opera desde el día", ini, m.ficha, f"{seg_semana:.0f} s")
te = df[(df["dia"] >= ini) & (df["dia"] <= fin)].reset_index(drop=True)
cola = m.cola(te, K)
cola["fraude"] = te.loc[cola.index, "fraude"]
cola.to_csv(PROCESADOS / f"cola_version2{SUF}_dias{ini}-{fin}.csv", index=False)
noches = []
for dia, g in te.groupby("dia"):
    c = cola[cola["dia"] == dia]
    noches.append({"dia": int(dia), "pagos": int(len(g)), "fraudes": int(g["fraude"].sum()),
                   "usd_fraude": round(float((g["fraude"] * g["TransactionAmt"]).sum()), 2),
                   "en_cola": int(len(c)), "fraudes_en_cola": int(c["fraude"].sum()),
                   "usd_en_cola": round(float((c["fraude"] * c["TransactionAmt"]).sum()), 2)})
semana = {"dias": [ini, fin], "modelo": m.ficha, "segundos_entrenar": round(seg_semana), "noches": noches,
          "total": {k: sum(n[k] for n in noches) for k in ("pagos", "fraudes", "usd_fraude", "en_cola", "fraudes_en_cola", "usd_en_cola")}}
ev = PROCESADOS / "version2_P2.parquet"
if not RAPIDO and ev.exists():
    e = pd.read_parquet(ev)
    e = e[(e["dia"] >= ini) & (e["dia"] <= fin)]
    esperado = por_dia(e["Versión 2"].to_numpy() * e["monto"].to_numpy(), e["dia"].to_numpy(), e["fraude"].to_numpy(),
                       e["monto"].to_numpy(), K)
    semana["coincide_con_18"] = bool(np.allclose([n["usd_en_cola"] for n in noches], esperado.round(2).to_numpy(), atol=0.01))
log("semana", semana["total"], "| coincide con 18_version2.py:", semana.get("coincide_con_18"))
del m, te

# 2. El modelo para operar después de los datos: se guarda y se comprueba al abrirlo
t = time.time()
m = ModeloFinal.version2(V2).entrenar(df, DESPUES)
seg_final = time.time() - t
huellas = m.guardar(CARPETA)
muestra = df[df["dia"] == DESPUES - 1].reset_index(drop=True)
igual = bool(np.allclose(m.probabilidad(muestra), ModeloFinal.abrir(CARPETA).probabilidad(muestra), rtol=0, atol=1e-7))
log("modelo que opera desde el día", DESPUES, m.ficha, f"{seg_final:.0f} s", "| al abrirlo da lo mismo:", igual)
if not igual:
    raise SystemExit("El modelo guardado no reproduce las probabilidades.")

R = {"plataforma": platform.platform(), "hilos": HILOS, "versiones": {"xgboost": xgb.__version__},
     "version2": V2, "cupo": K, "semana": semana,
     "final": {"modelo": m.ficha, "segundos_entrenar": round(seg_final), "carpeta": str(CARPETA.relative_to(RAIZ)),
               "archivos": huellas, "reabre_igual": igual},
     "segundos": round(time.time() - T0)}
(RESULTADOS / f"modelo_final{SUF}.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
log("listo", f"modelo_final{SUF}.json")
