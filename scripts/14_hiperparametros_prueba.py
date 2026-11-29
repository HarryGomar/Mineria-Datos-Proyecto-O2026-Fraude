"""Lectura posterior de la prueba con los hiperparámetros que eligió scripts/13_hiperparametros.py. Corre una vez.

Diseño de la prueba congelada: P1 = días 121–151 (entrena con 1–90) y P2 = días 152–182 (entrena con 1–121). La prueba
ya se había abierto, así que esta lectura no es confirmatoria y no cambia el veredicto del protocolo. Los dólares
cambian con la máquina: el modelo del protocolo se vuelve a entrenar aquí y la comparación principal es contra él;
también se reporta la cifra publicada en resultados/prueba.json.
Se niega a correr si su salida ya existe o si las huellas registradas en docs/anexo_hiperparametros.md no coinciden.
Uso: python scripts/14_hiperparametros_prueba.py
"""
from __future__ import annotations

import json
import os
import platform
import re
import time

import pandas as pd
import xgboost as xgb
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier

from revisar.congelado import huella
from revisar.datos import bloque, cargar, verificar_fuente
from revisar.evaluacion import auc, bootstrap, contraste, dinero, por_dia
from revisar.politicas import MLP, RF, XGB, Diseno, reglas
from revisar.rutas import PROCESADOS, RAIZ, RESULTADOS

K, REPLICAS, LOGIT_C, REGLA = 60, 1000, 0.003, "R_segmento"
PERIODOS = {"P1": (121, 151), "P2": (152, 182)}
DISENO = RAIZ / "docs" / "anexo_hiperparametros.md"
REGISTRADOS = ["scripts/13_hiperparametros.py", "scripts/14_hiperparametros_prueba.py"]
ENTRADA, SALIDA = RESULTADOS / "hiperparametros.json", RESULTADOS / "hiperparametros_prueba.json"
HILOS = os.cpu_count()
FIJOS_XGB = {"tree_method": "hist", "eval_metric": "logloss", "random_state": XGB["random_state"], "n_jobs": HILOS}
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


if SALIDA.exists():
    raise SystemExit(f"{SALIDA.name} ya existe: la lectura posterior de la prueba se corre una sola vez.")
registradas = dict(re.findall(r"\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|", DISENO.read_text(encoding="utf-8")))
distintas = [a for a in REGISTRADOS if registradas.get(a) != huella(a)]
if distintas:
    raise SystemExit(f"El código cambió después de registrar el diseño: {distintas}")
verificar_fuente()
H = json.loads(ENTRADA.read_text(encoding="utf-8"))
PUB = json.loads((RESULTADOS / "prueba.json").read_text(encoding="utf-8"))
FINAL = json.loads((RESULTADOS / "desarrollo_seleccion.json").read_text(encoding="utf-8"))["final"]
PROT, CAND = H["protocolo"], H["xgb"]["mejor"]


def red_params(p: dict) -> dict:
    return {**p, "hidden_layer_sizes": tuple(p["hidden_layer_sizes"])}


df = cargar(183)
log("datos", df.shape, "ajustado", CAND["params"], CAND["arboles"], "árboles")
R = {"plataforma": platform.platform(), "procesador": platform.processor(), "hilos": HILOS,
     "versiones": {"python": platform.python_version(), "xgboost": xgb.__version__},
     "entrada": {"archivo": ENTRADA.name, "huella": huella(f"resultados/{ENTRADA.name}")}}
for per, (ini, fin) in PERIODOS.items():
    tr, te = bloque(df, ini, fin)
    dis = Diseno(tr, "F3")
    A, B = dis.matriz(tr), dis.matriz(te)
    y = tr["fraude"].to_numpy()
    yt, d, m = te["fraude"].to_numpy(), te["dia"].to_numpy(), te["TransactionAmt"].to_numpy(float)

    def arboles_xgb(params: dict, n: int):
        return xgb.XGBClassifier(**FIJOS_XGB, **params, n_estimators=int(n)).fit(A, y).predict_proba(B)[:, 1]

    def bosque(params: dict):
        rf = RandomForestClassifier(**{**RF, **params, "n_jobs": HILOS})
        return rf.fit(dis.nativa(tr), y).predict_proba(dis.nativa(te))[:, 1]

    def red(params: dict):
        return MLPClassifier(**{**MLP, **red_params(params)}).fit(A, y).predict_proba(B)[:, 1]

    P = {"XGB protocolo": arboles_xgb(PROT["params"], PROT["arboles"]),
         "XGB ajustado": arboles_xgb(CAND["params"], CAND["arboles"])}
    log(per, "XGBoost listo")
    P |= {"Bosque protocolo": bosque(H["bosque"]["protocolo"]["params"]), "Bosque ajustado": bosque(H["bosque"]["mejor"]["params"])}
    log(per, "bosque listo")
    P |= {"Red protocolo": red(H["red"]["protocolo"]["params"]), "Red ajustada": red(H["red"]["mejor"]["params"]),
          "Logística": LogisticRegression(C=LOGIT_C, max_iter=3000).fit(A, y).predict_proba(B)[:, 1],
          "Regla": reglas(tr, te)[REGLA]}
    S = {n: p * m for n, p in P.items()}
    usd = {n: dinero(s, d, yt, m, K) for n, s in S.items()}
    rep = bootstrap(S, d, yt, m, K, REPLICAS, semilla=ini)
    diario = {n: por_dia(s, d, yt, m, K) for n, s in S.items()}
    pares = [("XGB ajustado", "XGB protocolo"), ("XGB ajustado", "Regla"), ("XGB ajustado", "Logística"),
             ("XGB protocolo", "Regla"), ("XGB protocolo", "Logística"), ("Bosque ajustado", "XGB ajustado"),
             ("Red ajustada", "XGB ajustado"), ("Bosque ajustado", "Bosque protocolo"), ("Red ajustada", "Red protocolo")]
    R[per] = {"dias": [ini, fin], "entrenamiento": len(tr), "pagos": len(te), "usd": usd,
              "publicado": {"XGB": PUB[per]["usd"][FINAL], "Regla": PUB[per]["usd"][REGLA]},
              "auc": {n: auc(yt, p) for n, p in P.items()},
              "contrastes": {f"{a} vs {b}": {**contraste(rep, a, b, usd), "dias_gana": int((diario[a] > diario[b]).sum())}
                             for a, b in pares}}
    pd.DataFrame({"dia": d, "fraude": yt, "monto": m, **P}).to_parquet(PROCESADOS / f"hiperparametros_prueba_{per}.parquet",
                                                                        index=False)
    c = R[per]["contrastes"]["XGB ajustado vs XGB protocolo"]
    log(per, {n: round(u) for n, u in usd.items()}, f"ajustado vs protocolo {c['rel']:+.3f}", [round(x, 3) for x in c["rel_ic95"]])
    del A, B
R["segundos"] = round(time.time() - T0)
SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
log("listo", SALIDA.name)
