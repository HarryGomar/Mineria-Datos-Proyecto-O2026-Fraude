"""Versión 2: ajuste de hiperparámetros con semillas promediadas, sobre F3 o F4.

Diseño en docs/anexo_version2.md, registrado en git antes de correr. Posterior a la prueba: no cambia el protocolo.
Corrige el problema del primer ajuste (docs/anexo_hiperparametros.md): cada combinación se medía con una sola semilla, y
la semilla sola mueve el dinero de 4% a 5% (PR #3), más que lo que se buscaba. Aquí cada combinación es el promedio de
las probabilidades de varias semillas, y se buscan solo los cuatro parámetros que se movieron en el primer ajuste.

- Ventanas internas (días 61–75, 76–90 y 91–105) y confirmación (106–120), como en el primer ajuste.
- Optuna (TPE, semilla 0); la primera combinación es la del protocolo. Espacio: tasa de 0.03 a 0.1 (log), profundidad de
  4 a 14, columnas por árbol de 0.1 a 0.6 y L2 de 1 a 300 (log). Filas 0.8 y peso mínimo por hoja 1, como el protocolo.
- Árboles: 60 / tasa (entre 300 y 2,000), medidos en diez cortes; se queda el corte con más dólares en las tres ventanas.
- Adopción: +1% sobre el protocolo (con las mismas semillas) y mejora en 2 de 3 ventanas. Confirmado si en los días
  106–120 la ventaja es positiva con límite inferior del IC 95% mayor que cero.
- Después, una sola lectura de la prueba (P1 y P2), no confirmatoria.
Uso: python scripts/17_hiperparametros_semillas.py --conjunto F3|F4 [--rapido]   (--rapido no lee la prueba)
"""
from __future__ import annotations

import argparse
import gc
import json
import platform
import time

import numpy as np
import optuna
import pandas as pd
import xgboost as xgb

from revisar.datos import PRIMER_DIA_PRUEBA, cargar, verificar_fuente
from revisar.evaluacion import bootstrap, contraste, dinero, por_dia
from revisar.mejoras import ARBOLES, FIJOS, HILOS, PROTOCOLO, Bloque
from revisar.rutas import PROCESADOS, RESULTADOS

ap = argparse.ArgumentParser()
ap.add_argument("--conjunto", choices=("F3", "F4"), required=True)
ap.add_argument("--rapido", action="store_true")
ARGS = ap.parse_args()
CONJ, RAPIDO = ARGS.conjunto, ARGS.rapido

K, REPLICAS, MIN_GANANCIA, MIN_VENTANAS = 60, 1000, 0.01, 2
N_SEMILLAS, COMBINACIONES = {"F3": (3, 25), "F4": (2, 20)}[CONJ]
PODA_INICIO = 6
INTERNAS = {"V1": (61, 75), "V2": (76, 90), "V3": (91, 105)}
CONFIRMA = (106, 120)
PRUEBA = {"P1": (121, 151), "P2": (152, 182)}
DIA_DESARROLLO, DIA_PRUEBA = PRIMER_DIA_PRUEBA, 183
ARBOLES_POR_TASA, MIN_ARBOLES, MAX_ARBOLES, CORTES, ARB_PROTOCOLO = 60, 300, 2000, 10, ARBOLES
if RAPIDO:
    INTERNAS, CONFIRMA = {"V1": (61, 64), "V2": (65, 68), "V3": (69, 72)}, (73, 76)
    PRUEBA, DIA_DESARROLLO, DIA_PRUEBA = {"P1": (69, 72), "P2": (73, 76)}, 77, 77
    N_SEMILLAS, COMBINACIONES, PODA_INICIO, REPLICAS = 2, 3, 2, 50
    MIN_ARBOLES, MAX_ARBOLES, ARB_PROTOCOLO = 40, 80, 80
SEMILLAS = list(range(N_SEMILLAS))
BUSCADOS = ("learning_rate", "max_depth", "colsample_bytree", "reg_lambda")
SUFIJO = f"{CONJ}{'_rapido' if RAPIDO else ''}"
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


def arboles(tasa: float) -> tuple[int, np.ndarray]:
    n_max = int(np.clip(round(ARBOLES_POR_TASA / tasa / CORTES) * CORTES, MIN_ARBOLES, MAX_ARBOLES))
    return n_max, np.linspace(n_max / CORTES, n_max, CORTES).round().astype(int)


def promedio(bl: Bloque, params: dict, n: int) -> np.ndarray:
    A, B = bl.matrices()
    return np.mean([xgb.XGBClassifier(**FIJOS, **params, n_estimators=int(n), random_state=s).fit(A, bl.y).predict_proba(B)[:, 1]
                    for s in SEMILLAS], axis=0)


def cortes_usd(bl: Bloque, params: dict, n_max: int, cortes: np.ndarray) -> np.ndarray:
    A, B = bl.matrices()
    suma = np.zeros((len(cortes), B.shape[0]))
    for s in SEMILLAS:
        mod = xgb.XGBClassifier(**FIJOS, **params, n_estimators=n_max, random_state=s).fit(A, bl.y)
        for i, k in enumerate(cortes):
            suma[i] += mod.predict_proba(B, iteration_range=(0, int(k)))[:, 1]
    return np.array([bl.usd(f / len(SEMILLAS)) for f in suma])


verificar_fuente()
df = cargar(DIA_DESARROLLO, vesta=CONJ == "F4")
assert df["dia"].max() < PRIMER_DIA_PRUEBA
V = {n: Bloque(df, ini, fin, CONJ) for n, (ini, fin) in INTERNAS.items()}
for v in V.values():
    v.matrices()
    v.df = None  # la búsqueda solo usa las matrices: se suelta la tabla completa
del df
gc.collect()
log("ventanas", {n: (len(v.y), len(v.yt)) for n, v in V.items()}, "semillas", SEMILLAS)

base = {n: v.usd(promedio(v, PROTOCOLO, ARB_PROTOCOLO)) for n, v in V.items()}
log("protocolo", {n: round(u) for n, u in base.items()}, round(sum(base.values())))

optuna.logging.set_verbosity(optuna.logging.WARNING)
estudio = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=0),
                              pruner=optuna.pruners.MedianPruner(n_startup_trials=PODA_INICIO, n_warmup_steps=1))
estudio.enqueue_trial({k: PROTOCOLO[k] for k in BUSCADOS})


def objetivo(trial: optuna.Trial) -> float:
    t = time.time()
    params = {**PROTOCOLO,
              "learning_rate": trial.suggest_float("learning_rate", 0.03, 0.1, log=True),
              "max_depth": trial.suggest_int("max_depth", 4, 14),
              "colsample_bytree": trial.suggest_float("colsample_bytree", 0.1, 0.6),
              "reg_lambda": trial.suggest_float("reg_lambda", 1.0, 300.0, log=True)}
    n_max, cortes = arboles(params["learning_rate"])
    acum, por_ventana = np.zeros(len(cortes)), {}
    for i, (n, v) in enumerate(V.items()):
        por_ventana[n] = cortes_usd(v, params, n_max, cortes)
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
    log("combinación", trial.number, {k: round(params[k], 3) for k in BUSCADOS}, int(cortes[j]), "árboles", round(acum[j]))
    return float(acum[j])


estudio.optimize(objetivo, n_trials=COMBINACIONES)
mejor = estudio.best_trial
cand = {"params": {**PROTOCOLO, **mejor.params}, "arboles": mejor.user_attrs["arboles"], "usd": mejor.value,
        "ventanas": mejor.user_attrs["ventanas"]}
ganancia = cand["usd"] / sum(base.values()) - 1
suben = int(sum(cand["ventanas"][n] > base[n] for n in V))
adopta = bool(ganancia >= MIN_GANANCIA and suben >= MIN_VENTANAS)
log("mejor", {k: round(cand["params"][k], 3) for k in BUSCADOS}, cand["arboles"], f"{ganancia:+.3f}", suben, "adopta" if adopta else "no adopta")
combinaciones = [{"numero": t.number, "estado": t.state.name, "params": t.params, "usd": t.value, **t.user_attrs} for t in estudio.trials]


def comparar(bl: Bloque, semilla_bootstrap: int) -> dict:
    P = {"Protocolo": promedio(bl, PROTOCOLO, ARB_PROTOCOLO), "Ajustado": promedio(bl, cand["params"], cand["arboles"])}
    Sc = {n: p * bl.m for n, p in P.items()}
    usd = {n: dinero(s, bl.d, bl.yt, bl.m, K) for n, s in Sc.items()}
    rep = bootstrap(Sc, bl.d, bl.yt, bl.m, K, REPLICAS, semilla=semilla_bootstrap)
    dias = {n: por_dia(s, bl.d, bl.yt, bl.m, K) for n, s in Sc.items()}
    return {"usd": usd, "contraste": {**contraste(rep, "Ajustado", "Protocolo", usd), "dias_gana": int((dias["Ajustado"] > dias["Protocolo"]).sum())},
            "puntajes": P}


del V
df = cargar(DIA_DESARROLLO, vesta=CONJ == "F4")
C = Bloque(df, *CONFIRMA, CONJ)
conf = comparar(C, CONFIRMA[0])
confirmado = bool(conf["contraste"]["rel"] > 0 and conf["contraste"]["rel_ic95"][0] > 0)
log("confirmación", {n: round(u) for n, u in conf["usd"].items()}, f"{conf['contraste']['rel']:+.3f}",
    [round(z, 3) for z in conf["contraste"]["rel_ic95"]], "confirmado" if confirmado else "no confirmado")
del C, df

df = cargar(DIA_PRUEBA, vesta=CONJ == "F4")  # una sola lectura de la prueba, sin cambiar nada
prueba = {}
for x, (ini, fin) in PRUEBA.items():
    bl = Bloque(df, ini, fin, CONJ)
    r = comparar(bl, ini)
    pd.DataFrame({"dia": bl.d, "fraude": bl.yt, "monto": bl.m, **r.pop("puntajes")}).to_parquet(
        PROCESADOS / f"hiperparametros_semillas_{SUFIJO}_{x}.parquet", index=False)
    prueba[x] = {"dias": [ini, fin], **r}
    log(x, {n: round(u) for n, u in r["usd"].items()}, f"{r['contraste']['rel']:+.3f}", [round(z, 3) for z in r["contraste"]["rel_ic95"]])
    del bl
conf.pop("puntajes")

R = {"conjunto": CONJ, "plataforma": platform.platform(), "hilos": HILOS,
     "versiones": {"xgboost": xgb.__version__, "optuna": optuna.__version__},
     "diseno": {"ventanas": INTERNAS, "confirmacion": CONFIRMA, "prueba": PRUEBA, "semillas": SEMILLAS, "combinaciones": COMBINACIONES,
                "buscados": BUSCADOS, "regla": {"min_ganancia": MIN_GANANCIA, "min_ventanas": MIN_VENTANAS}, "lee_la_prueba": not RAPIDO},
     "protocolo": {"params": PROTOCOLO, "arboles": ARB_PROTOCOLO, "ventanas": base, "usd": sum(base.values())},
     "busqueda": {"combinaciones": combinaciones, "mejor": cand, "ganancia": ganancia, "suben": suben, "adopta": adopta,
                  "completas": sum(t.state == optuna.trial.TrialState.COMPLETE for t in estudio.trials),
                  "podadas": sum(t.state == optuna.trial.TrialState.PRUNED for t in estudio.trials)},
     "confirmacion": {"dias": list(CONFIRMA), **conf, "confirmado": confirmado}, "prueba": prueba,
     "segundos": round(time.time() - T0)}
(RESULTADOS / f"hiperparametros_semillas_{SUFIJO}.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
log("listo", f"hiperparametros_semillas_{SUFIJO}.json")
