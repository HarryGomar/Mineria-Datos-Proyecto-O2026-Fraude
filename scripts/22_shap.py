"""Explicaciones SHAP del modelo congelado (XGBoost con F3) en el segundo mes de prueba (días 152–182).

XGBoost calcula los valores SHAP exactos de sus árboles (TreeSHAP, `pred_contribs=True`): para cada pago, la
contribución de cada columna a la probabilidad en escala logit; la suma de las contribuciones más el valor base da el
logit del modelo. Las columnas de la matriz de diseño (valor transformado, indicador de faltante, una por categoría) se
suman por variable original. No elige nada: el modelo es el congelado, entrenado con los días 1–121.

Salidas: importancia global (media del valor absoluto) en una muestra de pagos y en la cola; puntos para el gráfico de
enjambre; los dos fraudes del día 166 de la lámina 4; y los tres motivos principales de cada pago de la cola de ese día.

Explica al modelo oficial, el del veredicto y la lámina 4. El modelo que se entrega es la versión 2
(docs/anexo_version2.md); estas contribuciones no son las suyas.

Uso: python scripts/22_shap.py
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
import xgboost as xgb

from revisar.datos import bloque, cargar, verificar_fuente
from revisar.evaluacion import dinero, seleccion
from revisar.optimizacion import shap_por_variable, variable_de_columna
from revisar.politicas import XGB, Diseno
from revisar.rutas import RESULTADOS

K, PERIODO, DIA_EJEMPLO = 60, (152, 182), 166
CASOS = {"revisado": (554.0, 0.10112), "pasa": (30.0, 0.80393)}  # (monto, probabilidad) en la lámina 4
MUESTRA, TOP, PUNTOS = 3000, 12, 600
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


verificar_fuente()
df = cargar(PERIODO[1] + 1)
tr, te = bloque(df, *PERIODO)
dis = Diseno(tr, "F3")
A, B = dis.matriz(tr), dis.matriz(te)
mod = xgb.XGBClassifier(**XGB).fit(A, tr["fraude"].to_numpy())
p = mod.predict_proba(B)[:, 1]
m, d, yt = te["TransactionAmt"].to_numpy(float), te["dia"].to_numpy(), te["fraude"].to_numpy()
usd = dinero(p * m, d, yt, m, K)
congelado = json.loads((RESULTADOS / "prueba.json").read_text(encoding="utf-8"))["P2"]["usd"]["XGB|F3"]
# prueba.json se generó en otra máquina: con las mismas versiones, el punto flotante de otro CPU mueve la cola ~1-2%.
# Los datos son idénticos (las reglas reproducen el dólar exacto); se acepta hasta 3% y se guarda la diferencia.
diferencia = (usd - congelado) / congelado
assert abs(diferencia) < 0.03, (usd, congelado)
log("modelo reentrenado", round(usd), "congelado", round(congelado), f"diferencia {diferencia:+.2%}")

variables = variable_de_columna(dis.nombres, dis.num, dis.cat)
cola = seleccion(p * m, d, K)
rng = np.random.default_rng(0)
idx_muestra = np.sort(rng.choice(len(te), MUESTRA, replace=False))
idx_cola = np.flatnonzero(cola)
idx_dia = np.flatnonzero(d == DIA_EJEMPLO)
idx = np.unique(np.concatenate([idx_muestra, idx_cola, idx_dia]))
booster = mod.get_booster()
contrib = booster.predict(xgb.DMatrix(B[idx]), pred_contribs=True)
logit = np.log(p[idx] / (1 - p[idx]))
assert np.allclose(contrib.sum(axis=1), logit, atol=1e-3), "las contribuciones no suman el logit del modelo"
S, base = shap_por_variable(contrib, variables)
S.index = idx
log("contribuciones", S.shape, "valor base", float(base[0]))

# Valor de cada variable para colorear el enjambre: percentil de la numérica; para una categórica, la tasa de fraude
# de su categoría en el entrenamiento (alto = categoría con más fraude).
valor = {}
for v in S.columns:
    if v in dis.num:
        x = te[v].to_numpy(float)
        valor[v] = pd.Series(x).rank(pct=True).to_numpy()
    else:
        tasa = tr.groupby(v)["fraude"].mean()
        valor[v] = pd.Series(te[v].map(tasa).fillna(tr["fraude"].mean()).to_numpy()).rank(pct=True).to_numpy()


def importancia(ix):
    return S.loc[ix].abs().mean().sort_values(ascending=False)


imp_muestra, imp_cola = importancia(idx_muestra), importancia(idx_cola)
top = list(imp_muestra.index[:TOP])
pts = rng.choice(idx_muestra, PUNTOS, replace=False)
enjambre = {v: [[float(S.at[i, v]), float(valor[v][i])] for i in pts] for v in top}


def explicar(i, n=6):
    s = S.loc[i].sort_values(key=np.abs, ascending=False)
    fila = te.iloc[i]
    return dict(monto=float(m[i]), probabilidad=float(p[i]), fraude_esperado=float(p[i] * m[i]), fraude=int(yt[i]),
                en_cola=bool(cola[i]), producto=str(fila["ProductCD"]), valor_base=float(base[0]),
                logit=float(np.log(p[i] / (1 - p[i]))), resto=float(s.iloc[n:].sum()),
                contribuciones=[dict(variable=v, shap=float(c), valor=None if pd.isna(fila[v]) else
                                     (float(fila[v]) if v in dis.num else str(fila[v]))) for v, c in s.iloc[:n].items()])


casos = {}
for nombre, (monto, prob) in CASOS.items():
    cand = idx_dia[(yt[idx_dia] == 1) & np.isclose(m[idx_dia], monto)]
    # Mismo motivo que arriba: la probabilidad de la lámina viene del modelo de la otra máquina. El pago se identifica
    # por día, fraude y monto; si hay varios candidatos, el más cercano en probabilidad.
    i = int(cand[np.argmin(np.abs(p[cand] - prob))])
    casos[nombre] = {**explicar(i), "candidatos": int(len(cand)), "probabilidad_lamina": prob}
    log(nombre, casos[nombre]["monto"], round(casos[nombre]["probabilidad"], 4), casos[nombre]["contribuciones"][:3])

cola_dia = sorted((i for i in idx_dia if cola[i]), key=lambda i: -p[i] * m[i])
motivos = []
for i in cola_dia:
    s = S.loc[i]
    pos = s[s > 0].sort_values(ascending=False).head(3)
    motivos.append(dict(monto=float(m[i]), probabilidad=float(p[i]), fraude_esperado=float(p[i] * m[i]), fraude=int(yt[i]),
                        producto=str(te.iloc[i]["ProductCD"]), motivos=[[v, float(c)] for v, c in pos.items()]))

out = dict(periodo=PERIODO, usd=usd, usd_congelado=congelado, diferencia_congelado=float(diferencia), valor_base=float(base[0]), muestra=MUESTRA, pagos_cola=int(len(idx_cola)),
           importancia_muestra={v: float(x) for v, x in imp_muestra.items()},
           importancia_cola={v: float(x) for v, x in imp_cola.items()},
           top=top, enjambre=enjambre, casos=casos, dia=DIA_EJEMPLO, motivos_cola=motivos)
(RESULTADOS / "shap.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
log("listo shap.json", top[:6])
