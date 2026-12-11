"""Gráficas del anexo de optimización de hiperparámetros y de las explicaciones SHAP, con las primitivas de svg.py."""
from __future__ import annotations

from .svg import (AZUL, AZUL_MEDIO, GRIS, GRIS_CLARO, GRIS_MEDIO, LINEA, NARANJA, NARANJA_CLARO, NEGRO, VERDE, escala,
                  leyenda, linea, mil, pct, punto, rect, svg, texto, trazo)

LLAVE_CORTA = {
    "tarjeta": "Tarjeta (card1)", "segmento": "Segmento (protocolo)", "correo": "Correo × producto",
    "tabla": "Producto × decil de monto", "velocidad": "Velocidad de la tarjeta", "producto_tipo": "Producto × tipo",
    "producto_red_tipo": "Producto × red × tipo", "segmento_correo": "Segmento × correo",
    "tarjeta_producto": "Tarjeta × producto", "tarjeta_dir": "Tarjeta × dirección", "tarjeta_completa": "Tarjeta completa",
    "producto_hora": "Producto × hora", "producto_dispositivo": "Producto × dispositivo",
    "producto_antiguedad": "Producto × antigüedad",
}
PEN_NOMBRE = {"ridge": "Ridge (L2)", "elastic": "Elastic Net", "lasso": "Lasso (L1)"}
PEN_COLOR = {"ridge": VERDE, "elastic": AZUL_MEDIO, "lasso": AZUL}

_ESTAD = {"previos": "pagos previos", "ultimo_dia": "pagos en 24 h", "ultima_semana": "pagos en 7 días",
          "segundos_desde": "tiempo desde el anterior", "razon_monto": "monto / su promedio"}
_LLAVE = {"tarjeta": "tarjeta", "tarjeta_dir": "tarjeta + dirección", "tarjeta_dir_correo": "tarjeta + dir. + correo",
          "tarjeta_completa": "tarjeta completa", "cliente": "cliente"}
_SIMPLE = {"TransactionAmt": "Monto", "log_monto": "Monto (log)", "centavos": "Centavos del monto", "hora": "Hora",
           "dia_semana": "Día de la semana", "ProductCD": "Producto", "card1": "Tarjeta (card1)", "card2": "card2",
           "card4": "Red de la tarjeta", "card6": "Tipo de tarjeta", "addr1": "Dirección (addr1)", "addr2": "País (addr2)",
           "P_emaildomain": "Correo del comprador", "R_emaildomain": "Correo del destinatario", "DeviceType": "Tipo de dispositivo",
           "DeviceInfo": "Dispositivo", "D1": "Antigüedad de la tarjeta (D1)", "dist1": "Distancia 1", "dist2": "Distancia 2"}


def nombre_variable(v: str) -> str:
    if v in _SIMPLE:
        return _SIMPLE[v]
    if v.startswith("h_"):
        for e, en in _ESTAD.items():
            if v.endswith("_" + e):
                llave = v[2:-len(e) - 1]
                return f"{_LLAVE.get(llave, llave).capitalize()}: {en}"
    return v


def _ventana(w):
    return "todo el historial" if w is None else f"últimos {w} días"


# A · regla: la mejor configuración de cada llave contra la regla del protocolo
def regla_llaves(mejor_por_llave, protocolo_por_llave, base_total, elegida, identidad):
    filas = sorted(mejor_por_llave.items(), key=lambda kv: -kv[1]["total"])
    vmax = max(f["total"] for _, f in filas) * 1.12
    X = escala((0, vmax), (470, 1560))
    alto = 54
    el = [texto(0, 30, "Miles de USD en las tres ventanas internas, mejor suavizado y ventana de cada llave", "heading")]
    for i, (ll, f) in enumerate(filas):
        y = 70 + i * alto
        gana, ident = ll == elegida, ll in identidad
        color = AZUL if gana else (GRIS_CLARO if ident else GRIS_MEDIO)
        el += [texto(0, y + 27, LLAVE_CORTA[ll] + (" *" if ident else ""), "label-strong" if gana else "label", AZUL if gana else None),
               rect(X(0), y + 8, X(f["total"]) - X(0), 30, color),
               texto(X(f["total"]) + 12, y + 31, f"{mil(f['total'])} · s = {f['suavizado']} · {_ventana(f['ventana'])}", "axis",
                     AZUL if gana else None)]
        p = protocolo_por_llave.get(ll)
        if p is not None:
            el.append(linea(X(p), y + 2, X(p), y + 44, NEGRO, 3))
    yb = 70 + len(filas) * alto
    el += [linea(X(base_total), 60, X(base_total), yb, NARANJA, 3, True),
           texto(X(base_total) + 8, yb + 30, f"regla del protocolo: {mil(base_total)} mil", "label", NARANJA)]
    el += leyenda(0, yb + 76, [("la llave con suavizado 50 y todo el historial (protocolo)", NEGRO, "linea"),
                               ("* llave con identidad de tarjeta", GRIS_CLARO, "cuadro")], paso=None)
    return svg(1664, yb + 90, "Dólares de la mejor configuración de cada llave de la regla en las ventanas internas.", el)


# A · suavizado y ventana de la llave elegida
def regla_suavizado(filas, llave, suavizados, ventanas):
    fs = [f for f in filas if f["llave"] == llave]
    lo, hi = min(f["total"] for f in fs), max(f["total"] for f in fs)
    pad = (hi - lo) * .12 + 1
    Y = escala((lo - pad, hi + pad), (470, 80))
    X = lambda s: 160 + suavizados.index(s) * (880 / (len(suavizados) - 1))  # noqa: E731
    el = [texto(0, 30, f"{LLAVE_CORTA[llave]}: miles de USD según el suavizado", "heading")]
    paso = max(5_000, round((hi - lo) / 4 / 5_000) * 5_000)
    v = (int(lo - pad) // paso + 1) * paso
    while v < hi + pad:
        el += [linea(150, Y(v), 1060, Y(v)), texto(138, Y(v) + 7, mil(v), "axis", ancla="end")]
        v += paso
    colores = {None: GRIS_MEDIO, 60: AZUL_MEDIO, 30: AZUL}
    for w in ventanas:
        serie = sorted((f for f in fs if f["ventana"] == w), key=lambda f: f["suavizado"])
        el.append(trazo([(X(f["suavizado"]), Y(f["total"])) for f in serie], colores[w], 4))
        el += [punto(X(f["suavizado"]), Y(f["total"]), 7, colores[w]) for f in serie]
    for s in suavizados:
        el.append(texto(X(s), 512, f"{s:g}", "axis", NARANJA if s == 50 else None, "middle"))
    el += [texto(600, 552, "Suavizado s (pagos ficticios con la tasa global; 50 en el protocolo)", "label", ancla="middle")]
    el += leyenda(160, 604, [(_ventana(w), colores[w], "punto") for w in ventanas], paso=None)
    return svg(1080, 616, "Dólares de la llave elegida según el suavizado y la ventana de entrenamiento.", el)


# B · logística: Ridge, Elastic Net y Lasso según C
def logistica_penalizacion(filas, base):
    cs = sorted({f["C"] for f in filas})
    X = lambda c: 180 + cs.index(c) * (860 / (len(cs) - 1))  # noqa: E731
    lo, hi = min(f["total"] for f in filas), max(f["total"] for f in filas)
    pad = (hi - lo) * .1 + 1
    Y = escala((lo - pad, hi + pad), (470, 80))
    el = [texto(0, 30, "Logística: miles de USD en las tres ventanas según la penalización y C", "heading")]
    paso = max(10_000, round((hi - lo) / 4 / 10_000) * 10_000)
    v = (int(lo - pad) // paso + 1) * paso
    while v < hi + pad:
        el += [linea(150, Y(v), 1060, Y(v)), texto(138, Y(v) + 7, mil(v), "axis", ancla="end")]
        v += paso
    for pen in ("ridge", "elastic", "lasso"):
        serie = sorted((f for f in filas if f["penalizacion"] == pen), key=lambda f: f["C"])
        el.append(trazo([(X(f["C"]), Y(f["total"])) for f in serie], PEN_COLOR[pen], 4))
        for f in serie:
            grande = f is base or (f["penalizacion"], f["C"]) == (base["penalizacion"], base["C"])
            el.append(punto(X(f["C"]), Y(f["total"]), 12 if grande else 7, PEN_COLOR[pen]))
    las = {f["C"]: f for f in filas if f["penalizacion"] == "lasso"}
    for c in cs:
        el.append(texto(X(c), 512, f"C = {c:g}", "label", ancla="middle"))
        if c in las:
            act = las[c]["variables_activas"]
            n = round(sum(act.values()) / len(act))
            el.append(texto(X(c), 546, f"{n} var.", "axis", AZUL, "middle"))
    el += [texto(180, 590, "← más penalización", "micro"), texto(1040, 590, "menos penalización →", "micro", ancla="end"),
           texto(1060, 546, "variables que Lasso conserva", "micro", AZUL, "end")]
    el += leyenda(180, 640, [(PEN_NOMBRE[p], PEN_COLOR[p], "punto") for p in ("ridge", "elastic", "lasso")], paso=None)
    return svg(1080, 652, "Dólares de la logística con Ridge, Elastic Net y Lasso para cada valor de C.", el)


# C · XGBoost: las combinaciones de la búsqueda aleatoria, ordenadas
def xgb_busqueda(busqueda, base_total, barra):
    fs = sorted(busqueda, key=lambda f: -f["total"])
    lo, hi = min([f["total"] for f in fs] + [base_total]), max([f["total"] for f in fs] + [base_total])
    pad = (hi - lo) * .1 + 1
    Y = escala((lo - pad, hi + pad), (470, 80))
    X = lambda i: 170 + i * (880 / max(len(fs) - 1, 1))  # noqa: E731
    el = [texto(0, 30, f"XGBoost: miles de USD en las tres ventanas, {len(fs)} combinaciones al azar", "heading")]
    paso = max(5_000, round((hi - lo) / 4 / 5_000) * 5_000)
    v = (int(lo - pad) // paso + 1) * paso
    while v < hi + pad:
        el += [linea(150, Y(v), 1060, Y(v)), texto(138, Y(v) + 7, mil(v), "axis", ancla="end")]
        v += paso
    el += [linea(150, Y(base_total), 1060, Y(base_total), NARANJA, 3, True),
           texto(1060, Y(base_total) - 12, f"protocolo: {mil(base_total)} mil", "label", NARANJA, "end"),
           linea(150, Y(base_total * (1 + barra)), 1060, Y(base_total * (1 + barra)), GRIS_MEDIO, 2, True),
           texto(1060, Y(base_total * (1 + barra)) - 10, f"barra de adopción: +{barra * 100:.0f}%", "micro", ancla="end")]
    for i, f in enumerate(fs):
        el.append(punto(X(i), Y(f["total"]), 11 if i == 0 else 8, AZUL if f["adopta"] else GRIS_MEDIO))
    m = fs[0]["params"]
    el += [texto(170, 520, f"Mejor: tasa {m['learning_rate']}, profundidad {m['max_depth']}, peso mínimo {m['min_child_weight']}, "
                           f"submuestra {m['subsample']}, columnas {m['colsample_bytree']}", "micro"),
           texto(170, 548, f"λ = {m['reg_lambda']}, α = {m['reg_alpha']}, γ = {m['gamma']} · "
                           f"árboles por parada temprana: {' / '.join(str(v) for v in fs[0]['arboles'].values())}", "micro")]
    el += leyenda(170, 598, [("cumple la barra (+1% y 2 de 3 ventanas)", AZUL, "punto"), ("no la cumple", GRIS_MEDIO, "punto")], paso=None)
    return svg(1080, 610, "Dólares de cada combinación de hiperparámetros de XGBoost en la búsqueda aleatoria.", el)


# SHAP · importancia global: media del valor absoluto, en una muestra y en la cola
def shap_importancia(muestra, cola, top):
    vmax = max(max(muestra[v], cola.get(v, 0)) for v in top) * 1.15
    X = escala((0, vmax), (520, 1560))
    alto = 62
    el = [texto(520, 30, "Media de |SHAP| en escala logit", "micro")]
    for i, v in enumerate(top):
        y = 50 + i * alto
        el += [texto(0, y + 34, nombre_variable(v), "label"),
               rect(X(0), y + 8, X(muestra[v]) - X(0), 20, GRIS_MEDIO),
               rect(X(0), y + 30, X(cola.get(v, 0)) - X(0), 20, AZUL),
               texto(X(max(muestra[v], cola.get(v, 0))) + 10, y + 36, f"{muestra[v]:.2f} · {cola.get(v, 0):.2f}", "axis")]
    yb = 50 + len(top) * alto
    el += leyenda(520, yb + 34, [("muestra al azar de pagos", GRIS_MEDIO, "cuadro"), ("pagos de la cola", AZUL, "cuadro")], paso=None)
    return svg(1664, yb + 48, "Importancia SHAP de cada variable: muestra al azar y pagos de la cola.", el)


def _tono(q):
    """Del azul (valor bajo) al naranja (valor alto)."""
    a, b = (7, 107, 177), (191, 81, 40)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * q) for x, y in zip(a, b))


# SHAP · enjambre: cada punto es un pago; color, el valor de la variable
def shap_enjambre(enjambre, top):
    todos = [s for v in top for s, _ in enjambre[v]]
    lim = max(abs(min(todos)), abs(max(todos))) * 1.05
    X = escala((-lim, lim), (520, 1600))
    alto = 56
    el = [linea(X(0), 30, X(0), 40 + len(top) * alto, NEGRO, 2)]
    for i, v in enumerate(top):
        y = 50 + i * alto + 16
        el += [texto(0, y + 8, nombre_variable(v), "label"), linea(520, y, 1600, y, LINEA, 1)]
        # apila los puntos que caen cerca para que se vea la densidad
        cubetas: dict[int, int] = {}
        for s, q in sorted(enjambre[v], key=lambda t: t[0]):
            c = round(X(s) / 6)
            k = cubetas.get(c, 0)
            cubetas[c] = k + 1
            dy = ((k + 1) // 2) * 3.2 * (1 if k % 2 else -1)
            if abs(dy) <= 22:
                el.append(punto(X(s), y + dy, 3.6, _tono(q), "none", 0, .85))
    yb = 50 + len(top) * alto + 20
    for t in (-lim * .66, -lim * .33, 0, lim * .33, lim * .66):
        el.append(texto(X(t), yb + 20, f"{t:+.1f}" if abs(t) > 1e-9 else "0", "axis", ancla="middle"))
    el += [texto(X(-lim), yb + 58, "← baja la probabilidad", "micro"), texto(X(lim), yb + 58, "sube la probabilidad →", "micro", ancla="end"),
           texto(X(0), yb + 58, "SHAP (logit)", "micro", ancla="middle")]
    for j in range(11):
        el.append(rect(520 + j * 22, yb + 82, 22, 16, _tono(j / 10)))
    el += [texto(520 + 11 * 22 + 12, yb + 97, "valor de la variable: bajo → alto (categóricas: tasa de fraude de la categoría)", "micro")]
    return svg(1664, yb + 110, "Gráfico de enjambre SHAP: contribución de cada variable en una muestra de pagos.", el)


# SHAP · los dos fraudes del día 166: del valor base a la probabilidad del modelo
def shap_casos(casos, titulos):
    el = []
    ancho, x0s = 760, (0, 900)
    for (nombre, c), x0, titulo in zip(casos.items(), x0s, titulos):
        pasos = [(nombre_variable(k["variable"]), k["shap"]) for k in c["contribuciones"]] + [("Resto de variables", c["resto"])]
        acum = [c["valor_base"]]
        for _, s in pasos:
            acum.append(acum[-1] + s)
        lo, hi = min(acum) - .3, max(acum) + .3
        X = escala((lo, hi), (x0 + 300, x0 + ancho))
        el += [texto(x0, 30, titulo, "label-strong"),
               texto(x0, 62, f"{c['monto']:,.0f} USD × {c['probabilidad'] * 100:.0f}% = {c['fraude_esperado']:,.0f} USD esperados · "
                             + ("entra a la cola" if c["en_cola"] else "no entra"), "micro", AZUL if c["en_cola"] else NARANJA)]
        y = 96
        el += [texto(x0, y + 22, "Valor base (promedio)", "label"), linea(X(acum[0]), y + 2, X(acum[0]), y + 36, NEGRO, 3)]
        for i, (n, s) in enumerate(pasos):
            y = 96 + (i + 1) * 46
            a, b = acum[i], acum[i + 1]
            el += [texto(x0, y + 22, n, "micro" if len(n) > 26 else "label"),
                   rect(X(min(a, b)), y + 4, abs(X(b) - X(a)), 28, NARANJA if s > 0 else AZUL_MEDIO),
                   texto(X(max(a, b)) + 8, y + 25, f"{s:+.2f}", "axis")]
        y = 96 + (len(pasos) + 1) * 46
        el += [texto(x0, y + 22, "Logit del modelo", "label-strong"), linea(X(acum[-1]), y + 2, X(acum[-1]), y + 36, NEGRO, 3),
               texto(X(acum[-1]) + 10, y + 26, f"{acum[-1]:.2f} → p = {c['probabilidad'] * 100:.1f}%", "axis", NEGRO)]
    yb = 96 + (len(pasos) + 2) * 46
    el += leyenda(0, yb + 30, [("sube la probabilidad", NARANJA, "cuadro"), ("la baja", AZUL_MEDIO, "cuadro")], paso=None)
    return svg(1664, yb + 44, "Explicación SHAP de dos fraudes del día 166: uno que entra a la cola y uno que no.", el)


__all__ = ["regla_llaves", "regla_suavizado", "logistica_penalizacion", "xgb_busqueda", "shap_importancia", "shap_enjambre",
           "shap_casos", "nombre_variable", "LLAVE_CORTA", "PEN_NOMBRE", "GRIS", "NARANJA_CLARO", "pct"]
