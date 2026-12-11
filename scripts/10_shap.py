"""SHAP del modelo final (XGB|F3) en la prueba P2 (días 152-182), con TreeSHAP de XGBoost (pred_contribs).

Entrena igual que 03_prueba.py: pagos de días anteriores a 122. Junta las columnas de la matriz (cuantil, faltante y
una por categoría) en la variable de origen. Guarda resultados/shap.json.
"""
from __future__ import annotations

import json
import time

import numpy as np
import xgboost as xgb

from revisar.datos import bloque, cargar, verificar_fuente
from revisar.politicas import XGB, Diseno
from revisar.rutas import RESULTADOS

verificar_fuente()
T0 = time.time()
K = 60


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


df = cargar(183, vesta=True)
tr, te = bloque(df, 152, 182)
dis = Diseno(tr, "F3")
A, B = dis.matriz(tr), dis.matriz(te)
modelo = xgb.XGBClassifier(**XGB).fit(A, tr["fraude"].to_numpy())
p = modelo.predict_proba(B)[:, 1]
log("modelo listo", A.shape, B.shape)

contrib = modelo.get_booster().predict(xgb.DMatrix(B), pred_contribs=True)  # log-odds; última columna = base
base, phi = float(contrib[0, -1]), contrib[:, :-1]
log("shap listo", phi.shape)


JUNTAS = {"TransactionAmt": "monto", "log_monto": "monto"}


def columna(nombre: str) -> str:
    if nombre.startswith("falta_"):
        return nombre[len("falta_"):]
    if nombre in dis.num:
        return nombre
    return max((c for c in dis.cat if nombre.startswith(c + "_")), key=len)


def origen(nombre: str) -> str:  # monto y log del monto son la misma información
    c = columna(nombre)
    return JUNTAS.get(c, c)


variables = sorted({origen(n) for n in dis.nombres})
NUMERICAS = set(dis.num) | {"monto"}
idx = {v: [i for i, n in enumerate(dis.nombres) if origen(n) == v] for v in variables}
V = np.column_stack([phi[:, idx[v]].sum(axis=1) for v in variables])  # SHAP por variable de origen

# Lista de revisión de cada día: 60 pagos con mayor probabilidad × monto
m, d, y = te["TransactionAmt"].to_numpy(float), te["dia"].to_numpy(), te["fraude"].to_numpy()
fe = p * m
lista = np.zeros(len(te), bool)
for dia in np.unique(d):
    i = np.flatnonzero(d == dia)
    lista[i[np.argsort(-fe[i])[:K]]] = True

media_abs = np.abs(V).mean(axis=0)
orden = np.argsort(-media_abs)
X = te.assign(monto=te["TransactionAmt"])


def resumen(j: int) -> dict:
    v = variables[j]
    s = V[:, j]
    out = {"variable": v, "media_abs": float(media_abs[j]), "media_abs_lista": float(np.abs(s[lista]).mean()),
           "es_numerica": v in NUMERICAS}
    if v in NUMERICAS:  # dirección: correlación de rangos entre el valor y su SHAP
        x = X[v].to_numpy(float)
        ok = ~np.isnan(x)
        rx = np.argsort(np.argsort(x[ok])); rs = np.argsort(np.argsort(s[ok]))
        out["spearman"] = float(np.corrcoef(rx, rs)[0, 1]) if ok.sum() > 100 else None
        out["falta"] = float(1 - ok.mean())
        qs = np.quantile(x[ok], [0.1, 0.5, 0.9]) if ok.any() else [None] * 3
        out["cuantiles"] = [float(q) for q in qs]
        bajo, alto = ok & (x <= qs[0]), ok & (x >= qs[2])
        out["shap_bajo"], out["shap_alto"] = float(s[bajo].mean()), float(s[alto].mean())
        out["shap_falta"] = float(s[~ok].mean()) if (~ok).any() else None
    else:
        if v == "M1-M9":
            return out
        g = te[v].astype(str).to_frame("c").assign(s=s).groupby("c")["s"].agg(["mean", "count"])
        g = g[g["count"] >= 200].sort_values("mean")
        out["categorias_sube"] = [[str(k), float(r["mean"]), int(r["count"])] for k, r in g.tail(3)[::-1].iterrows()]
        out["categorias_baja"] = [[str(k), float(r["mean"]), int(r["count"])] for k, r in g.head(3).iterrows()]
    return out


def valor(k: int, v: str):
    if v == "M1-M9":
        return None
    x = X.iloc[k][v]
    return None if x != x else str(x)


# Ejemplo: el pago con mayor fraude esperado del día 166
i166 = np.flatnonzero(d == 166)
k = int(i166[np.argmax(fe[i166])])
contrib_k = V[k]
top_k = np.argsort(-np.abs(contrib_k))[:8]
ejemplo = {"dia": 166, "monto": float(m[k]), "probabilidad": float(p[k]), "fraude": int(y[k]), "base_logodds": base,
           "logodds": float(base + contrib_k.sum()),
           "contribuciones": [{"variable": variables[j], "shap": float(contrib_k[j]),
                               "valor": valor(k, variables[j])}
                              for j in top_k],
           "resto": float(contrib_k.sum() - contrib_k[top_k].sum())}

R = {"modelo": "XGB|F3", "periodo": "P2", "dias": [152, 182], "entrena_hasta_dia": 121, "pagos": int(len(te)),
     "variables": len(variables), "base_logodds": base,
     "suma_media_abs": float(media_abs.sum()),
     "top": [resumen(j) for j in orden[:20]],
     "todas": [[variables[j], float(media_abs[j]), float(np.abs(V[lista, j]).mean())] for j in orden],
     "pagos_lista": int(lista.sum()),
     "ejemplo": ejemplo}
(RESULTADOS / "shap.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
log("guardado", RESULTADOS / "shap.json")
