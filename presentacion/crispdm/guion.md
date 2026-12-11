# Guion: Qué pagos revisar (versión CRISP-DM)

Cuatro secciones de unos 2 minutos cada una (alrededor de 280 palabras). El número entre corchetes es el tiempo aproximado de cada lámina. Las láminas de anexos no se presentan: se usan solo si preguntan.

---

## Sección 1. El problema (Fase 1: comprensión del negocio)

**Lámina 1. Portada · Lámina 2. Sección 1** [10 s]
Cada noche, el equipo de riesgo de Vesta puede revisar a mano 60 pagos. La pregunta de este proyecto es sencilla: ¿cuáles 60?

**Lámina 3. Perder menos por fraude con el mismo equipo** [45 s]
Vesta procesa y garantiza pagos en línea: cuando un pago resulta fraude, Vesta paga el contracargo. Su objetivo de negocio es perder menos dinero por fraude sin crecer su equipo de revisión, y el éxito se mide en dólares detenidos al mes frente a sus reglas actuales.
En minería de datos, esto es una clasificación binaria: con lo que se sabe ese día, estimamos la probabilidad de que cada pago sea fraude. Como lo que importa es el dinero, multiplicamos esa probabilidad por el monto y revisamos los pagos con mayor fraude esperado. Antes de ver la prueba fijamos la meta: 20% más dólares que la mejor regla y 10% más que una regresión logística.

**Lámina 4. Cada noche se revisan 60 de unos 3,200 pagos** [35 s]
La decisión es diaria. Si un pago revisado es fraude, se detiene; si pasa, llega el contracargo y se pierde el monto completo. El fraude que pasa cuesta unos 17 mil dólares al día, y los montos varían mucho: la mediana es de 76 dólares y el promedio de 146. Por eso medimos dinero, no número de casos.

**Lámina 5. Se revisan los 60 pagos con mayor fraude esperado** [30 s]
Así se ve un día real, el 166. Cada punto es un pago. Arriba de la línea quedan los 60 con mayor probabilidad por monto. Un fraude de 554 dólares con 10% de probabilidad entra a la lista; uno de 30 dólares con 80% no. Esa noche el modelo detuvo 10 fraudes y 4 mil dólares; la regla, 2 fraudes y 1,800.

---

## Sección 2. Los datos (Fase 2: comprensión de los datos y Fase 3: preparación)

**Lámina 6. Sección 2** [5 s]
Pasamos a los datos.

**Lámina 7. Los datos de Vesta: 590,540 pagos, 57% completos** [40 s]
Los datos los publicó Vesta en la competencia IEEE-CIS de Kaggle: 590 mil pagos reales de 182 días, con 3.5% de fraude. El fraude se conoce por el contracargo, que llega semanas después.
Al verificar la calidad, 57% de las celdas tienen dato. Las columnas del pago y la tarjeta están 93% completas; las anónimas de Vesta, 58%; y las del dispositivo solo 16%, porque apenas uno de cada cuatro pagos lo registró. No borramos filas: cada faltante se vuelve un indicador, porque faltar también es información.

**Lámina 8. Ninguna variable separa sola el fraude** [25 s]
Al explorar, cada punto es un pago: naranja si es fraude y gris si es legítimo. En monto, hora, antigüedad de la tarjeta o tiempo desde el pago anterior, las dos clases se mezclan. Ninguna variable basta sola; hay que combinarlas.

**Lámina 9. El fraude se concentra en tres categorías** [25 s]
Si el fraude fuera parejo, esperaríamos 3.5% en todas las categorías. En cambio, el producto C tiene 11.2%, más de tres veces lo esperado; los pagos desde celular, 9.9%; y las tarjetas de crédito, 6.6%. Por eso entran al modelo, aunque ninguna decide sola.

**Lámina 10. Cliente = tarjeta + dirección + fecha de alta** [30 s]
Fase 3, preparación. Vesta no entrega un identificador de cliente, así que lo reconstruimos con la tarjeta, la dirección y la fecha de alta. Con solo los pagos anteriores de cada cliente calculamos su historial. Cuando pasa menos de una hora desde su pago anterior, el fraude sube a 6.8%. Ese historial agregó 21 mil dólares en desarrollo.

---

## Sección 3. El modelo y la prueba (Fase 4: modelado y Fase 5: evaluación)

**Lámina 11. Sección 3** [5 s]
Con los datos listos, construimos y evaluamos el modelo.

**Lámina 12. Partición por tiempo, no al azar** [25 s]
Partimos los datos por tiempo, como funcionaría en la operación: aprender del pasado y medir en el futuro. Elegimos el modelo con los días 61 a 120 y congelamos todo antes de abrir la prueba, los días 121 a 182, que corrimos una sola vez.

**Lámina 13. XGBoost es el modelo que más fraude detiene** [30 s]
En desarrollo compitieron 31 combinaciones: reglas, regresión logística regularizada, árboles, bosques y XGBoost. Ganó XGBoost, con 448 mil dólares detenidos, por encima de la logística, con 397, y de la mejor regla, con 275. La regla para elegir se escribió antes del torneo.

**Lámina 14. El modelo cumple las dos metas en ambos meses** [30 s]
Fase 5, evaluación. Las metas eran ganarle a la regla por 20% y a la logística por 10%, con un intervalo de confianza de 95% por encima de cero. En los dos meses de prueba se cumplen: contra la regla, más 30 y más 63%; contra la logística, más 13 y más 22%.

**Lámina 15. Elegimos el modelo por dólares, no por AUC** [30 s]
Una lección del curso. Ordenar solo por probabilidad tiene mejor AUC, 0.87 contra 0.82, pero detiene 47% menos dinero. El AUC cuenta aciertos, y a Vesta le cuestan los dólares. Por eso la métrica de evaluación son dólares en la lista.

**Lámina 16. Centavos, monto y días desde el alta pesan más** [30 s]
Para ver qué usa el modelo, calculamos SHAP: cuánto mueve cada variable la probabilidad de cada pago. Lo que más pesa es centavos, monto y días desde el alta: juntas, 19% del efecto. Las tarjetas de crédito, las tarjetas recién dadas de alta y los montos altos suben el riesgo. Son señales que un analista reconoce.

---

## Sección 4. Mejoras y despliegue (iteración y Fase 6: despliegue)

**Lámina 17. Sección 4** [5 s]
CRISP-DM no es una cascada: después de evaluar volvimos atrás antes de desplegar.

**Lámina 18. Las variables nuevas propuestas no se adoptan** [35 s]
Regresamos a la preparación y buscamos variables nuevas. En las ventanas donde se eligieron subían 6.1%, pero en días que la búsqueda no había visto bajaron 5.3%. No se adoptan. El mismo procedimiento sí aprobó la versión 2: las columnas de Vesta, ya auditadas, y el reentrenamiento semanal.

**Lámina 19. Cada noche, el equipo recibe 60 pagos a revisar** [40 s]
Fase 6, despliegue. Cada noche el modelo ordena los pagos del día y el equipo revisa los primeros 60. A los 30 días se sabe cuáles eran fraude, y cada semana el modelo se reentrena con esos pagos. Si dos semanas seguidas detiene menos que la regla, se vuelve a la regla. El modelo final ya está implementado.

**Lámina 20. Recomendamos adoptar el modelo** [40 s]
En los dos meses de prueba, el modelo detuvo 438 mil dólares contra 301 mil de la mejor regla: 45% más, con el mismo equipo. Recomendamos tres pasos a Vesta. Uno: adoptar la versión 2, que llevó 10.7% más que el modelo probado. Dos: confirmarlo con un piloto de un mes, asignando días al azar a la lista actual o a la del modelo. Tres: medir lo que cuesta una revisión, porque si es barata conviene revisar más de 60. Gracias.

---

## Anexos (solo si preguntan)

| Lámina | Fase | Quién la defiende | Respuesta en una línea |
|---|---|---|---|
| 22. Si revisar es barato, conviene revisar más de 60 pagos | 1 · Negocio | Sección 4 | Con cualquier costo por revisión, el modelo deja más ganancia neta que la regla y la logística (14 de 14 escenarios) |
| 23. Los pagos caros concentran el fraude en dólares | 2 · Datos | Sección 2 | El 10% de pagos más caros reúne 53% de los dólares de fraude |
| 24. Calidad de los datos: faltantes, fechas y etiqueta propagada | 2 · Datos | Sección 2 | Dispositivo falta en 74%; los faltantes se marcan con un indicador porque también informan |
| 25. Qué se observa y qué se supone | 2 · Datos | Sección 2 | Monto y etiqueta son observados; el dinero salvado y la práctica actual son supuestos, iguales para todas las políticas |
| 26. Preparación: de 456 columnas crudas a 93 variables | 3 · Preparación | Sección 2 | Seleccionar, limpiar, integrar y formatear, todo ajustado solo con entrenamiento |
| 27. Seis controles contra la fuga de información | 3 · Preparación | Sección 2 | Corte de 30 días, historial solo hacia atrás, protocolo congelado: con etiquetas barajadas el modelo cae a 117 mil |
| 28. El modelo detiene 45% más fraude que la regla | 5 · Evaluación | Sección 3 | 438 contra 301 mil USD en los dos meses |
| 29. El modelo captura 46% del fraude con 2% de los pagos | 5 · Evaluación | Sección 3 | Lift de 22 sobre revisar al azar |
| 30. La prueba confirma el orden del desarrollo | 5 · Evaluación | Sección 3 | Modelo, luego logística, luego regla, en los dos meses |
| 31. El modelo supera a las reglas y a la logística; con el ensamble empata | 5 · Evaluación | Sección 3 | 1,000 réplicas pareadas por días; todos a la derecha de cero |
| 32. Cada dólar de fraude cae en una caja | 5 · Evaluación | Sección 3 | Solo el modelo detiene 77 y 115 mil; solo la regla, 28 y 27 mil |
| 33. El modelo gana en todas las métricas, no solo en dólares | 5 · Evaluación | Sección 3 | El modelo gana en AUC, PR-AUC, Brier, precisión, recall y F1, en los dos meses |
| 34. La ventaja se mantiene en todos los escenarios | 5 · Evaluación | Sección 3 | Peor caso: +20.6% contra la regla y +8.8% contra la logística |
| 35. Las 12 variables con más efecto en el modelo | 5 · Evaluación | Sección 3 | Centavos, monto y días desde el alta son las tres variables con más efecto |
| 36. Por qué el pago de 944 USD encabezó la lista del día 166 | 5 · Evaluación | Sección 3 | Pasa de 3.2% a 49%: lo suben el monto, la tarjeta recién dada de alta y los pagos de la semana; sí era fraude |
