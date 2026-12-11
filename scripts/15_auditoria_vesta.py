"""Auditoría temporal de las 367 columnas de Vesta (C1–C14, D2–D15, V1–V339). Solo días 1–120: no lee la prueba.

El protocolo dejó fuera estas columnas (F4) porque la descripción pública no dice cuándo se calculan: una columna
calculada con información posterior al pago no existiría en operación. Esta auditoría lo pone a prueba con los datos.
Diseño y resultado en docs/anexo_columnas_vesta.md.

Tres pruebas:
1. Tarjeta nueva (sin etiquetas). En el primer pago de una tarjeta dada de alta ese mismo día, una columna calculada
   con información pasada no puede saber cuántos pagos hará el cliente después. Se mide la correlación de Spearman
   entre la columna y los pagos futuros del cliente (tarjeta + dirección + día de alta).
2. Reloj de las D (sin etiquetas). Si D es "días desde un evento pasado", avanza con el calendario entre dos pagos
   del mismo cliente; si D3 es "días desde el pago anterior", se parece a la brecha hacia atrás y no a la de adelante.
3. Separación (con etiquetas, días 1–120). Una columna que separa el fraude casi perfecto por sí sola es el síntoma de
   fuga que enseña el curso. Se mide el AUC de cada columna sola.
Uso: python scripts/15_auditoria_vesta.py
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.metrics import roc_auc_score

from revisar.datos import ARCHIVO, DIA, PRIMER_DIA_PRUEBA, VESTA, verificar_fuente
from revisar.rutas import RESULTADOS

FILTRO = [("TransactionDT", "<", PRIMER_DIA_PRUEBA * DIA)]
D = [f"D{i}" for i in range(1, 16)]
DIAS_ADELANTE = 7          # la tarjeta nueva necesita al menos una semana de datos por delante
MIN_PARES, BLOQUE = 1000, 60
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    return float(pd.Series(a).rank().corr(pd.Series(b).rank()))


verificar_fuente()
base = pq.read_table(ARCHIVO, columns=["TransactionDT", "isFraud", "card1", "addr1"] + D, filters=FILTRO).to_pandas()
orden = np.argsort(base["TransactionDT"].to_numpy(), kind="stable")
base = base.iloc[orden].reset_index(drop=True)
assert base["TransactionDT"].max() < PRIMER_DIA_PRUEBA * DIA
y = base["isFraud"].astype(str).astype(float).astype(int).to_numpy()
dia_f = base["TransactionDT"].to_numpy() / DIA
dia = np.floor(dia_f).astype(int)
uid = pd.factorize(base["card1"].astype(str) + "|" + base["addr1"].astype(str) + "|" + np.floor(dia - base["D1"]).astype(str))[0]
g = pd.Series(uid).groupby(uid)
previos, n = g.cumcount().to_numpy(), g.transform("size").to_numpy()
atras = dia_f - pd.Series(dia_f).groupby(uid).shift(1).to_numpy()
adelante = pd.Series(dia_f).groupby(uid).shift(-1).to_numpy() - dia_f
nuevas = np.flatnonzero((base["D1"].to_numpy() == 0) & (previos == 0) & (dia <= PRIMER_DIA_PRUEBA - 1 - DIAS_ADELANTE))
futuros = n[nuevas] - 1
hora = (base["TransactionDT"].to_numpy() % DIA) / DIA
log("pagos", len(base), "clientes", len(np.unique(uid)), "tarjetas nuevas", len(nuevas))

# Referencias: datos del presente o del pasado que el protocolo ya usa
monto = pq.read_table(ARCHIVO, columns=["TransactionAmt"], filters=FILTRO).to_pandas()["TransactionAmt"].to_numpy()[orden]
ref = {"monto (presente)": monto, "hora del día (presente)": hora}
referencias = {k: {"rho_futuros": spearman(v[nuevas], futuros), "auc": float(max(a := roc_auc_score(y, v), 1 - a))}
               for k, v in ref.items()}


def auditar(nombre: str, x: np.ndarray) -> dict:
    out = {"con_dato": float(np.mean(~np.isnan(x))), "con_dato_tarjeta_nueva": float(np.mean(~np.isnan(x[nuevas])))}
    xn, ok = x[nuevas], ~np.isnan(x[nuevas])
    out["rho_futuros"] = spearman(xn[ok], futuros[ok]) if ok.sum() >= MIN_PARES and len(np.unique(xn[ok])) > 1 else None
    m = ~np.isnan(x)
    out["auc"] = (float(max(a := roc_auc_score(y[m], x[m]), 1 - a))
                  if m.sum() >= MIN_PARES and len(np.unique(x[m])) > 1 and 0 < y[m].sum() < m.sum() else None)
    if nombre.startswith("D"):
        dx = pd.Series(x).groupby(uid).diff().to_numpy()
        dd = pd.Series(dia_f).groupby(uid).diff().to_numpy()
        par = ~np.isnan(dx) & ~np.isnan(dd)
        out["avanza_con_reloj"] = float(np.mean(np.abs(dx[par] - dd[par]) <= 1)) if par.sum() >= MIN_PARES else None
        ok2 = ~np.isnan(x) & ~np.isnan(atras) & ~np.isnan(adelante)
        out["rho_atras"] = spearman(x[ok2], atras[ok2]) if ok2.sum() >= MIN_PARES else None
        out["rho_adelante"] = spearman(x[ok2], adelante[ok2]) if ok2.sum() >= MIN_PARES else None
        out["rho_hora"] = spearman(x[~np.isnan(x)], hora[~np.isnan(x)]) if (~np.isnan(x)).sum() >= MIN_PARES else None
    return out


columnas = {}
for c in D[1:]:
    columnas[c] = auditar(c, pd.to_numeric(base[c], errors="coerce").to_numpy(float))
resto = [c for c in VESTA if not c.startswith("D")]
for i in range(0, len(resto), BLOQUE):
    t = pq.read_table(ARCHIVO, columns=resto[i:i + BLOQUE], filters=FILTRO).to_pandas().iloc[orden].reset_index(drop=True)
    for c in resto[i:i + BLOQUE]:
        columnas[c] = auditar(c, pd.to_numeric(t[c], errors="coerce").to_numpy(float))
    log("auditadas", len(columnas), "de", len(VESTA))

T = pd.DataFrame(columnas).T
T["grupo"] = T.index.str[0]
resumen = {}
for gname, q in T.groupby("grupo"):
    r, a = q["rho_futuros"].dropna().astype(float).abs(), q["auc"].dropna().astype(float)
    resumen[gname] = {"columnas": int(len(q)), "rho_futuros_mediana": float(r.median()), "rho_futuros_max": float(r.max()),
                      "rho_futuros_max_col": str(r.idxmax()), "auc_mediana": float(a.median()), "auc_max": float(a.max()),
                      "auc_max_col": str(a.idxmax())}
    log(gname, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in resumen[gname].items()})
R = {"dias": [1, PRIMER_DIA_PRUEBA - 1], "pagos": len(base), "clientes": int(len(np.unique(uid))),
     "tarjetas_nuevas": {"primeros_pagos": len(nuevas), "vuelve_a_pagar": float(np.mean(futuros > 0)),
                         "dias_adelante_minimos": DIAS_ADELANTE},
     "referencias": referencias, "resumen": resumen,
     "columnas": {c: {k: (None if v is None or (isinstance(v, float) and np.isnan(v)) else v) for k, v in f.items() if k != "grupo"}
                  for c, f in T.drop(columns="grupo").to_dict(orient="index").items()},
     "segundos": round(time.time() - T0)}
(RESULTADOS / "auditoria_vesta.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
log("listo auditoria_vesta.json")
