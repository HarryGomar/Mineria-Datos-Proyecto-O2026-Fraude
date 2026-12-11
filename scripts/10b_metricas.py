"""Todas las métricas de clasificación de la prueba (P1 y P2) para el anexo: AUC, PR-AUC, Brier, log-loss y, en el
punto de operación (60 pagos al día por probabilidad × monto), precisión, recall, F1, exactitud y especificidad.

Lee los puntajes que guardó 03_prueba.py; no vuelve a entrenar. Comprueba que la matriz coincide con prueba.json.
Guarda resultados/metricas.json.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, f1_score, log_loss, roc_auc_score

from revisar.evaluacion import seleccion
from revisar.politicas import puntaje
from revisar.rutas import PROCESADOS, RESULTADOS

SEL = json.loads((RESULTADOS / "desarrollo_seleccion.json").read_text(encoding="utf-8"))
PRUEBA = json.loads((RESULTADOS / "prueba.json").read_text(encoding="utf-8"))
POLITICAS = {"modelo": SEL["final"], "logistica": SEL["mejor_logit"], "regla": SEL["mejor_regla"]}
K = 60

R = {"politicas": POLITICAS, "K": K}
for per in ("P1", "P2"):
    df = pd.read_parquet(PROCESADOS / f"prueba_puntajes_{per}.parquet")
    y, m, d = df["fraude"].to_numpy(), df["monto"].to_numpy(float), df["dia"].to_numpy()
    base = float(y.mean())
    R[per] = {"pagos": int(len(y)), "fraudes": int(y.sum()), "tasa": base,
              "brier_tasa_media": float(brier_score_loss(y, np.full(len(y), base)))}
    for clave, nombre in POLITICAS.items():
        p = df[nombre].to_numpy(float)
        sel = seleccion(puntaje(nombre.split("|")[0], p, m), d, K)
        vp, fp = int((sel & (y == 1)).sum()), int((sel & (y == 0)).sum())
        fn, vn = int((~sel & (y == 1)).sum()), int((~sel & (y == 0)).sum())
        ref = PRUEBA[per]["matriz"][nombre]
        assert (vp, fp, fn, vn) == (ref["revisado_fraude"]["pagos"], ref["revisado_legitimo"]["pagos"],
                                    ref["no_revisado_fraude"]["pagos"], ref["no_revisado_legitimo"]["pagos"]), (per, nombre)
        prec, rec = vp / (vp + fp), vp / (vp + fn)
        es_prob = not nombre.startswith("R_")  # la regla da una tasa histórica por segmento, no una probabilidad por pago
        pc = np.clip(p, 1e-6, 1 - 1e-6)
        # Mejor F1 posible con un umbral de probabilidad (sin cupo), para comparar con el punto de operación
        orden = np.argsort(-p)
        vp_acum = np.cumsum(y[orden])
        n = np.arange(1, len(y) + 1)
        f1_curva = 2 * vp_acum / (n + y.sum())
        j = int(np.argmax(f1_curva))
        R[per][clave] = {
            "auc": float(roc_auc_score(y, p)), "pr_auc": float(average_precision_score(y, p)),
            "brier": float(brier_score_loss(y, p)) if es_prob else None,
            "log_loss": float(log_loss(y, pc)) if es_prob else None,
            "vp": vp, "fp": fp, "fn": fn, "vn": vn,
            "precision": prec, "recall": rec, "f1": float(f1_score(y, sel)),
            "exactitud": (vp + vn) / len(y), "especificidad": vn / (vn + fp),
            "recall_usd": float((sel * y * m).sum() / (y * m).sum()),
            "usd": float((sel * y * m).sum()),
            "f1_max_umbral": float(f1_curva[j]), "revisiones_f1_max_por_dia": float((j + 1) / len(np.unique(d))),
        }
(RESULTADOS / "metricas.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
for per in ("P1", "P2"):
    for c in POLITICAS:
        r = R[per][c]
        print(per, c, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
