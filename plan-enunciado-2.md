# Plan de implementación del Enunciado 2 · Grupo 14

El objetivo es que GitLab valide, construya, escanee, publique, despliegue y verifique el stack de FinTech Nova. La mejora del TP1 acordada a partir de la devolución de la cátedra es **aplicar builds multietapa a las siete imágenes**, incluidas las de servicios interpretados y la base de datos. El plan propone AWS Academy como destino porque el grupo ya dispone de scripts, pruebas y documentación para EC2.

## 1. Fijar el alcance y registrar la referencia del TP1

1. Tomar como inventario los siete servicios de `docker-compose.yml`. El Grupo 14 tiene cuatro integrantes según el README, por lo que corresponde una web, cinco APIs y una base compartida. La segunda web del enunciado corresponde a grupos de cinco.
2. Registrar el commit de partida, la plataforma de las imágenes y, cuando estén disponibles, sus referencias y digests. Usar la tabla de tamaños de la sección 3.1 del README como antecedente y tomar mediciones comparables para la Parte 2.
3. Anotar las condiciones que debe cumplir el despliegue: HTTPS público en 443 como única entrada a la aplicación, puerto 80 cerrado, APIs y MariaDB en la red interna, volumen persistente, límites de recursos, política `restart: always` y secretos inyectados al desplegar.
4. Partir de `.gitlab-ci.yml`. Actualmente contiene un job llamado `comprobacion` que usa la etiqueta `devops-runner` e imprime un saludo.

**Criterio de cierre.** El grupo tiene identificados el commit de referencia, los siete contextos de construcción y las condiciones a verificar después de los cambios.

## 2. Aplicar la corrección de multistage a los siete servicios

Cuatro Dockerfiles ya utilizan etapas de construcción y ejecución. El trabajo nuevo se concentra en `api-pagos`, `api-clientes` y `db`. En cada caso, definir qué produce la primera etapa, qué copia la última y qué necesita el proceso al arrancar.

| Dockerfile | Trabajo previsto | Comprobación específica |
|---|---|---|
| `api-pagos/Dockerfile` | Crear una etapa de dependencias con Node y el lockfile. Ejecutar `npm ci --omit=dev`. En la etapa final usar una base compatible y copiar `node_modules`, los manifiestos necesarios para `npm start` y `src/`. Conservar el usuario `node`. | Arrancar la API y leer pagos desde MariaDB. Revisar que el caché generado por la instalación quede en la primera etapa. |
| `api-clientes/Dockerfile` | Instalar los paquetes de `requirements.txt` en un entorno virtual, por ejemplo `/opt/venv`, en la primera etapa. Copiar ese entorno a la misma ruta sobre una base Python compatible, añadir el código de la API y conservar el usuario `app`. | Comprobar que el proceso usa el Python del entorno copiado, carga el conector de base de datos y responde en clientes. |
| `db/Dockerfile` | Incorporar una etapa de preparación que reúna los scripts de inicialización, compruebe sus nombres, orden, finales LF y sintaxis del script de shell. Copiar desde esa etapa los archivos validados a `/docker-entrypoint-initdb.d/` en la imagen MariaDB prevista. Conservar los permisos requeridos y el arranque de la imagen oficial. | Probar con un volumen de prueba nuevo para verificar la inicialización de las cinco bases. Recrear después el contenedor con ese mismo volumen y comprobar que conserva un dato de prueba. |
| `api-facturas/Dockerfile` | Revisar la separación existente entre Maven/JDK y el JRE que recibe el JAR. | Arrancar el JAR con los límites de memoria de Compose y consultar facturas. |
| `api-transacciones/Dockerfile` | Conservar la compilación en Go y la copia del binario a Alpine. Revisar los certificados necesarios para las conexiones salientes. | Consultar transacciones y comprobar la funcionalidad que requiere HTTPS saliente. |
| `api-tarjetas/Dockerfile` | Revisar las etapas SDK y ASP.NET y la copia de la salida de `dotnet publish`. | Arrancar la aplicación con el usuario configurado y consultar tarjetas. |
| `web/Dockerfile` | Revisar las etapas Node/Vite y NGINX. La imagen de ejecución debe servir la salida `dist/` y conservar la configuración del proxy y de TLS. | Abrir la portada por HTTPS y consultar las cinco rutas de API a través de NGINX. |

1. Implementar primero pagos y comparar su resultado con el Dockerfile de una etapa. Es el caso que permite mostrar cómo se separa la instalación de dependencias de la ejecución en JavaScript. Continuar con clientes y DB, y revisar los otros cuatro servicios.
2. Incorporar a la validación de CI un control sobre los **siete Dockerfiles que realmente consume la matriz de build**. Comprobar que la etapa final utiliza un artefacto preparado en una etapa anterior. Completar el control estructural construyendo y probando cada imagen.
3. Medir las imágenes anteriores y nuevas bajo las mismas condiciones de arquitectura, bases y método de medición. Registrar por servicio el tamaño final, la diferencia en MB y porcentaje y los archivos o herramientas que se dejaron fuera. Si interesa medir la carga de despliegue, cronometrar también una descarga con condiciones de caché equivalentes. CPU y RAM en ejecución requieren una medición aparte bajo la misma carga.
4. Actualizar la sección 3.1 del README con el diseño final y los resultados, incluidos los tamaños que apenas cambien. La base oficial puede dominar el tamaño de MariaDB; en ese caso documentar el beneficio concreto de validar los scripts antes de empaquetarlos. Elegir para la demo un ejemplo con evidencia.

**Criterio de cierre.** Las siete imágenes tienen etapas con una finalidad identificable, el stack conserva su comportamiento y el README permite verificar el impacto medido de la corrección.

## 3. Conseguir una primera validación útil en GitLab

1. Comprobar que el proyecto tiene habilitado el Container Registry del LabSys y que un runner acepta `devops-runner`. Identificar el executor, cuántos jobs admite en simultáneo y qué método de construcción soporta. Documentar en el README la elección del runner.
2. Validar la sintaxis del pipeline con CI Lint. En la etapa `validacion`, revisar YAML, comprobar el requisito multietapa y validar Compose con valores de prueba derivados de los `env.example`. Evitar imprimir configuraciones expandidas que contengan secretos.
3. Ejecutar las pruebas existentes de `tests/test_deployment.py`. Cubren, entre otros casos, selección de imágenes, rechazo de puertos inesperados y errores de verificación HTTPS. Adaptarlas cuando cambien las referencias al registry.
4. Definir reglas para que las ramas de trabajo validen, construyan y escaneen. Propuesta: en la rama predeterminada agregar publicación y habilitar un job manual de despliegue. Al aprobarlo, el pipeline deberá preparar la instancia, levantar los servicios y verificarlos automáticamente.

**Criterio de cierre.** Una rama obtiene resultados útiles sin iniciar AWS, y un error de configuración detiene el avance a las etapas dependientes.

## 4. Migrar Compose al registry del proyecto

1. Reemplazar las referencias a las dos cuentas de Docker Hub en `docker-compose.yml` por el prefijo del proyecto. Por ejemplo, la referencia de pagos quedaría como `${REGISTRY_PREFIX}/api-pagos-g14:${IMAGE_TAG}`.
2. Usar `CI_REGISTRY_IMAGE` como prefijo y proponer el SHA completo del commit como etiqueta de entrega. Transferir ambos valores explícitamente a EC2. Conservar los digests publicados para vincular la entrega con el contenido exacto de las imágenes.
3. Actualizar `env.example`, revisar los supuestos de `deploy.py` y distinguir las variables de interpolación de Compose de los archivos de entorno de cada servicio. Conservar el nombre del proyecto Compose y el volumen de MariaDB.
4. Verificar que las siete referencias resuelvan al registry del proyecto y al commit esperado. Mantener los nombres internos que utilizan NGINX y las APIs para llegar a sus dependencias.

**Criterio de cierre.** A partir de un commit se pueden enumerar las siete referencias que descargará la instancia.

## 5. Construir, escanear y publicar las imágenes

El flujo propuesto es `validacion → construccion → seguridad → publicacion → despliegue → verificacion`.

1. Definir una matriz de siete pares servicio/contexto en `.gitlab-ci.yml`. Cada job debe usar el Dockerfile y el contexto del directorio correspondiente. Habilitar builds y escaneos independientes en paralelo dentro de la capacidad del runner.
2. Probar primero con una imagen el intercambio entre jobs. Como diseño inicial, exportar la imagen como artefacto temporal identificado por servicio y commit. Verificar los límites de tamaño y retención del LabSys antes de extenderlo a la matriz completa.
3. Si los límites impiden usar archivos de imagen, evaluar referencias temporales en el registry del proyecto y promover por digest tras aprobar los controles. En ambos diseños debe poder demostrarse que la versión publicada para despliegue contiene exactamente la imagen escaneada.
4. Publicar el conjunto de entrega una vez superados los controles. Registrar las siete referencias y sus digests. El despliegue solo queda habilitado si la publicación del conjunto terminó con éxito.

**Criterio de cierre.** Desde un pipeline se puede seguir cada servicio desde su Dockerfile hasta el digest publicado.

## 6. Integrar los cuatro controles exigidos

| Categoría | Implementación propuesta | Evidencia |
|---|---|---|
| SAST | Usar un analizador como Semgrep con reglas para Python, JavaScript, Java, Go y C#. Revisar su cobertura por lenguaje. | Archivos analizados, hallazgos y severidades. |
| Vulnerabilidades en imágenes | Reutilizar Trivy en las siete imágenes de la corrida. | Informe por imagen, asociado al commit. |
| Buenas prácticas en Dockerfiles | Reutilizar Checkov sobre los siete Dockerfiles y revisar cada hallazgo en el contexto del servicio. | Archivo, regla y decisión tomada. |
| Linting | Aplicar un linter de YAML al pipeline y a Compose. Ampliar por lenguaje si el grupo acuerda reglas adicionales. | Resultado reproducible con archivo, línea y regla. |

1. Ejecutar los cuatro controles en las corridas de validación de cambios y conservar los reportes como artefactos descargables incluso si un control falla.
2. Acordar una política en `SEGURIDAD.md`. Como punto de partida, bloquear la publicación ante hallazgos críticos de SAST o imágenes, errores obligatorios de lint o un escaneo incompleto. Definir qué reglas de Dockerfile serán bloqueantes.
3. Para una vulnerabilidad crítica sin parche, evaluar el componente y su exposición. Mantener el bloqueo salvo excepción documentada para ese hallazgo, con mitigación, responsable y fecha de revisión.
4. Usar `resultados-seguridad/` como antecedente del TP1. Documentar los resultados de la corrida nueva, qué se corrigió y qué riesgos se aceptaron.

**Criterio de cierre.** El grupo puede abrir los cuatro tipos de informes y explicar con un resultado real qué deja pasar o bloquea el pipeline.

## 7. Desplegar desde GitLab a una EC2 nueva

1. Inventariar el host, usuario SSH, clave de acceso, identidad esperada del host, archivos de entorno de los servicios y credenciales del registry. Usar variables de GitLab protegidas, enmascaradas o de tipo archivo según corresponda. Acotar el acceso a las ramas y jobs que las necesitan.
2. Separar el permiso de escritura que usa el job de publicación del acceso de EC2. Proponer para la instancia un deploy token con `read_registry`. Mantener credenciales fuera del repositorio, las imágenes, los logs, las capturas y los artefactos.
3. Adaptar las partes reutilizables de `deploy.py` para que el runner pueda comprobar el sistema, instalar Docker y el plugin de Compose, entregar la configuración, autenticar en el registry, descargar imágenes y levantar el stack. Revisar su comprobación de Ubuntu 26.04 al elegir la AMI.
4. Documentar el inicio de cada sesión de dos horas de AWS Academy. Actualizar instancia, IP, Security Group, llave SSH y credenciales temporales según corresponda. Distinguir los datos necesarios para aprovisionar con `create_ec2.py` de los utilizados para desplegar sobre la instancia. Verificar el acceso SSH desde el runner autorizado.
5. Serializar los despliegues al mismo entorno. Registrar la versión anterior y la nueva y prever cómo volver a la anterior en la misma instancia conservando el volumen de MariaDB. Documentar que recuperar datos tras perder la instancia requiere un respaldo independiente.

**Criterio de cierre.** Partiendo de una EC2 limpia y de variables vigentes, el pipeline deja operativo el stack completo.

## 8. Verificar el resultado y obtener evidencia de la misma sesión

1. Crear un job posterior al despliegue que consulte por HTTPS las rutas usadas en `deploy.py`: portada, `/api/clientes`, `/api/pagos`, `/api/facturas`, `/api/transacciones` y `/api/tarjetas`.
2. Dar un tiempo acotado al arranque y comprobar tanto el estado HTTP como el contenido esperado de cada respuesta. Verificar que la portada corresponde al grupo y que las rutas de API devuelven datos con el formato previsto. Documentar cómo se valida el certificado autofirmado.
3. Hacer fallar el job ante un error persistente, una respuesta inesperada o un timeout. Conservar un resumen por ruta con estado y duración.
4. En la misma sesión de AWS, capturar el pipeline exitoso, las seis comprobaciones y la aplicación funcionando. Vincular la evidencia al SHA desplegado y actualizar `AWS_EC2.md` con los datos de esa sesión.

**Criterio de cierre.** El pipeline queda verde cuando la web y las cinco APIs responden correctamente a través de la entrada pública.

## 9. Cerrar la entrega en la rama predeterminada

| Entregable | Contenido a verificar |
|---|---|
| `.gitlab-ci.yml` | Pipeline reproducible con etapas, paralelismo, controles, artefactos, publicación, despliegue y verificación. |
| Container Registry y `docker-compose.yml` | Siete imágenes publicadas, referencias coherentes con la entrega y acceso de lectura desde EC2. |
| Siete Dockerfiles | Builds multietapa y pruebas funcionales de las imágenes finales. |
| `README.md` | Diagramas del pipeline y la arquitectura, jobs paralelos, ubicación de los controles, comparación multietapa antes/después, otras mejoras del TP1 resueltas y pendientes, capturas de la misma sesión y enlaces al registry y a la documentación. |
| `SEGURIDAD.md` | Elección de herramientas, hallazgos reales, correcciones, riesgos aceptados, política de bloqueo y gestión de secretos. |
| `ERRORES.md` | Problemas reales de la Parte 2, diagnóstico, solución y verificación posterior. Registrarlos a medida que ocurran. |
| `AWS_EC2.md` | Datos de la última sesión en la que corrió el pipeline completo y sus evidencias. |
| Material de presentación | Guion, Markdown, capturas o diapositivas utilizados por el grupo y subidos al repositorio. |

**Criterio de cierre.** Revisar la entrega desde `main` o la rama predeterminada y comprobar que el commit de las capturas se puede rastrear hasta las imágenes desplegadas.

## 10. Preparar la Sprint Demo para el CTO

| Tiempo | Qué mostrar |
|---|---|
| 0:00–1:00 | Un problema concreto del despliegue del TP1 y qué gana FinTech Nova con una entrega reproducible. |
| 1:00–3:00 | Un pipeline real. Mostrar los jobs paralelos y estimar el ahorro con sus duraciones observadas. |
| 3:00–5:00 | La corrección multietapa con un antes/después medido y un hallazgo de seguridad con la decisión tomada. |
| 5:00–7:00 | La web operativa, la verificación de las cinco APIs y cómo se detecta una falla. |
| 7:00–9:00 | Un error interesante, su resolución, el impacto de una caída y el riesgo residual de depender de una EC2. |
| 9:00–10:00 | Cierre y margen para terminar dentro del máximo evaluado. |

Ensayar con cronómetro y reservar los diez minutos posteriores para feedback. Todos los integrantes deben poder explicar la arquitectura y el pipeline completos. Preparar las cuatro respuestas del enunciado con evidencia del proyecto: qué mejoró frente al despliegue manual, qué decisión tomar ante una vulnerabilidad crítica sin parche, qué etapa ahorra más tiempo por paralelismo y cuánto impacta una hora de caída. Si faltan cifras de negocio, declarar los supuestos del cálculo.
