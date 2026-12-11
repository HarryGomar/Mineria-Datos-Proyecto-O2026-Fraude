"""Agrega a presentacion/crispdm/presentacion.html la lámina de SHAP y los anexos de métricas, variables y calidad.

Lee resultados/shap.json (10_shap.py) y resultados/metricas.json (10b_metricas.py); las tablas de calidad, supuestos,
fuga y escenarios se copian de presentacion/que-pagos-revisar.html. Se puede correr varias veces: primero quita las
láminas que agregó antes.
"""
from __future__ import annotations

import html
import json
import math
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DECK = RAIZ / "presentacion" / "crispdm" / "presentacion.html"
ORIGINAL = RAIZ / "presentacion" / "que-pagos-revisar.html"
SH = json.loads((RAIZ / "resultados" / "shap.json").read_text(encoding="utf-8"))
ME = json.loads((RAIZ / "resultados" / "metricas.json").read_text(encoding="utf-8"))

AZUL, GRIS, TINTA, TEXTO, MUTED, LINEA, NARANJA = "#076BB1", "#C9D1DB", "#0B0D12", "#343B48", "#586172", "#E0E5EC", "#BF5128"
FUENTE = "font-family:Inter,Arial,sans-serif"
DISPLAY = "font-family:'Space Grotesk',Arial,sans-serif"

NOMBRE = {
    "monto": "Monto del pago", "centavos": "Centavos del monto", "D1": "Días desde el alta (D1)",
    "card6": "Tipo de tarjeta", "card3": "card3 (tarjeta, anónima)", "card1": "card1 (tarjeta, anónima)",
    "card2": "card2 (tarjeta, anónima)", "card5": "card5 (tarjeta, anónima)", "card4": "Red de la tarjeta",
    "R_emaildomain": "Correo del destinatario", "P_emaildomain": "Correo del comprador",
    "h_tarjeta_previos": "Pagos previos de la tarjeta", "h_cliente_ultima_semana": "Pagos del cliente en 7 días",
    "h_cliente_previos": "Pagos previos del cliente", "h_cliente_segundos_desde": "Tiempo desde su pago anterior",
    "M1-M9": "Banderas M1–M9 (anónimas)", "addr1": "Dirección de cobro (addr1)", "id_01": "id_01 (identidad, anónima)",
    "hora": "Hora del día", "ProductCD": "Producto", "DeviceType": "Tipo de dispositivo", "DeviceInfo": "Dispositivo",
    "h_tarjeta_completa_razon_monto": "Monto frente a los previos de la tarjeta",
}
CATEG = {"credit": "crédito", "debit": "débito", "NA": "sin dato", "nan": "sin dato"}
ANONIMAS = {"card1", "card2", "card3", "card5", "addr1", "M1-M9"}


def nombre(v: str) -> str:
    return NOMBRE.get(v, v)


def direccion(t: dict) -> str:
    v = t["variable"]
    if v == "centavos":
        assert t["spearman"] < -0.3 and t["shap_bajo"] > 0 > t["shap_alto"]
        return "monto sin centavos → más riesgo"
    if t["es_numerica"]:
        r = t.get("spearman")
        if r is None or abs(r) < 0.3:
            return "efecto mixto"
        return "más alto → más riesgo" if r > 0 else "más bajo → más riesgo"
    if v in ANONIMAS:
        return "depende del código"
    def corto(lista):
        out = []
        for c in lista:
            if len(" y ".join(out + [c])) > 20:
                break
            out.append(c)
        return out or lista[:1]
    sube = corto([CATEG.get(c, c) for c, s, _ in t["categorias_sube"] if s > 0])
    baja = corto([CATEG.get(c, c) for c, s, _ in t["categorias_baja"] if s < 0])
    v_ = lambda l, a, b: " y ".join(l) + (a if len(l) == 1 else b)  # noqa: E731
    partes = ([v_(sube, " sube", " suben")] if sube else []) + ([v_(baja, " baja", " bajan")] if baja else [])
    return "; ".join(partes)


def pct(x: float, d: int = 0) -> str:
    return f"{100 * x:.{d}f}%"


def svg_barras_shap(n: int = 10) -> str:
    top = SH["top"][:n]
    total = SH["suma_media_abs"]
    fila, x0, ancho, y0 = 56, 470, 520, 50
    vmax = top[0]["media_abs"]
    h = y0 + fila * n + 10
    out = [f'<svg viewBox="0 0 1664 {h}" style="width:1664px;height:{h}px" xmlns="http://www.w3.org/2000/svg" role="img" '
           f'aria-label="Parte del efecto SHAP total de las {n} variables con más efecto en el modelo final.">',
           f'<text x="{x0}" y="26" style="{FUENTE};font-size:22px;fill:{MUTED}">Parte del efecto total sobre la probabilidad</text>',
           f'<text x="{x0 + ancho + 110}" y="26" style="{FUENTE};font-size:22px;fill:{MUTED}">Cómo mueve el riesgo</text>']
    for i, t in enumerate(top):
        y = y0 + i * fila
        w = ancho * t["media_abs"] / vmax
        color = AZUL if i < 3 else GRIS
        out += [f'<text x="{x0 - 20}" y="{y + 31}" text-anchor="end" style="{FUENTE};font-size:27px;font-weight:{600 if i < 3 else 400};fill:{TINTA}">{html.escape(nombre(t["variable"]))}</text>',
                f'<rect x="{x0}" y="{y + 8}" width="{w:.1f}" height="{fila - 20}" fill="{color}"/>',
                f'<text x="{x0 + w + 12:.1f}" y="{y + 31}" style="{FUENTE};font-size:24px;font-weight:600;fill:{AZUL if i < 3 else TEXTO}">{pct(t["media_abs"] / total)}</text>',
                f'<text x="{x0 + ancho + 110}" y="{y + 31}" style="{FUENTE};font-size:24px;fill:{TEXTO}">{html.escape(direccion(t))}</text>']
    out.append("</svg>")
    return "".join(out)


def sig(z: float) -> float:
    return 1 / (1 + math.exp(-z))


def logit(p: float) -> float:
    return math.log(p / (1 - p))


def svg_cascada() -> str:
    e = SH["ejemplo"]
    filas = [(f'{nombre(c["variable"])}' + (f': {fmt_valor(c)}' if c["valor"] is not None else ""), c["shap"]) for c in e["contribuciones"]]
    filas.append(("Resto de las variables", e["resto"]))
    cum, puntos = e["base_logodds"], []
    for et, s in filas:
        puntos.append((et, cum, cum + s))
        cum += s
    assert abs(cum - e["logodds"]) < 1e-3 and abs(sig(cum) - e["probabilidad"]) < 1e-3
    lo = min(min(a, b) for _, a, b in puntos) - 0.25
    hi = max(max(a, b) for _, a, b in puntos) + 0.35
    x0, ancho, fila, y0 = 560, 1060, 45, 60
    X = lambda z: x0 + ancho * (z - lo) / (hi - lo)  # noqa: E731
    n = len(puntos) + 2
    h = y0 + fila * n + 50
    out = [f'<svg viewBox="0 0 1664 {h}" style="width:1664px;height:{h}px" xmlns="http://www.w3.org/2000/svg" role="img" '
           f'aria-label="Contribución SHAP de cada variable a la probabilidad del pago de {e["monto"]:.0f} USD.">']
    for p in (0.02, 0.05, 0.1, 0.25, 0.5):
        z = logit(p)
        if lo < z < hi:
            out += [f'<line x1="{X(z):.1f}" x2="{X(z):.1f}" y1="{y0 - 10}" y2="{y0 + fila * n}" stroke="{LINEA}" stroke-width="2"/>',
                    f'<text x="{X(z):.1f}" y="{y0 - 22}" text-anchor="middle" style="{FUENTE};font-size:22px;fill:{MUTED}">{pct(p)}</text>']
    out.append(f'<text x="{x0 - 20}" y="{y0 - 22}" text-anchor="end" style="{FUENTE};font-size:22px;fill:{MUTED}">Probabilidad de fraude</text>')

    def linea(i, et, z, fuerte):
        y = y0 + i * fila
        return [f'<text x="{x0 - 20}" y="{y + 33}" text-anchor="end" style="{FUENTE};font-size:25px;font-weight:{600 if fuerte else 400};fill:{TINTA}">{html.escape(et)}</text>',
                f'<rect x="{X(z) - 5:.1f}" y="{y + 10}" width="10" height="{fila - 18}" fill="{TINTA}"/>',
                f'<text x="{X(z) + 16:.1f}" y="{y + 34}" style="{DISPLAY};font-size:28px;font-weight:600;fill:{TINTA}">{pct(sig(z), 1)}</text>']

    out += linea(0, "Pago promedio (punto de partida)", e["base_logodds"], True)
    for i, (et, a, b) in enumerate(puntos, start=1):
        y = y0 + i * fila
        color = AZUL if b > a else NARANJA
        out += [f'<text x="{x0 - 20}" y="{y + 33}" text-anchor="end" style="{FUENTE};font-size:25px;fill:{TEXTO}">{html.escape(et)}</text>',
                f'<rect x="{X(min(a, b)):.1f}" y="{y + 10}" width="{abs(X(b) - X(a)):.1f}" height="{fila - 18}" fill="{color}"/>']
    out += linea(n - 1, f"Este pago: {e['monto']:,.0f} USD", e["logodds"], True)
    out.append("</svg>")
    return "".join(out)


def fmt_valor(c: dict) -> str:
    v, val = c["variable"], c["valor"]
    if v in ("monto", "TransactionAmt"):
        return f"{float(val):,.0f} USD"
    if v == "D1":
        return f"{float(val):.0f} días"
    if v == "centavos":
        return "0" if float(val) == 0 else f"{float(val):.2f}"
    if v == "card6":
        return CATEG.get(val, val)
    if v == "h_cliente_ultima_semana":
        return f"{float(val):.0f}"
    try:
        return f"{float(val):.1f}"
    except ValueError:
        return val


PIE_ANEXO = '<div class="pie"><p>Anexos</p><p>Qué pagos revisar</p></div>'


def lamina(sid, titulo, fase, cuerpo, nota="", pie=PIE_ANEXO, aside=""):
    return (f'<section id="{sid}" class="lamina anx" data-agregada="10c">\n<h2>{titulo}</h2>\n<p class="fase">{fase}</p>\n{cuerpo}\n'
            + (f'<p class="nota">{nota}</p>\n' if nota else "") + f"{pie}\n<aside>{aside}</aside>\n</section>\n")


def shap_principal() -> str:
    CORTO = {"centavos": "centavos", "monto": "monto", "D1": "días desde el alta", "card6": "tipo de tarjeta"}
    top3 = [CORTO.get(t["variable"], nombre(t["variable"]).split(" (")[0].lower()) for t in SH["top"][:3]]
    parte3 = sum(t["media_abs"] for t in SH["top"][:3]) / SH["suma_media_abs"]
    titulo = f"{top3[0].capitalize()}, {top3[1]} y {top3[2]} pesan más"
    nota = (f"SHAP medio sin signo del modelo final · Prueba, días {SH['dias'][0]}–{SH['dias'][1]}, {SH['pagos']:,} pagos · "
            f"Las tres primeras suman {pct(parte3)} del efecto")
    aside = (f"[30 s] Para ver qué usa el modelo, calculamos SHAP: cuánto mueve cada variable la probabilidad de cada pago. "
             f"Lo que más pesa es {top3[0]}, {top3[1]} y {top3[2]}: juntas, {pct(parte3)} del efecto. Las tarjetas de crédito, "
             f"las tarjetas recién dadas de alta y los montos altos suben el riesgo. Son señales que un analista reconoce.")
    return lamina("shap", titulo, "Fase 5 · Evaluación · Qué aprendió el modelo", f'<div class="fig completa">{svg_barras_shap()}</div>',
                  nota, '<div class="pie"><p>Sección 3 de 4 · El modelo y la prueba</p><p>Qué pagos revisar</p></div>', aside)


def shap_pago() -> str:
    e = SH["ejemplo"]
    estado = "era fraude" if e["fraude"] == 1 else "era legítimo"
    titulo = f"Por qué el pago de {e['monto']:,.0f} USD encabezó la lista del día {e['dia']}"
    nota = (f"Valores SHAP del modelo final; azul sube la probabilidad, naranja la baja · El pago {estado} · "
            f"Fraude esperado: {pct(e['probabilidad'])} × {e['monto']:,.0f} = {e['probabilidad'] * e['monto']:,.0f} USD")
    aside = (f"Anexo. El pago que encabezó la lista del día {e['dia']}: parte de {pct(sig(e['base_logodds']), 1)} y termina en "
             f"{pct(e['probabilidad'])}. Lo suben sobre todo una tarjeta dada de alta hace pocos días, el monto alto y varios pagos del "
             f"cliente en la semana. El pago {estado}.")
    return lamina("a-shap-pago", titulo, "Fase 5 · Evaluación · SHAP de un pago real", f'<div class="fig completa">{svg_cascada()}</div>', nota, aside=aside)


def variables(N: int = 12) -> str:
    filas = []
    total = SH["suma_media_abs"]
    for t in SH["top"][:N]:
        filas.append(f'<tr><th>{html.escape(nombre(t["variable"]))}</th><td>{html.escape(direccion(t))}</td>'
                     f'<td class="num">{pct(t["media_abs"] / total, 1)}</td><td class="num">{t["media_abs_lista"]:.2f}</td></tr>')
    resto = 1 - sum(t["media_abs"] for t in SH["top"][:N]) / total
    cuerpo = ('<table class="t-anx chica"><thead><tr><th>Variable</th><th>Cómo mueve el riesgo</th><th class="num">Parte del efecto</th>'
              '<th class="num">SHAP medio en la lista</th></tr></thead><tbody>' + "".join(filas) + '</tbody></table>')
    nota = (f"Las otras {SH['variables'] - N} variables suman {pct(resto)} del efecto · SHAP medio sin signo, en log-odds, "
            f"dentro de los {SH['pagos_lista']:,} pagos que entraron a la lista · Monto incluye su logaritmo")
    return lamina("a-variables", f"Las {N} variables con más efecto en el modelo", "Fase 5 · Evaluación · Variables importantes (SHAP)",
                  cuerpo, nota, aside="Anexo. Las doce variables que más mueven la probabilidad, con la dirección de su efecto.")


def metricas() -> str:
    pol = [("modelo", "Modelo"), ("logistica", "Logística"), ("regla", "Regla")]
    filas = [("AUC", "auc", 3, True), ("PR-AUC", "pr_auc", 3, True), ("Brier", "brier", 4, False), ("Log-loss", "log_loss", 3, False),
             ("Precisión", "precision", 1, True), ("Recall (pagos)", "recall", 1, True), ("F1", "f1", 3, True),
             ("Recall (dólares)", "recall_usd", 1, True), ("Exactitud", "exactitud", 1, True), ("Especificidad", "especificidad", 1, True),
             ("F1 máximo, umbral libre", "f1_max_umbral", 3, True)]
    gana = True
    cab = "".join(f'<th class="num{" m" if c == "modelo" else ""}">{n} · {per}</th>' for c, n in pol for per in ("P1", "P2"))
    cuerpo = [f'<table class="t-anx met"><thead><tr><th>Métrica</th>{cab}</tr></thead><tbody>']
    for et, k, dec, mayor in filas:
        celdas = []
        for c, _ in pol:
            for per in ("P1", "P2"):
                v = ME[per][c][k]
                txt = "—" if v is None else (pct(v, dec) if k in ("precision", "recall", "recall_usd", "exactitud", "especificidad") else f"{v:.{dec}f}")
                celdas.append(f'<td class="num{" m" if c == "modelo" else ""}">{txt}</td>')
        for per in ("P1", "P2"):
            vals = [ME[per][c][k] for c, _ in pol if ME[per][c][k] is not None]
            mejor = max(vals) if mayor else min(vals)
            gana &= ME[per]["modelo"][k] == mejor
        cuerpo.append(f"<tr><th>{et}</th>{''.join(celdas)}</tr>")
    cuerpo.append("</tbody></table>")
    titulo = "El modelo gana en todas las métricas, no solo en dólares" if gana else "Todas las métricas de clasificación en la prueba"
    tasa = (ME["P1"]["fraudes"] + ME["P2"]["fraudes"]) / (ME["P1"]["pagos"] + ME["P2"]["pagos"])
    nota = (f"Precisión, recall, F1, exactitud y especificidad: en el punto de operación, 60 pagos al día por probabilidad × monto · "
            f"Exactitud alta en todas porque {pct(1 - tasa, 1)} de los pagos son legítimos · La regla da una tasa por segmento, no una probabilidad: sin Brier ni log-loss · "
            f"F1 máximo: el mejor umbral de probabilidad sin cupo")
    aside = ("Anexo. Todas las métricas de clasificación. El modelo es mejor que la logística y la regla en cada una y en los dos meses. "
             "La exactitud no sirve para comparar: con 96% de legítimos, cualquiera pasa de 94%.")
    return lamina("a-metricas", titulo, "Fase 5 · Evaluación · Métricas de clasificación", "".join(cuerpo), nota, aside=aside)


def original(titulo: str) -> str:
    s = ORIGINAL.read_text(encoding="utf-8")
    m = re.search(r'<section class="slide apendice appendix" data-title="' + re.escape(titulo) + r'">(.*?)</section>', s, re.S)
    assert m, titulo
    return m.group(1)


def portar(sid, titulo_orig, fase, aside, titulo=None) -> str:
    b = original(titulo_orig)
    b = re.sub(r'<p class="kicker">.*?</p>', "", b)
    nota = re.search(r"<footer>(.*?)</footer>", b, re.S)
    b = re.sub(r"<footer>.*?</footer>", "", b, flags=re.S)
    h2 = re.search(r"<h2>(.*?)</h2>", b, re.S).group(1)
    b = re.sub(r"<h2>.*?</h2>", "", b, flags=re.S)
    b = b.replace('class="tabla chica"', 'class="t-anx chica"').replace('class="tabla"', 'class="t-anx"')
    return lamina(sid, titulo or h2, fase, b, nota.group(1) if nota else "", aside=aside)


def escenarios() -> str:
    b = original("La ventaja se mantiene en todos los escenarios")
    tabla = re.search(r'<table class="matrix compacta">.*?</table>', b, re.S).group(0)
    clave = re.search(r'<p class="matrix-key">(.*?)</p>', b, re.S).group(1)
    peor = re.findall(r'<p class="big">(.*?)</p>', b)[0], re.findall(r'<p class="measure green">(.*?)</p>', b)[0]
    foot = re.search(r"<footer>(.*?)</footer>", b, re.S).group(1)
    nota = f"{clave} · Peor caso: {peor[0]} contra la regla y {peor[1]} contra la logística · {foot}"
    return lamina("a-escenarios", "La ventaja se mantiene en todos los escenarios", "Fase 5 · Evaluación · Robustez",
                  f'<div class="matriz-anx">{tabla}</div>', nota,
                  aside="Anexo. Con la mitad o el doble del cupo, sin los pagos más caros o con el monto topado, el modelo sigue ganando.")


CSS = """
.anx .nota { margin:auto 0 0; padding-top:18px; font-size:21px; line-height:1.35; color:#586172; }
.t-anx { width:1664px; border-collapse:collapse; font:400 26px/1.3 'Inter', Arial, sans-serif; color:#343B48; }
.t-anx th, .t-anx td { text-align:left; padding:15px 26px 15px 0; border-bottom:2px solid #E0E5EC; vertical-align:top; }
.t-anx thead th { color:#586172; font:500 22px/1.15 'Inter', Arial, sans-serif; border-bottom-color:#A5AEBC; }
.t-anx tbody th { font:600 26px/1.25 'Inter', Arial, sans-serif; color:#0B0D12; width:25%; }
.t-anx .num { text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums; }
.t-anx tr > :last-child { padding-right:0; }
.t-anx code { font:500 .9em 'JetBrains Mono', Consolas, monospace; }
.t-anx .obs { color:#076BB1; font-weight:600; white-space:nowrap; }
.t-anx .sup { color:#BF5128; font-weight:600; white-space:nowrap; }
.t-anx.chica { font-size:23px; }
.t-anx.chica tbody th { font-size:23px; }
.t-anx.chica th, .t-anx.chica td { padding:10px 22px 10px 0; }
.t-anx.met { font-size:24px; }
.t-anx.met th, .t-anx.met td { padding:9px 18px 9px 0; }
.t-anx.met tbody th { font-size:24px; width:22%; }
.t-anx.met .m { color:#076BB1; font-weight:600; }
.matriz-anx .matrix { width:1664px; border-spacing:7px 5px; table-layout:fixed; }
.matriz-anx .matrix th, .matriz-anx .matrix td { text-align:center; padding:10px; font:400 25px/1.2 'Inter', Arial, sans-serif; }
.matriz-anx .matrix thead th { color:#586172; font-weight:500; vertical-align:bottom; }
.matriz-anx .matrix th:first-child { width:26%; text-align:left; padding-left:0; }
.matriz-anx .matrix tbody th { font-weight:600; color:#0B0D12; }
.matriz-anx .matrix th small { display:block; color:#586172; font-size:20px; font-weight:400; margin-top:3px; }
.matriz-anx .matrix td { background:var(--cell, #F3F5F8); white-space:nowrap; }
.matriz-anx .matrix td b { font:600 34px/1 'Space Grotesk', Arial, sans-serif; letter-spacing:-.03em; color:#0B0D12; }
.matriz-anx .matrix td b.muted { color:#586172; }
"""

s = DECK.read_text(encoding="utf-8")
s = re.sub(r'<section id="[^"]+" class="lamina anx" data-agregada="10c">.*?</section>\n', "", s, flags=re.S)
s = re.sub(r"\n/\* 10c \*/.*?/\* fin 10c \*/", "", s, flags=re.S)
s = s.replace("\n</style>", "\n/* 10c */" + CSS + "/* fin 10c */\n</style>", 1)


def despues(s: str, sid: str, nuevo: str) -> str:
    m = re.search(r'<section id="' + re.escape(sid) + r'".*?</section>\n', s, re.S)
    assert m, sid
    return s[:m.end()] + nuevo + s[m.end():]


s = despues(s, "auc", shap_principal())
s = despues(s, "a-deciles",
            portar("a-calidad", "Calidad de los datos: faltantes, fechas relativas y etiqueta propagada",
                   "Fase 2 · Comprensión de los datos · Verificar la calidad",
                   "Anexo. Faltantes, fechas relativas y etiqueta propagada, y qué hicimos con cada uno.",
                   titulo="Calidad de los datos: faltantes, fechas y etiqueta propagada")
            + portar("a-supuestos", "Qué se observa y qué se supone", "Fase 2 · Comprensión de los datos · Supuestos",
                     "Anexo. Qué medimos directamente y qué suponemos; los supuestos afectan igual a todas las políticas."))
s = despues(s, "a-preparacion",
            portar("a-fuga", "Seis controles contra la fuga de información", "Fase 3 · Preparación de los datos · Evitar la fuga",
                   "Anexo. Los seis controles para que el modelo no vea el futuro ni la etiqueta."))
s = despues(s, "a-traza", metricas() + escenarios() + variables() + shap_pago())
DECK.write_text(s, encoding="utf-8", newline="")
print("láminas:", len(re.findall(r"<section\b", s)))
