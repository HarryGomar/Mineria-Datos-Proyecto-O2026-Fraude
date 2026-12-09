"""Búsqueda bayesiana (Optuna, TPE) de hiperparámetros de XGBoost. Diseño en docs/anexo_optuna.md.

- Mismas ventanas que scripts/10_optimizacion.py: internas 61–75, 76–90 y 91–105 (30 días de margen) y confirmación
  106–120, que la búsqueda no usa. Nada lee días de la prueba (≥ 121).
- Objetivo: dólares de fraude en la cola de 60 pagos por día (probabilidad × monto), sumados en las tres ventanas.
  Árboles por parada temprana (optimizacion.parada_temprana, sin cambios).
- Arranque: las 24 combinaciones de resultados/optimizacion.json entran como pruebas terminadas. Después, 60 nuevas.
- Por sesiones: cada prueba queda en datos/procesados/optuna.db al terminar; cortar y relanzar sigue donde iba.
  --pruebas N limita la sesión a N pruebas nuevas.
- Confirmación en 106–120 de las tres mejores, el protocolo y la mejor del script 10, un modelo a la vez (también
  reanudable). Una candidata reemplaza al protocolo solo si pasa la barra interna, sube ≥ 1% en confirmación y su
  modelo final (un entrenamiento con sus árboles fijos) cuesta como máximo 1.75 veces el del protocolo.

Uso: python scripts/13_optuna.py [--rapido] [--pruebas N] [--solo-siembra]
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import optuna
import pandas as pd
import xgboost as xgb
from optuna.distributions import FloatDistribution, IntDistribution
from optuna.trial import TrialState

from revisar.datos import PRIMER_DIA_PRUEBA, bloque, cargar, verificar_fuente
from revisar.evaluacion import auc, bootstrap, contraste, dinero
from revisar.optimizacion import parada_temprana
from revisar.politicas import XGB, Diseno
from revisar.rutas import PROCESADOS, RESULTADOS

ap = argparse.ArgumentParser()
ap.add_argument("--rapido", action="store_true", help="ventanas cortas y pocas pruebas, para probar el código")
ap.add_argument("--pruebas", type=int, default=10**9, help="máximo de pruebas nuevas en esta sesión")
ap.add_argument("--solo-siembra", action="store_true", help="siembra las combinaciones del script 10 y sale")
ARGS = ap.parse_args()
RAPIDO = ARGS.rapido

K = 60
INTERNAS = {"V1": (61, 75), "V2": (76, 90), "V3": (91, 105)}
CONFIRMA = (106, 120)
ULTIMO_DIA = PRIMER_DIA_PRUEBA
MIN_GANANCIA, MIN_VENTANAS = 0.01, 2
MIN_CONFIRMACION, MAX_COSTO = 0.01, 1.75
PROTOCOLO_XGB = dict(XGB)
N_PRUEBAS, TOPE, PACIENCIA, VALIDACION_DIAS, REPLICAS = 60, 3000, 150, 10, 1000
if RAPIDO:
    INTERNAS, CONFIRMA, ULTIMO_DIA = {"V1": (61, 64), "V2": (65, 68), "V3": (69, 72)}, (73, 76), 77
    PROTOCOLO_XGB["n_estimators"] = 25
    N_PRUEBAS, TOPE, PACIENCIA, REPLICAS = 3, 60, 10, 50
SUFIJO = "_rapido" if RAPIDO else ""
SALIDA = RESULTADOS / f"optuna{SUFIJO}.json"
BASE_DB = PROCESADOS / f"optuna{SUFIJO}.db"
PUNTAJES = PROCESADOS / f"optuna_confirmacion{SUFIJO}.parquet"
DIEZ = json.loads((RESULTADOS / f"optimizacion{SUFIJO}.json").read_text(encoding="utf-8"))["xgboost"]
T0 = time.time()

# Espacio de docs/anexo_optuna.md. Las mismas distribuciones sirven para sugerir y para sembrar.
DISTRIBUCIONES = {
    "learning_rate": FloatDistribution(0.02, 0.1, log=True),
    "max_depth": IntDistribution(4, 12),
    "min_child_weight": FloatDistribution(1, 100, log=True),
    "subsample": FloatDistribution(0.5, 1.0),
    "colsample_bytree": FloatDistribution(0.1, 0.8),
    "reg_lambda": FloatDistribution(0.1, 200, log=True),
    "reg_alpha": FloatDistribution(0, 10),
    "gamma": FloatDistribution(0, 5),
}


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


def espacio(trial: optuna.Trial) -> dict:
    out = {}
    for n, d in DISTRIBUCIONES.items():
        if isinstance(d, IntDistribution):
            out[n] = trial.suggest_int(n, d.low, d.high)
        else:
            out[n] = trial.suggest_float(n, d.low, d.high, log=d.log)
    return out


def total(r: dict) -> float:
    return float(sum(r[n] for n in INTERNAS))


def comparar(r: dict, base: dict) -> dict:
    g = total(r) / total(base) - 1
    s = int(sum(r[n] > base[n] for n in INTERNAS))
    return dict(ganancia=g, suben=s, adopta=bool(g >= MIN_GANANCIA and s >= MIN_VENTANAS))


def leer() -> dict:
    return json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.exists() else {}


def guardar(**partes):
    previo = leer()
    previo.update(rapido=RAPIDO, internas=INTERNAS, confirmacion=CONFIRMA,
                  regla_adopcion=dict(min_ganancia=MIN_GANANCIA, min_ventanas=MIN_VENTANAS,
                                      min_confirmacion=MIN_CONFIRMACION, max_costo=MAX_COSTO), **partes)
    SALIDA.write_text(json.dumps(previo, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


verificar_fuente()
df = cargar(ULTIMO_DIA)
assert df["dia"].max() < PRIMER_DIA_PRUEBA
log("datos", df.shape)


class Ventana:
    def __init__(self, ini, fin):
        self.tr, self.te = bloque(df, ini, fin)
        self.y, self.dias_tr = self.tr["fraude"].to_numpy(), self.tr["dia"].to_numpy()
        self.yt, self.m, self.d = self.te["fraude"].to_numpy(), self.te["TransactionAmt"].to_numpy(float), self.te["dia"].to_numpy()
        dis = Diseno(self.tr, "F3")
        self.A, self.B = dis.matriz(self.tr), dis.matriz(self.te)

    def usd(self, p) -> float:
        return dinero(p * self.m, self.d, self.yt, self.m, K)


# ---------------------------------------------------------------- Estudio: crear o retomar, sembrar
storage = optuna.storages.RDBStorage(f"sqlite:///{BASE_DB}")
optuna.logging.set_verbosity(optuna.logging.WARNING)
# La semilla avanza con las pruebas ya guardadas: con semilla fija, cada sesión repetiría la misma primera propuesta.
previas = len(optuna.load_study(study_name="xgb", storage=storage).trials) if "xgb" in [
    s.study_name for s in optuna.get_all_study_summaries(storage)] else 0
study = optuna.create_study(study_name="xgb", storage=storage, direction="maximize", load_if_exists=True,
                            sampler=optuna.samplers.TPESampler(seed=previas, multivariate=True))
cortadas = [t for t in study.get_trials(deepcopy=False) if t.state == TrialState.RUNNING]
for t in cortadas:  # una sesión anterior se cortó a media prueba: esa prueba no cuenta
    storage.set_trial_state_values(t._trial_id, TrialState.FAIL)
if cortadas:
    log("pruebas cortadas marcadas como fallidas", [t.number for t in cortadas])


def sembrar(study: optuna.Study, busqueda: list[dict]) -> int:
    """Agrega las combinaciones del script 10 como pruebas terminadas, una sola vez."""
    if any(t.user_attrs.get("origen") == "aleatoria_10" for t in study.get_trials(deepcopy=False)):
        return 0
    for f in busqueda:
        params = {n: (int(f["params"][n]) if isinstance(d, IntDistribution) else float(f["params"][n]))
                  for n, d in DISTRIBUCIONES.items()}
        study.add_trial(optuna.trial.create_trial(
            params=params, distributions=DISTRIBUCIONES, value=float(f["total"]),
            user_attrs=dict(origen="aleatoria_10", usd=f["usd"], arboles=f["arboles"], auc=f["auc"], segundos=None)))
    return len(busqueda)


log("sembradas", sembrar(study, DIEZ["busqueda"]), "pruebas en el estudio", len(study.trials))
if ARGS.solo_siembra:
    raise SystemExit(0)

V = {n: Ventana(*r) for n, r in INTERNAS.items()}
log("ventanas", {n: (len(v.tr), len(v.te)) for n, v in V.items()})

# ---------------------------------------------------------------- Protocolo en las ventanas internas
PREVIO = leer()
if "base" in PREVIO:
    base = PREVIO["base"]
else:
    usd_b, seg_b = {}, {}
    for n, v in V.items():
        t = time.perf_counter()
        p = xgb.XGBClassifier(**PROTOCOLO_XGB).fit(v.A, v.y).predict_proba(v.B)[:, 1]
        seg_b[n], usd_b[n] = time.perf_counter() - t, v.usd(p)
    base = dict(usd=usd_b, total=total(usd_b), segundos=seg_b)
    guardar(base=base)
# Si el protocolo no da lo mismo que en el script 10, las 24 sembradas se compararían con otra base.
assert abs(base["total"] / DIEZ["base"]["total"] - 1) < 1e-6, (base["total"], DIEZ["base"]["total"])
log("protocolo", {n: round(u) for n, u in base["usd"].items()}, round(base["total"]))


# ---------------------------------------------------------------- Búsqueda
def objetivo(trial: optuna.Trial) -> float:
    params = espacio(trial)
    usd, arboles, aucs, seg = {}, {}, {}, {}
    for n, v in V.items():
        t = time.perf_counter()
        p, arboles[n] = parada_temprana(v.A, v.y, v.dias_tr, v.B, {**PROTOCOLO_XGB, **params}, TOPE, PACIENCIA,
                                        VALIDACION_DIAS)
        seg[n], usd[n], aucs[n] = time.perf_counter() - t, v.usd(p), auc(v.yt, p)
    for k, val in dict(origen="optuna", usd=usd, arboles=arboles, auc=float(np.mean(list(aucs.values()))),
                       segundos=seg).items():
        trial.set_user_attr(k, val)
    c = comparar(usd, base["usd"])
    log("prueba", trial.number, {k: round(x, 4) if isinstance(x, float) else x for k, x in params.items()},
        round(total(usd)), f"{c['ganancia']:+.3f}", c["suben"], arboles, f"{sum(seg.values()):.0f}s")
    return total(usd)


def nuevas() -> int:
    return sum(t.state == TrialState.COMPLETE and t.user_attrs.get("origen") == "optuna" for t in study.trials)


def pruebas() -> list[dict]:
    out = []
    for t in study.trials:
        if t.state != TrialState.COMPLETE:
            continue
        a = t.user_attrs
        out.append(dict(numero=t.number, origen=a["origen"], params=t.params, usd=a["usd"], total=t.value,
                        arboles=a["arboles"], auc=a["auc"], segundos=a["segundos"], **comparar(a["usd"], base["usd"])))
    return out


faltan = N_PRUEBAS - nuevas()
if faltan > 0:
    sesion = min(faltan, ARGS.pruebas)
    log(f"búsqueda: {nuevas()} de {N_PRUEBAS} hechas; esta sesión corre {sesion}")
    try:
        study.optimize(objetivo, n_trials=sesion, catch=(xgb.core.XGBoostError, ValueError))
    finally:  # también con Ctrl+C: lo terminado queda en optuna.json
        guardar(pruebas=pruebas())
faltan = N_PRUEBAS - nuevas()
if faltan > 0:
    log(f"faltan {faltan} pruebas: relanza el script para seguir")
    raise SystemExit(0)

P = pruebas()
orden = sorted(P, key=lambda f: -f["total"])
top3 = [f["numero"] for f in orden[:3]]
PREVIO = leer()
if "top3" in PREVIO:
    assert PREVIO["top3"] == top3, ("el top 3 cambió desde que empezó la confirmación", PREVIO["top3"], top3)
guardar(pruebas=P, top3=top3)
log("top 3", [(f["numero"], f["origen"], round(f["total"]), f"{f['ganancia']:+.3f}", f["suben"]) for f in orden[:3]])

# ---------------------------------------------------------------- Confirmación en días que la búsqueda no usó
del V
Cv = Ventana(*CONFIRMA)
por_numero = {f["numero"]: f for f in P}
MODELOS = {"xgb": None, "xgb_ajustado": DIEZ["mejor"]["params"],
           **{f"optuna_{i + 1}": por_numero[n]["params"] for i, n in enumerate(top3)}}
conf = leer().get("confirmacion_resultados", {})
hechos = conf.get("modelos", {})
puntajes = pd.read_parquet(PUNTAJES) if PUNTAJES.exists() and hechos else pd.DataFrame(
    {"dia": Cv.d, "fraude": Cv.yt, "monto": Cv.m})
for nombre, params in MODELOS.items():
    if nombre in hechos:
        continue
    t = time.perf_counter()
    if params is None:
        p, arboles = xgb.XGBClassifier(**PROTOCOLO_XGB).fit(Cv.A, Cv.y).predict_proba(Cv.B)[:, 1], PROTOCOLO_XGB["n_estimators"]
        segundos = segundos_modelo = time.perf_counter() - t
    else:
        p, mejor = parada_temprana(Cv.A, Cv.y, Cv.dias_tr, Cv.B, {**PROTOCOLO_XGB, **params}, TOPE, PACIENCIA,
                                   VALIDACION_DIAS)
        segundos, arboles = time.perf_counter() - t, int(round(mejor * 1.1))
        # Costo del modelo ya elegido: un solo entrenamiento con sus árboles fijos, como el protocolo.
        t = time.perf_counter()
        xgb.XGBClassifier(**{**PROTOCOLO_XGB, **params, "n_estimators": arboles}).fit(Cv.A, Cv.y)
        segundos_modelo = time.perf_counter() - t
    hechos[nombre] = dict(usd=Cv.usd(p), segundos=segundos, segundos_modelo=segundos_modelo, arboles=arboles,
                          auc=auc(Cv.yt, p), params=params)
    puntajes[nombre] = p * Cv.m
    puntajes.to_parquet(PUNTAJES, index=False)
    guardar(confirmacion_resultados=dict(modelos=hechos))
    log("confirmación", nombre, round(hechos[nombre]["usd"]), f"{hechos[nombre]['segundos']:.0f}s", arboles)

S = {n: puntajes[n].to_numpy() for n in MODELOS}
usd = {n: hechos[n]["usd"] for n in MODELOS}
rep = bootstrap(S, Cv.d, Cv.yt, Cv.m, K, REPLICAS, semilla=CONFIRMA[0])
contrastes = {f"{n}_vs_xgb": contraste(rep, n, "xgb", usd) for n in MODELOS if n != "xgb"}
ranking = []
for i, n in enumerate(top3):
    nombre, f = f"optuna_{i + 1}", por_numero[n]
    c = contrastes[f"{nombre}_vs_xgb"]
    costo = hechos[nombre]["segundos"] / hechos["xgb"]["segundos"]
    fila = dict(modelo=nombre, numero=n, origen=f["origen"], params=f["params"], ganancia_interna=f["ganancia"],
                suben=f["suben"], ganancia_confirmacion=c["rel"], ic95=c["rel_ic95"], costo=costo,
                costo_modelo=hechos[nombre]["segundos_modelo"] / hechos["xgb"]["segundos_modelo"],
                arboles=hechos[nombre]["arboles"], cumple_barra=f["adopta"],
                cumple_confirmacion=bool(c["rel"] >= MIN_CONFIRMACION), cumple_costo=bool(hechos[nombre]["segundos_modelo"] / hechos["xgb"]["segundos_modelo"] <= MAX_COSTO))
    fila["reemplaza"] = fila["cumple_barra"] and fila["cumple_confirmacion"] and fila["cumple_costo"]
    ranking.append(fila)
guardar(confirmacion_resultados=dict(modelos=hechos, contrastes=contrastes, ranking=ranking,
                                     usd_fraude=float((Cv.yt * Cv.m).sum()), pagos=len(Cv.te), entrenamiento=len(Cv.tr)))
for r in ranking:
    log(r["modelo"], f"interna {r['ganancia_interna']:+.3f} ({r['suben']}/3)",
        f"confirmación {r['ganancia_confirmacion']:+.3f} [{r['ic95'][0]:+.3f}, {r['ic95'][1]:+.3f}]",
        f"costo {r['costo']:.2f}x (modelo final {r['costo_modelo']:.2f}x)", "REEMPLAZA" if r["reemplaza"] else "no reemplaza")
log("listo", SALIDA.name)
