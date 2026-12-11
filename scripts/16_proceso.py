"""Versión 2, mejoras del proceso: promedio de semillas, peso por recencia y reentrenamiento semanal.

Diseño en docs/anexo_version2.md, registrado en git antes de correr. Posterior a la prueba congelada: no cambia el
protocolo ni su veredicto. Todo usa XGBoost con los hiperparámetros del protocolo.

Decide con los bloques de desarrollo del torneo (D1: días 61–90, D2: 91–120), en tres etapas, cada una sobre la anterior:
1. Semillas: el promedio de N semillas se adopta si no pierde más de 1% en D1 + D2 contra la semilla 0 (el protocolo).
   Su valor es la estabilidad: la semilla sola mueve el dinero de 4% a 5% (PR #3).
2. Recencia: peso con vida media de 30, 60 o 120 días; la mejor se adopta si sube al menos 1% en D1 + D2 y sube en los dos.
3. Semanal: reentrenar cada 7 días con los pagos de 30 días o más; se adopta si sube al menos 1% en D1 + D2 y en los dos.
Después lee la prueba (P1: días 121–151, P2: 152–182) una sola vez, sin cambiar nada. No es confirmatoria.

Uso: python scripts/16_proceso.py --conjunto F3|F4 [--rapido]   (--rapido: días 61–76 y modelos chicos; no lee la prueba)
"""
from __future__ import annotations

import argparse
import json
import platform
import time

import numpy as np
import pandas as pd
import xgboost as xgb

from revisar.datos import PRIMER_DIA_PRUEBA, cargar, verificar_fuente
from revisar.evaluacion import bootstrap, contraste, dinero, por_dia
from revisar.mejoras import ARBOLES, HILOS, PROTOCOLO, Bloque
from revisar.rutas import PROCESADOS, RESULTADOS

ap = argparse.ArgumentParser()
ap.add_argument("--conjunto", choices=("F3", "F4"), required=True)
ap.add_argument("--rapido", action="store_true")
ARGS = ap.parse_args()
CONJ, RAPIDO = ARGS.conjunto, ARGS.rapido

K, REPLICAS = 60, 1000
N_SEMILLAS = {"F3": 5, "F4": 3}[CONJ]
VIDAS = (30, 60, 120)
TOLERANCIA_SEMILLAS, MIN_GANANCIA = -0.01, 0.01
DESARROLLO = {"D1": (61, 90), "D2": (91, 120)}
PRUEBA = {"P1": (121, 151), "P2": (152, 182)}
DIA_DESARROLLO, DIA_PRUEBA, ARB = PRIMER_DIA_PRUEBA, 183, ARBOLES
if RAPIDO:
    DESARROLLO, PRUEBA = {"D1": (61, 64), "D2": (65, 68)}, {"P1": (69, 72), "P2": (73, 76)}
    DIA_DESARROLLO = DIA_PRUEBA = 77
    N_SEMILLAS, VIDAS, ARB, REPLICAS = 2, (30,), 50, 50
SEMILLAS = list(range(N_SEMILLAS))
SUFIJO = f"{CONJ}{'_rapido' if RAPIDO else ''}"
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


verificar_fuente()

# ── Desarrollo: tres etapas en orden ────────────────────────────────────────────────────────────────────────────────
df = cargar(DIA_DESARROLLO, vesta=CONJ == "F4")
assert df["dia"].max() < PRIMER_DIA_PRUEBA
B = {b: Bloque(df, ini, fin, CONJ) for b, (ini, fin) in DESARROLLO.items()}
dev = {b: {} for b in B}
tot = lambda clave: sum(dev[b][clave] for b in B)  # noqa: E731
suben = lambda a, c: all(dev[b][a] > dev[b][c] for b in B)  # noqa: E731

for b, bl in B.items():  # 1 · semillas
    ps = bl.mensual(PROTOCOLO, ARB, SEMILLAS)
    dev[b]["semillas"] = [bl.usd(p) for p in ps]
    dev[b]["protocolo"], dev[b]["promedio"] = dev[b]["semillas"][0], bl.usd(np.mean(ps, axis=0))
    log(b, "semillas", [round(u) for u in dev[b]["semillas"]], "promedio", round(dev[b]["promedio"]))
g1 = tot("promedio") / tot("protocolo") - 1
adopta1 = bool(g1 >= TOLERANCIA_SEMILLAS)
S, base = (SEMILLAS, "promedio") if adopta1 else ([0], "protocolo")
log("etapa 1", f"{g1:+.3f}", "adopta" if adopta1 else "no adopta")

for h in VIDAS:  # 2 · recencia
    for b, bl in B.items():
        dev[b][f"vida_{h}"] = bl.usd(np.mean(bl.mensual(PROTOCOLO, ARB, S, h), axis=0))
    log("vida media", h, {b: round(dev[b][f"vida_{h}"]) for b in B})
mejor_h = max(VIDAS, key=lambda h: tot(f"vida_{h}"))
g2 = tot(f"vida_{mejor_h}") / tot(base) - 1
adopta2 = bool(g2 >= MIN_GANANCIA and suben(f"vida_{mejor_h}", base))
H, base2 = (mejor_h, f"vida_{mejor_h}") if adopta2 else (None, base)
log("etapa 2", mejor_h, f"{g2:+.3f}", "adopta" if adopta2 else "no adopta")

for b, bl in B.items():  # 3 · semanal
    bl.liberar()
    dev[b]["semanal"] = bl.usd(bl.semanal(PROTOCOLO, ARB, S, H))
    log(b, "semanal", round(dev[b]["semanal"]))
g3 = tot("semanal") / tot(base2) - 1
adopta3 = bool(g3 >= MIN_GANANCIA and suben("semanal", base2))
log("etapa 3", f"{g3:+.3f}", "adopta" if adopta3 else "no adopta")
decision = {"semillas": S, "vida_media": H, "semanal": adopta3,
            "etapas": {"semillas": {"ganancia": g1, "adopta": adopta1},
                       "recencia": {"mejor_vida_media": mejor_h, "ganancia": g2, "suben_en_los_dos": suben(f"vida_{mejor_h}", base), "adopta": adopta2},
                       "semanal": {"ganancia": g3, "suben_en_los_dos": suben("semanal", base2), "adopta": adopta3}}}
del B, df

# ── Prueba: una sola lectura, sin cambiar nada ──────────────────────────────────────────────────────────────────────
df = cargar(DIA_PRUEBA, vesta=CONJ == "F4")
prueba = {}
for x, (ini, fin) in PRUEBA.items():
    bl = Bloque(df, ini, fin, CONJ)
    ps = bl.mensual(PROTOCOLO, ARB, SEMILLAS)
    P = {"Protocolo (semilla 0)": ps[0], f"Promedio de {N_SEMILLAS} semillas": np.mean(ps, axis=0),
         f"Recencia, vida media {mejor_h} días": np.mean(bl.mensual(PROTOCOLO, ARB, S, mejor_h), axis=0)}
    bl.liberar()
    P["Semanal"] = bl.semanal(PROTOCOLO, ARB, S, H)
    elegida = "Semanal" if adopta3 else (f"Recencia, vida media {mejor_h} días" if adopta2 else
                                          (f"Promedio de {N_SEMILLAS} semillas" if adopta1 else "Protocolo (semilla 0)"))
    Sc = {n: p * bl.m for n, p in P.items()}
    usd = {n: dinero(s, bl.d, bl.yt, bl.m, K) for n, s in Sc.items()}
    rep = bootstrap(Sc, bl.d, bl.yt, bl.m, K, REPLICAS, semilla=ini)
    diario = {n: por_dia(s, bl.d, bl.yt, bl.m, K) for n, s in Sc.items()}
    prot, prom, rec = list(P)[:3]
    pares = [(prom, prot), (rec, prot), ("Semanal", prot), (rec, prom), ("Semanal", prom), ("Semanal", rec)]
    prueba[x] = {"dias": [ini, fin], "usd": usd, "elegida": elegida, "semillas": [bl.usd(p) for p in ps],
                 "contrastes": {f"{a} vs {c}": {**contraste(rep, a, c, usd), "dias_gana": int((diario[a] > diario[c]).sum())}
                                for a, c in pares}}
    pd.DataFrame({"dia": bl.d, "fraude": bl.yt, "monto": bl.m, **P}).to_parquet(PROCESADOS / f"proceso_{SUFIJO}_{x}.parquet", index=False)
    log(x, {n: round(u) for n, u in usd.items()}, "elegida:", elegida)
    del bl, ps, P

R = {"conjunto": CONJ, "plataforma": platform.platform(), "hilos": HILOS, "versiones": {"xgboost": xgb.__version__},
     "diseno": {"desarrollo": DESARROLLO, "prueba": PRUEBA, "semillas": SEMILLAS, "vidas_medias": VIDAS, "arboles": ARB,
                "tolerancia_semillas": TOLERANCIA_SEMILLAS, "min_ganancia": MIN_GANANCIA, "lee_la_prueba": not RAPIDO},
     "desarrollo": dev, "decision": decision, "prueba": prueba, "segundos": round(time.time() - T0)}
(RESULTADOS / f"proceso_{SUFIJO}.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
log("listo", f"proceso_{SUFIJO}.json")
