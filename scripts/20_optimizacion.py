"""Optimización de hiperparámetros con validación cruzada temporal. Solo desarrollo: no lee pagos del día 121 en adelante.

Diseño, fijado en docs/anexo_optimizacion.md antes de correr:
- Las mismas ventanas internas del anexo de variables (días 61–75, 76–90 y 91–105, 30 días de margen) y el mismo
  bloque de confirmación (106–120), que la búsqueda no usa.
- Las mismas variables del modelo congelado (F3) y la misma matriz de diseño (`politicas.Diseno`).
- Tres búsquedas, cada una contra el comparador del protocolo:
  A. Regla: llave × suavizado × ventana de entrenamiento, y después combinación hacia adelante de llaves, en dos
     familias: de segmento (sin identidad de tarjeta) y todas (con llaves de tarjeta, que memorizan contracargos).
  B. Logística: Ridge (L2), Elastic Net (mitad L1) y Lasso (L1), con seis valores de C.
  C. XGBoost: 24 combinaciones al azar de ocho hiperparámetros, con parada temprana.
- Se adopta una configuración solo si sube el dinero total de las tres ventanas al menos 1% y sube en al menos dos.
Métrica: dólares de fraude en la cola de 60 por día, ordenada por probabilidad × monto.

Reanudable: cada etapa se guarda en resultados/optimizacion.json al terminar (la logística por ventana, XGBoost por
combinación). Si la corrida se interrumpe, volver a correr el mismo comando sigue desde lo último guardado; cada ajuste
tiene semilla fija, así que el resultado es el mismo que el de una corrida sin cortes. Para empezar de cero se borra el
archivo.

Uso: python scripts/20_optimizacion.py [--rapido] [--solo A,B,C]   (--rapido: ventanas cortas, para probar el código)
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd
import xgboost as xgb
from joblib import Parallel, delayed

from revisar.datos import PRIMER_DIA_PRUEBA, bloque, cargar, verificar_fuente
from revisar.evaluacion import auc, bootstrap, contraste, dinero
from revisar.optimizacion import (CS, LLAVES, PENALIZACIONES, PROTOCOLO_REGLAS, SUAVIZADOS, VENTANAS, codigos,
                                  IDENTIDAD, logistica, muestra_xgb, parada_temprana, tasa, variable_de_columna,
                                  ventana)
from revisar.politicas import XGB, Diseno, reglas
from revisar.rutas import RESULTADOS

ap = argparse.ArgumentParser()
ap.add_argument("--rapido", action="store_true")
ap.add_argument("--solo", default="A,B,C")
ARGS = ap.parse_args()
RAPIDO, SOLO = ARGS.rapido, set(ARGS.solo.split(","))

K = 60
INTERNAS = {"V1": (61, 75), "V2": (76, 90), "V3": (91, 105)}
CONFIRMA = (106, 120)
MIN_GANANCIA, MIN_VENTANAS = 0.01, 2
PROTOCOLO_XGB = dict(XGB)
BASE_REGLA, BASE_LOGIT = ("segmento", 50, None), ("ridge", 0.003)
N_XGB, VALIDACION_DIAS, PACIENCIA, TOPE_ARBOLES = 24, 10, 150, 3000
REPLICAS = 1000
ULTIMO_DIA = PRIMER_DIA_PRUEBA
CS_USADOS, SATURA = CS, 300
if RAPIDO:
    INTERNAS, CONFIRMA, ULTIMO_DIA = {"V1": (61, 64), "V2": (65, 68), "V3": (69, 72)}, (73, 76), 77
    PROTOCOLO_XGB["n_estimators"] = 25
    N_XGB, TOPE_ARBOLES, PACIENCIA, REPLICAS, CS_USADOS, SATURA = 2, 60, 10, 50, (0.003, 0.03), 30
SALIDA = RESULTADOS / ("optimizacion_rapido.json" if RAPIDO else "optimizacion.json")
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


verificar_fuente()
df = cargar(ULTIMO_DIA)
assert df["dia"].max() < PRIMER_DIA_PRUEBA
log("datos", df.shape)


class Ventana:
    def __init__(self, ini, fin):
        self.tr, self.te = bloque(df, ini, fin)
        self.y, self.dias_tr = self.tr["fraude"].to_numpy(), self.tr["dia"].to_numpy()
        self.yt, self.m, self.d = self.te["fraude"].to_numpy(), self.te["TransactionAmt"].to_numpy(float), self.te["dia"].to_numpy()
        self.cod = {ll: codigos(self.tr, self.te, ll) for ll in LLAVES}
        self._matrices = None

    def matrices(self):
        if self._matrices is None:
            dis = Diseno(self.tr, "F3")
            self._matrices = (dis, dis.matriz(self.tr), dis.matriz(self.te))
        return self._matrices

    def razon(self, ll, suav, w):
        """Tasa suavizada de la llave entre la tasa global del mismo entrenamiento."""
        sel = ventana(self.dias_tr, w)
        ctr, cte = self.cod[ll]
        return tasa(ctr[sel], self.y[sel], cte, suav) / self.y[sel].mean()

    def usd(self, score):
        return dinero(score, self.d, self.yt, self.m, K)


def total(r):
    return float(sum(r[n] for n in INTERNAS))


def comparar(r, base):
    g = total(r) / total(base) - 1
    s = int(sum(r[n] > base[n] for n in INTERNAS))
    return dict(ganancia=g, suben=s, adopta=bool(g >= MIN_GANANCIA and s >= MIN_VENTANAS))


def guardar(**partes):
    previo = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.exists() else {}
    previo.update(rapido=RAPIDO, internas=INTERNAS, confirmacion=CONFIRMA,
                  regla_adopcion=dict(min_ganancia=MIN_GANANCIA, min_ventanas=MIN_VENTANAS), **partes)
    SALIDA.write_text(json.dumps(previo, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


PREVIO = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.exists() else {}
if PREVIO:
    log("reanuda", SALIDA.name, [k for k in ("regla", "logistica_parcial", "logistica", "xgboost", "confirmacion_resultados") if k in PREVIO])
V = {n: Ventana(*r) for n, r in INTERNAS.items()}
log("ventanas", {n: (len(v.tr), len(v.te)) for n, v in V.items()})

# La regla generalizada reproduce las reglas del protocolo con sus valores originales (suavizado 50, todo el historial)
for v in V.values():
    R = reglas(v.tr, v.te)
    for ll, nombre in PROTOCOLO_REGLAS.items():
        assert np.allclose(v.razon(ll, 50, None) * v.y.mean(), R[nombre]), nombre

# ---------------------------------------------------------------- A · regla
if "A" in SOLO and "regla" not in PREVIO:
    rejilla = []
    for ll in LLAVES:
        for suav in SUAVIZADOS:
            for w in VENTANAS:
                r = {n: v.usd(v.razon(ll, suav, w) * v.m) for n, v in V.items()}
                rejilla.append(dict(llave=ll, suavizado=suav, ventana=w, usd=r, total=total(r)))
    base = next(f for f in rejilla if (f["llave"], f["suavizado"], f["ventana"]) == BASE_REGLA)
    mejor_por_llave = {ll: max((f for f in rejilla if f["llave"] == ll), key=lambda f: f["total"]) for ll in LLAVES}

    def cfg(f):
        return (f["llave"], f["suavizado"], f["ventana"])

    def usd_comb(cfgs):
        out = {}
        for n, v in V.items():
            s = v.m.copy()
            for c in cfgs:
                s = s * v.razon(*c)
            out[n] = v.usd(s)
        return out

    def buscar(familia, llaves):
        """Mejor llave simple de la familia y después combinación hacia adelante (cada llave con su mejor suavizado
        y ventana), con la misma barra de adopción."""
        mejor = max((f for f in rejilla if f["llave"] in llaves), key=lambda f: f["total"])
        log(f"regla {familia}: mejor simple", cfg(mejor), round(mejor["total"]), "base", round(base["total"]))
        actual, r_actual, rondas = [cfg(mejor)], mejor["usd"], []
        while True:
            restantes = [ll for ll in llaves if ll not in {c[0] for c in actual}]
            if not restantes:
                break
            pruebas = {ll: usd_comb(actual + [cfg(mejor_por_llave[ll])]) for ll in restantes}
            ll_m = max(pruebas, key=lambda ll: total(pruebas[ll]))
            c = comparar(pruebas[ll_m], r_actual)
            rondas.append(dict(ronda=len(rondas) + 1, partida=[list(x) for x in actual], partida_total=total(r_actual),
                               pruebas={ll: total(p) for ll, p in pruebas.items()}, mejor=ll_m, usd=pruebas[ll_m], **c))
            log(f"regla {familia}: ronda", len(rondas), ll_m, f"{c['ganancia']:+.3f}", c["suben"], "entra" if c["adopta"] else "para")
            if not c["adopta"]:
                break
            actual.append(cfg(mejor_por_llave[ll_m]))
            r_actual = pruebas[ll_m]
        final = dict(configuracion=[dict(llave=a, suavizado=b, ventana=w) for a, b, w in actual], usd=r_actual,
                     total=total(r_actual), contra_protocolo=comparar(r_actual, base["usd"]))
        log(f"regla {familia} final", actual, round(total(r_actual)), final["contra_protocolo"])
        return dict(llaves=list(llaves), mejor_simple=mejor, rondas=rondas, final=final)

    familias = {"segmento": buscar("segmento", [ll for ll in LLAVES if ll not in IDENTIDAD]),
                "todas": buscar("todas", list(LLAVES))}
    guardar(regla=dict(base=base, rejilla=rejilla, mejor_por_llave=mejor_por_llave, familias=familias, llaves=LLAVES,
                       identidad=list(IDENTIDAD)))

# ---------------------------------------------------------------- B · logística: Ridge, Elastic Net y Lasso
if "B" in SOLO and "logistica" not in PREVIO:
    combos = [(p, c) for p in PENALIZACIONES for c in CS_USADOS]
    res = {f"{p}|{c}": {} for p, c in combos}
    variables_v3 = None
    parcial = PREVIO.get("logistica_parcial", {})
    for n, v in V.items():
        if n in parcial:
            for k in res:
                res[k][n] = parcial[n]["res"][k]
            variables_v3 = parcial[n]["variables"]
            log("logística", n, "ya guardada")
            continue
        dis, A, B = v.matrices()
        salidas = Parallel(n_jobs=min(len(combos), 18), backend="loky")(
            delayed(logistica)(A, v.y, B, c, p, SATURA) for p, c in combos)
        variables = variable_de_columna(dis.nombres, dis.num, dis.cat)
        for (p, c), (prob, coef, it, conv) in zip(combos, salidas):
            activas = np.abs(coef) > 0
            vivas = sorted({variables[i] for i in np.flatnonzero(activas)})
            res[f"{p}|{c}"][n] = dict(usd=v.usd(prob * v.m), auc=auc(v.yt, prob), columnas=int(len(coef)),
                                      columnas_activas=int(activas.sum()), variables_activas=len(vivas),
                                      iteraciones=it, convergio=conv,
                                      **({"vivas": vivas} if n == list(INTERNAS)[-1] else {}))
        variables_v3 = sorted(set(variables))
        parcial[n] = dict(res={k: r[n] for k, r in res.items()}, variables=variables_v3)
        guardar(logistica_parcial=parcial)
        log("logística", n, {k: round(r[n]["usd"]) for k, r in res.items()})
    filas = []
    for k, r in res.items():
        p, c = k.split("|")
        filas.append(dict(penalizacion=p, C=float(c), usd={n: r[n]["usd"] for n in INTERNAS},
                          total=total({n: r[n]["usd"] for n in INTERNAS}),
                          auc=float(np.mean([r[n]["auc"] for n in INTERNAS])),
                          columnas_activas={n: r[n]["columnas_activas"] for n in INTERNAS},
                          variables_activas={n: r[n]["variables_activas"] for n in INTERNAS},
                          convergio=all(r[n]["convergio"] for n in INTERNAS),
                          iteraciones={n: r[n]["iteraciones"] for n in INTERNAS},
                          vivas_ultima=r[list(INTERNAS)[-1]]["vivas"]))
    base_l = next(f for f in filas if (f["penalizacion"], f["C"]) == BASE_LOGIT)
    mejor_por_pen = {p: max((f for f in filas if f["penalizacion"] == p), key=lambda f: f["total"]) for p in PENALIZACIONES}
    mejor_l = max(filas, key=lambda f: f["total"])
    c = comparar(mejor_l["usd"], base_l["usd"])
    log("logística: mejor", mejor_l["penalizacion"], mejor_l["C"], round(mejor_l["total"]), "base", round(base_l["total"]), c)
    guardar(logistica=dict(base=base_l, rejilla=filas, mejor_por_penalizacion=mejor_por_pen, mejor=mejor_l,
                           contra_protocolo=c, variables_F3=variables_v3))

# ---------------------------------------------------------------- C · XGBoost: búsqueda aleatoria con parada temprana
if "C" in SOLO and not PREVIO.get("xgboost", {}).get("completa"):
    configs = muestra_xgb(N_XGB)
    hecho = PREVIO.get("xgboost")
    if hecho:
        base_x, busqueda = hecho["base"]["usd"], hecho["busqueda"]
        assert [f["params"] for f in busqueda] == configs[:len(busqueda)], "las combinaciones guardadas no son las de la semilla"
        log("xgb: reanuda en la combinación", len(busqueda) + 1)
    else:
        base_x, busqueda = {}, []
        for n, v in V.items():
            _, A, B = v.matrices()
            base_x[n] = v.usd(xgb.XGBClassifier(**PROTOCOLO_XGB).fit(A, v.y).predict_proba(B)[:, 1] * v.m)
    log("xgb: protocolo", {n: round(u) for n, u in base_x.items()}, round(total(base_x)))
    for i, params in enumerate(configs):
        if i < len(busqueda):
            continue
        r, arboles, aucs = {}, {}, {}
        for n, v in V.items():
            _, A, B = v.matrices()
            p, arboles[n] = parada_temprana(A, v.y, v.dias_tr, B, {**PROTOCOLO_XGB, **params}, TOPE_ARBOLES,
                                               PACIENCIA, VALIDACION_DIAS)
            r[n], aucs[n] = v.usd(p * v.m), auc(v.yt, p)
        busqueda.append(dict(params=params, usd=r, total=total(r), arboles=arboles, auc=float(np.mean(list(aucs.values()))),
                             **comparar(r, base_x)))
        log("xgb", i + 1, len(configs), params, round(total(r)), f"{busqueda[-1]['ganancia']:+.3f}", arboles)
        guardar(xgboost=dict(base=dict(usd=base_x, total=total(base_x), params={k: PROTOCOLO_XGB[k] for k in
                             ("n_estimators", "max_depth", "learning_rate", "subsample", "colsample_bytree")}),
                             busqueda=busqueda, completa=False))
    mejor_x = max(busqueda, key=lambda f: f["total"])
    arboles_final = int(np.median(list(mejor_x["arboles"].values())))
    guardar(xgboost=dict(base=dict(usd=base_x, total=total(base_x), params={k: PROTOCOLO_XGB[k] for k in
                         ("n_estimators", "max_depth", "learning_rate", "subsample", "colsample_bytree")}),
                         busqueda=busqueda, mejor=mejor_x, arboles_final=arboles_final,
                         contra_protocolo=comparar(mejor_x["usd"], base_x), completa=True))
    log("xgb: mejor", mejor_x["params"], round(mejor_x["total"]), f"{mejor_x['ganancia']:+.3f}", mejor_x["suben"])

# ---------------------------------------------------------------- Confirmación en días que la búsqueda no usó
if SOLO == {"A", "B", "C"} and "confirmacion_resultados" not in PREVIO:
    for v in V.values():
        v._matrices = None
    R = json.loads(SALIDA.read_text(encoding="utf-8"))
    Cv = Ventana(*CONFIRMA)
    dis, A, B = Cv.matrices()
    S = {"regla": Cv.razon(*BASE_REGLA) * Cv.m}
    for fam, nombre in (("segmento", "regla_segmento"), ("todas", "regla_todas")):
        s = Cv.m.copy()
        for c in R["regla"]["familias"][fam]["final"]["configuracion"]:
            s = s * Cv.razon(c["llave"], c["suavizado"], c["ventana"])
        S[nombre] = s
    ml = R["logistica"]["mejor"]
    S["logit"] = logistica(A, Cv.y, B, BASE_LOGIT[1], BASE_LOGIT[0])[0] * Cv.m
    p_l, coef_l, _, _ = logistica(A, Cv.y, B, ml["C"], ml["penalizacion"], SATURA)
    S["logit_ajustada"] = p_l * Cv.m
    S["xgb"] = xgb.XGBClassifier(**PROTOCOLO_XGB).fit(A, Cv.y).predict_proba(B)[:, 1] * Cv.m
    mx = R["xgboost"]["mejor"]
    S["xgb_ajustado"] = parada_temprana(A, Cv.y, Cv.dias_tr, B, {**PROTOCOLO_XGB, **mx["params"]}, TOPE_ARBOLES,
                                        PACIENCIA, VALIDACION_DIAS)[0] * Cv.m
    usd = {n: Cv.usd(s) for n, s in S.items()}
    rep = bootstrap(S, Cv.d, Cv.yt, Cv.m, K, REPLICAS, semilla=CONFIRMA[0])
    pares = [("regla_segmento", "regla"), ("regla_todas", "regla"), ("logit_ajustada", "logit"), ("xgb_ajustado", "xgb"),
             ("xgb", "regla"), ("xgb", "regla_segmento"), ("xgb", "regla_todas"), ("xgb", "logit"), ("xgb", "logit_ajustada")]
    guardar(confirmacion_resultados=dict(usd=usd, contrastes={f"{a}_vs_{b}": contraste(rep, a, b, usd) for a, b in pares},
                                         usd_fraude=float((Cv.yt * Cv.m).sum()), pagos=len(Cv.te), entrenamiento=len(Cv.tr),
                                         logit_columnas_activas=int((np.abs(coef_l) > 0).sum()), logit_columnas=int(len(coef_l))))
    log("confirmación", {n: round(u) for n, u in usd.items()})
log("listo", SALIDA.name)
