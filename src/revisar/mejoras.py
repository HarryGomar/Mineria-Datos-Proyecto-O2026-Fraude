"""Piezas de la versión 2, posteriores a la prueba (docs/anexo_version2.md): promedio de semillas, peso por recencia,
reentrenamiento semanal y XGBoost con hiperparámetros dados. Solo importa los módulos congelados; no los modifica."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
import scipy.sparse as sp
import xgboost as xgb

from .datos import bloque
from .evaluacion import dinero
from .politicas import XGB, Diseno

HILOS = os.cpu_count()
K = 60
TROZO = 100_000
FIJOS = {"tree_method": "hist", "eval_metric": "logloss", "n_jobs": HILOS}
PROTOCOLO = {"learning_rate": XGB["learning_rate"], "max_depth": XGB["max_depth"], "min_child_weight": 1.0,
             "subsample": XGB["subsample"], "colsample_bytree": XGB["colsample_bytree"], "reg_lambda": 1.0}
ARBOLES = XGB["n_estimators"]


def matriz(dis: Diseno, d: pd.DataFrame) -> sp.csr_matrix:
    """La matriz de diseño del protocolo, armada por tramos de filas y guardada en 32 bits para que F4 quepa en 8 GB.
    Cada fila se transforma igual que con Diseno.matriz; XGBoost usa 32 bits por dentro de todos modos."""
    return sp.vstack([dis.matriz(d.iloc[i:i + TROZO]).astype(np.float32) for i in range(0, len(d), TROZO)]).tocsr()


def pesos_recencia(dias: np.ndarray, vida_media: float | None) -> np.ndarray | None:
    """Peso 1/2 cada `vida_media` días hacia atrás desde el último día de entrenamiento; promedio 1. None = sin peso."""
    if not vida_media:
        return None
    w = 0.5 ** ((dias.max() - dias) / vida_media)
    return w / w.mean()


def modelo(A, y, params: dict, arboles: int, semilla: int, w=None) -> xgb.XGBClassifier:
    return xgb.XGBClassifier(**FIJOS, **params, n_estimators=int(arboles), random_state=int(semilla)).fit(A, y, sample_weight=w)


def por_semilla(A, y, B, params: dict, arboles: int, semillas, w=None) -> list[np.ndarray]:
    """Probabilidad de cada semilla; el promedio de semillas es np.mean(..., axis=0)."""
    return [modelo(A, y, params, arboles, s, w).predict_proba(B)[:, 1] for s in semillas]


class Bloque:
    """Entrenamiento (días < inicio − margen) y evaluación (inicio a fin) con la matriz de diseño del conjunto."""

    def __init__(self, df: pd.DataFrame, ini: int, fin: int, conjunto: str, margen: int = 30):
        self.df, self.ini, self.fin, self.conjunto, self.margen = df, ini, fin, conjunto, margen
        self.tr, self.te = bloque(df, ini, fin, margen)
        self.y, self.dias_tr = self.tr["fraude"].to_numpy(), self.tr["dia"].to_numpy()
        self.yt, self.d = self.te["fraude"].to_numpy(), self.te["dia"].to_numpy()
        self.m = self.te["TransactionAmt"].to_numpy(float)
        self.A = self.B = None

    def matrices(self):
        """Arma las matrices una vez y suelta la copia del entrenamiento, que ya no hace falta."""
        if self.A is None:
            if self.tr is None:
                raise RuntimeError("Las matrices ya se liberaron; después de liberar() solo queda semanal().")
            dis = Diseno(self.tr, self.conjunto)
            self.A, self.B = matriz(dis, self.tr), matriz(dis, self.te)
            self.tr = None
        return self.A, self.B

    def liberar(self):
        self.A = self.B = self.tr = None

    def usd(self, p: np.ndarray) -> float:
        return dinero(p * self.m, self.d, self.yt, self.m, K)

    def mensual(self, params: dict, arboles: int, semillas, vida_media=None) -> list[np.ndarray]:
        """Un modelo para todo el bloque, como en el protocolo. Devuelve la probabilidad de cada semilla."""
        A, B = self.matrices()
        return por_semilla(A, self.y, B, params, arboles, semillas, pesos_recencia(self.dias_tr, vida_media))

    def semanal(self, params: dict, arboles: int, semillas, vida_media=None, paso: int = 7) -> np.ndarray:
        """Reentrena cada `paso` días: cada semana usa los pagos con al menos `margen` días de antigüedad. La primera
        semana es el modelo mensual. Devuelve el promedio de semillas."""
        p = np.empty(len(self.te))
        for s in range(self.ini, self.fin + 1, paso):
            tr = self.df[self.df["dia"] < s - self.margen].reset_index(drop=True)
            k = (self.d >= s) & (self.d <= min(s + paso - 1, self.fin))
            dis = Diseno(tr, self.conjunto)
            A, B = matriz(dis, tr), matriz(dis, self.te[k])
            y, w = tr["fraude"].to_numpy(), pesos_recencia(tr["dia"].to_numpy(), vida_media)
            del tr, dis
            p[k] = np.mean(por_semilla(A, y, B, params, arboles, semillas, w), axis=0)
            del A, B
        return p
