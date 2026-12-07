# Guion: Qué pagos revisar

Diecisiete láminas para 12 a 14 minutos, menos de un minuto cada una, y veintidós de apéndice para preguntas. Cada
lámina dice arriba del título en qué fase de CRISP-DM está. Cada bloque indica qué se ve y qué se dice.

## 1 · Qué pagos revisar

**Ver.** Portada: los pagos de un día; en azul, los 60 que el modelo manda a revisión; en naranja, los fraudes que pasan.

**Decir.** Cada cuadro es un pago de un solo día, del tamaño de su monto. El equipo de riesgo puede revisar a mano 60 al día, alrededor de 2% de los pagos. Un fraude revisado se detiene antes del contracargo; uno que pasa se pierde completo. La pregunta del proyecto es una sola: qué 60 pagos revisar cada día para detener la mayor cantidad posible de fraude en dólares.

## 2 · El modelo detiene 45% más fraude

**Ver.** Fraude detenido en los dos meses de prueba por la práctica actual, la logística y el modelo.

**Decir.** Este es el resultado. En dos meses que apartamos hasta el final, la mejor regla, que representa la práctica actual, detiene 301 mil dólares de fraude. Una logística con la misma información, 372 mil. El modelo, 438 mil: 137 mil dólares más que la regla, 45% más, con exactamente las mismas revisiones. No hace falta más personal; solo cambia el orden de la cola. Y gana en cada mes por separado, y en 54 de los 62 días. El resto de la charla explica cómo llegamos aquí y por qué el resultado es creíble.

## 3 · Cada noche se revisan 60 de unos 3,200 pagos

**Ver.** A la izquierda, el árbol de la decisión: cada pago se revisa o se deja pasar, con lo que cuesta cada resultado. A la derecha, lo que cuesta el fraude: el total de un día típico y el monto de cada fraude.

**Decir.** Primera fase de CRISP-DM: entender el negocio. Cada noche llegan unos 3,200 pagos y el equipo de riesgo del procesador puede revisar 60, alrededor de 2%. Para cada pago hay dos opciones. Si se revisa y era fraude, se detiene; el costo es la revisión. Si se deja pasar y era legítimo, no pasa nada; si era fraude, llega el contracargo y se pierde el monto completo. Es la matriz de confusión del curso, en dólares. Lo que está en juego: en un día típico de los primeros cuatro meses hay unos 118 fraudes que suman 17 mil dólares. Un fraude va de 29 centavos a 4,191 dólares; la mediana es 76 y el promedio 146, porque unos pocos fraudes caros pesan mucho. Hoy se decide con una regla fija; como Vesta no la publica, la representamos con la mejor de seis reglas de tasa histórica por monto. El éxito se mide en dólares de fraude detenidos con las mismas 60 revisiones.

## 4 · Se revisan los 60 pagos con mayor fraude esperado

**Ver.** Los pagos del día 166 por probabilidad estimada y monto, en escala logarítmica; la línea marca 44 USD de fraude esperado y hay dos fraudes reales señalados. Abajo a la derecha, el fraude detenido en los dos meses de prueba al ordenar solo por probabilidad y al ordenar por fraude esperado.

**Decir.** Revisar conviene cuando la probabilidad por el monto supera el costo de revisar: es la regla del curso, p mayor o igual a C entre LTV, con el monto como valor en riesgo. Con un cupo fijo, se revisan los 60 pagos con mayor probabilidad por monto. Cada punto es un pago de un día, y los 60 revisados quedan arriba de la línea. Dos fraudes reales: uno de 554 dólares con 10% de probabilidad vale 56 dólares esperados y se revisa. Otro de 30 dólares con 80% es mucho más sospechoso, pero vale 24 y pasa. Por eso abajo a la derecha quedan fraudes con probabilidad alta: son pagos chicos. Cambiarlos por pagos caros vale la pena: en los dos meses de prueba, ordenar solo por probabilidad detiene 231 mil dólares; ordenar por fraude esperado, 438 mil, casi el doble. Y las probabilidades son confiables: cuando el modelo dice 20%, cerca de 20% resulta fraude.

## 5 · Ninguna variable separa sola el fraude

**Ver.** Matriz de dispersión de cuatro variables, como un pairplot: cada columna es una variable en el eje horizontal, con su nombre abajo, y cada fila una variable en el eje vertical, con su nombre a la izquierda. Los puntos son 300 fraudes y 300 legítimos al azar de los días 1 a 120; la diagonal tiene el histograma de todos los pagos de cada clase, sin el 1% de valores extremos y con la altura en raíz cuadrada. A la derecha, un hallazgo por variable, con las cifras de fraude en naranja y las de legítimos en gris.

**Decir.** Segunda fase, los datos: 590 mil pagos de 182 días de la competencia IEEE-CIS de Vesta, de una copia pública con huella verificada. Solo 3.5% es fraude. Antes de modelar miramos cómo se reparten fraude y legítimo en cuatro variables: en naranja el fraude, en gris los legítimos. La señal más clara es el tiempo desde el pago anterior del mismo cliente: la mediana es de 1.9 horas en fraude y de 28 horas en legítimos. En cuentas de 1 a 7 días, casi 10% de los pagos es fraude, casi el triple del promedio. Según la hora, la tasa va de 2% a 10%, y es más alta en las horas con menos pagos. El monto solo casi no distingue: la mediana es 76 dólares en fraude y 69 en legítimos. Aun así, en cada par de variables las nubes se enciman: ningún corte simple separa las clases, y por eso hace falta un modelo que combine muchas variables. Este análisis usa solo los días 1 a 120, antes de la prueba.

## 6 · El fraude se concentra en tres categorías

**Ver.** Cuatro variables categóricas: qué parte de los fraudes y qué parte de los legítimos cae en cada categoría. En cada variable se resalta la categoría con la tasa de fraude más alta cuando llega a casi el doble del promedio; en el correo ninguna destaca.

**Decir.** Las variables categóricas muestran dónde se concentra el fraude. El producto C tiene 39% de los fraudes y solo 11% de los legítimos: 11% de sus pagos son fraude, tres veces el promedio. Las tarjetas de crédito llevan la mitad de los fraudes y una cuarta parte de los legítimos. Los pagos desde celular, 28% de los fraudes y 9% de los legítimos. En el correo ninguna categoría destaca: la tasa va de 2.4% a 5.4%. Son señales útiles, pero ninguna basta sola: revisar todo el producto C serían cientos de pagos al día. El modelo las combina con el monto y el historial del cliente.

## 7 · Los pagos caros concentran el fraude en dólares

**Ver.** Parte de los dólares de fraude por decil de monto y, debajo, la tasa de fraude de cada decil.

**Decir.** Lo que más importa para el negocio: la tasa de fraude es parecida en todos los montos, entre 2% y 6%, pero el dinero no se reparte igual. El 10% de los pagos más caros concentra 53% del fraude en dólares. Un modelo que solo cuente fraudes llenaría la cola de fraudes baratos. Por eso el monto entra al orden.

## 8 · Cliente = tarjeta + dirección + fecha de alta

**Ver.** A la izquierda, seis pagos reales con la misma tarjeta y la misma dirección, separados en dos clientes por su fecha de alta; a la derecha, la tasa de fraude según el tiempo desde el pago anterior del cliente y lo que agrega en dólares.

**Decir.** Tercera fase, la preparación. Los datos están anonimizados y no traen una columna de cliente, así que la construimos. Tarjeta y dirección no bastan: la misma tarjeta con la misma dirección puede ser de dos cuentas. La columna D1 cuenta los días desde el alta de la cuenta; si se resta del día del pago, queda la fecha de alta, que no cambia. En este ejemplo real, seis pagos comparten la tarjeta 16630 y la dirección 205. Al restar D1, tres dan alta el día 18 y tres el día 26: son dos clientes. Los tres pagos del cliente A son fraude y los del B son legítimos. Así, 12 mil números de tarjeta se vuelven 165 mil clientes. Con cada cliente medimos, solo con pagos anteriores y sin etiquetas, cuántos pagos lleva, cuántos en el último día y en la última semana, cuánto pasó desde el anterior y cómo se compara el monto con su promedio. Si el mismo cliente pagó hace menos de una hora, 6.8% de los pagos es fraude, casi el doble del promedio. Con este historial, el mismo modelo detiene 21 mil dólares más en desarrollo.

## 9 · Partición por tiempo, no al azar

**Ver.** Fraude diario en dólares, días 1 a 182, coloreado según su uso: entrenamiento, desarrollo y prueba.

**Decir.** Cuarta fase, el modelado, empieza por el diseño de la prueba. La partición es por tiempo, no al azar, porque en producción siempre se predice el futuro con el pasado. Los días 1 a 60 solo entrenan. En los días 61 a 120 se eligieron el modelo, las variables y los rivales. Los dos últimos meses, días 121 a 182, se congelaron con un protocolo y se evaluaron una sola vez, al final. Entre entrenar y evaluar dejamos 30 días, porque el contracargo tarda en llegar.

## 10 · XGBoost es el modelo que más fraude detiene

**Ver.** Dólares en desarrollo de la mejor regla, el árbol, el bosque y XGBoost; línea punteada, la logística; en gris, los demás modelos.

**Decir.** Con las mismas 93 variables y el mismo cupo, comparamos los modelos del curso en los días de desarrollo. La mejor regla detiene 275 mil dólares. Un solo árbol de decisión, 243 mil: queda debajo de la regla, porque un árbol solo es inestable. El bosque aleatorio promedia cientos de árboles y sube a 398 mil, al nivel de la logística. XGBoost entrena los árboles en secuencia, cada uno corrigiendo los errores de los anteriores, y llega a 448 mil: 63% más que la regla. La red neuronal y el bosque de aislamiento quedan atrás, y el ensamble no mejora a XGBoost. XGBoost supera a la logística en los dos bloques de desarrollo; por eso es el modelo que pasa a la prueba.

## 11 · El modelo cumple las dos metas en ambos meses

**Ver.** Cada punto es la ventaja medida del modelo en un mes de prueba, contra la mejor regla y contra la logística; la barra es su intervalo de 95% y la línea punteada, la meta. A la derecha, las dos condiciones para cumplir.

**Decir.** Quinta fase, la evaluación. Antes de evaluar la prueba fijamos dos metas para cada mes: detener al menos 20% más que la regla y al menos 10% más que la logística. Además, el intervalo de 95% tiene que quedar arriba de cero, para descartar que la ventaja sea azar; los intervalos salen de remuestrear días completos mil veces. Contra la regla, el modelo gana 30% el primer mes y 63% el segundo. Contra la logística, 13% y 22%. Los cuatro puntos quedan a la derecha de su meta y ningún intervalo toca el cero. Una tercera meta, superar al mismo modelo ordenado solo por probabilidad, también se cumple; se ve en la siguiente lámina y en el apéndice.

## 12 · Elegimos el modelo por dólares, no por AUC

**Ver.** ROC-AUC contra fraude detenido en la prueba para cuatro políticas con el mismo cupo; a la derecha, la exactitud de no revisar nada.

**Decir.** Esta es la lección central del curso aplicada al caso. Ordenar solo por probabilidad da el mejor AUC, 0.87, y también gana en precisión, recall y F1. Pero detiene 231 mil dólares, contra 438 mil del modelo: 47% menos. Es el mismo XGBoost; el modelo solo multiplica por el monto. La exactitud es peor todavía: no revisar nada acierta en 96.6% de los pagos, porque casi todos son legítimos. Estas métricas cuentan aciertos, y un fraude de 8 dólares pesa lo mismo que uno de 900. Si la decisión se mide en dinero, la métrica para elegir tiene que ser dinero.

## 13 · El modelo captura 46% del fraude con 2% de los pagos

**Ver.** Curva de ganancia acumulada en dólares del modelo y de la regla contra el azar, hasta 20% de los pagos revisados.

**Decir.** La curva de ganancia ordena los pagos de cada día y acumula el fraude en dólares. Con el cupo de 60, que es 2% de los pagos, el modelo captura 46% del fraude en dólares y la regla 32%. Revisar al azar capturaría 2%: el lift es de 22 veces. Dicho de otra forma, para detener lo mismo que la regla, al modelo le basta con 45% de las revisiones.

## 14 · Las variables nuevas propuestas no se adoptan

**Ver.** Cambio en el fraude detenido con las variables nuevas: en los días de validación donde se eligieron y en quince días que la búsqueda no vio. A la derecha, qué se propuso, por qué no se adopta y qué pasó en la prueba.

**Decir.** Después de la prueba intentamos mejorar el modelo, como se haría en mantenimiento. Propusimos ocho grupos de variables nuevas, y una búsqueda con validación cruzada temporal en tres ventanas, más una rejilla de hiperparámetros, eligió tres: el perfil del monto, la novedad del correo o del dispositivo y un cliente más fino. En validación, donde se eligieron, subían el resultado 6.1%. En quince días que la búsqueda no vio, lo bajaron 5.3%, con el intervalo de 95% entero bajo cero; en los dos meses de prueba quedaron en +1.5% y 0%. La razón es el sobreajuste a la validación: elegir y medir con los mismos días premia lo que funcionó en esos días, no lo que detecta fraude. Por eso se queda el modelo original, y ningún cambio se adopta sin confirmarlo en días nuevos.

## 15 · Si revisar es barato, conviene revisar más de 60 pagos

**Ver.** Beneficio neto en la prueba según las revisiones por día, para costos de 10, 20 y 50 dólares; puntos, el cupo elegido en desarrollo.

**Decir.** Sexta fase, el despliegue, empieza por el tamaño del cupo. Si cada revisión cuesta, el neto es el fraude detenido menos el costo de revisar: es la curva de beneficio del curso. Con 10 dólares por revisión, el desarrollo elige 450 revisiones al día y el neto en la prueba sube 112 mil dólares. En la prueba la curva es casi plana entre 200 y 450 revisiones: lo que importa es pasar de decenas a cientos. Con 50 dólares, el mejor cupo es 66, casi el actual: el cupo de 60 solo es óptimo si revisar cuesta alrededor de 50 dólares. En los doce escenarios de costo que probamos, el modelo deja más neto que la regla y que la logística.

## 16 · Cada noche, el equipo recibe 60 pagos a revisar

**Ver.** A la izquierda, la lista de la noche del día 166: los primeros pagos con su monto, probabilidad, fraude esperado y resultado real, y el fraude detenido esa noche por el modelo y por la regla. A la derecha, el ciclo de operación en cuatro pasos y el respaldo.

**Decir.** Así funcionaría en operación. Cada noche, el modelo calcula para cada pago del día la probabilidad de fraude por el monto y entrega al equipo los 60 con el valor más alto. El equipo, el cupo y la revisión no cambian: cada caso lo sigue decidiendo una persona. Esta es la lista de la noche del día 166, un día típico del segundo mes. Arriba van pagos caros con probabilidad media: la mayoría resulta legítima, pero es donde un fraude cuesta más. Esa noche, la lista del modelo detuvo 10 fraudes y 4 mil dólares; la de la regla, 2 fraudes y 1,800. A la derecha, el ciclo: a los 30 días llega el contracargo y cada pago queda etiquetado, y cada semana se reentrena el modelo con esos pagos. Si dos semanas seguidas el modelo detiene menos que la regla, se vuelve a la regla.

## 17 · Recomendamos adoptar el modelo

**Ver.** Fraude detenido acumulado día a día en los dos meses de prueba: modelo, logística, regla y revisión al azar; a la derecha, los tres pasos.

**Decir.** Recomendamos adoptar el modelo para ordenar la lista de revisión. En los dos meses de prueba acumuló 438 mil dólares de fraude detenido; la logística, 372 mil; la regla, 301 mil; y revisar 60 pagos al azar, unos 20 mil. Son 137 mil dólares más que la regla, y la brecha se abre de forma pareja: el modelo gana en 54 de los 62 días. Tres pasos. Primero, adoptarlo en su versión 2, que ya está implementada: usa las columnas de Vesta, se reentrena cada semana y en la prueba llevó 10.7% más que el modelo que acabamos de mostrar, con el mismo cupo y sin más personal. Segundo, confirmarlo con un piloto de un mes con días al azar, para medir el efectivo recuperado. Tercero, medir lo que cuesta una revisión: si cuesta 10 dólares, revisar cientos de pagos al día deja 112 mil dólares más de neto. Los límites están en el apéndice: medimos exposición, no efectivo; la etiqueta de Vesta se propaga a la cuenta; y los datos son de 2017 y 2018. Gracias.

## 18 · Las seis fases de CRISP-DM

**Ver.** Apéndice. Cada fase de CRISP-DM con lo que se hizo, las técnicas del curso y sus láminas.

**Decir.** Si preguntan por la metodología: cada fase tiene sus láminas en la charla y en el apéndice, y cada lámina dice su fase arriba del título.

## 19 · Mapa de requisitos

**Ver.** Apéndice. Cada requisito del proyecto con cómo se cumple y en qué lámina.

**Decir.** Si preguntan por un requisito: aquí está dónde se cumple cada uno; el reporte tiene el detalle completo.

## 20 · La prueba confirma el orden del desarrollo

**Ver.** Apéndice. Cada política frente al techo del oráculo en cada mes de prueba.

**Decir.** El orden de desarrollo se repite en la prueba: modelo, logística, regla, solo probabilidad y mayor monto. El modelo captura 49% y 52% del techo; la regla, 38% y 32%.

## 21 · El modelo supera a las reglas y a la logística; con el ensamble empata

**Ver.** Apéndice. Ventaja del modelo con IC 95% contra seis comparadores.

**Decir.** Además de las tres hipótesis, el modelo supera al bosque y empata con el ensamble, que es más complejo. Las columnas opacas de Vesta darían más; se excluyeron por diseño, y la auditoría posterior no encontró información futura en ellas.

## 22 · La ventaja se mantiene en todos los escenarios

**Ver.** Apéndice. Ventaja contra la regla y la logística con medio cupo, doble cupo, sin los pagos más caros, con el monto topado y por días.

**Decir.** La ventaja no depende de unos pocos pagos grandes: sin los pagos sobre el percentil 99 sigue en al menos 21% contra la regla y 9% contra la logística, y el modelo gana en 24 a 28 de los 31 días de cada mes.

## 23 · Con cualquier costo por revisión, el modelo deja más neto

**Ver.** Apéndice. Neto del modelo, la logística y la regla con seis costos por revisión y dos tasas de recuperación.

**Decir.** Cada política elige su cupo en desarrollo y se mide en la prueba. En los doce escenarios, el modelo deja más neto; con 100 dólares por revisión, la regla deja de revisar.

## 24 · Cada dólar de fraude cae en una caja: ambos, solo modelo, solo regla o ninguno

**Ver.** Apéndice. Traza del fraude de cada mes: lo que revisan ambas políticas, solo el modelo, solo la regla o ninguna.

**Decir.** Modelo y regla difieren en 1,200 a 1,300 revisiones por mes. El modelo encuentra cientos de fraudes que la regla no ve; la regla encuentra pocas decenas que el modelo no ve, más caros pero muchos menos.

## 25 · Precisión–recall muestra mejor el punto de operación que la ROC

**Ver.** Apéndice. Curvas ROC y precisión–recall con la cola real de 60 por día marcada.

**Decir.** En la ROC la cola queda pegada al eje, con 1.5% de falsos positivos; en precisión–recall se ve que 70% de las revisiones van a legítimos. Las dos curvas ignoran el monto.

## 26 · Las probabilidades subestiman un poco el fraude

**Ver.** Apéndice. Curva de calibración del modelo y de la logística, con el fraude esperado contra el observado en la cola.

**Decir.** El modelo reduce el error de Brier 18% contra la tasa media y la logística 7%. Las probabilidades subestiman un poco, por eso el umbral óptimo de beneficio queda algo por debajo del costo.

## 27 · Qué se observa y qué se supone

**Ver.** Apéndice. Tabla de cantidades observadas y supuestos.

**Decir.** Monto y etiqueta son observados. El dinero salvado por revisión, el retraso de la etiqueta y la práctica actual son supuestos, iguales para todas las políticas.

## 28 · Calidad de los datos: faltantes, fechas relativas y etiqueta propagada

**Ver.** Apéndice. Hallazgos de calidad de datos y su tratamiento.

**Decir.** Hay muchos faltantes informativos, fechas relativas y una etiqueta que Vesta propaga a la cuenta: 62% de los clientes con algún fraude tienen todos sus pagos marcados.

## 29 · 93 variables en cinco grupos

**Ver.** Apéndice. Catálogo de variables y cómo entran a la matriz de diseño.

**Decir.** Monto y reloj, distancias e identidad, categóricas, historial de tarjeta y cliente reconstruido. Las 367 columnas opacas quedan fuera; no se repondera el desbalance para no deformar la probabilidad.

## 30 · Seis controles contra la fuga de información

**Ver.** Apéndice. Riesgos de fuga, control y comprobación.

**Decir.** Con las etiquetas barajadas, el modelo cae a 117 mil dólares, debajo de ordenar por monto: no hay señal que venga de una fuga.

## 31 · El historial del cliente agrega 21 mil USD en desarrollo

**Ver.** Apéndice. Dólares de XGBoost con cada conjunto de variables; rombos, la logística.

**Decir.** Con el mismo XGBoost, el historial del cliente agrega 21 mil dólares. Las columnas opacas agregarían 71 mil; se excluyeron antes de la prueba porque no se sabía cuándo se calculan, y la auditoría posterior no encontró información futura.

## 32 · La penalización con más dólares no coincide con la de mayor AUC

**Ver.** Apéndice. Dólares y AUC de la logística según la penalización L2.

**Decir.** El dinero toca techo en C igual a 0.003 y el AUC en 0.01: elegir por AUC habría dado otra logística.

## 33 · Importancia por permutación: monto y centavos es el grupo principal

**Ver.** Apéndice. Dólares que pierde la cola al permutar cada grupo de variables.

**Decir.** El monto es el grupo más importante; sin el historial del cliente se pierden 35 mil dólares. El historial de la tarjeta aporta casi cero porque el del cliente ya lo contiene.

## 34 · Parada temprana en 618 árboles

**Ver.** Apéndice. Pérdida logarítmica en entrenamiento y validación según el número de árboles.

**Decir.** La validación deja de mejorar cerca de 600 árboles, el mismo número que fijó el protocolo; después, el entrenamiento sigue bajando y eso es sobreajuste.

## 35 · Ajustar los hiperparámetros sube en la confirmación, pero no en la prueba

**Ver.** Apéndice. Ventaja de XGBoost, el bosque y la red ajustados sobre su versión del protocolo, en la búsqueda, en la confirmación y en los dos meses de prueba.

**Decir.** Si preguntan por la optimización de hiperparámetros: el modelo final se ajustó después de la prueba, con un diseño registrado antes de correr. Optuna probó 60 combinaciones en tres ventanas del desarrollo; la mejor subió 3.4% ahí y 6% en quince días que no vio. En los dos meses de prueba, la ventaja fue de 0.1%: los hiperparámetros del protocolo ya estaban bien. Ajustar el bosque y la red tampoco cambia el orden. Como la semilla sola mueve el dinero 4 a 5%, repetimos la búsqueda promediando varias semillas, con las variables actuales y con las de Vesta: tampoco se confirma. La mejora está en las variables y en el proceso.

## 36 · Las columnas de Vesta pasan la auditoría: +8–9% en la prueba

**Ver.** Apéndice. Dólares del mismo XGBoost sin y con las columnas de Vesta en los cuatro bloques; a la derecha, la auditoría temporal.

**Decir.** Las 367 columnas de Vesta se excluyeron porque no se sabía cuándo se calculan. Las auditamos sin tocar la prueba: en el primer pago de tarjetas nuevas, ninguna predice cuántos pagos hará el cliente después, ninguna separa el fraude sola y las D se comportan como relojes del pasado. Con ellas, el modelo lleva 8 a 9% más dinero en la prueba y gana en los cuatro bloques. Por eso son la base de la versión 2. En operación hace falta que Vesta las entregue al cierre de cada día.

## 37 · La versión 2 lleva 9–13% más que el modelo oficial en la prueba

**Ver.** Apéndice. Dólares del modelo oficial, de F4 con el protocolo y de la versión 2 en los cuatro bloques, con la ventaja de la versión 2 y su intervalo.

**Decir.** La versión 2 es el modelo que entregamos, medido con reglas que registramos antes de correr. Usa las columnas de Vesta, promedia tres semillas y se reentrena cada semana, como promete el despliegue. Contra el modelo oficial lleva 13% más en el primer mes de prueba y 9% más en el segundo, con intervalos arriba de cero, y gana en los cuatro bloques. El reentrenamiento semanal es lo más consistente: también sube con las variables actuales. Ni el peso por recencia ni ajustar hiperparámetros pasaron sus reglas. Ya está implementada: un script la entrena cada semana con los pagos que ya tienen etiqueta, la guarda y arma la cola de cada noche. Como la prueba ya estaba abierta, su ventaja no es confirmatoria: la prueba congelada confirmó el modelo que presentamos.

## 38 · Validación cruzada temporal para buscar variables nuevas

**Ver.** Apéndice. Ventanas de búsqueda, días de confirmación y prueba, con su entrenamiento y margen.

**Decir.** Tres ventanas de quince días eligen variables; los días 106 a 120 confirman; la prueba se lee una sola vez. Es el diseño detrás de la lámina 14.

## 39 · La ventaja se repite en los cuatro pliegues

**Ver.** Apéndice. Ventaja del modelo en los cuatro bloques en el tiempo, los dos que lo eligieron y los dos de prueba, con su parte del oráculo y su lugar entre las políticas elegibles.

**Decir.** Si preguntan por sobreajuste: los dos bloques de desarrollo y los dos meses de prueba forman una validación cruzada en el tiempo, y cada uno entrena solo con días anteriores. El modelo gana a la regla, a la logística y al orden por probabilidad en los cuatro. Su parte del oráculo sube de 41 y 46% en los bloques que lo eligieron a 49 y 52% en la prueba; si la elección estuviera sobreajustada, caería. Solo el ensamble con el bosque le gana en dos bloques, por menos de 4%, y perdió por mucho en el primero.
