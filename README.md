# TP 2026 — FinTech Nova: Docker, AWS EC2 y pipeline CI/CD

**Grupo 14** — Desarrollo y Operaciones (DevOps), UTN FRC

| Integrante | Legajo |
| --- | --- |
| Acosta, Joaquín Ezequiel | 86591 |
| Bottero, Constantino | 400892 |
| Mina, Tomás | 87680 |
| Reinaudo, Francisco | 400281 |

Los cuatro apellidos y legajos están en la portada del frontend desplegado
([`web/index.html`](web/index.html)), visibles al entrar por HTTPS sin necesidad de autenticarse.

**Contenido**

1. [Qué entregamos en la Parte 2](#1-qué-entregamos-en-la-parte-2)
2. [Pipeline CI/CD](#2-pipeline-cicd)
3. [Arquitectura actualizada](#3-arquitectura-actualizada)
4. [Mejoras de la Parte 1: implementadas y pendientes](#4-mejoras-de-la-parte-1-implementadas-y-pendientes)
5. [Evidencias: pipeline y aplicación en AWS en una misma sesión](#5-evidencias-pipeline-y-aplicación-en-aws-en-una-misma-sesión)
6. [Registry de imágenes](#6-registry-de-imágenes)
7. [Documentación del grupo](#7-documentación-del-grupo)
8. [Decisiones de diseño vigentes](#8-decisiones-de-diseño-vigentes)
9. [Las dos clases de variables de entorno](#9-las-dos-clases-de-variables-de-entorno)
10. [Cómo levantarlo](#10-cómo-levantarlo)
11. [Estructura del repositorio](#11-estructura-del-repositorio)

---

## 1. Qué entregamos en la Parte 2

En la Parte 1 dockerizamos seis microservicios políglotas, los orquestamos con Compose y los
desplegamos en una EC2 accesible **solo por HTTPS**. El build, el escaneo y el despliegue salían
de la máquina de un integrante.

En la Parte 2 todo ese recorrido pasó a un **pipeline de GitLab CI** que, por cada commit:

1. valida el `docker-compose.yml`;
2. corre tres controles de seguridad y calidad en paralelo — **SAST** (Semgrep), **revisión de
   Dockerfiles** (Hadolint) y **lint** (yamllint, Ruff, `sh -n` y pruebas unitarias);
3. construye las siete imágenes en paralelo, las escanea con **Trivy** y solo publica en Docker Hub
   las que no tienen vulnerabilidades CRITICAL, taggeadas con el **SHA del commit**;
4. despliega en la EC2 por SSH **las imágenes exactas de ese pipeline, fijadas por digest**, y
   verifica por HTTPS la web y las cinco APIs.

**Última ejecución verificada:** pipeline
[#17376](https://labsys.frc.utn.edu.ar/gitlab/desarrollo-y-operaciones-devops/tps-2026/grupo-14/tp-1-devops/-/pipelines/17376)
sobre el commit `bc5637c` de `feat/tomi`, **13 jobs en verde** (15 min 5 s), con despliegue en
`https://13.218.238.98/` el **19 de noviembre de 2026**. Las capturas de esa sesión están en la
[sección 5](#5-evidencias-pipeline-y-aplicación-en-aws-en-una-misma-sesión). Como el Learner Lab
entrega una instancia nueva en cada sesión, esa IP deja de estar viva al cerrarla.

El commit posterior (`dd98910`) solo agrega el material de la presentación en
`docs/presentacion/`: no toca código, Dockerfiles ni pipeline.

---

## 2. Pipeline CI/CD

Definido en [`.gitlab-ci.yml`](.gitlab-ci.yml), con la lógica de cada paso en [`ci/`](ci).
Las variables necesarias, las pruebas y el detalle de cada control están en
[`docs/PARTE_2.md`](docs/PARTE_2.md) y [`docs/DESPLIEGUE_CI.md`](docs/DESPLIEGUE_CI.md).

### 2.1. Diagrama

Los nodos en **rojo** son controles de seguridad que **bloquean** el avance si fallan. Los de borde
punteado no forman parte del camino normal.

```mermaid
flowchart TB
  trigger(["git push a una rama<br/>o merge request"])

  subgraph S1["1 · validacion"]
    direction LR
    V["validar-compose<br/>docker compose config --quiet"]
    R["diagnostico-red-runner<br/>manual · opcional"]
  end

  subgraph S2["2 · controles — 3 jobs en paralelo"]
    direction LR
    SAST["sast<br/>Semgrep 1.145.0 · p/default"]
    HAD["dockerfiles<br/>Hadolint 2.12.0 · 7 Dockerfiles"]
    LINT["lint<br/>yamllint · Ruff · sh -n · unittest"]
  end

  subgraph S3["3 · imagenes — matriz de 7 jobs en paralelo, uno por servicio"]
    direction LR
    BLD["docker build --pull<br/>fintech-ci/SERVICE:SHA"]
    TRV["Trivy 0.74.0<br/>reporte JSON completo"]
    GATE{"¿alguna<br/>CRITICAL?"}
    PUSH["docker push<br/>usuario/repo:SHA<br/>solo rama protegida, fuera de MR"]
    STOP["job rojo<br/>sin push"]
    BLD --> TRV --> GATE
    GATE -- "no" --> PUSH
    GATE -- "sí o error" --> STOP
  end

  subgraph S4["4 · despliegue"]
    direction LR
    DEP["desplegar-ec2<br/>needs: los 7 jobs · resource_group<br/>valida SHA y digest de cada artifact"]
    VER["verificación HTTPS<br/>/ y las 5 APIs"]
    DEP --> VER
  end

  HUB[("Docker Hub<br/>tag = SHA del commit")]
  EC2["EC2 · compose up --wait<br/>imágenes fijadas por digest"]

  trigger --> V
  V --> SAST
  V --> HAD
  V --> LINT
  SAST --> BLD
  HAD --> BLD
  LINT --> BLD
  PUSH --> HUB
  PUSH --> DEP
  DEP -- "SSH :22 · known_hosts verificado" --> EC2
  HUB -- "pull por digest · token de solo lectura" --> EC2

  classDef seg fill:#fde7e7,stroke:#c62828,stroke-width:2px,color:#1a1a1a
  classDef bloqueo fill:#eeeeee,stroke:#757575,stroke-dasharray:4 3,color:#1a1a1a
  class SAST,HAD,LINT,TRV,GATE,DEP seg
  class STOP,R bloqueo
```

### 2.2. Stages y jobs

| Stage | Job | Runner | Qué hace | Si falla |
| --- | --- | --- | --- | --- |
| `validacion` | `validar-compose` | `runner-without-dind` | `docker compose config --quiet` con valores ficticios: valida sintaxis e interpolación sin levantar nada | Corta el pipeline |
| `validacion` | `diagnostico-red-runner` | `runner-without-dind` | **Manual.** Informa la IP pública de salida del runner, necesaria para abrirle el puerto 22 en el Security Group | `allow_failure`: no bloquea |
| `controles` | `sast` | `runner-without-dind` | Semgrep sobre las cinco APIs, `web`, `deploy.py`, `create_ec2.py` y `ci/`. [`ci/check_sast.py`](ci/check_sast.py) aplica la política sobre el JSON | Bloquea las imágenes |
| `controles` | `dockerfiles` | `runner-without-dind` | Hadolint sobre los siete `Dockerfile` | Bloquea las imágenes |
| `controles` | `lint` | `runner-without-dind` | yamllint (CI, Compose), Ruff (Python), `sh -n` sobre `ci/image.sh` y las pruebas de `tests/` | Bloquea las imágenes |
| `imagenes` | `construir-escanear-publicar` ×7 | `devops-runner` (DinD) | [`ci/image.sh`](ci/image.sh): build, Trivy, control de CRITICAL y push de **la misma imagen**, sin reconstruir | Esa imagen no se publica y el deploy no corre |
| `despliegue` | `desplegar-ec2` | `runner-without-dind` | [`ci/deploy_ec2.py`](ci/deploy_ec2.py): instala Docker si falta, envía Compose y `.env`, hace `pull` por digest, `up --wait` y verifica seis URLs por HTTPS | Job rojo; no hay rollback automático |

Todos los reportes (Semgrep en JSON/SARIF, Hadolint por Dockerfile, salida del lint, Trivy por
imagen y el `deployment.json` del despliegue) se guardan como **artifacts por 7 días**, también
cuando el control falla: un rojo siempre deja la evidencia de por qué.

### 2.3. Qué corre en paralelo y qué espera

- **`validacion`**: `validar-compose` corre solo. `diagnostico-red-runner` no depende de nada
  (`needs: []`) y se dispara a mano cuando hace falta.
- **`controles`**: `sast`, `dockerfiles` y `lint` son **independientes y corren en paralelo**.
  Los tres tienen que aprobar para pasar al stage siguiente.
- **`imagenes`**: un solo job con `parallel: matrix` sobre `SERVICE`, que GitLab expande en **siete
  jobs paralelos** (`db`, `web` y las cinco APIs), sujetos a la concurrencia del runner. Cada uno
  construye y publica su imagen de forma independiente.
- **`despliegue`**: `desplegar-ec2` declara `needs` sobre los siete jobs de la matriz: **espera a
  que las siete imágenes estén publicadas** y toma sus artifacts. `resource_group: ec2-sandbox`
  serializa despliegues y `interruptible: false` evita que un pipeline nuevo corte uno en curso.

Se usan dos runners con propósitos distintos: `devops-runner` es el único con Docker-in-Docker y
se reserva para los builds; todo lo demás corre en `runner-without-dind`, sin daemon de Docker.

### 2.4. Dónde intervienen los controles de seguridad

| Punto del pipeline | Control | Qué bloquea |
| --- | --- | --- |
| `sast` | Semgrep CE, reglas `p/default` | Hallazgos `ERROR`/`HIGH`/`CRITICAL`, errores del motor, o algún servicio sin archivos analizados. `WARNING`/`INFO` se reportan para revisión |
| `dockerfiles` | Hadolint | Reglas de nivel `error` (por ejemplo `DL3021`, que ya nos detectó un `COPY` mal escrito en `api-pagos`) |
| `lint` | yamllint, Ruff, `sh -n`, `unittest` | YAML con claves duplicadas o mal indentado, errores de Python, sintaxis de shell, regresiones en la política de SAST y de despliegue |
| `construir-escanear-publicar` | Trivy sobre la imagen recién construida | **Cualquier CRITICAL, tenga parche o no**, y cualquier error del escáner. El control se aplica sobre el mismo JSON que queda como reporte |
| `construir-escanear-publicar` | Reglas de publicación | El push solo ocurre desde **ramas protegidas** y **nunca** desde merge requests. Los tokens de Docker Hub son variables *masked* y *protected*, entran por `--password-stdin` a un `DOCKER_CONFIG` temporal que se borra al terminar |
| `desplegar-ec2` | Trazabilidad | Rechaza el despliegue si algún artifact no corresponde al SHA del commit y al repositorio esperado, o si falta un digest inequívoco |
| `desplegar-ec2` | Canal SSH | `StrictHostKeyChecking=yes` contra un `known_hosts` verificado por fuera del job; nunca un `ssh-keyscan` a ciegas |
| `desplegar-ec2` | Mínimo privilegio | La EC2 descarga con un **token de solo lectura** distinto de los de escritura del build. Los `.env` viajan desde variables *File* protegidas y quedan con permisos `600` |
| Infraestructura | Security Group | 443 abierto a Internet; **22 solo desde dos IP /32** (salida del runner y administración); 80 y los puertos de las APIs y la base, cerrados |

La política completa y los hallazgos que estos controles detectaron en la primera ejecución —y cómo
se corrigieron sin agregar excepciones— están en [`SEGURIDAD.md`](SEGURIDAD.md).

### 2.5. Cuándo se publica y cuándo se despliega

| Evento | Controles | Build + Trivy | Push a Docker Hub | Deploy |
| --- | --- | --- | --- | --- |
| Push a rama no protegida | Sí | Sí | No | No |
| Merge request | Sí | Sí | No | No |
| Push a rama protegida | Sí | Sí | Sí | Solo si `DEPLOY_ENABLED=true` y la rama es `DEPLOY_BRANCH` |

Cuando hay un merge request abierto, el push a esa rama no genera un segundo pipeline (bloque
`workflow:`), para no construir dos veces lo mismo.

---

## 3. Arquitectura actualizada

```mermaid
flowchart TB
  dev(["Integrante<br/>git push"])
  user(["Usuario<br/>navegador"])

  subgraph GL["GitLab UTN FRC · labsys"]
    direction LR
    repo["Repositorio<br/>.gitlab-ci.yml"]
    r1["runner-without-dind<br/>validación · controles · deploy"]
    r2["devops-runner<br/>Docker-in-Docker · build + Trivy"]
    vars[("Variables CI/CD<br/>protegidas · enmascaradas · File")]
    repo --> r1
    repo --> r2
    vars -.-> r1
    vars -.-> r2
  end

  subgraph HUB["Docker Hub · 7 repositorios públicos"]
    hub[("joaquinacosta/* · tminad/*<br/>tag = SHA del commit")]
  end

  subgraph AWS["AWS · us-east-1"]
    subgraph VPC["VPC 10.0.0.0/16"]
      igw["Internet Gateway"]
      subgraph SUB["Subred pública 10.0.1.0/24 · us-east-1a"]
        sg{{"Security Group<br/>entrada: 443 desde 0.0.0.0/0<br/>22 solo desde 2 IP /32: runner y administración<br/>salida: todo"}}
        subgraph EC2["EC2 t3.medium · Ubuntu Server 26.04"]
          sshd["sshd :22<br/>host"]
          engine["Docker Engine + Compose<br/>~/tp1-devops"]
          subgraph NET["network-fintech-g14 · bridge"]
            web["web-fintech-g14<br/>NGINX · HTTPS :443<br/>único puerto publicado"]
            ac["api-clientes-g14<br/>:8080"]
            ap["api-pagos-g14<br/>:8080"]
            af["api-facturas-g14<br/>:8080"]
            at["api-transacciones-g14<br/>:8080"]
            aj["api-tarjetas-g14<br/>:8080"]
            db[("db-fintech-g14<br/>MariaDB :3306 · 5 esquemas")]
          end
          vol[("volumen<br/>db-fintech-g14-data")]
        end
      end
    end
  end

  fx["open.er-api.com<br/>tipo de cambio"]
  geo["ipapi.co<br/>geolocalización"]

  dev --> repo
  r2 -- "push :SHA · token R/W" --> hub
  r1 -- "SSH :22 · compose + .env" --> sg
  sg --> sshd
  sshd --> engine
  hub -- "pull por digest · token solo lectura" --> engine
  engine -. "levanta" .-> web
  user -- "HTTPS :443" --> igw
  igw --> sg
  sg -- ":443" --> web
  web -- "HTTP :8080" --> ac
  web --> ap
  web --> af
  web --> at
  web --> aj
  ac --> db
  ap --> db
  af --> db
  at --> db
  aj --> db
  db --- vol
  ap -- "HTTPS" --> fx
  at -- "HTTPS" --> geo

  classDef seg fill:#fde7e7,stroke:#c62828,stroke-width:2px,color:#1a1a1a
  class sg,vars seg
```

El diagrama de la Parte 1, con el despliegue manual desde la PC, se conserva en
[`docs/diagrama-arquitectura.jpeg`](docs/diagrama-arquitectura.jpeg).

### 3.1. Qué cambió respecto de la Parte 1

- **El despliegue lo hace GitLab, no una PC.** El runner `runner-without-dind` entra por SSH a la
  EC2. Por eso el Security Group tiene ahora **dos** reglas de entrada al 22, ambas `/32`: la de la
  salida del runner y la del integrante que administra. [`create_ec2.py`](create_ec2.py) las crea
  con `--ssh-cidr` y `--runner-ssh-cidr`, y rechaza cualquier rango que no sea una IPv4 pública /32.
- **Docker Hub aparece como pieza explícita**, con dos credenciales distintas: tokens de
  lectura/escritura para el push desde el build, y un token de **solo lectura** para el pull desde
  la EC2. Los de escritura nunca llegan a la instancia.
- **Las imágenes se identifican por digest**, no por tag. `ci/deploy_ec2.py` genera un override de
  Compose (`compose.images.json`) con el `sha256` de cada imagen publicada en *ese* pipeline. Lo que
  corre en la EC2 es exactamente lo que Trivy escaneó.
- **Solo viaja lo necesario.** El paquete que llega a la instancia contiene el `docker-compose.yml`,
  el override y los `.env`; los `init-scripts` ya están dentro de la imagen de `db`.

Lo demás se mantiene: un solo puerto publicado (`web`, 443), cinco APIs y la base sin `ports:`,
TLS terminado en NGINX, una MariaDB con cinco esquemas, persistencia en un volumen nombrado y dos
salidas a Internet que degradan sin romper.

### 3.2. Dos caminos de entrada, con propósitos distintos

- **El tráfico de la aplicación** entra por el Internet Gateway y llega al puerto **443**, abierto
  a `0.0.0.0/0` porque cualquiera tiene que poder ver el TP. Termina en `web-fintech-g14`.
- **La administración y el despliegue** entran por **SSH al 22**, restringido a las dos IP
  autorizadas. Es el canal que usa el job `desplegar-ec2` (y, para un despliegue manual,
  [`deploy.py`](deploy.py)).

El 22 es un puerto del **host**, atendido por el `sshd` de Ubuntu, y no tiene nada que ver con
Docker. **El puerto 80 no aparece en ninguna parte** — ni en el `Dockerfile` de `web`, ni en el
compose, ni en las reglas de entrada. No hay redirección HTTP→HTTPS porque no hay HTTP que
redirigir.

### 3.3. Qué pasa adentro de la red de Docker

- **El TLS se termina en el borde.** NGINX desencripta en `web` y reenvía a las APIs por HTTP
  plano dentro de la red bridge. Ninguna API tiene certificado propio ni lo necesita: ese tráfico
  nunca sale de la instancia.
- **Una sola instancia de MariaDB con cinco esquemas.** Todas las APIs convergen en
  `db-fintech-g14:3306`, con un usuario de aplicación al que `db/init-scripts/00-databases.sh` le
  da permiso solo sobre la base que le toca a cada servicio.
- **La persistencia es explícita.** El volumen `db-fintech-g14-data` montado en `/var/lib/mysql`
  hace que los datos sobrevivan a un `docker compose down`. El job de despliegue nunca ejecuta
  `down -v` ni borra volúmenes.

### 3.4. Las dos salidas a Internet

`api-pagos` consulta el tipo de cambio ARS→USD en `open.er-api.com` y `api-transacciones`
geolocaliza la IP de origen contra `ipapi.co`, ambas por HTTPS y habilitadas por la regla de
salida abierta del Security Group. Las dos **degradan sin romper**: si la API externa no responde
en 5 segundos, el alta se guarda igual sin el campo enriquecido (`monto_usd` en `null`, o la
transacción sin país).

---

## 4. Mejoras de la Parte 1: implementadas y pendientes

En la Parte 1 dejamos documentadas nueve mejoras de arquitectura y proceso (README, §6) y ocho
deudas de seguridad ([`SEGURIDAD.md`](SEGURIDAD.md) §7). Este es su estado en esta entrega.

### 4.1. Implementadas

| Mejora planteada en la Parte 1 | Qué hicimos |
| --- | --- |
| **Integración continua** en lugar de builds desde la PC de un integrante | Pipeline de GitLab de cuatro stages: validación, controles, imágenes y despliegue ([§2](#2-pipeline-cicd)) |
| **Escaneo de seguridad como barrera automática**, no como corrida manual | Trivy dentro de cada job de imagen: una CRITICAL impide el push. Se sumaron Semgrep (SAST), Hadolint y lint como controles previos |
| **Versionado real de las imágenes**: el mismo tag se re-publicaba al corregir un Dockerfile | Cada imagen se publica con el **SHA completo del commit**; `latest` no se toca. El despliegue fija además el **digest**, así que es reproducible |
| **Vulnerabilidades heredadas de las imágenes base** (SEGURIDAD §7.1) | La primera corrida del pipeline bloqueó seis de las siete imágenes. Se corrigieron sin excepciones: PyMySQL 1.1.1, `node:24-trixie-slim`, `.NET 8.0-noble`, Go 1.26 + Alpine 3.23, Spring Boot 4.0.9 y `gosu` recompilado con Go 1.26 en la imagen de `db`. En el pipeline #17376 **las siete pasan el control de CRITICAL** |
| **Despliegue automatizado** | `desplegar-ec2` reemplaza a correr `deploy.py` a mano: mismos pasos, pero disparado por el pipeline y con las imágenes que ese pipeline validó |
| **Pruebas de integración** contra el stack real (parcial, ver 4.2) | El deploy verifica por HTTPS `/` y los cinco endpoints contra la EC2 real, y falla si alguno no responde 200. `api-facturas` ejecuta en el build una prueba HTTP de alta, consulta, modificación y baja (`mvn verify`) |
| **Secretos fuera de archivos copiados a mano** (parcial, ver 4.2) | Los `.env` ya no salen de la PC de nadie: viven como variables *File* protegidas de GitLab, se envían por SSH y quedan con permisos `600` |
| **Multistage en `api-clientes` y `api-pagos`**, observación de la cátedra sobre la Parte 1 | Las dos APIs que tenían una sola etapa ahora separan la instalación de dependencias de la ejecución ([§8.1](#81-multistage-en-las-siete-imágenes)). Con eso, **las siete imágenes son multistage** |
| **`env.example` en la raíz** (SEGURIDAD §7.7) | Resuelto al cierre de la Parte 1: [`env.example`](env.example) documenta las variables de interpolación del compose |

### 4.2. Pendientes

| Mejora | Estado |
| --- | --- |
| **Una sola cuenta u organización en Docker Hub** | Pendiente. Siguen las dos cuentas personales; el pipeline elige la cuenta por servicio |
| **Healthchecks en las cinco APIs** (y `HEALTHCHECK` en los Dockerfile, SEGURIDAD §7.2) | Pendiente. Solo `db` tiene healthcheck; `compose up --wait` espera a `db` *healthy* y al resto *running* |
| **Timeouts explícitos en NGINX** | Pendiente. Siguen los 60 s por defecto |
| **Nombre estable para la instancia** (Elastic IP o DNS) y **certificado real** | Pendiente. La IP cambia en cada sesión del sandbox; por eso `EC2_HOST` y `SSH_KNOWN_HOSTS` se reconfiguran cada vez |
| **Clave privada TLS embebida en la imagen y certificado sin SAN** (SEGURIDAD §7.3 y §7.4) | Pendiente. El despliegue verifica HTTPS sin validar identidad, igual que `curl -k` |
| **Secrets Manager / SSM Parameter Store** | Parcial: los secretos ya no circulan entre integrantes, pero se siguen materializando como `.env` en el disco de la instancia |
| **Pruebas funcionales completas en CI** | Parcial: el deploy prueba disponibilidad, no el CRUD ni la persistencia de las cinco APIs; eso se verificó a mano en la instancia |
| **Validar el acoplamiento `nginx.conf` ↔ `container_name`** (SEGURIDAD §7.5) | Pendiente. Ningún control del pipeline lo comprueba |
| **Higiene del repositorio** (SEGURIDAD §7.8) | Pendiente. Siguen versionados `api-facturas/target/`, `api-tarjetas/obj/` y `dockerfiles-tp1.tar.gz` |
| **Rollback y despliegue sin corte** | Pendiente. Un deploy fallido deja el job rojo, pero no vuelve solo a la versión anterior |
| **Hallazgos no bloqueantes** | Pendiente de revisión: alertas `WARNING` de Semgrep, dos `DL3018` de Hadolint (paquetes `apk` sin versión fija) y el aviso de MySqlConnector 2.3.7 en el build de `api-tarjetas` |
| **Despliegue desde `main`** | El contenido ya está integrado en `main`, pero el despliegue verificado corrió desde `feat/tomi`. En la próxima sesión del sandbox hay que apuntar `DEPLOY_BRANCH` a `main` |

---

## 5. Evidencias: pipeline y aplicación en AWS en una misma sesión

Todas las capturas se tomaron el **19 de noviembre de 2026**, dentro de la misma sesión del
Learner Lab. Lo que las une:

| Dato | Dónde se ve |
| --- | --- |
| Instancia `i-0eea02e0997a84170` (`tp1-g14-918e4385`), lanzada a las 00:54 | Capturas 3, 4 y 5 |
| IP pública `13.218.238.98` | Capturas 3, 4 y 6 |
| Pipeline #17376, commit `bc5637c`, `desplegar-ec2` en verde, terminado ~01:58 | Capturas 1 y 2 |
| Aplicación respondiendo en `https://13.218.238.98/`, ~02:01 | Captura 6 |

### 5.1. Ejecución exitosa del pipeline

**1. Pipeline #17376 agrupado por stage** — 13 jobs en verde: `validar-compose`, los tres
controles, la matriz de imágenes y `desplegar-ec2`. `diagnostico-red-runner` aparece sin ejecutar
porque es manual.

![Pipeline #17376 en estado Passed con los cuatro stages: validacion, controles, imagenes y despliegue](docs/e2-evidencias/01-pipeline-17376-stages.jpeg)

**2. Matriz de imágenes desplegada** — los siete jobs paralelos de `construir-escanear-publicar`,
uno por servicio, todos aprobados (es decir: construidos, sin CRITICAL en Trivy y publicados).

![Detalle del job construir-escanear-publicar con sus siete jobs: api-clientes, api-facturas, api-pagos, api-tarjetas, api-transacciones, db y web](docs/e2-evidencias/02-pipeline-17376-matriz-imagenes.jpeg)

### 5.2. Infraestructura en AWS

**3. Instancias EC2 de la sesión** — la nuestra es `tp1-g14-918e4385`, `t3.medium` en
`us-east-1a`, con 3/3 comprobaciones. `Bastion Host` y `Lab Instance` son propias del Learner Lab.

![Listado de instancias EC2 con tp1-g14-918e4385 en ejecución e IP 13.218.238.98](docs/e2-evidencias/03-ec2-instancias.jpeg)

**4. Detalle de la instancia** — IP pública `13.218.238.98`, privada `10.0.1.11`, tipo `t3.medium`.

![Resumen de la instancia i-0eea02e0997a84170 con su IP pública, IP privada y VPC](docs/e2-evidencias/04-ec2-detalle-instancia.jpeg)

**5. Reglas de entrada del Security Group** — exactamente tres: 443 desde `0.0.0.0/0` y 22
desde dos IP `/32` (runner y administración). No hay regla para el 80 ni para ningún puerto de las
APIs o de la base.

![Reglas de entrada del Security Group tp1-g14-918e4385: dos reglas SSH /32 y HTTPS 443 abierto](docs/e2-evidencias/05-security-group-entrada.jpeg)

### 5.3. Aplicación funcionando

**6. Frontend por HTTPS en el puerto 443**, con los cuatro integrantes en la portada y la pestaña
Clientes cargando datos desde la base. El aviso "No es seguro" es el esperado: el certificado es
autofirmado.

![Panel de FinTech Nova en https://13.218.238.98 con la lista de clientes cargada](docs/e2-evidencias/06-aplicacion-https.jpeg)

El detalle de esta sesión (instancia, red, cada regla del Security Group, conexión SSH del runner
y pasos del despliegue) está en [`AWS_EC2.md`](AWS_EC2.md). Ese archivo también conserva las
capturas de la Parte 1 que no se repitieron: AMI, subred, tablas de rutas y reglas de salida.

---

## 6. Registry de imágenes

Seguimos en **Docker Hub**, con las mismas cuentas y repositorios de la Parte 1 (Docker Hub está
permitido para el despliegue en AWS; el razonamiento está en [`docs/PARTE_2.md`](docs/PARTE_2.md)).
Los siete repositorios son públicos. Cada pipeline exitoso desde una rama protegida publica el tag
`<SHA completo del commit>`; el desplegado en la sección 5 es
`bc5637c35acab637fcac6091b427be7bb48faaae`.

| Servicio | Repositorio | Tags |
| --- | --- | --- |
| `db` | [joaquinacosta/db-fintech-g14](https://hub.docker.com/r/joaquinacosta/db-fintech-g14) | [tags](https://hub.docker.com/r/joaquinacosta/db-fintech-g14/tags) |
| `web` | [joaquinacosta/web-fintech-g14](https://hub.docker.com/r/joaquinacosta/web-fintech-g14) | [tags](https://hub.docker.com/r/joaquinacosta/web-fintech-g14/tags) |
| `api-facturas` | [joaquinacosta/api-facturas-g14](https://hub.docker.com/r/joaquinacosta/api-facturas-g14) | [tags](https://hub.docker.com/r/joaquinacosta/api-facturas-g14/tags) |
| `api-transacciones` | [joaquinacosta/api-transacciones-g14](https://hub.docker.com/r/joaquinacosta/api-transacciones-g14) | [tags](https://hub.docker.com/r/joaquinacosta/api-transacciones-g14/tags) |
| `api-clientes` | [tminad/api-clientes-g14](https://hub.docker.com/r/tminad/api-clientes-g14) | [tags](https://hub.docker.com/r/tminad/api-clientes-g14/tags) |
| `api-pagos` | [tminad/api-pagos-g14](https://hub.docker.com/r/tminad/api-pagos-g14) | [tags](https://hub.docker.com/r/tminad/api-pagos-g14/tags) |
| `api-tarjetas` | [tminad/api-tarjetas-g14](https://hub.docker.com/r/tminad/api-tarjetas-g14) | [tags](https://hub.docker.com/r/tminad/api-tarjetas-g14/tags) |

La trazabilidad de cada publicación queda en los artifacts del job de imagen
(`reports/<servicio>/published-image.txt` y `published-digests.json`) y la del despliegue en
`reports/deploy/deployment.json`, con commit, host y digest de cada imagen.

---

## 7. Documentación del grupo

| Documento | Contenido |
| --- | --- |
| [`docs/PARTE_2.md`](docs/PARTE_2.md) | Decisiones de la Parte 2: registry, runners, pipeline, variables de Docker Hub y cómo probar cada control |
| [`docs/DESPLIEGUE_CI.md`](docs/DESPLIEGUE_CI.md) | El job `desplegar-ec2`: variables de GitLab, acceso SSH del runner, comprobaciones y límites |
| [`SEGURIDAD.md`](SEGURIDAD.md) | Política de los controles del pipeline, hallazgos de Trivy en CI y su corrección, gestión de secretos, certificado TLS, exposición, usuarios no-root, resultados de la Parte 1 |
| [`ERRORES.md`](ERRORES.md) | Errores conceptuales de las Partes 1 y 2 y cómo los resolvimos, con apéndice de falsas alarmas |
| [`AWS_EC2.md`](AWS_EC2.md) | Instancia, red, Security Group y despliegue de la última sesión (pipeline #17376, 19/11/2026), más la sesión de la Parte 1 con sus capturas de AMI, subred y rutas |
| [`DEPLOY_PY.md`](DEPLOY_PY.md) | Uso de `create_ec2.py` y del despliegue manual con `deploy.py` |
| [`docs/presentacion/`](docs/presentacion) | Sprint Demo: presentación, PDF de respaldo y guion |
| [`docs/e2-evidencias/`](docs/e2-evidencias) | Capturas de esta entrega |
| [`resultados-seguridad/`](resultados-seguridad) | Salida cruda de Trivy y Checkov de la Parte 1 |
| [Pipelines en GitLab](https://labsys.frc.utn.edu.ar/gitlab/desarrollo-y-operaciones-devops/tps-2026/grupo-14/tp-1-devops/-/pipelines) | Historial de ejecuciones y artifacts con los reportes de cada control |

---

## 8. Decisiones de diseño vigentes

Estas decisiones vienen de la Parte 1 y siguen en pie; donde la Parte 2 cambió algo, se aclara.

### 8.1. Multistage en las siete imágenes

En la Parte 1 lo aplicamos solo donde había un artefacto compilado (`.jar`, binario, ensamblados,
`dist/`). En la Parte 2 lo extendimos a las dos APIs interpretadas: en Python y Node no hay
compilación, pero sí hay una **instalación de dependencias** que deja en la imagen herramientas y
cachés que no se usan en runtime.

| Servicio | Etapas | Por qué |
| --- | --- | --- |
| `api-facturas` | `maven:3.9.9-eclipse-temurin-21` → `eclipse-temurin:21-jre-jammy` | El `.jar` es autocontenido. Desde la Parte 2 el build corre `mvn verify` con pruebas antes de empaquetar |
| `api-transacciones` | `golang:1.26-alpine3.23` → `alpine:3.23` | Binario estático (`CGO_ENABLED=0`). Se actualizó el compilador porque la vulnerabilidad estaba en la biblioteca estándar de Go embebida en el binario |
| `api-tarjetas` | `sdk:8.0-noble` → `aspnet:8.0-noble` | `dotnet publish` produce los ensamblados; el SDK es solo de build |
| `web` | `node:20-alpine` → `nginx:alpine` | Vite genera `dist/` estático; Node no se usa para servirlo |
| `db` | `golang:1.26-alpine3.23` → `mariadb:11.8.9-ubi9` | **Nuevo en la Parte 2:** la primera etapa recompila `gosu` 1.19 con Go actualizado; la imagen final no lleva el compilador |
| `api-clientes` | `python:3.12-slim` → `python:3.12-slim` | **Nuevo en la Parte 2.** La primera etapa instala `requirements.txt` en un venv (`/opt/venv`) creado sin pip; la final recibe ese venv y solo los tres módulos de la API (`app.py`, `db_config.py`, `main.py`) |
| `api-pagos` | `node:24-trixie-slim` → `node:24-trixie-slim` | **Nuevo en la Parte 2.** La primera etapa corre `npm ci --omit=dev`; la final recibe `node_modules`, `package.json` y `src/`, sin la caché de npm ni archivos sueltos del contexto |

En estas dos APIs la ganancia de tamaño es chica, porque las dependencias se necesitan igual en
runtime. Lo que sí cambia es **qué hay** en la imagen: ni pip en la de clientes, ni caché de npm,
ni `README.md`, `env.example` o `Dockerfile` copiados por un `COPY . .`.

| API | Una etapa | Multistage | Reducción | Medición |
| --- | ---: | ---: | ---: | --- |
| `api-clientes` | 48.450.961 B | 45.072.131 B | 3,38 MB (6,97 %) | Dockerfiles actuales, `linux/amd64`, campo `.Size` de `docker image inspect` (19/11/2026) |
| `api-pagos` | 85.279.738 B | 82.779.301 B | 2,50 MB (2,93 %) | Mismo método, medido en `feature/tp2` con la base anterior `node:24-bookworm-slim` (17/11/2026) |

La primera versión multistage se desarrolló en la rama `feature/tp2`. Al integrarla se conservaron
las correcciones posteriores de `main`: la base `trixie` de pagos (Trivy había bloqueado `bookworm`
por CVE-2023-45853) y las instrucciones `RUN` en formato exec de clientes (Semgrep no podía
analizar la forma shell con `&&`).

### 8.2. Usuarios no-root en los siete contenedores

Ninguno corre como `root`, y la forma de conseguirlo depende de la imagen base
([`ERRORES.md`](ERRORES.md) §7 documenta lo que nos costó):

- **Debian/Ubuntu** (`api-clientes`, `api-facturas`): `groupadd` + `useradd`, uid/gid 10001.
- **Alpine/BusyBox** (`api-transacciones`): `addgroup -S` + `adduser -S`.
- **Usuario provisto por la base** (`api-pagos` → `node`, `api-tarjetas` → `app`): alcanza con `USER`.
- **`db`**: la imagen UBI de MariaDB ya declara `USER mysql`. Para instalar y probar el `gosu`
  recompilado, el Dockerfile pasa a `root` y al final **restaura `USER mysql`**, comprobando el UID.
- **`web`**: `USER nginx`, con propiedad de los certificados y de `/var/cache/nginx`, y el PID en
  `/tmp` ([`SEGURIDAD.md`](SEGURIDAD.md) §4.2).

Un no-root puede escuchar en el 443 porque dentro de un contenedor
`net.ipv4.ip_unprivileged_port_start` vale 0.

### 8.3. Puerto 443 y certificado autofirmado en build-time

Entramos como `https://<ip>/`, sin puerto en la URL. El certificado lo genera `openssl` dentro del
`Dockerfile` de `web` (`CN=fintech-nova-g14`, 365 días); la contrapartida —la clave privada queda
en una imagen pública— es una decisión consciente, analizada en [`SEGURIDAD.md`](SEGURIDAD.md) §2,
y sigue pendiente ([§4.2](#42-pendientes)).

### 8.4. Resolución DNS por request en NGINX

`resolver 127.0.0.11` + `set $upstream ...` hace que NGINX resuelva cada request contra el DNS de
Docker en vez de hacerlo al arrancar. Así `web` levanta aunque las APIs todavía estén iniciando.

### 8.5. `container_name` fijo y su costo

Los upstreams de `nginx.conf` tienen que coincidir con los `container_name` del compose. Ese
acoplamiento ya nos costó un 502 en los cinco endpoints ([`ERRORES.md`](ERRORES.md) §6), y al
fijar el nombre Compose pierde su prefijado automático.

### 8.6. Orden de arranque real

`db` tiene `healthcheck` con `healthcheck.sh --connect --innodb_initialized` y las APIs dependen
de ella con `condition: service_healthy` y `start_period: 60s`. En la Parte 2, `compose up --wait`
hace que el job de despliegue también espere ese estado antes de verificar por HTTPS.

### 8.7. Límites de recursos para una `t3.medium`

Los siete servicios tienen `deploy.resources.limits` repartidos sobre 2 vCPU / 4 GB.
`api-facturas` lleva además `JAVA_TOOL_OPTIONS` con `-Xmx256m`, metaspace acotado y
`UseSerialGC`, porque la JVM no ajusta su heap sola al límite del contenedor.

### 8.8. Automatización en Python

[`deploy.py`](deploy.py) y [`create_ec2.py`](create_ec2.py) usan solo biblioteca estándar y corren
igual en Windows, Linux y macOS. En la Parte 2, `ci/deploy_ec2.py` **reutiliza** la instalación de
Docker y la verificación HTTPS de `deploy.py`, en lugar de duplicarlas.

---

## 9. Las dos clases de variables de entorno

- **Interpolación** — el `.env` de la raíz resuelve las `${...}` del compose (`DOCKERHUB_USER_1`,
  `version_db`, …) y **nunca entra a un contenedor**. Documentado en [`env.example`](env.example).
  En CI, `ci/deploy_ec2.py` lo genera con el SHA del commit como versión de las siete imágenes.
- **Inyección** — los `env_file:` de cada servicio van al entorno del proceso (`DB_HOST`,
  `DB_USER`, …). Cada servicio tiene su `env.example`; en CI llegan desde variables *File* de
  GitLab (`DB_ENV`, `API_CLIENTES_ENV`, …).

Ningún `.env` real está en el repositorio: los cubre `**/.env` en el [`.gitignore`](.gitignore).

---

## 10. Cómo levantarlo

### Desde GitLab (camino de la Parte 2)

1. Configurar las variables de Docker Hub de [`docs/PARTE_2.md`](docs/PARTE_2.md) y proteger la
   rama desde la que se va a publicar.
2. Crear la EC2 habilitando SSH para la IP de administración y la del runner (la informa el job
   manual `diagnostico-red-runner`):

   ```bash
   python create_ec2.py --region us-east-1 --subnet-id <subred-publica> \
       --key-name <key-pair> --ssh-cidr <ip-admin>/32 --runner-ssh-cidr <ip-runner>/32
   ```

3. Cargar en GitLab `EC2_HOST`, `SSH_PRIVATE_KEY`, `SSH_KNOWN_HOSTS`, los seis `.env` y el token de
   pull, según [`docs/DESPLIEGUE_CI.md`](docs/DESPLIEGUE_CI.md).
4. Definir `DEPLOY_ENABLED=true` y `DEPLOY_BRANCH`, y lanzar un pipeline **nuevo** (no un *Retry*,
   que ejecutaría la configuración vieja).

### En local

Las siete imágenes se bajan de Docker Hub; no se construye nada.

```bash
cp env.example .env          # completar los dos usuarios y los siete tags
cp db/env.example db/.env
cp api-clientes/env.example api-clientes/.env
# ... idem para pagos, facturas, transacciones y tarjetas

docker compose config        # validar la interpolación sin levantar nada
docker compose pull
docker compose up -d
docker compose ps
```

Las APIs esperan a que `db` esté `healthy`, así que durante el primer minuto figuran en `Created`.

### Probar

```bash
curl -k https://localhost/
curl -k https://localhost/api/clientes
curl -k https://localhost/api/pagos
curl -k https://localhost/api/facturas
curl -k https://localhost/api/transacciones
curl -k https://localhost/api/tarjetas
```

El `-k` es obligatorio por el certificado autofirmado.

### Pruebas de los scripts, sin Docker ni AWS

```bash
python -m unittest discover -s tests
```

### Despliegue manual (camino de la Parte 1)

`python deploy.py <ip-publica> <ruta/clave.pem>` sigue funcionando para desplegar desde una PC;
el paso a paso está en [`DEPLOY_PY.md`](DEPLOY_PY.md).

---

## 11. Estructura del repositorio

```
.
├── .gitlab-ci.yml          Pipeline: validación, controles, imágenes y despliegue
├── ci/
│   ├── image.sh            Build + Trivy + control de CRITICAL + push, por servicio
│   ├── deploy_ec2.py       Despliegue por SSH con imágenes fijadas por digest
│   ├── check_sast.py       Política de bloqueo sobre el reporte de Semgrep
│   ├── runner_ip.py        IP de salida del runner, para el Security Group
│   └── lint-requirements.txt
├── .yamllint.yml, ruff.toml  Reglas del job de lint
├── db/                     MariaDB 11.8.9 + gosu recompilado + init-scripts (5 bases)
├── api-clientes/           Python · Flask
├── api-pagos/              Node · Express      → API externa de tipo de cambio
├── api-facturas/           Java · Spring Boot  (con prueba HTTP en el build)
├── api-transacciones/      Go · net/http       → API externa de geolocalización
├── api-tarjetas/           .NET · Minimal API
├── web/                    Vite + NGINX (termina TLS, proxy a las 5 APIs)
├── docker-compose.yml      Orquestación: 7 servicios, solo pull
├── env.example             Variables de interpolación del compose
├── deploy.py               Despliegue manual de punta a punta (Parte 1)
├── create_ec2.py           Creación de la EC2 y su Security Group
├── tests/                  Pruebas de los scripts y de la política de CI, sin recursos reales
├── docs/
│   ├── PARTE_2.md, DESPLIEGUE_CI.md
│   ├── diagrama-arquitectura.jpeg   Arquitectura de la Parte 1
│   ├── e2-evidencias/      Capturas de esta entrega
│   ├── evidencias/aws/     Capturas de la consola de AWS (Parte 1)
│   └── presentacion/       Sprint Demo
└── resultados-seguridad/   Salida de Trivy y Checkov (Parte 1)
```
