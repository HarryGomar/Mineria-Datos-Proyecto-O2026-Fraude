"""Ajuste de hiperparámetros sobre F3 con validación cruzada temporal. Solo desarrollo: no lee el día 121 en adelante.

Diseño fijado en docs/anexo_hiperparametros.md antes de correr. Es posterior a la prueba congelada y no cambia el
protocolo ni su veredicto: el resultado principal sigue siendo XGBoost con F3 y los hiperparámetros del protocolo.

- Ventanas internas con origen móvil (las del anexo de variables): días 61–75, 76–90 y 91–105; cada una entrena con
  los días anteriores a su inicio menos 30. Confirmación en los días 106–120, que la búsqueda no usa.
- XGBoost: búsqueda bayesiana con Optuna (muestreador TPE y poda por la mediana), 60 combinaciones; la primera es la
  del protocolo. El número de árboles se elige por dólares: cada combinación entrena una vez y se mide en diez cortes.
- Bosque aleatorio y red: rejillas pequeñas en las mismas ventanas, para saber si el orden del torneo cambia cuando
  todos los modelos se ajustan.
- Regla de adopción (la del anexo de variables): +1% en el total de las tres ventanas y mejora en al menos dos.
Métrica: dólares de fraude en la cola de 60 por día, ordenada por probabilidad × monto.

Uso: python scripts/13_hiperparametros.py [--rapido]   (--rapido: ventanas cortas y modelos chicos, para probar el código)
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import time

import numpy as np
import optuna
import pandas as pd
import sklearn
import xgboost as xgb
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier

from revisar.datos import PRIMER_DIA_PRUEBA, bloque, cargar, verificar_fuente
from revisar.evaluacion import auc, bootstrap, contraste, dinero, por_dia
from revisar.politicas import MLP, RF, XGB, Diseno, reglas
from revisar.rutas import PROCESADOS, RESULTADOS

ap = argparse.ArgumentParser()
ap.add_argument("--rapido", action="store_true")
RAPIDO = ap.parse_args().rapido

K, REPLICAS, MARGEN = 60, 1000, 30
INTERNAS = {"V1": (61, 75), "V2": (76, 90), "V3": (91, 105)}
CONFIRMA = (106, 120)
ULTIMO_DIA = PRIMER_DIA_PRUEBA
HILOS = os.cpu_count()
MIN_GANANCIA, MIN_VENTANAS = 0.01, 2
COMBINACIONES, SEMILLA, PODA_INICIO = 60, 0, 10
# Árboles máximos según la tasa de aprendizaje (tasa × árboles ≈ constante), medidos en diez cortes
ARBOLES_POR_TASA, MIN_ARBOLES, MAX_ARBOLES, CORTES = 60, 300, 3000, 10
PROTOCOLO_ARBOLES = XGB["n_estimators"]
PROTOCOLO_XGB = {"learning_rate": XGB["learning_rate"], "max_depth": XGB["max_depth"], "min_child_weight": 1.0,
                 "subsample": XGB["subsample"], "colsample_bytree": XGB["colsample_bytree"], "reg_lambda": 1.0}
FIJOS_XGB = {"tree_method": "hist", "eval_metric": "logloss", "random_state": XGB["random_state"], "n_jobs": HILOS}
RF_ARBOLES = RF["n_estimators"]
PROTOCOLO_RF = {"max_features": RF["max_features"], "min_samples_leaf": RF["min_samples_leaf"]}
REJILLA_RF = [{"max_features": f, "min_samples_leaf": h} for f in (0.1, 0.3, 0.5) for h in (1, 5, 20)]
PROTOCOLO_MLP = {"hidden_layer_sizes": MLP["hidden_layer_sizes"], "alpha": MLP["alpha"], "max_iter": MLP["max_iter"]}
REJILLA_MLP = [{"hidden_layer_sizes": c, "alpha": a, "max_iter": 200} for c in ((64, 32), (128, 64)) for a in (1e-4, 1e-3, 1e-2)]
LOGIT_C, REGLA = 0.003, "R_segmento"
if RAPIDO:
    INTERNAS, CONFIRMA, ULTIMO_DIA = {"V1": (61, 64), "V2": (65, 68), "V3": (69, 72)}, (73, 76), 77
    COMBINACIONES, PODA_INICIO, REPLICAS = 4, 2, 50
    MIN_ARBOLES, MAX_ARBOLES, PROTOCOLO_ARBOLES, RF_ARBOLES = 50, 100, 100, 20
    REJILLA_RF = [REJILLA_RF[0], PROTOCOLO_RF]
    PROTOCOLO_MLP = {**PROTOCOLO_MLP, "max_iter": 2}
    REJILLA_MLP = [{**REJILLA_MLP[0], "max_iter": 2}]
SALIDA = RESULTADOS / ("hiperparametros_rapido.json" if RAPIDO else "hiperparametros.json")
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


def arboles(tasa: float) -> tuple[int, np.ndarray]:
    n_max = int(np.clip(round(ARBOLES_POR_TASA / tasa / CORTES) * CORTES, MIN_ARBOLES, MAX_ARBOLES))
    return n_max, np.linspace(n_max / CORTES, n_max, CORTES).round().astype(int)


class Ventana:
    """Entrenamiento (días < inicio − 30) y evaluación (inicio a fin) con la matriz de diseño de F3."""

    def __init__(self, ini: int, fin: int):
        self.tr, self.te = bloque(df, ini, fin, MARGEN)
        self.dis = Diseno(self.tr, "F3")
        self.A, self.B = self.dis.matriz(self.tr), self.dis.matriz(self.te)
        self.y = self.tr["fraude"].to_numpy()
        self.yt, self.d = self.te["fraude"].to_numpy(), self.te["dia"].to_numpy()
        self.m = self.te["TransactionAmt"].to_numpy(float)

    def usd(self, p: np.ndarray) -> float:
        return dinero(p * self.m, self.d, self.yt, self.m, K)

    def xgb_cortes(self, params: dict, n_max: int, cortes: np.ndarray) -> np.ndarray:
        mod = xgb.XGBClassifier(**FIJOS_XGB, **params, n_estimators=n_max).fit(self.A, self.y)
        return np.array([self.usd(mod.predict_proba(self.B, iteration_range=(0, int(k)))[:, 1]) for k in cortes])

    def xgb(self, params: dict, n: int) -> np.ndarray:
        return xgb.XGBClassifier(**FIJOS_XGB, **params, n_estimators=int(n)).fit(self.A, self.y).predict_proba(self.B)[:, 1]

    def rf(self, params: dict) -> np.ndarray:
        bosque = RandomForestClassifier(**{**RF, **params, "n_estimators": RF_ARBOLES, "n_jobs": HILOS})
        return bosque.fit(self.dis.nativa(self.tr), self.y).predict_proba(self.dis.nativa(self.te))[:, 1]

    def mlp(self, params: dict) -> np.ndarray:
        return MLPClassifier(**{**MLP, **params}).fit(self.A, self.y).predict_proba(self.B)[:, 1]


verificar_fuente()
df = cargar(ULTIMO_DIA)
assert df["dia"].max() < PRIMER_DIA_PRUEBA
V = {n: Ventana(*r) for n, r in INTERNAS.items()}
log("ventanas", {n: (len(v.tr), len(v.te)) for n, v in V.items()}, "hilos", HILOS)

# 1 · El protocolo, entrenado en esta máquina: la base de todas las comparaciones
base = {n: v.usd(v.xgb(PROTOCOLO_XGB, PROTOCOLO_ARBOLES)) for n, v in V.items()}
log("protocolo", {n: round(u) for n, u in base.items()}, round(sum(base.values())))

# 2 · XGBoost: búsqueda bayesiana; el número de árboles se elige por dólares en diez cortes
optuna.logging.set_verbosity(optuna.logging.WARNING)
estudio = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=SEMILLA),
                              pruner=optuna.pruners.MedianPruner(n_startup_trials=PODA_INICIO, n_warmup_steps=1))
estudio.enqueue_trial(PROTOCOLO_XGB)


def objetivo(trial: optuna.Trial) -> float:
    t = time.time()
    params = {"learning_rate": trial.suggest_float("learning_rate", 0.02, 0.2, log=True),
              "max_depth": trial.suggest_int("max_depth", 3, 12),
              "min_child_weight": trial.suggest_float("min_child_weight", 1.0, 100.0, log=True),
              "subsample": trial.suggest_float("subsample", 0.5, 1.0),
              "colsample_bytree": trial.suggest_float("colsample_bytree", 0.2, 1.0),
              "reg_lambda": trial.suggest_float("reg_lambda", 0.1, 100.0, log=True)}
    n_max, cortes = arboles(params["learning_rate"])
    acum, por_ventana = np.zeros(len(cortes)), {}
    for i, (n, v) in enumerate(V.items()):
        por_ventana[n] = v.xgb_cortes(params, n_max, cortes)
        acum += por_ventana[n]
        trial.report(float(acum.max()), i)
        if i < len(V) - 1 and trial.should_prune():
            log("combinación", trial.number, "podada tras", n)
            raise optuna.TrialPruned()
    j = int(np.argmax(acum))
    trial.set_user_attr("arboles", int(cortes[j]))
    trial.set_user_attr("ventanas", {n: float(u[j]) for n, u in por_ventana.items()})
    trial.set_user_attr("curva", {"cortes": cortes.tolist(), "usd": acum.tolist()})
    trial.set_user_attr("segundos", round(time.time() - t, 1))
    log("combinación", trial.number, {k: round(v, 3) for k, v in params.items()}, int(cortes[j]), "árboles", round(acum[j]))
    return float(acum[j])


estudio.optimize(objetivo, n_trials=COMBINACIONES)
combinaciones = [{"numero": t.number, "estado": t.state.name, "params": t.params, "usd": t.value, **t.user_attrs}
                 for t in estudio.trials]
mejor = estudio.best_trial
cand = {"params": mejor.params, "arboles": mejor.user_attrs["arboles"], "usd": mejor.value,
        "ventanas": mejor.user_attrs["ventanas"]}
ganancia = cand["usd"] / sum(base.values()) - 1
suben = int(sum(cand["ventanas"][n] > base[n] for n in V))
adopta = bool(ganancia >= MIN_GANANCIA and suben >= MIN_VENTANAS)
protocolo_arboles = estudio.trials[0].user_attrs.get("arboles")
log("mejor", cand["params"], cand["arboles"], "árboles", f"{ganancia:+.3f}", suben, "adopta" if adopta else "no adopta")

# 3 · Bosque aleatorio y red: rejillas pequeñas en las mismas ventanas
def rejilla(nombre: str, configs: list[dict], ajustar) -> list[dict]:
    filas = []
    for c in configs:
        u = {n: v.usd(ajustar(v, c)) for n, v in V.items()}
        filas.append({"params": c, "usd": sum(u.values()), "ventanas": u})
        log(nombre, c, round(sum(u.values())))
    return filas


rf = rejilla("bosque", REJILLA_RF, Ventana.rf)
mlp_base = rejilla("red del protocolo", [PROTOCOLO_MLP], Ventana.mlp)[0]
mlp = rejilla("red", REJILLA_MLP, Ventana.mlp)
mejor_rf, mejor_mlp = max(rf, key=lambda f: f["usd"]), max(mlp + [mlp_base], key=lambda f: f["usd"])
rf_base = next(f for f in rf if f["params"] == PROTOCOLO_RF)

# 4 · Confirmación en días que la búsqueda no usó
for v in V.values():
    v.A = v.B = None
C = Ventana(*CONFIRMA)
log("confirmación", len(C.tr), len(C.te))
P = {"XGB protocolo": C.xgb(PROTOCOLO_XGB, PROTOCOLO_ARBOLES),
     "XGB ajustado": C.xgb(cand["params"], cand["arboles"]),
     "Bosque protocolo": C.rf(PROTOCOLO_RF), "Bosque ajustado": C.rf(mejor_rf["params"]),
     "Red protocolo": C.mlp(PROTOCOLO_MLP), "Red ajustada": C.mlp(mejor_mlp["params"]),
     "Logística": LogisticRegression(C=LOGIT_C, max_iter=3000).fit(C.A, C.y).predict_proba(C.B)[:, 1],
     "Regla": reglas(C.tr, C.te)[REGLA]}
S = {n: p * C.m for n, p in P.items()}
usd_c = {n: dinero(s, C.d, C.yt, C.m, K) for n, s in S.items()}
rep = bootstrap(S, C.d, C.yt, C.m, K, REPLICAS, semilla=CONFIRMA[0])
pares = [("XGB ajustado", "XGB protocolo"), ("Bosque ajustado", "XGB ajustado"), ("Red ajustada", "XGB ajustado"),
         ("Bosque ajustado", "Bosque protocolo"), ("Red ajustada", "Red protocolo"),
         ("XGB ajustado", "Logística"), ("XGB ajustado", "Regla")]
diario = {n: por_dia(s, C.d, C.yt, C.m, K) for n, s in S.items()}
contrastes = {f"{a} vs {b}": {**contraste(rep, a, b, usd_c), "dias_gana": int((diario[a] > diario[b]).sum())}
              for a, b in pares}
c0 = contrastes["XGB ajustado vs XGB protocolo"]
confirmado = bool(c0["rel"] > 0 and c0["rel_ic95"][0] > 0)
log("confirmación", {n: round(u) for n, u in usd_c.items()}, f"ajustado vs protocolo {c0['rel']:+.3f}",
    [round(x, 3) for x in c0["rel_ic95"]], "confirmado" if confirmado else "no confirmado")
pd.DataFrame({"dia": C.d, "fraude": C.yt, "monto": C.m, **P}).to_parquet(
    PROCESADOS / ("hiperparametros_confirmacion_rapido.parquet" if RAPIDO else "hiperparametros_confirmacion.parquet"),
    index=False)

R = {"plataforma": platform.platform(), "procesador": platform.processor(), "hilos": HILOS,
     "versiones": {"python": platform.python_version(), "xgboost": xgb.__version__, "sklearn": sklearn.__version__,
                   "optuna": optuna.__version__},
     "diseno": {"ventanas": INTERNAS, "confirmacion": CONFIRMA, "margen": MARGEN, "K": K, "combinaciones": COMBINACIONES,
                "semilla": SEMILLA, "regla": {"min_ganancia": MIN_GANANCIA, "min_ventanas": MIN_VENTANAS},
                "arboles": {"por_tasa": ARBOLES_POR_TASA, "min": MIN_ARBOLES, "max": MAX_ARBOLES, "cortes": CORTES},
                "rejilla_rf": REJILLA_RF, "rejilla_mlp": REJILLA_MLP},
     "protocolo": {"params": PROTOCOLO_XGB, "arboles": PROTOCOLO_ARBOLES, "ventanas": base, "usd": sum(base.values()),
                   "arboles_elegidos_por_dolares": protocolo_arboles},
     "xgb": {"combinaciones": combinaciones, "mejor": cand, "ganancia": ganancia, "suben": suben, "adopta": adopta,
             "completas": sum(t.state == optuna.trial.TrialState.COMPLETE for t in estudio.trials),
             "podadas": sum(t.state == optuna.trial.TrialState.PRUNED for t in estudio.trials)},
     "bosque": {"rejilla": rf, "protocolo": rf_base, "mejor": mejor_rf},
     "red": {"rejilla": mlp, "protocolo": mlp_base, "mejor": mejor_mlp},
     "confirmacion": {"dias": list(CONFIRMA), "entrenamiento": len(C.tr), "pagos": len(C.te), "usd": usd_c,
                      "auc": {n: auc(C.yt, p) for n, p in P.items()}, "contrastes": contrastes, "confirmado": confirmado},
     "segundos": round(time.time() - T0)}
SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
log("listo", SALIDA.name)
