# Parte 2: avance y decisiones

## Destino y registry

Se mantiene AWS EC2 y Docker Hub. Según la aclaración de la profesora transmitida
por el grupo, Docker Hub está permitido para AWS y GitLab Registry se requiere
para el servidor de la facultad. Esta decisión difiere del enunciado escrito.

Las cuentas y repositorios de Docker Hub de la Parte 1 se conservan. El versionado
previsto es el SHA completo del commit, común a las siete imágenes de una entrega.
Compose ya permite indicar esos tags por servicio.

## Runners comprobados

Los logs aportados por el grupo para el commit `f16dda63`, rama `feat/tomi`,
demuestran:

| Tag | Executor | Prueba realizada | Uso previsto |
| --- | --- | --- | --- |
| `devops-runner` | Docker | Docker-in-Docker y build mínimo exitoso | Construcción |
| `runner-without-dind` | Docker | Job Alpine exitoso | Validaciones sin daemon Docker |

La segunda prueba no demuestra que el runner tenga prohibido Docker-in-Docker;
simplemente no se necesita para su uso previsto. La concurrencia del laboratorio
determina cuántos builds pueden ejecutarse simultáneamente.

## Pipeline implementado

El pipeline completo está **verificado de punta a punta** en el pipeline
[#17376](https://labsys.frc.utn.edu.ar/gitlab/desarrollo-y-operaciones-devops/tps-2026/grupo-14/tp-1-devops/-/pipelines/17376)
(commit `bc5637c`, rama `feat/tomi`, 19/11/2026): 13 jobs en verde en 15 min 5 s.
Aprobaron la validación de Compose, los tres controles, las siete
publicaciones y el job `desplegar-ec2`, que desplegó en la EC2 de esa sesión
(`13.218.238.98`) las imágenes seleccionadas por digest a partir de los
artifacts de ese mismo pipeline y verificó la web y las cinco APIs por HTTPS.
Variables, alcance y pruebas del despliegue en [DESPLIEGUE_CI.md](DESPLIEGUE_CI.md).
Las capturas de esa ejecución y de la aplicación en AWS están en la sección 5
del [README](../README.md#5-evidencias-pipeline-y-aplicación-en-aws-en-una-misma-sesión).

```mermaid
flowchart LR
  V[Validar Compose] --> S[SAST: Semgrep]
  V --> D[Dockerfiles: Hadolint]
  V --> L[Lint: YAML, Python y shell]
  S --> B[7 jobs: construir, escanear y publicar]
  D --> B
  L --> B
  B --> A[Artifacts: reportes Trivy y trazabilidad]
  B --> H[Docker Hub: solo si pasa seguridad y la rama esta protegida]
  H --> E[Desplegar EC2: habilitado por variable y rama seleccionada]
  E --> P[Verificar web y 5 APIs por HTTPS]
```

`validar-compose` valida sin iniciar servicios. Cada job de la matriz ejecuta
`ci/image.sh`: construye, analiza con Trivy y publica la misma imagen sin
reconstruirla. El push solo se ejecuta desde ramas protegidas y fuera de merge
requests; en las demás ramas se construye y analiza sin necesitar credenciales.

Entre la validación de Compose y los jobs de imágenes se ejecuta el stage
`controles`: `sast`, `dockerfiles` y `lint` son independientes y pueden correr
en paralelo. Cualquier fallo bloquea todos los jobs de imágenes. Sus artifacts
están en `reports/controles/`, con JSON/SARIF de Semgrep, JSON/texto por Dockerfile
y resultados de lint. No se necesitan nuevas variables de GitLab para esta etapa.
La política y hallazgos iniciales están en [SEGURIDAD.md](../SEGURIDAD.md).

Trivy genera un JSON con todas las severidades y una tabla legible. El control
se aplica sobre ese mismo JSON: cualquier CRITICAL bloquea el push, incluso sin
parche disponible. Un error del escáner también bloquea. Las demás severidades
se informan y deben revisarse; no hay excepciones automáticas.

Los reportes se conservan siete días mediante `artifacts: when: always`, incluso
si falla el control. No se exportan imágenes a archivos ni se suben como artifacts.
Cada imagen aprobada se publica independientemente; si otra falla, puede haber
una entrega parcial en Docker Hub. Por eso el deploy declara `needs` sobre los
siete jobs de la matriz: solo corre si todas las imágenes del commit se publicaron.

## Variables de Docker Hub

En GitLab, Settings > CI/CD > Variables, crear variables de tipo Variable:

| Variable | Valor / finalidad | Protección |
| --- | --- | --- |
| `DOCKERHUB_USER_1` | `joaquinacosta` (cuenta de la Parte 1) | Protected |
| `DOCKERHUB_TOKEN_1` | Token de esa cuenta con lectura y escritura | Masked y Protected |
| `DOCKERHUB_USER_2` | `tminad` (cuenta de la Parte 1) | Protected |
| `DOCKERHUB_TOKEN_2` | Token de esa cuenta con lectura y escritura | Masked y Protected |

Desactivar expansión de referencias en los tokens. No pegarlos en archivos ni
en conversaciones. Verificar que las cuentas y los repositorios sigan vigentes.
La cuenta 1 publica `db-fintech-g14`, `web-fintech-g14`, `api-facturas-g14` y
`api-transacciones-g14`; la cuenta 2, `api-clientes-g14`, `api-pagos-g14` y
`api-tarjetas-g14`. El tag es el SHA completo del commit; no se modifica `latest`.

Crear los tokens en la configuración de la cuenta de Docker Hub y pegarlos
directamente en las variables. La autenticación usa `--password-stdin` y un
directorio temporal fuera de los artifacts, eliminado al terminar el script.

La verificación se hizo publicando desde `feat/tomi`, protegida específicamente
para eso. La entrega publica desde `main`, que debe estar protegida para que el push ocurra.
No hace falta quitar la protección de los tokens para probar: las ramas no
protegidas generan reportes pero omiten el push explícitamente.

## Cómo probar esta etapa

1. Subir los cambios en una rama de trabajo. Abrir el nuevo pipeline, no usar
   Retry sobre el anterior: ese ejecutaría la configuración vieja.
2. Revisar `validar-compose`, luego `sast`, `dockerfiles` y `lint`. Si aprueban,
   siguen los siete jobs `construir-escanear-publicar`.
3. Abrir los artifacts: `reports/<servicio>/trivy.json`, `trivy.txt`, `gate.txt`
   y datos del build. Si falla por críticos, revisar y corregir las dependencias
   o bases detectadas; no desactivar el control para conseguir verde.
4. Con variables configuradas y una rama protegida, verificar que cada job que
   aprueba publique el tag del commit en su repositorio Docker Hub. Los archivos
   `published-image.txt` y `published-digests.json` registran lo publicado.
5. La prueba local `python -m unittest discover -s tests -p test_ci_image.py`
   simula Docker para verificar que fallos de build, escaneo o control impidan el
   push, y que una rama no protegida nunca publique. No sustituye la prueba real.

Estado de los pendientes que tenía esta etapa:

| Pendiente | Estado |
| --- | --- |
| Evidencias de los controles aprobados | Hecho: pipeline #17376, reportes en los artifacts |
| Capturas del pipeline y referencias de las imágenes publicadas | Hecho: [`docs/e2-evidencias/`](e2-evidencias) y sección 6 del README |
| Configurar EC2 y variables CI/CD y ejecutar el despliegue | Hecho: `desplegar-ec2` aprobado en #17376 |
| Verificación HTTPS de web y cinco APIs, evidencias de una sesión de AWS | Hecho: verificación dentro del job y capturas de la misma sesión |
| Documentación general y demo de hasta diez minutos | Hecho: [README](../README.md) y [`presentacion/`](presentacion) |
| Revisar las alertas SAST no bloqueantes (`WARNING`/`INFO`) | **Pendiente** |

Las mejoras que siguen pendientes para una próxima iteración están listadas en la
sección 4.2 del [README](../README.md#42-pendientes).

Referencia: [GitLab CI/CD YAML](https://docs.gitlab.com/ci/yaml/).
Autenticación: [Docker Hub tokens](https://docs.docker.com/security/access-tokens/).
Control: [Trivy convert](https://trivy.dev/docs/latest/references/configuration/cli/trivy_convert/).
SAST: [Semgrep CLI](https://semgrep.dev/docs/cli-reference).
Dockerfiles: [Hadolint](https://github.com/hadolint/hadolint).

## Comprobación de los controles

El primer reporte SAST de Semgrep 1.145.0 registró un error `PartialParsing`
en las instrucciones `RUN` de `api-clientes/Dockerfile` (salida 3 con `--strict`).
La imagen ya había construido correctamente: este resultado corresponde al
analizador, no a un fallo de Docker. Se reescribieron esas instrucciones en
formato exec JSON manteniendo los comandos y el usuario final `app`.
La corrección quedó confirmada: en el pipeline #17376 `sast` aprobó con `--strict`,
que hace fallar el job ante cualquier error de parseo.
El job ahora imprime los errores del JSON antes de conservar la salida fallida
del motor; no se desactiva `--strict` ni se excluye el Dockerfile.

Ese reporte contenía además 13 hallazgos `WARNING` y uno `INFO`, ninguno por
encima del umbral de bloqueo. Las alertas sobre Flask, HTTP interno, CSRF y
Nginx quedan visibles para revisión; que no bloqueen no demuestra ausencia de
riesgos ni constituye una excepción a futuras alertas de mayor severidad.

- `sast`: descargar `reports/controles/sast/semgrep.json` y `semgrep.sarif`.
  El log del evaluador debe informar cantidad de hallazgos y bloqueantes.
  Un fallo del motor o falta de cobertura de un servicio también debe dar rojo.
- `dockerfiles`: abrir los reportes por servicio. Se esperan dos recomendaciones
  DL3018 documentadas, que no bloquean; un error como DL3021 sí debe bloquear.
- `lint`: abrir `yamllint.txt`, `ruff.json`, `shell.txt` y `policy-tests.txt`.
- Para demostrar el bloqueo en una rama temporal sin protección, introducir
  por separado un YAML con clave duplicada o un `COPY` con varios orígenes y
  destino sin `/`. Confirmar que el control falla y que los jobs de imágenes no
  se ejecutan. Revertir después el cambio de prueba. No hacerlo sobre la rama
  destinada a publicar.
- Las pruebas `tests/test_sast_policy.py` verifican casos de reportes limpios,
  críticos, errores y análisis incompleto. La detección real de Semgrep debe
  verificarse con sus propios resultados; estas pruebas no ejecutan el motor.
