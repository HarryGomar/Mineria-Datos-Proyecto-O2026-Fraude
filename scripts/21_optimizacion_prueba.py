"""Lectura posterior de la prueba: las configuraciones que eligió scripts/20_optimizacion.py, medidas una sola vez en
los días 121–182 con el diseño de la prueba (P1: 121–151, P2: 152–182; 30 días de margen).

No cambia el veredicto de docs/protocolo.md. docs/anexo_optimizacion.md registra, antes de correr la búsqueda, las
huellas de este código, de scripts/20_optimizacion.py y de src/revisar/optimizacion.py. Se niega a correr dos veces.
Primero reproduce el modelo, la regla y la logística congelados y compara sus dólares con resultados/prueba.json.

Uso: python scripts/21_optimizacion_prueba.py [--rapido]   (--rapido: ventanas de desarrollo en lugar de la prueba)
"""
from __future__ import annotations

import argparse
import json
import re
import time

import numpy as np
import pandas as pd
import xgboost as xgb

from revisar.congelado import huella
from revisar.datos import bloque, cargar, verificar_fuente
from revisar.evaluacion import auc, bootstrap, contraste, dinero, por_dia
from revisar.optimizacion import logistica, parada_temprana, puntaje_regla
from revisar.politicas import XGB, Diseno, reglas
from revisar.rutas import PROCESADOS, RAIZ, RESULTADOS

ap = argparse.ArgumentParser()
ap.add_argument("--rapido", action="store_true")
RAPIDO = ap.parse_args().rapido

ANEXO = RAIZ / "docs" / "anexo_optimizacion.md"
HUELLAS = ["src/revisar/optimizacion.py", "scripts/20_optimizacion.py", "scripts/21_optimizacion_prueba.py"]
registradas = dict(re.findall(r"\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|", ANEXO.read_text(encoding="utf-8")))
distintas = [r for r in HUELLAS if registradas.get(r) != huella(r)]
if distintas:
    raise SystemExit(f"El código no coincide con las huellas de docs/anexo_optimizacion.md: {distintas}")

SEL = json.loads((RESULTADOS / ("optimizacion_rapido.json" if RAPIDO else "optimizacion.json")).read_text(encoding="utf-8"))
assert SEL["rapido"] == RAPIDO and SEL["xgboost"]["completa"]
SALIDA = RESULTADOS / ("optimizacion_prueba_rapido.json" if RAPIDO else "optimizacion_prueba.json")
if SALIDA.exists() and not RAPIDO:
    raise SystemExit("La lectura ya corrió: la prueba se lee una sola vez.")
K, REPLICAS = 60, 1000
PERIODOS, ULTIMO = {"P1": (121, 151), "P2": (152, 182)}, 183
PROTOCOLO_XGB, TOPE, PACIENCIA, SATURA = dict(XGB), 3000, 150, 300
if RAPIDO:
    PERIODOS, ULTIMO, REPLICAS = {"P1": (91, 94), "P2": (95, 98)}, 99, 50
    PROTOCOLO_XGB["n_estimators"], TOPE, PACIENCIA, SATURA = 25, 60, 10, 30
CONGELADO = None if RAPIDO else json.loads((RESULTADOS / "prueba.json").read_text(encoding="utf-8"))
REGLAS = {f"regla_{f}": SEL["regla"]["familias"][f]["final"]["configuracion"] for f in ("segmento", "todas")}
LOGITS = {f"logit_{p}": SEL["logistica"]["mejor_por_penalizacion"][p] for p in ("ridge", "elastic", "lasso")}
MX = SEL["xgboost"]["mejor"]
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


verificar_fuente()
df = cargar(ULTIMO)
log("datos", df.shape, "reglas", REGLAS, "logísticas", {k: (v["penalizacion"], v["C"]) for k, v in LOGITS.items()},
    "xgb", MX["params"])
R = {"seleccion_10": huella(f"resultados/{'optimizacion_rapido' if RAPIDO else 'optimizacion'}.json"), "reglas": REGLAS,
     "logisticas": {k: dict(penalizacion=v["penalizacion"], C=v["C"]) for k, v in LOGITS.items()}, "xgb": MX["params"],
     "adopciones": {"regla_segmento": SEL["regla"]["familias"]["segmento"]["final"]["contra_protocolo"],
                    "regla_todas": SEL["regla"]["familias"]["todas"]["final"]["contra_protocolo"],
                    "logistica": SEL["logistica"]["contra_protocolo"], "xgb": SEL["xgboost"]["contra_protocolo"]}}
for per, (ini, fin) in PERIODOS.items():
    tr, te = bloque(df, ini, fin)
    dis = Diseno(tr, "F3")
    A, B = dis.matriz(tr), dis.matriz(te)
    y, yt = tr["fraude"].to_numpy(), te["fraude"].to_numpy()
    m, d = te["TransactionAmt"].to_numpy(float), te["dia"].to_numpy()
    P = {"xgb": xgb.XGBClassifier(**PROTOCOLO_XGB).fit(A, y).predict_proba(B)[:, 1]}
    P["xgb_ajustado"] = parada_temprana(A, y, tr["dia"].to_numpy(), B, {**PROTOCOLO_XGB, **MX["params"]}, TOPE, PACIENCIA)[0]
    activas = {}
    P["logit"] = logistica(A, y, B, 0.003, "ridge")[0]
    for n, v in LOGITS.items():
        P[n], coef, _, _ = logistica(A, y, B, v["C"], v["penalizacion"], SATURA)
        activas[n] = int((np.abs(coef) > 0).sum())
    log(per, "modelos listos")
    S = {n: p * m for n, p in P.items()}
    S["regla"] = reglas(tr, te)["R_segmento"] * m
    for n, c in REGLAS.items():
        S[n] = puntaje_regla(tr, te, c)
    usd = {n: dinero(s, d, yt, m, K) for n, s in S.items()}
    rep = bootstrap(S, d, yt, m, K, REPLICAS, semilla=int(ini))
    pares = [("xgb", "regla"), ("xgb", "regla_segmento"), ("xgb", "regla_todas"), ("regla_segmento", "regla"),
             ("regla_todas", "regla"), ("xgb", "logit"), ("xgb", "logit_ridge"), ("xgb", "logit_elastic"),
             ("xgb", "logit_lasso"), ("logit_lasso", "logit"), ("logit_elastic", "logit"), ("xgb_ajustado", "xgb")]
    C = {f"{a}_vs_{b}": contraste(rep, a, b, usd) for a, b in pares}
    diario = pd.DataFrame({n: por_dia(S[n], d, yt, m, K) for n in ("xgb", "regla_segmento", "regla_todas")})
    R[per] = dict(dias=[ini, fin], usd=usd, contrastes=C, usd_fraude=float((yt * m).sum()),
                  auc={n: auc(yt, p) for n, p in P.items()}, columnas_activas=activas, columnas=len(dis.nombres),
                  dias_gana={n: int((diario["xgb"] > diario[n]).sum()) for n in ("regla_segmento", "regla_todas")},
                  n_dias=int(len(diario)))
    if CONGELADO:
        cu = CONGELADO[per]["usd"]
        R[per]["reproduce"] = {"xgb": [usd["xgb"], cu["XGB|F3"]], "regla": [usd["regla"], cu["R_segmento"]],
                               "logit": [usd["logit"], cu["LOGIT_C0.003|F3"]]}
    pd.DataFrame({"dia": d, "fraude": yt, "monto": m, **{n: np.asarray(s, float) for n, s in S.items()}}).to_parquet(
        PROCESADOS / f"optimizacion_puntajes_{per}{'_rapido' if RAPIDO else ''}.parquet", index=False)
    log(per, {n: round(u) for n, u in usd.items()}, {k: f"{v['rel']:+.3f}" for k, v in C.items()}, R[per].get("reproduce", ""))
SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
log("listo", SALIDA.name)
