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

## Pipeline implementado hasta ahora

```mermaid
flowchart LR
  V[Validar Compose] --> B[Construir: 7 jobs independientes]
  B --> A[Artifacts: imagen comprimida, ID y checksum por servicio]
```

`validar-compose` usa las plantillas sin credenciales reales y valida sin iniciar
servicios. Cada job `construir` construye un Dockerfile, etiqueta la imagen con el
commit y guarda un archivo comprimido. Las próximas etapas podrán escanear y
publicar esa misma imagen, sin reconstruirla.

`fintech-ci/<servicio>:<commit>` es una etiqueta local del daemon temporal, no un
repositorio al que se haga push. La futura publicación deberá reetiquetar la
imagen para la cuenta de Docker Hub correspondiente.

Los artifacts vencen al día. En la primera ejecución debe comprobarse que el
límite de tamaño del GitLab del laboratorio admite cada imagen comprimida.
Si rechaza una subida por tamaño, habrá que ajustar el transporte o solicitar
un aumento del límite; no equivale a un fallo de construcción.

Los diagnósticos anteriores eran manuales y permitían fallar. Los jobs actuales
son automáticos y sus fallos bloquean el pipeline.

## Cómo probar esta etapa

1. Subir `.gitlab-ci.yml` y este documento en la rama de trabajo.
2. Abrir el pipeline: debe aparecer `validar-compose` y después siete jobs
   `construir`, uno por servicio. No requieren variables secretas.
3. Comprobar que todos finalicen correctamente, incluida la subida de artifacts.
4. Revisar los artifacts de cada build: imagen `.tar.gz`, archivo `.id` y
   `.sha256`. El log debe mostrar el SHA del commit en el tag construido.

Esta etapa todavía no demuestra cumplimiento completo del TP2. Quedan pendientes:

1. SAST, escaneo de imágenes, revisión de Dockerfiles y linting, con reportes y
   una política documentada para los hallazgos.
2. Publicación de las imágenes aprobadas en Docker Hub.
3. Preparación de EC2 y despliegue desde GitLab con secretos en variables CI/CD.
4. Verificación HTTPS de web y cinco APIs y evidencias de una sesión de AWS.
5. Documentación general y demo de hasta diez minutos.

Referencia: [GitLab CI/CD YAML](https://docs.gitlab.com/ci/yaml/).
