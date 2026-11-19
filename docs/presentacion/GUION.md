# Guion de la Sprint Demo · Grupo 14

Exposición de **8:25 minutos** medida a 138 palabras por minuto, con una pausa de un segundo por clic. Con nervios se suele hablar más lento: a 120 palabras por minuto dura unas 9:30 y sigue entrando. El máximo es 10:00 y cada minuto de exceso baja la nota grupal: **no agregar texto**, el margen es para pausas y transiciones.

El mismo texto está en las notas de `sprint-demo.html` (tecla **P**: vista del orador con cronómetro). Si se cambia algo acá, cambiarlo también allá.

## Reparto y puntos de control

| Integrante | Slides | Ventana | Palabras | Duración |
| --- | --- | --- | ---: | ---: |
| Constantino Bottero | 1–3 | 0:00 – 2:10 | 301 | 2:10 |
| Joaquín Acosta | 4–6 | 2:10 – 4:30 | 297 | 2:17 |
| Tomás Mina | 7–9 | 4:30 – 6:30 | 266 | 1:59 |
| Francisco Reinaudo | 10–12 | 6:30 – 8:25 | 260 | 1:59 |

**Puntos de control al ensayar:** si al terminar la slide 3 el cronómetro pasa de 2:25, o al terminar la 6 pasa de 4:45, o al terminar la 9 pasa de 6:45, el siguiente orador usa las versiones cortas («Si vamos atrasados»).

## Reglas de lenguaje (del enunciado)

La pregunta para cada frase: *¿esto es específico de nuestro trabajo o es teoría que cualquiera podría recitar?* Si es teoría, se saca.

| No decir | Decir |
| --- | --- |
| Números de versión (de imágenes, frameworks, herramientas) | «actualizamos el framework», «cambiamos la imagen base» |
| Códigos de vulnerabilidades (CVE-…) | «una vulnerabilidad crítica que permitía ejecutar código de forma remota» |
| Opciones de comandos (`--exit-code`, `-k`, …) | Nada: no aportan al CTO |
| Nombres de las APIs externas | «el servicio de conversión de moneda», «el de geolocalización» |
| «Docker-in-Docker», «DinD» | «el runner que puede construir imágenes» |
| «artifact» | «archivo del pipeline» o «reportes» |
| «digest», «SHA» | «huella única», «identificador del commit» |
| Explicar qué es CI/CD, un contenedor, un reverse proxy o un CVE | Nombrar la herramienta y su rol en una frase |
| «tipo», «onda», «re», «o sea», «nada», «bueno, eh…» | Pausa en silencio |
| Recorrer varios errores | Uno solo: la slide 11 |

## Guion por slide

`[CLIC]` marca dónde avanzar la animación: hacerlo **antes** de la frase, para que la imagen acompañe lo que se dice.

### 1 · Portada — Constantino Bottero · 0:00 – 0:15

*En pantalla:* Título y la línea del pipeline animada. Sin clics.  
*Idea que tiene que quedar:* **Pasamos de desplegar a mano a un proceso automático.**

> Buenas tardes, somos el Grupo 14. En este sprint dejamos de desplegar FinTech Nova a mano: ahora cada cambio se construye, se revisa, se publica y se verifica solo. Les contamos qué ganamos, qué riesgos controlamos y qué nos falta.

*Si vamos atrasados:* Sin recorte: son 15 segundos.  
*40 palabras · 17 s*

### 2 · Mejoras de la entrega anterior — Constantino Bottero · 0:15 – 1:20

*En pantalla:* Tabla Antes → Ahora. Las filas aparecen solas.  
*Idea que tiene que quedar:* **Resolvimos las debilidades que nosotros mismos señalamos en la entrega anterior.**

> En la entrega anterior nosotros mismos señalamos cinco debilidades, y este sprint las resolvimos.
>
> Primero, el despliegue dependía de la computadora de un integrante; hoy lo hace el pipeline ante cada cambio.
>
> Segundo, reutilizábamos el mismo número de versión, así que no sabíamos con certeza qué estaba corriendo. Ahora cada imagen lleva el identificador del commit que la generó.
>
> Tercero, el análisis de seguridad lo corrimos a mano, una sola vez. Ahora corre siempre y, si encuentra algo crítico, la imagen no se publica.
>
> Cuarto, las credenciales estaban en las máquinas de cada uno; ahora están protegidas en GitLab.
>
> Y quinto, atendimos lo que se nos pidió en la revisión de la entrega anterior: todas las APIs usan construcción multietapa, así la imagen final lleva solo lo necesario para ejecutarse. Clientes quedó un 7 % más liviana y Pagos un 3 %.

*Si vamos atrasados:* Leer solo las cinco filas de la columna Ahora.  
*142 palabras · 62 s*

### 3 · Valor para el negocio — Constantino Bottero · 1:20 – 2:10

*En pantalla:* Tres números grandes y el banner de huella. Sin clics.  
*Idea que tiene que quedar:* **Nada llega a producción sin haber sido revisado, y lo que llega es exactamente lo revisado.**

> ¿Qué gana FinTech Nova con esto?
>
> Primero, nadie ejecuta comandos para desplegar. Eliminamos el error humano y la dependencia de que una persona en particular esté disponible.
>
> Segundo, cada cambio dispara doce trabajos automáticos: validación, controles de seguridad, construcción de las siete imágenes y despliegue.
>
> Tercero, desde que alguien sube un cambio hasta que la aplicación está verificada en AWS pasan unos quince minutos. Y lo que llega a AWS es exactamente lo que se analizó, porque el despliegue elige cada imagen por su huella única.
>
> Lo único que sigue siendo manual es preparar la instancia al comienzo de cada sesión del entorno de AWS, que se renueva cada dos horas.
>
> Joaquín les muestra cómo está armado el pipeline.

*Si vamos atrasados:* Decir los tres números y la frase de la huella; saltear lo de la sesión de AWS.  
*119 palabras · 52 s*

### 4 · Pipeline en paralelo — Joaquín Acosta · 2:10 – 3:10

*En pantalla:* Gráfico en el tiempo. Cuatro clics: controles, imágenes, despliegue y comparación con la ejecución en serie.  
*Idea que tiene que quedar:* **Las siete imágenes corren en paralelo: eso es lo que más tiempo ahorra.**

> Así recorre el pipeline un cambio, de izquierda a derecha en el tiempo.
>
> **[CLIC]** Primero se valida la configuración y corren en paralelo tres controles: código, Dockerfiles y configuración. Los ejecuta un runner liviano, porque no necesitan construir imágenes. Si cualquiera falla, no se construye nada.
>
> **[CLIC]** Si pasan, arrancan siete trabajos en paralelo, uno por imagen, en el runner que sí puede construir. Cada uno construye, analiza y, solo si no hay nada crítico, publica.
>
> **[CLIC]** Al final se despliega en AWS y el mismo trabajo verifica por HTTPS la web y las cinco APIs. Si una no responde, el pipeline queda en rojo.
>
> **[CLIC]** Todo tarda unos quince minutos. Uno detrás de otro, los mismos trabajos tardarían casi una hora: el paralelismo nos ahorra tres cuartas partes del tiempo, sobre todo en las imágenes.

*Si vamos atrasados:* Hacer los cuatro clics seguidos y decir solo la última frase.  
*132 palabras · 61 s*

### 5 · Decisión de registry — Joaquín Acosta · 3:10 – 3:55

*En pantalla:* GitLab interno caído. Clic: aparece Docker Hub. Clic: aprobación y contrapartida.  
*Idea que tiene que quedar:* **Elegimos un registro que no dependa de un servidor que se cae.**

> Una decisión de este sprint. El plan era publicar en el GitLab interno, pero ese servidor estuvo dos días fuera de servicio y su registro de imágenes no estaba habilitado para nuestro proyecto. Si el despliegue depende de eso, cada caída frena las entregas.
>
> **[CLIC]** Lo planteamos, se aprobó el cambio y pasamos a Docker Hub, que no depende de esa infraestructura y al que la instancia en AWS llega directamente.
>
> **[CLIC]** La contrapartida es depender de un proveedor externo y de sus límites de descarga. Lo aceptamos a conciencia.

*Si vamos atrasados:* Decir el motivo (dos días caído) y la contrapartida.  
*88 palabras · 40 s*

### 6 · Credenciales — Joaquín Acosta · 3:55 – 4:30

*En pantalla:* Variables de GitLab y dos caminos. Clic: puntos animados y acceso restringido. Clic: rama no protegida bloqueada.  
*Idea que tiene que quedar:* **Las credenciales solo llegan a la rama protegida, y la instancia solo puede leer.**

> Ninguna credencial está en el repositorio ni en el pipeline. Son variables protegidas de GitLab, y los tokens además están enmascarados, así que no aparecen en los registros.
>
> **[CLIC]** Para publicar se usa un token de escritura. Para desplegar, la instancia recibe uno de solo lectura y una llave de acceso remoto, que solo se acepta desde dos direcciones autorizadas.
>
> **[CLIC]** Cualquier otra rama construye y analiza, pero no recibe credenciales: no publica ni despliega.
>
> Tomás sigue con seguridad.

*Si vamos atrasados:* Decir solo la primera frase y la de solo lectura.  
*77 palabras · 35 s*

### 7 · Controles de seguridad — Tomás Mina · 4:30 – 4:55

*En pantalla:* Cuatro filas, aparecen solas. Sin clics.  
*Idea que tiene que quedar:* **Cuatro controles automáticos, cada uno con un rol claro.**

> Cada cambio pasa por cuatro controles automáticos.
>
> Antes de construir, Semgrep busca fallas de seguridad en el código, Hadolint revisa los Dockerfiles en busca de errores y malas prácticas, y yamllint y Ruff validan que la configuración y los scripts estén bien escritos.
>
> Antes de publicar, Trivy analiza cada imagen en busca de vulnerabilidades conocidas.
>
> Los reportes quedan descargables siete días, aunque el control falle.

*Si vamos atrasados:* Nombrar las cuatro herramientas con su rol, sin la frase de los reportes.  
*65 palabras · 28 s*

### 8 · Hallazgos — Tomás Mina · 4:55 – 5:40

*En pantalla:* Cuadrados por imagen y números a la derecha. Clic: aparecen las correcciones.  
*Idea que tiene que quedar:* **El pipeline frenó lo que tenía que frenar, y todo se corrigió sin excepciones.**

> ¿Qué encontraron? La primera vez que el pipeline corrió completo, frenó seis de las siete imágenes: catorce vulnerabilidades críticas. Nueve estaban en Facturas, y una permitía ejecutar código de forma remota, el peor caso para una fintech.
>
> **[CLIC]** Ninguna se aceptó como excepción; todas se corrigieron. En Facturas actualizamos el framework y, como era un cambio grande, agregamos una prueba funcional que corre antes de generar la imagen. En Clientes actualizamos una librería. En Transacciones y en la base recompilamos con versiones corregidas, y en Pagos y Tarjetas cambiamos la imagen base. Hoy las siete se publican sin vulnerabilidades críticas.

*Si vamos atrasados:* Decir seis de siete, catorce críticas, ejecución remota en Facturas y que se corrigieron todas.  
*99 palabras · 44 s*

### 9 · Política ante vulnerabilidades — Tomás Mina · 5:40 – 6:30

*En pantalla:* Cinco carriles. Clic: los tres que cortan. Clic: advertencias. Clic: caso real sin parche.  
*Idea que tiene que quedar:* **Lo crítico corta siempre, incluso sin parche; lo menor se informa.**

> Todo esto responde a una política deliberadamente estricta.
>
> **[CLIC]** Si falla un control previo, no se construye ninguna imagen; ya nos pasó con el control de código. Si una imagen tiene una vulnerabilidad crítica, no se publica, tenga parche o no. Y si el análisis falla, también se corta.
>
> **[CLIC]** Las advertencias menores quedan en el reporte, sin cortar.
>
> **[CLIC]** ¿Y una crítica sin parche? Nos pasó en Pagos y Tarjetas. En vez de aceptarla, cambiamos a otra variante oficial de la imagen donde ya estaba resuelta. El costo es que algo quizás no explotable frene una entrega; para una fintech, lo preferimos.
>
> Francisco cierra.

*Si vamos atrasados:* Decir la regla (crítica corta aunque no tenga parche) y el caso de Pagos y Tarjetas.  
*102 palabras · 47 s*

### 10 · Qué pasa si algo falla — Francisco Reinaudo · 6:30 – 7:20

*En pantalla:* Arquitectura con tráfico animado. Cuatro clics: cae Pagos, se reinicia, falla el externo, cae la instancia.  
*Idea que tiene que quedar:* **Un servicio caído no tira el resto; la instancia única sí, y eso es lo que falta resolver.**

> ¿Qué pasa si algo falla? Todo el tráfico entra por una única puerta segura, que lo reparte entre las cinco APIs.
>
> **[CLIC]** Si Pagos deja de responder, el resto de la aplicación sigue atendiendo.
>
> **[CLIC]** Y se reinicia sola, sin que nadie intervenga.
>
> **[CLIC]** Si falla un servicio externo, como el de conversión de moneda, el pago se registra igual, sin la conversión.
>
> **[CLIC]** El riesgo que no cubrimos es la instancia: si cae, cae todo. Con nuestros supuestos de operaciones y comisión, una hora sin servicio cuesta unos mil doscientos dólares, sin contar reclamos ni pérdida de confianza. Para reducirlo faltan alertas, respaldo de la base y una segunda instancia.

*Si vamos atrasados:* Hacer los cuatro clics y decir solo la frase de la instancia y el costo.  
*107 palabras · 51 s*

### 11 · El error que más nos enseñó — Francisco Reinaudo · 7:20 – 8:00

*En pantalla:* Antes: la imagen viaja y se corta. Clic: aparece el después.  
*Idea que tiene que quedar:* **Un problema de tiempo nos llevó a la decisión técnica más importante del sprint.**

> Un error que nos enseñó mucho. Al principio, cada imagen pasaba por tres trabajos separados y viajaba de uno a otro como archivo del pipeline. Con las livianas funcionaba, pero Facturas y la base de datos son tan grandes que la transferencia se cortaba por tiempo, aunque se hubieran construido bien.
>
> **[CLIC]** Ahí tomamos la decisión técnica más importante del sprint: un único trabajo por imagen. La imagen ya no viaja, solo los reportes, y además garantizamos que se publica exactamente lo que se escaneó. Cedimos algo de detalle por etapa en GitLab.

*Si vamos atrasados:* Decir el problema en una frase y la decisión: un único trabajo por imagen.  
*92 palabras · 41 s*

### 12 · Cierre — Francisco Reinaudo · 8:00 – 8:25

*En pantalla:* Logrado y próximo sprint. Clic final: pasa a la slide de consultas.  
*Idea que tiene que quedar:* **Camino automático y verificado; el próximo riesgo es la instancia única.**

> En resumen, hoy cada cambio llega a AWS en unos quince minutos, sin intervención manual y con controles que frenan lo crítico. El próximo sprint apunta al riesgo principal que queda, la instancia única: alertas, respaldo diario de la base, una segunda instancia y volver solos a la versión anterior si un despliegue falla.
>
> **[CLIC]** Muchas gracias. Quedamos atentos a sus preguntas.

*Si vamos atrasados:* Decir solo la primera oración y agradecer.  
*61 palabras · 28 s*

### 13 · Consultas — todo el grupo · desde 8:25

Queda en pantalla durante el intercambio de feedback (10 minutos aparte). Responde quien más sepa del tema, pero **todos deben poder responder cualquier pregunta**: la nota individual depende de eso.

## Preguntas probables y respuestas

Respuestas de 20 a 30 segundos. Si no se sabe algo, decirlo y ofrecer verificarlo; no inventar.

**Para pensar 1 · ¿Qué ventajas concretas obtiene FinTech Nova al pasar de un script manual a un pipeline?**  
Nadie ejecuta comandos para desplegar, así que no hay error humano ni dependencia de una persona. Ninguna imagen llega a producción sin pasar cuatro controles. Lo que se despliega es exactamente lo que se analizó, identificado por su huella. Y del commit a la aplicación verificada pasan unos quince minutos. (Slides 2 y 3)

**Para pensar 2 · Una vulnerabilidad crítica en una imagen base oficial sin parche: ¿qué deciden?**  
La publicación se corta igual: nuestra política no tiene excepciones para lo crítico. Nos pasó en Pagos y Tarjetas, y la resolvimos cambiando a otra variante oficial de la imagen donde ya estaba corregida. Si no existiera ninguna variante corregida, evaluaríamos si el componente afectado se usa de verdad y documentaríamos una excepción con responsable y fecha de revisión, pero sería una decisión consciente, no un desvío silencioso. (Slide 9)

**Para pensar 3 · ¿Qué parte del pipeline ahorra más tiempo gracias al paralelismo?**  
La construcción y el análisis de las siete imágenes: corren a la vez, así que la etapa dura lo que la más pesada (Facturas o la base de datos) y no la suma de las siete. El pipeline completo tarda 15 minutos; los mismos trabajos uno detrás de otro sumarían 59 minutos y 42 segundos: cuatro veces más. Los tres controles previos también corren en paralelo. (Slide 4)

**Para pensar 4 · Si la aplicación estuviera caída una hora, ¿qué impacto tendría y qué falta para reducirlo?**  
Con nuestros supuestos (1.500 operaciones por hora, 40 dólares promedio, 2 % de comisión), unos 1.200 dólares por hora, más reclamos y pérdida de confianza. Hoy lo mitigan el reinicio automático, que un servicio caído no tire al resto y la verificación en cada despliegue. Falta monitoreo con alertas, respaldo de la base, una segunda instancia y volver solos a la versión anterior. (Slide 10)

**¿Qué runners usan y por qué?**  
Dos runners compartidos. Uno liviano, sin capacidad de construir imágenes, para la validación, los controles y el despliegue: no la necesitan. Y otro que sí puede construir imágenes, solo para los siete trabajos de imagen.

**¿Cuál es la diferencia entre variable enmascarada y protegida?**  
Enmascarada: su valor no aparece en los registros del pipeline. Protegida: solo se entrega a ramas protegidas. Nuestros tokens son las dos cosas; por eso protegimos la rama de trabajo, y una rama cualquiera no puede publicar ni desplegar.

**¿Cómo versionan las imágenes?**  
Cada imagen se etiqueta con el identificador completo del commit que la generó; no usamos la etiqueta «latest». Además, el despliegue elige cada imagen por su huella única, así que no puede desplegarse una imagen distinta a la analizada.

**¿Cómo se autentica la instancia contra Docker Hub?**  
Con un token de solo lectura guardado como variable protegida y enmascarada. Los tokens de escritura nunca salen del pipeline. La sesión se borra al terminar, también si hay un error.

**El entorno de AWS que usamos cambia instancia, IP y llaves cada dos horas. ¿Cómo lo resuelven?**  
Al iniciar cada sesión creamos la instancia con nuestro script, que abre solo HTTPS al público y el acceso remoto solo para nuestra dirección y la del runner. Después actualizamos en GitLab la dirección, la llave y la huella del servidor, y el pipeline despliega solo. Es el único paso manual, y está documentado. Los datos de la base no sobreviven a una sesión nueva: es una limitación del entorno. Para esta entrega alcanzó con una sola sesión.

**¿Cómo se conecta el pipeline a la instancia?**  
Por acceso remoto (SSH), que la instancia solo acepta desde dos direcciones: la de un integrante y la de salida del runner. Para conocer la dirección del runner agregamos un trabajo manual de diagnóstico de red; con ese dato, el script que crea la instancia la habilita en el grupo de seguridad. Además, el pipeline verifica la identidad del servidor antes de conectarse, así que no se conecta a una máquina distinta de la esperada.

**¿Por qué Docker Hub y no el registro de GitLab?**  
El GitLab interno estuvo dos días caído en pleno sprint y su registro no estaba habilitado para el proyecto. Lo planteamos y se aprobó el cambio para el despliegue en AWS. La contrapartida es depender de un proveedor externo y de sus límites de descarga.

**Si Docker Hub se cae, ¿qué pasa?**  
La aplicación que ya está corriendo sigue funcionando: las imágenes ya están en la instancia. Lo que no podríamos es publicar ni desplegar versiones nuevas hasta que vuelva.

**¿Por qué un solo trabajo por imagen y no etapas separadas?**  
Porque pasar imágenes de 500 a 700 MB entre trabajos se cortaba por tiempo. Juntarlo eliminó esa transferencia y además garantiza que se publica exactamente lo que se escaneó. Cedimos detalle visual por etapa en GitLab; los reportes de cada paso siguen disponibles.

**¿Hay corte de servicio durante un despliegue? ¿Pueden volver atrás?**  
Puede haber una interrupción breve mientras se recrean los contenedores: no garantizamos cero corte. Dos despliegues nunca corren a la vez. Volver atrás es manual: se re-ejecuta el despliegue de un pipeline anterior mientras sus reportes sigan disponibles (siete días). Automatizarlo es parte del próximo sprint.

**¿Qué encontró el control de código?**  
En la primera ejecución cortó porque no pudo interpretar un Dockerfile; lo reescribimos y pasó. Hoy informa advertencias menores sobre la configuración de las APIs y del servidor web, que quedan en el reporte sin cortar.

**¿Qué encontró la revisión de Dockerfiles?**  
Un error en el Dockerfile de Pagos, que corregimos, y dos recomendaciones menores que quedan informadas.

**¿Qué riesgos de seguridad siguen abiertos?**  
El certificado es autofirmado y viene dentro de la imagen; generarlo por instancia queda pendiente. Hay vulnerabilidades de severidad alta que se informan pero no cortan. Y la instancia única sin respaldo, que es el principal riesgo de disponibilidad.

## Ensayo

- Ensayar **tres veces completas con cronómetro**, con la vista del orador (tecla P). El cronómetro se pone ámbar y rojo según la ventana de cada slide.
- No leer: cada orador memoriza la **idea** de cada slide y dice el texto con sus palabras. El texto es la referencia de largo y de contenido.
- Cada integrante ensaya **también las slides de otro**: cualquiera puede ser consultado sobre cualquier parte.
- Practicar los pases entre oradores (están al final de las slides 3, 6 y 9): sin silencios ni «bueno, ahora…».
- Quien no habla no lee el celular ni mira la pantalla: mira al CTO.

## Antes de presentar

- [ ] Opcional: cargar la duración real de cada job de imagen y del despliegue (`DATA.duraciones`) para que las barras de la slide 4 sean exactas. Los totales (15 min en paralelo, 59:42 en serie) ya son reales.
- [ ] Unir el multistage de Clientes y Pagos (rama `feature/tp2`) con `feat/tomi` antes de la entrega: la slide 2 lo afirma.
- [ ] Acordar entre todos los supuestos de negocio de la slide 10 (`DATA.negocio`) y saber justificarlos.
- [ ] Abrir `sprint-demo.html` en Chrome o Edge, tecla **F** (pantalla completa) y **P** (vista del orador). Probar el control remoto o las flechas.
- [ ] Tener `sprint-demo.pdf` a mano por si falla el navegador. Si el proyector lava los colores, tecla **L** (tema claro).
