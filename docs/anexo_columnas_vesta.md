# Anexo: auditoría temporal de las columnas de Vesta

Escrito el 29 de noviembre de 2026, después de la prueba congelada. No cambia el protocolo (`docs/protocolo.md`) ni
su veredicto: el resultado oficial sigue siendo XGBoost con F3.

## Por qué

El protocolo dejó fuera las 367 columnas que construyó Vesta (C1–C14, D2–D15 y V1–V339; con ellas, el conjunto F4)
porque la descripción pública no dice en qué momento se calculan, y una columna con información posterior al pago no
existiría en operación. Fue la decisión prudente antes de la prueba, pero dejó fuera la mayor mejora medida en el
proyecto. Con el mismo XGBoost y los mismos hiperparámetros, F4 lleva más dinero que F3 en los cuatro bloques:

| Bloque | Días | F3 (miles de USD) | F4 (miles de USD) | Cambio | Precisión de la cola F3 → F4 |
|---|---|---:|---:|---:|---|
| Desarrollo D1 | 61–90 | 183.7 | 219.7 | +19.6% | |
| Desarrollo D2 | 91–120 | 264.2 | 299.0 | +13.2% | |
| Prueba P1 | 121–151 | 211.4 | 229.2 | +8.4% | 33% → 46% |
| Prueba P2 | 152–182 | 226.7 | 246.7 | +8.8% | 28% → 41% |

En la prueba, el intervalo pareado de 95% de F3 contra F4 queda entero bajo cero en los dos meses (−14.7% a −0.7% y
−13.9% a −2.0%). El AUC sube de 0.87 a 0.91. Estas cifras son las de la corrida congelada (`resultados/desarrollo.csv`
y `resultados/prueba.json`), donde F4 se midió como diagnóstico.

La pregunta pendiente no es de rendimiento sino de legitimidad: ¿estas columnas usan información posterior al pago?

## Cómo se auditó

`scripts/15_auditoria_vesta.py`, solo con los días 1–120; resultados en `resultados/auditoria_vesta.json`. El cliente
es el del protocolo: tarjeta + dirección + día de alta.

1. **Tarjeta nueva, sin etiquetas.** En el primer pago de una tarjeta dada de alta ese mismo día (119,236 pagos, con
   al menos una semana de datos por delante), una columna calculada con información pasada no puede saber cuántos pagos
   hará el cliente después. Se mide la correlación de Spearman entre la columna y esos pagos futuros. Referencias con
   datos del presente: el monto da −0.035 y la hora del día −0.206 (de noche paga otro tipo de cliente).
2. **Reloj de las D, sin etiquetas.** Si una D cuenta los días desde un evento pasado, avanza con el calendario entre dos
   pagos del mismo cliente, se parece a la brecha con el pago anterior y no a la brecha con el siguiente, y no existe
   en el primer pago de una tarjeta nueva.
3. **Separación, con etiquetas de los días 1–120.** Una sola columna que separa el fraude casi perfecto (AUC cercano a
   0.99) es el síntoma de fuga que señala el curso. Se mide el AUC de cada columna sola.

## Resultado

| Grupo | Columnas | Correlación con los pagos futuros: mediana / máxima | AUC de la columna sola: mediana / máxima |
|---|---:|---|---|
| C | 14 | 0.074 / 0.094 (C1) | 0.631 / 0.684 (C4) |
| D | 14 | 0.056 / 0.223 (D9) | 0.598 / 0.746 (D5) |
| V | 339 | 0.016 / 0.092 (V302) | 0.567 / 0.743 (V258) |

- **Ninguna columna conoce la actividad futura del cliente.** Todas las C y V quedan por debajo de 0.1, entre el monto y
  la hora del día. La única que pasa de 0.2 es D9, que es la hora del día: su correlación con la hora es 0.998.
- **Las D se comportan como relojes anclados en el pasado.** D1 y D2 avanzan con el calendario en 100% y 99% de los
  pares. D3 sigue a los días desde el pago anterior (0.95) y no a los días hasta el siguiente (0.44). D2 y D3 están
  vacías en el primer pago de una tarjeta nueva (0%, contra cerca de 50% en general): no hay pago anterior.
- **Ninguna columna separa el fraude por sí sola.** El AUC más alto es 0.746, lejos de 0.99.

## Qué dice y qué no

La auditoría descarta las formas comunes de fuga temporal: columnas calculadas al final del periodo, conteos que
incluyen pagos futuros o relojes que miran hacia adelante. No demuestra que Vesta haya calculado todo en tiempo real.
Una columna podría usar información que llega después del pago, como un contracargo, sin delatarse en estas pruebas.
También es posible que algunas V resuman el historial de contracargos de la cuenta, que en estos datos se mezcla con la
regla con que Vesta propaga la etiqueta (reporte, sección 8). Por eso la recomendación pasa por el piloto y por una
pregunta a Vesta.

Contexto de negocio: el equipo de riesgo del caso es el de Vesta, y estas son sus propias variables, entregadas con
cada pago. En operación, lo único que hay que confirmar es que se calculan antes del cierre del día.

## Recomendación

**Versión 2 del modelo: XGBoost con F4 y los hiperparámetros del protocolo**, para el siguiente reentrenamiento.

- Lleva 8–9% más dinero que F3 en los dos meses de prueba, con intervalos fuera de cero, y gana en los cuatro bloques.
- Ningún bloque es nuevo para F4: todos se leyeron en el torneo y en la prueba congelada. La recomendación descansa en
  la consistencia de los cuatro bloques y en esta auditoría, no en una prueba confirmatoria.
- Antes de adoptarla: preguntar a Vesta en qué momento se calcula cada grupo de columnas, y medirla en el piloto
  pareado contra F3, con F3 como respaldo.

## Transparencia

Las tres pruebas se exploraron primero en borradores y después se formalizaron en el script con los mismos criterios.
No hubo umbrales fijados de antemano: las referencias son la hora del día (un dato del presente) y el AUC cercano a
0.99 que el curso señala como síntoma de fuga. La auditoría no usa ningún pago del día 121 en adelante.
