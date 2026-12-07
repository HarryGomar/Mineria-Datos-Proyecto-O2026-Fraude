"""El modelo final en operación: la versión 2 (docs/anexo_version2.md) lista para entrenar cada semana, guardarse y
armar la cola de cada noche. Usa las piezas de mejoras.py y los módulos congelados sin modificarlos."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb

from .evaluacion import seleccion
from .mejoras import K, matriz, modelo
from .politicas import Diseno

FICHA = ("opera_desde_dia", "aprende_de_dias", "pagos", "fraudes", "columnas")


class ModeloFinal:
    """Se entrena cada semana con los pagos que ya tienen etiqueta (al menos `margen` días de antigüedad): un diseño
    del conjunto y un XGBoost por semilla. Cada noche puntúa los pagos del día con el promedio de semillas y manda a
    la cola los K de mayor fraude esperado (probabilidad × monto), con la misma regla de selección que la evaluación."""

    def __init__(self, conjunto: str, params: dict, arboles: int, semillas, margen: int = 30):
        self.conjunto, self.params, self.arboles = conjunto, dict(params), int(arboles)
        self.semillas, self.margen = [int(s) for s in semillas], int(margen)
        self.dis, self.xgb, self.ficha = None, [], {}

    @classmethod
    def version2(cls, config: dict) -> "ModeloFinal":
        """Con la configuración que adoptó scripts/18_version2.py (resultados/version2.json, clave "version2")."""
        if config.get("vida_media"):
            raise ValueError("La versión 2 adoptada no usa peso por recencia.")
        return cls(config["conjunto"], config["params"], config["arboles"], config["semillas"])

    def entrenar(self, df: pd.DataFrame, dia: int) -> "ModeloFinal":
        """El modelo que opera desde el día `dia`: aprende de los pagos de los días anteriores a dia − margen."""
        tr = df[df["dia"] < dia - self.margen].reset_index(drop=True)
        self.dis = Diseno(tr, self.conjunto)
        A, y = matriz(self.dis, tr), tr["fraude"].to_numpy()
        self.xgb = [modelo(A, y, self.params, self.arboles, s).get_booster() for s in self.semillas]
        self.ficha = {"opera_desde_dia": int(dia), "aprende_de_dias": [int(tr["dia"].min()), int(tr["dia"].max())],
                      "pagos": int(len(tr)), "fraudes": int(y.sum()), "columnas": int(A.shape[1])}
        return self

    def probabilidad(self, d: pd.DataFrame) -> np.ndarray:
        B = matriz(self.dis, d)
        return np.mean([b.inplace_predict(B) for b in self.xgb], axis=0)

    def cola(self, d: pd.DataFrame, k: int = K) -> pd.DataFrame:
        """Los k pagos de cada día con mayor fraude esperado, ordenados de mayor a menor dentro de cada día. Conserva el
        índice de `d` para poder cruzar la cola con otras columnas."""
        p = self.probabilidad(d)
        monto = d["TransactionAmt"].to_numpy(float)
        sel = seleccion(p * monto, d["dia"].to_numpy(), k)
        out = d.loc[sel, ["dia", "TransactionDT", "TransactionAmt", "ProductCD", "card4", "card6"]].copy()
        out["probabilidad"], out["fraude_esperado"] = p[sel], (p * monto)[sel]
        return out.sort_values(["dia", "fraude_esperado"], ascending=[True, False])

    def guardar(self, carpeta) -> dict[str, str]:
        """Guarda el diseño, un XGBoost por semilla y la ficha; devuelve la huella SHA-256 de cada archivo."""
        carpeta = Path(carpeta)
        carpeta.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.dis, carpeta / "diseno.joblib")
        for s, b in zip(self.semillas, self.xgb):
            b.save_model(carpeta / f"xgboost_semilla{s}.ubj")
        ficha = {"conjunto": self.conjunto, "params": self.params, "arboles": self.arboles, "semillas": self.semillas,
                 "margen": self.margen, **self.ficha}
        (carpeta / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=1), encoding="utf-8")
        return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(carpeta.iterdir()) if f.is_file()}

    @classmethod
    def abrir(cls, carpeta) -> "ModeloFinal":
        carpeta = Path(carpeta)
        f = json.loads((carpeta / "ficha.json").read_text(encoding="utf-8"))
        m = cls(f["conjunto"], f["params"], f["arboles"], f["semillas"], f["margen"])
        m.dis = joblib.load(carpeta / "diseno.joblib")
        m.xgb = [xgb.Booster(model_file=str(carpeta / f"xgboost_semilla{s}.ubj")) for s in m.semillas]
        m.ficha = {k: f[k] for k in FICHA}
        return m
