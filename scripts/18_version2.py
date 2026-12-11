"""Versión 2 final: junta lo que adoptaron 16 y 17 sobre F4 y la mide una vez en los cuatro bloques del protocolo.

Diseño en docs/anexo_version2.md, registrado en git antes de correr. Posterior a la prueba: no cambia el veredicto.
Regla para que una mejora entre a la versión 2:
- Promedio de semillas: se adoptó en desarrollo y en la prueba no pierde más de 1% en ningún mes.
- Recencia, reentrenamiento semanal e hiperparámetros: se adoptaron en desarrollo (los hiperparámetros, además,
  confirmados en los días 106–120) y su ventaja puntual en la prueba es positiva en P1 y en P2. La lectura de la prueba
  solo sirve de filtro: no es confirmatoria.
Se compara contra el modelo oficial (XGBoost con F3, semilla 0), contra F4 con el protocolo y contra la mejor regla,
todos entrenados en esta máquina, en D1 (días 61–90), D2 (91–120), P1 (121–151) y P2 (152–182).
Uso: python scripts/18_version2.py [--rapido]   (--rapido: lee los resultados _rapido y no lee la prueba)
"""
from __future__ import annotations

import argparse
import json
import platform
import time

import numpy as np
import pandas as pd
import xgboost as xgb

from revisar.datos import bloque, cargar, verificar_fuente
from revisar.evaluacion import bootstrap, contraste, dinero, por_dia
from revisar.mejoras import ARBOLES, HILOS, PROTOCOLO, Bloque
from revisar.politicas import reglas
from revisar.rutas import PROCESADOS, RESULTADOS

ap = argparse.ArgumentParser()
ap.add_argument("--rapido", action="store_true")
RAPIDO = ap.parse_args().rapido
K, REPLICAS, TOLERANCIA_SEMILLAS = 60, 1000, -0.01
BLOQUES = {"D1": (61, 90), "D2": (91, 120), "P1": (121, 151), "P2": (152, 182)}
DIA, ARB = 183, ARBOLES
if RAPIDO:
    BLOQUES, DIA, ARB, REPLICAS = {"D1": (61, 64), "D2": (65, 68), "P1": (69, 72), "P2": (73, 76)}, 77, 50, 50
SUF = "_rapido" if RAPIDO else ""
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


PR = json.loads((RESULTADOS / f"proceso_F4{SUF}.json").read_text(encoding="utf-8"))
HP = json.loads((RESULTADOS / f"hiperparametros_semillas_F4{SUF}.json").read_text(encoding="utf-8"))
dec, et, pp = PR["decision"], PR["decision"]["etapas"], PR["prueba"]
n_sem = len(PR["diseno"]["semillas"])
prot, prom, rec = "Protocolo (semilla 0)", f"Promedio de {n_sem} semillas", f"Recencia, vida media {et['recencia']['mejor_vida_media']} días"
rel = lambda par: [pp[x]["contrastes"][f"{par[0]} vs {par[1]}"]["rel"] for x in pp]  # noqa: E731

entra = {}
entra["semillas"] = bool(et["semillas"]["adopta"] and min(rel((prom, prot))) >= TOLERANCIA_SEMILLAS)
base = prom if entra["semillas"] else prot
entra["recencia"] = bool(et["recencia"]["adopta"] and min(rel((rec, prom if et["semillas"]["adopta"] else prot))) > 0)
previa = rec if et["recencia"]["adopta"] else (prom if et["semillas"]["adopta"] else prot)
entra["semanal"] = bool(et["semanal"]["adopta"] and min(rel(("Semanal", previa))) > 0)
hp_rel = [HP["prueba"][x]["contraste"]["rel"] for x in HP["prueba"]]
entra["hiperparametros"] = bool(HP["busqueda"]["adopta"] and HP["confirmacion"]["confirmado"] and min(hp_rel) > 0)
SEM = dec["semillas"] if entra["semillas"] else [0]
VIDA = et["recencia"]["mejor_vida_media"] if entra["recencia"] else None
PARAMS, N_ARB = (HP["busqueda"]["mejor"]["params"], HP["busqueda"]["mejor"]["arboles"]) if entra["hiperparametros"] else (PROTOCOLO, ARB)
log("entra a la versión 2:", entra, "| semillas", SEM, "vida media", VIDA)

verificar_fuente()
df = cargar(DIA, vesta=True)
out = {}
for b, (ini, fin) in BLOQUES.items():
    tr, te = bloque(df, ini, fin)
    regla = reglas(tr, te)["R_segmento"]
    del tr, te
    f3 = Bloque(df, ini, fin, "F3")
    P = {"Oficial: XGBoost F3": f3.mensual(PROTOCOLO, ARB, [0])[0]}
    f3.liberar()
    f4 = Bloque(df, ini, fin, "F4")
    P["F4 con el protocolo"] = f4.mensual(PROTOCOLO, ARB, [0])[0]
    if entra["semanal"]:
        f4.liberar()
        P["Versión 2"] = f4.semanal(PARAMS, N_ARB, SEM, VIDA)
    else:
        P["Versión 2"] = np.mean(f4.mensual(PARAMS, N_ARB, SEM, VIDA), axis=0)
    P["Mejor regla"] = regla
    Sc = {n: p * f4.m for n, p in P.items()}
    usd = {n: dinero(s, f4.d, f4.yt, f4.m, K) for n, s in Sc.items()}
    rep = bootstrap(Sc, f4.d, f4.yt, f4.m, K, REPLICAS, semilla=ini)
    dias = {n: por_dia(s, f4.d, f4.yt, f4.m, K) for n, s in Sc.items()}
    pares = [("Versión 2", "Oficial: XGBoost F3"), ("Versión 2", "F4 con el protocolo"), ("F4 con el protocolo", "Oficial: XGBoost F3"),
             ("Versión 2", "Mejor regla"), ("Oficial: XGBoost F3", "Mejor regla")]
    out[b] = {"dias": [ini, fin], "usd": usd,
              "contrastes": {f"{a} vs {c}": {**contraste(rep, a, c, usd), "dias_gana": int((dias[a] > dias[c]).sum())} for a, c in pares}}
    if b.startswith("P"):
        pd.DataFrame({"dia": f4.d, "fraude": f4.yt, "monto": f4.m, **P}).to_parquet(PROCESADOS / f"version2{SUF}_{b}.parquet", index=False)
    log(b, {n: round(u) for n, u in usd.items()})
    del f3, f4, P

R = {"plataforma": platform.platform(), "hilos": HILOS, "versiones": {"xgboost": xgb.__version__},
     "entra": entra, "version2": {"conjunto": "F4", "semillas": SEM, "vida_media": VIDA, "semanal": entra["semanal"],
                                  "params": PARAMS, "arboles": N_ARB},
     "bloques": out, "segundos": round(time.time() - T0)}
(RESULTADOS / f"version2{SUF}.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
log("listo", f"version2{SUF}.json")
