"""Optimización de hiperparámetros con validación cruzada temporal: reglas, logística (Ridge, Lasso, Elastic Net)
y XGBoost. La usan scripts/20_optimizacion.py (desarrollo) y scripts/21_optimizacion_prueba.py (lectura de la prueba).

No modifica los módulos congelados (datos.py, politicas.py, evaluacion.py): usa su matriz de diseño (`Diseno`) y su
cola (`dinero`). La regla generalizada reproduce exactamente las reglas del protocolo con sus valores originales.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression

# ---------------------------------------------------------------- reglas: tasa histórica suavizada × monto

# Campos que empiezan con "_" se calculan por bloque (los cortes de monto salen del entrenamiento).
LLAVES = {
    "tarjeta": ["card1"],
    "segmento": ["ProductCD", "card4", "card6", "DeviceType"],
    "correo": ["P_emaildomain", "ProductCD"],
    "tabla": ["ProductCD", "_decil"],
    "velocidad": ["ProductCD", "_vel_previos", "_vel_dia"],
    "producto_tipo": ["ProductCD", "card6"],
    "producto_red_tipo": ["ProductCD", "card4", "card6"],
    "segmento_correo": ["ProductCD", "card4", "card6", "DeviceType", "P_emaildomain"],
    "tarjeta_producto": ["card1", "ProductCD"],
    "tarjeta_dir": ["card1", "addr1"],
    "tarjeta_completa": ["card1", "card2", "card3", "card4", "card5", "card6"],
    "producto_hora": ["ProductCD", "_hora"],
    "producto_dispositivo": ["ProductCD", "DeviceInfo"],
    "producto_antiguedad": ["ProductCD", "_antiguedad"],
}
# Las llaves del protocolo (politicas.reglas), con su nombre de regla.
PROTOCOLO_REGLAS = {"tarjeta": "R_tarjeta", "segmento": "R_segmento", "correo": "R_correo", "tabla": "R_tabla",
                    "velocidad": "R_velocidad"}
# Llaves con identidad de tarjeta: su tasa es el historial de contracargos de la tarjeta, que en estos datos está
# inflado porque Vesta propaga la etiqueta de fraude a la cuenta. Se buscan aparte de las llaves de segmento.
IDENTIDAD = ("tarjeta", "tarjeta_dir", "tarjeta_producto", "tarjeta_completa")
SUAVIZADOS = (1, 5, 10, 25, 50, 100, 250, 1000)
VENTANAS = (None, 60, 30)  # días de entrenamiento más recientes; None = todo el entrenamiento (el protocolo)


def _tramos(x: pd.Series, cortes) -> np.ndarray:
    return np.searchsorted(cortes, x.fillna(0).to_numpy(), side="right")


def _campo(d: pd.DataFrame, c: str, cortes_monto) -> pd.Series:
    if c == "_decil":
        return pd.Series(_tramos(d["TransactionAmt"], cortes_monto), index=d.index).astype(str)
    if c == "_vel_previos":
        return pd.Series(_tramos(d["h_tarjeta_dir_previos"], [0.5, 2.5, 9.5]), index=d.index).astype(str)
    if c == "_vel_dia":
        return pd.Series(_tramos(d["h_tarjeta_dir_ultimo_dia"], [0.5, 1.5]), index=d.index).astype(str)
    if c == "_hora":
        return (d["hora"] // 3).astype(int).astype(str)
    if c == "_antiguedad":  # días desde el alta de la tarjeta (D1), en tramos
        return pd.Series(np.searchsorted([0.5, 7.5, 30.5, 180.5], d["D1"].fillna(-1).to_numpy(), side="right"),
                         index=d.index).astype(str)
    return d[c].astype(str)


def codigos(tr: pd.DataFrame, te: pd.DataFrame, llave: str) -> tuple[np.ndarray, np.ndarray]:
    """Código entero de la llave en entrenamiento y evaluación (el mismo grupo tiene el mismo código)."""
    cortes = list(np.quantile(tr["TransactionAmt"], np.linspace(0, 1, 11)[1:-1]))

    def cadena(d):
        k = _campo(d, LLAVES[llave][0], cortes)
        for c in LLAVES[llave][1:]:
            k = k + "|" + _campo(d, c, cortes)
        return k
    cod, _ = pd.factorize(pd.concat([cadena(tr), cadena(te)], ignore_index=True))
    return cod[:len(tr)], cod[len(tr):]


def tasa(ctr: np.ndarray, ytr: np.ndarray, cte: np.ndarray, suavizado: float) -> np.ndarray:
    """Tasa de fraude suavizada hacia la tasa global, como en politicas._tasa. Grupo nuevo: la tasa global."""
    prior = ytr.mean()
    n = int(max(ctr.max(initial=0), cte.max(initial=0))) + 1
    fraudes = np.bincount(ctr, weights=ytr, minlength=n)
    pagos = np.bincount(ctr, minlength=n)
    t = (fraudes + suavizado * prior) / (pagos + suavizado)
    return np.where(pagos[cte] > 0, t[cte], prior)


def ventana(dias_tr: np.ndarray, w: int | None) -> np.ndarray:
    return np.ones(len(dias_tr), bool) if w is None else dias_tr > dias_tr.max() - w


def combinar(tasas: list[np.ndarray], prior: float) -> np.ndarray:
    """Varias tasas en una: la tasa global por el producto de las razones tasa / tasa global (Bayes ingenuo)."""
    out = np.full(len(tasas[0]), prior)
    for t in tasas:
        out = out * (t / prior)
    return out


# ---------------------------------------------------------------- logística: Ridge (L2), Lasso (L1) y Elastic Net

PENALIZACIONES = {"ridge": 0.0, "elastic": 0.5, "lasso": 1.0}  # proporción L1 (l1_ratio)
CS = (0.001, 0.003, 0.01, 0.03, 0.1, 0.3)


def logistica(A, y, B, C: float, penalizacion: str, max_iter: int = 300):
    """Devuelve probabilidad para B, coeficientes, iteraciones y si convergió. Ridge usa lbfgs, igual que el
    protocolo; Lasso y Elastic Net usan saga (las numéricas ya están en escala normal por el diseño)."""
    l1 = PENALIZACIONES[penalizacion]
    if l1 == 0.0:
        mod = LogisticRegression(C=C, max_iter=3000)
    else:
        mod = LogisticRegression(C=C, penalty="elasticnet", l1_ratio=l1, solver="saga", max_iter=max_iter, tol=1e-4,
                                 random_state=0)
    with warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always", ConvergenceWarning)
        mod.fit(A, y)
    convergio = not any(issubclass(a.category, ConvergenceWarning) for a in avisos)
    return mod.predict_proba(B)[:, 1], mod.coef_.ravel(), int(np.max(mod.n_iter_)), convergio


def variable_de_columna(nombres: list[str], num: list[str], cat: list[str]) -> list[str]:
    """Variable original de cada columna de la matriz de diseño (numérica, indicador de faltante o one-hot)."""
    nums, cats = set(num), sorted(cat, key=len, reverse=True)
    out = []
    for n in nombres:
        if n in nums:
            out.append(n)
        elif n.startswith("falta_") and n[6:] in nums:
            out.append(n[6:])
        else:
            out.append(next(c for c in cats if n.startswith(c + "_")))
    return out


# ---------------------------------------------------------------- XGBoost: búsqueda aleatoria

ESPACIO_XGB = {
    "learning_rate": [0.03, 0.05, 0.1],
    "max_depth": [4, 6, 8, 10],
    "min_child_weight": [1, 5, 20],
    "subsample": [0.6, 0.8, 1.0],
    "colsample_bytree": [0.3, 0.5, 0.8],
    "reg_lambda": [1, 5, 20],
    "reg_alpha": [0, 1],
    "gamma": [0, 1],
}


def parada_temprana(A, y, dias_tr, B, params: dict, tope: int = 3000, paciencia: int = 150, dias_validacion: int = 10):
    """La misma lógica que variables.parada_temprana: valida con los últimos días del entrenamiento, elige el número
    de árboles por pérdida logarítmica y reentrena con todo el entrenamiento y 10% más de árboles. Usa xgb.train con
    un DMatrix de validación: la API de sklearn arma la validación como QuantileDMatrix y con matrices dispersas
    tarda unas 30 veces más por ronda. Devuelve la probabilidad para B y el mejor número de árboles."""
    import xgboost as xgb

    ajuste = dias_tr < dias_tr.max() - dias_validacion + 1
    nucleo = {"objective": "binary:logistic", "eval_metric": "logloss", "tree_method": params.get("tree_method", "hist"),
              "eta": params["learning_rate"], "max_depth": params["max_depth"], "subsample": params["subsample"],
              "colsample_bytree": params["colsample_bytree"], "min_child_weight": params.get("min_child_weight", 1),
              "lambda": params.get("reg_lambda", 1), "alpha": params.get("reg_alpha", 0), "gamma": params.get("gamma", 0),
              "seed": params.get("random_state", 0), "nthread": params.get("n_jobs", 16)}
    dtr = xgb.QuantileDMatrix(A[ajuste], y[ajuste], nthread=nucleo["nthread"])
    dva = xgb.DMatrix(A[~ajuste], y[~ajuste], nthread=nucleo["nthread"])
    b = xgb.train(nucleo, dtr, tope, evals=[(dva, "validacion")], early_stopping_rounds=paciencia, verbose_eval=False)
    mejor = int(b.best_iteration) + 1
    final = xgb.XGBClassifier(**{**params, "n_estimators": int(round(mejor * 1.1))}).fit(A, y)
    return final.predict_proba(B)[:, 1], mejor


def muestra_xgb(n: int, semilla: int = 0) -> list[dict]:
    """n combinaciones distintas del espacio, al azar con semilla fija."""
    rng = np.random.default_rng(semilla)
    vistas, out = set(), []
    while len(out) < n:
        c = {k: v[int(rng.integers(len(v)))] for k, v in ESPACIO_XGB.items()}
        c = {k: (float(v) if isinstance(v, float) else int(v)) for k, v in c.items()}
        clave = tuple(sorted(c.items()))
        if clave not in vistas:
            vistas.add(clave)
            out.append(c)
    return out


# ---------------------------------------------------------------- SHAP: contribuciones por variable original

def shap_por_variable(contrib: np.ndarray, variables: list[str]) -> tuple[pd.DataFrame, np.ndarray]:
    """Suma las contribuciones (log-odds) de las columnas de cada variable original. La última columna de
    `pred_contribs` es el valor base. Devuelve un DataFrame pagos × variables y el valor base."""
    base = contrib[:, -1]
    df = pd.DataFrame(contrib[:, :-1], columns=variables)
    return df.T.groupby(level=0, sort=False).sum().T, base


def puntaje_regla(tr: pd.DataFrame, te: pd.DataFrame, configuracion: list[dict]) -> np.ndarray:
    """Monto × producto de las razones tasa / tasa global de cada llave de la configuración (una o varias)."""
    s = te["TransactionAmt"].to_numpy(float).copy()
    y, dias = tr["fraude"].to_numpy(), tr["dia"].to_numpy()
    for c in configuracion:
        sel = ventana(dias, c["ventana"])
        ctr, cte = codigos(tr, te, c["llave"])
        s = s * tasa(ctr[sel], y[sel], cte, c["suavizado"]) / y[sel].mean()
    return s
