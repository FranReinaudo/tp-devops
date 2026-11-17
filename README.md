# TP 2026 — Parte 1: Dockerización y despliegue en AWS EC2

**Grupo 14** — Desarrollo y Operaciones (DevOps), UTN FRC

| Integrante               | Legajo |
| ------------------------ | ------ |
| Acosta, Joaquín Ezequiel | 86591  |
| Bottero, Constantino     | 400892 |
| Mina, Tomás              | 87680  |
| Reinaudo, Francisco      | 400281 |

Los cuatro apellidos y legajos están en la portada del frontend desplegado
([`web/index.html`](web/index.html)), visibles al entrar por HTTPS sin necesidad de autenticarse.

---

## 1. Qué resolvimos

Partimos de seis microservicios políglotas que ya funcionaban en local sin Docker. El trabajo fue
dockerizarlos, orquestarlos y desplegarlos en una única instancia EC2, accesible **solo por
HTTPS**, sin tocar la lógica de negocio.

El resultado son **siete imágenes** publicadas en Docker Hub —las seis del enunciado más la de
`db`, que lleva su propio `Dockerfile`— orquestadas con un `docker-compose.yml` que no construye
nada: solo hace `pull`. En la instancia conviven siete contenedores sobre una red bridge
compartida, de los cuales **uno solo publica un puerto al host**.

Último despliegue verificado: **11 de octubre de 2026**, en `https://54.242.64.16/`. Los datos de
esa instancia, su Security Group y las capturas de la consola de AWS están en
[`AWS_EC2.md`](AWS_EC2.md). Como el sandbox del Learner Lab entrega una instancia nueva en cada
sesión, esa IP ya no está viva; la evidencia es la de esa sesión.

---

## 2. Arquitectura desplegada

![Diagrama de la arquitectura desplegada: VPC, subred pública, instancia EC2, la red de Docker con los siete contenedores, el volumen de la base y las dos APIs externas](docs/diagrama-arquitectura.jpeg)

El diagrama se lee de afuera hacia adentro: la nube de AWS, la región `us-east-1`, la VPC
`10.0.0.0/16`, la subred pública `10.0.1.0/24` en `us-east-1a`, la instancia EC2 y, dentro de
ella, la red de Docker donde viven los siete contenedores.

### 2.1. Dos caminos de entrada, con propósitos distintos

Se ven dos flechas llegando a la instancia, y conviene no confundirlas:

- **El tráfico de la aplicación** entra por el Internet Gateway y llega al puerto **443**, abierto
  a `0.0.0.0/0` porque cualquiera tiene que poder ver el TP. Termina en `web-fintech-g14`.
- **La administración** entra por **SSH al 22**, restringido en el Security Group a la IP pública
  desde la que trabajamos. Es el canal que usa [`deploy.py`](deploy.py) para instalar Docker,
  copiar los archivos y ejecutar el `up`.

La distinción importa: el 22 es un puerto del **host**, atendido por el `sshd` de Ubuntu, y no
tiene nada que ver con Docker. Del lado de los contenedores, `web` sigue siendo el único con
`ports:` en el compose, y publica únicamente `443:443`. Las cinco APIs y la base **no publican
ningún puerto**: solo se alcanzan desde dentro de `network-fintech-g14`, por el DNS interno de
Docker.

El Security Group, dibujado arriba a la derecha, es lo que hace cumplir todo esto: entrada
únicamente por 443 y 22, salida libre. **El puerto 80 no aparece en ninguna parte** — ni en el
`Dockerfile` de `web`, ni en el compose, ni en las reglas de entrada. No hay redirección
HTTP→HTTPS porque no hay HTTP que redirigir.

### 2.2. Qué pasa adentro de la red de Docker

- **El TLS se termina en el borde.** NGINX desencripta en `web` y reenvía a las APIs por HTTP
  plano —de ahí el `HTTP :8080` en las cinco cajas— dentro de la red bridge. Ninguna API tiene
  certificado propio ni lo necesita: ese tráfico nunca sale de la instancia.
- **Una sola instancia de MariaDB con cinco esquemas.** Cada API aparece con su base al pie
  (`db_clientes`, `db_pagos`, …) pero todas las flechas convergen en el mismo contenedor,
  `db-fintech-g14`, por el puerto 3306. No son cinco bases de datos: es una con cinco esquemas, y
  un usuario de aplicación compartido al que `db/init-scripts/00-databases.sh` le da permiso solo
  sobre la que le toca a cada servicio.
- **La persistencia es explícita.** El volumen `db-fintech-g14-data` montado en `/var/lib/mysql`
  es lo que hace que los datos sobrevivan a un `docker compose down`. También es la razón por la
  que los `init-scripts` corren una sola vez: MariaDB solo los ejecuta si encuentra el directorio
  vacío.

### 2.3. Las dos salidas a Internet

`api-pagos` consulta el tipo de cambio ARS→USD en `open.er-api.com` y `api-transacciones`
geolocaliza la IP de origen contra `ipapi.co`. Son las dos cajas de la derecha, fuera de la nube
de AWS: salen de la instancia por HTTPS, habilitadas por la regla de salida abierta del Security
Group.

Las dos **degradan sin romper**. Si la API externa está caída, tiene rate-limit o no hay salida a
Internet, el alta se guarda igual sin el campo enriquecido: `api-pagos` deja `monto_usd` en
`null` y `api-transacciones` guarda la transacción sin país. Ambas cortan a los 5 segundos. Es
una decisión de diseño del código que recibimos, y explica por qué el ABM sigue funcionando
aunque esas cajas no respondan.

---

## 3. Decisiones de diseño

### 3.1. Multistage sí, pero no en los seis

El multistage no es un fin en sí mismo: sirve cuando hay un **artefacto compilado separable** del
toolchain que lo produjo. Lo aplicamos en cuatro servicios y lo descartamos en dos, a conciencia:

### 3.1.1 Construcción multietapa de las cinco APIs y la web (Actualizacion segun correcciones)

En el TP1 cuatro servicios usaban builds multietapa. En la Parte 2 extendimos el diseño a clientes y pagos para separar la instalación de dependencias de la ejecución. MariaDB conserva el Dockerfile de la cátedra.

| Servicio            | Etapas                                                            | Por qué                                                                                                                                                    |
| ------------------- | ----------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `api-facturas`      | `maven:3.9.9-eclipse-temurin-21` → `eclipse-temurin:21-jre-jammy` | El `.jar` es autocontenido; Maven y el JDK no hacen falta en runtime                                                                                       |
| `api-transacciones` | `golang:1.22-alpine` → `alpine:3.20`                              | Binario estático (`CGO_ENABLED=0`): la imagen final solo necesita `ca-certificates`                                                                        |
| `api-tarjetas`      | `sdk:8.0` → `aspnet:8.0`                                          | `dotnet publish` produce los ensamblados; el SDK es solo de build                                                                                          |
| `web`               | `node:20-alpine` → `nginx:alpine`                                 | Vite genera `dist/` estático; Node no se usa para servirlo                                                                                                 |
| `api-clientes`      | Python 3.12 slim → Python 3.12 slim                               | Se instala en `/opt/venv` con el pip de la primera etapa. La segunda recibe ese entorno sin una copia adicional de pip y los tres módulos de la API.       |
| `api-pagos`         | Node 24 Bookworm slim → misma base                                | La primera etapa ejecuta `npm ci --omit=dev`. La segunda recibe `node_modules`, `package.json` y `src/`. La caché de npm queda en la etapa de instalación. |

**Medición de la Parte 2 (17 de noviembre de 2026).** Reconstruimos los Dockerfiles de una etapa del commit `5d39bea` y los multietapa con el mismo contexto de cada API, base y plataforma `linux/amd64`. Tomamos el campo `.Size` de `docker image inspect` en el mismo motor local; la diferencia en MB usa 1 MB = 1.000.000 de bytes.

| API      | Una etapa (bytes) | Multietapa (bytes) | Reducción (MB) | Reducción (%) |
| -------- | ----------------: | -----------------: | -------------: | ------------: |
| Pagos    |        85.279.738 |         82.779.301 |           2,50 |        2,93 % |
| Clientes |        48.449.674 |         45.071.319 |           3,38 |        6,97 % |

**Prueba funcional.** En una red temporal de Docker, las imágenes finales consultaron una MariaDB inicializada con los datos del TP1. `GET /clientes` devolvió HTTP 200 y tres clientes. `GET /pagos` devolvió HTTP 200 y dos pagos. La prueba comprobó el contenido JSON de ambas respuestas. El job `validar_multietapa` de GitLab comprueba que la etapa final de cada Dockerfile de aplicación copie un artefacto de una etapa anterior.

**Referencia histórica del TP1.** La comparación anterior usa reconstrucciones emparejadas. Los siguientes valores pertenecen al registro original de las siete imágenes.

| Imagen                  | Tamaño    |
| ----------------------- | --------- |
| `api-transacciones-g14` | **29 MB** |
| `web-fintech-g14`       | 105 MB    |
| `api-clientes-g14`      | 197 MB    |
| `api-tarjetas-g14`      | 323 MB    |
| `api-pagos-g14`         | 346 MB    |
| `api-facturas-g14`      | 497 MB    |
| `db-fintech-g14`        | 702 MB    |

Go sobre Alpine da 29 MB; la imagen de la JVM, 497 MB, y eso **ya es con multistage** — sin él
cargaría además Maven y el JDK completo. `db` es la más grande y no hay nada que recortar: es
`mariadb:11.8.9-ubi9` oficial, fijada por el enunciado, más los `init-scripts`.

### 3.2. Usuarios no-root en los siete contenedores

Ninguno corre como `root`. La forma de conseguirlo cambió según la imagen base, y esa diferencia
fue fuente de un error que documentamos en [`ERRORES.md`](ERRORES.md):

- **Debian/Ubuntu** (`api-clientes`, `api-facturas`): `groupadd` + `useradd`, uid/gid 10001.
- **Alpine/BusyBox** (`api-transacciones`): `addgroup -S` + `adduser -S`. BusyBox no trae
  `useradd`, así que los comandos de Debian fallan.
- **Usuario ya provisto por la base** (`api-pagos` → `node`, `api-tarjetas` → `app`): alcanza con
  `USER`. Asumir esto cuando la base _no_ lo trae es exactamente lo que nos rompió
  `api-transacciones`.
- **`db`**: la imagen oficial de MariaDB arranca como `root` y su propio entrypoint baja a
  `mysql` antes de ejecutar el servidor. Un `USER` nuestro rompería la inicialización.
- **`web`**: el más trabajoso. Además de `USER nginx` hubo que darle al usuario la propiedad de
  los certificados y de `/var/cache/nginx`, y mover el PID a `/tmp`, porque `/var/run` no es
  escribible para un no-root. Está detallado en [`SEGURIDAD.md`](SEGURIDAD.md) §4.2.

Un no-root puede escuchar en el 443 porque dentro de un contenedor
`net.ipv4.ip_unprivileged_port_start` vale 0, no 1024 como en el host.

### 3.3. Puerto 443, no 8443

El enunciado permitía cualquiera de los dos. Arrancamos con 8443 y migramos a 443 para entrar
como `https://<ip>/` sin escribir el puerto en la URL. El cambio se propagó al Security Group, al
`docker-compose.yml` y a la documentación de forma consistente.

### 3.4. Certificado autofirmado generado en build-time

Lo genera `openssl` dentro del `Dockerfile` de `web`, con `CN=fintech-nova-g14` y 365 días. La
contrapartida —la clave privada queda embebida en una imagen pública de Docker Hub— es **una
decisión consciente, no un descuido**: está analizada, con la clave extraída de la imagen como
demostración, en [`SEGURIDAD.md`](SEGURIDAD.md) §2.

### 3.5. Resolución DNS por request en NGINX

`web/nginx/nginx.conf` usa `resolver 127.0.0.11` junto con `set $upstream ...` en lugar de poner
el nombre directamente en `proxy_pass`. La diferencia es de arranque: con el nombre literal, NGINX
resuelve al cargar la configuración y **no levanta** si alguna API todavía no existe. Con la
variable, resuelve en cada request contra el DNS interno de Docker. Así `web` arranca aunque las
APIs estén iniciando, y se recupera solo cuando aparecen.

### 3.6. `container_name` fijo y su costo

Los nombres de los upstreams en `nginx.conf` (`api-clientes-g14:8080`, etc.) tienen que coincidir
exactamente con los `container_name` del compose. Ese acoplamiento ya nos costó un 502 en los
cinco endpoints a la vez ([`ERRORES.md`](ERRORES.md) §6) y tiene un segundo efecto: al fijar el
nombre, Compose pierde su prefijado automático (`tp1-devops-db-fintech-g14-1`), de modo que
cualquier contenedor suelto con ese nombre bloquea el `up`.

### 3.7. Orden de arranque real, no esperanzado

`db` declara un `healthcheck` con `healthcheck.sh --connect --innodb_initialized` y las cinco APIs
dependen de él con `condition: service_healthy`. `depends_on` a secas solo espera que el
contenedor **exista**, no que MariaDB acepte conexiones — y la primera vez tarda, porque corre los
cinco scripts de inicialización. De ahí el `start_period: 60s`.

### 3.8. Límites de recursos pensados para una `t3.medium`

Los siete servicios tienen `deploy.resources.limits` de CPU y memoria, repartidos sobre los 2
vCPU / 4 GB de la instancia. El caso especial es `api-facturas`: a la JVM hay que decirle
explícitamente que se contenga, porque el límite del contenedor no la hace ajustar su heap sola.
Por eso lleva `JAVA_TOOL_OPTIONS` con `-Xmx256m`, metaspace acotado y `UseSerialGC` dentro de un
límite de 512 MB.

### 3.9. Dos cuentas de Docker Hub

Las imágenes están repartidas entre dos cuentas personales del grupo, parametrizadas como
`DOCKERHUB_USER_1` y `DOCKERHUB_USER_2`. No es lo ideal (ver §6) pero evitó compartir credenciales
de una cuenta única. Las siete son **públicas**, así que la EC2 no necesita `docker login`.

### 3.10. Automatización del despliegue en Python

El enunciado admite resolverlo con un script de Bash o de Python, y elegimos Python.
[`deploy.py`](deploy.py) está escrito **solo con biblioteca estándar** —no hace falta ningún
`pip install` previo— y corre igual en Windows, Linux y macOS. El camino de Bash habría obligado a
la mayoría del equipo, que trabaja en Windows, a pasar por WSL en cada despliegue.

Lo acompaña [`create_ec2.py`](create_ec2.py), que crea la instancia y su Security Group con AWS CLI
y guarda estado local para reanudar sin duplicar recursos cuando el sandbox corta la sesión a las
2 horas.

---

### 3.11. Runner de GitLab para la Parte 2

Elegimos el runner de grupo **#12**, con la etiqueta `devops-runner`, porque ya ejecutó correctamente el job de prueba del proyecto en `main` (commit `c5504926`). Su log identifica GitLab Runner 18.4.0, executor Docker e imagen predeterminada `docker:latest`. El job ejecutó `echo "Hola"` y terminó con `Job succeeded`. El grupo también dispone del runner **#22**, etiquetado `runner-without-dind`.

Las fichas del #12 y del #22 muestran que ambos están en línea y aceptan jobs sin etiqueta. El log del job de prueba identifica el slot `concurrent-0`. El máximo de jobs simultáneos y el método habilitado para construir imágenes en el #12 siguen pendientes de confirmación.

**Container Registry.** En `feature/tp2` (commit `c13d0e01`), el job `consultar_registry` del runner #12 mostró `CI_REGISTRY=registry-alumnos.labsis.frc.utn.edu.ar:8443`. Para `CI_REGISTRY_IMAGE` imprimió `NO DEFINIDA`, el valor alternativo del script cuando la variable está vacía o ausente. El grupo obtuvo HTTP 404 al abrir el enlace directo y la opción Container Registry no figuraba en la configuración del proyecto. Quedan por confirmar la habilitación para el grupo y la ruta autorizada para publicar sus imágenes.

[Jobs del grupo](https://labsys.frc.utn.edu.ar/gitlab/desarrollo-y-operaciones-devops/tps-2026/grupo-14/tp-1-devops/-/jobs)

## 4. Las dos clases de variables de entorno

Esto confunde y el compose usa las dos a la vez:

- **Interpolación** — el `.env` de la raíz. Resuelve las `${...}` del propio YAML
  (`DOCKERHUB_USER_1`, `version_db`, …). Compose lo lee automáticamente por tener ese nombre
  exacto, y **esas variables nunca entran a un contenedor**: solo deciden qué imagen bajar.
  Documentado en [`env.example`](env.example).
- **Inyección** — los `env_file:` de cada servicio. Van al entorno del proceso de adentro
  (`DB_HOST`, `DB_USER`, …) y Compose no las interpreta, solo las transporta. Cada servicio tiene
  su propio `env.example` como plantilla.

Ninguno de los `.env` reales está en el repositorio: los cubre `**/.env` en el
[`.gitignore`](.gitignore). Cómo llegan a la EC2 está en [`SEGURIDAD.md`](SEGURIDAD.md) §1.4.

---

## 5. Capturas de pantalla

**Aplicación desplegada en AWS, por HTTPS en el puerto 443:**

![Panel de FinTech Nova accesible en https://54.242.64.16/ con la portada del grupo](docs/evidencias/aws/05-aplicacion-https.png)

El aviso de certificado no confiable del navegador es el esperado: el certificado es autofirmado.

Las capturas de la consola de AWS —detalle de la instancia, AMI, VPC y subred, y el Security Group
con sus reglas de entrada y salida— están en [`AWS_EC2.md`](AWS_EC2.md), que las comenta una por
una.

> **Pendiente:** faltan las capturas de los `curl` contra los cinco endpoints a través de la web
> pública, tomadas dentro de una misma sesión del sandbox. El enunciado las pide explícitamente y
> son la evidencia que se muestra en la presentación. Cuando se tomen, van en
> `docs/evidencias/curl/` y se enlazan desde esta sección.

---

## 6. Posibles mejoras

Estas son mejoras de arquitectura y de proceso. Las de seguridad —vulnerabilidades heredadas de
las imágenes base, `HEALTHCHECK` ausente en los `Dockerfile`, la clave privada embebida, el
certificado sin SAN— están en [`SEGURIDAD.md`](SEGURIDAD.md) §7, con su análisis.

1. **Integración continua.** Hoy el build y el push de las siete imágenes salen de la máquina de
   un integrante. Un pipeline de GitLab CI que construya, escanee con Trivy y publique en cada
   merge a `main` eliminaría el "a mí me funciona" y dejaría el escaneo de seguridad como barrera
   automática en vez de una corrida manual.
2. **Versionado real de las imágenes.** Todas están en `1.0.0` o `1.0.1`, y al corregir un
   `Dockerfile` se re-publica el mismo tag. Eso rompe la trazabilidad: el `1.0.0` de ayer no es el
   de hoy. Taggear con el SHA del commit, y reservar las versiones semánticas para releases,
   haría cada despliegue reproducible.
3. **Una sola cuenta u organización en Docker Hub.** Dos cuentas personales obligan a dos
   variables de interpolación y reparten la responsabilidad de publicar. Una organización con los
   cuatro como miembros centralizaría permisos y tokens.
4. **Healthchecks en las cinco APIs.** Solo `db` tiene uno. Sin healthcheck propio, una API que
   responde el TCP pero no puede hablar con la base figura como `Up` igual, y `restart: always` no
   la reinicia porque el proceso no murió.
5. **Timeouts y reintentos explícitos en NGINX.** Los `proxy_connect_timeout` /
   `proxy_read_timeout` están en sus valores por defecto (60 s), que para una API caída es mucho:
   el navegador se queda esperando en vez de fallar rápido.
6. **Un nombre estable para la instancia.** Con Elastic IP o un DNS propio, la IP dejaría de
   cambiar en cada sesión del sandbox y habilitaría un certificado real de Let's Encrypt en lugar
   del autofirmado, cerrando además la deuda del build-time.
7. **Secretos fuera de los `.env` copiados por SSH.** AWS Secrets Manager o SSM Parameter Store
   evitarían que las credenciales viajen como archivos y se materialicen en disco en la instancia.
8. **Pruebas de integración de verdad.** [`tests/test_deployment.py`](tests/test_deployment.py)
   cubre la lógica de los scripts con todo mockeado —sin Docker, SSH ni AWS—, que es lo correcto
   para tests unitarios rápidos. Falta el complemento: levantar el stack con Compose en CI y
   pegarle a los cinco endpoints de verdad.
9. **Higiene del repositorio.** Quedan `api-facturas/target/` y `api-tarjetas/obj/` versionados
   por error, el `.gitignore` no cubre `target/`, `obj/`, `bin/` ni `dist/`, y sobran un
   `dockerfiles-tp1.tar.gz` y un `.dockerignore` huérfano en `aplicaciones-contenedores/db/`,
   resto de la estructura de carpetas anterior.

---

## 7. Imágenes en Docker Hub

Las siete son públicas:

| Servicio            | Imagen                                                                                              |
| ------------------- | --------------------------------------------------------------------------------------------------- |
| `db`                | [joaquinacosta/db-fintech-g14](https://hub.docker.com/r/joaquinacosta/db-fintech-g14)               |
| `web`               | [joaquinacosta/web-fintech-g14](https://hub.docker.com/r/joaquinacosta/web-fintech-g14)             |
| `api-facturas`      | [joaquinacosta/api-facturas-g14](https://hub.docker.com/r/joaquinacosta/api-facturas-g14)           |
| `api-transacciones` | [joaquinacosta/api-transacciones-g14](https://hub.docker.com/r/joaquinacosta/api-transacciones-g14) |
| `api-clientes`      | [tminad/api-clientes-g14](https://hub.docker.com/r/tminad/api-clientes-g14)                         |
| `api-pagos`         | [tminad/api-pagos-g14](https://hub.docker.com/r/tminad/api-pagos-g14)                               |
| `api-tarjetas`      | [tminad/api-tarjetas-g14](https://hub.docker.com/r/tminad/api-tarjetas-g14)                         |

---

## 8. Documentación del grupo

| Archivo                                         | Contenido                                                                                                                                                              |
| ----------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`SEGURIDAD.md`](SEGURIDAD.md)                  | Gestión de secretos, decisión sobre el certificado TLS, arquitectura de exposición, usuarios no-root, resultados de Trivy y Checkov con las CVE analizadas una por una |
| [`ERRORES.md`](ERRORES.md)                      | Los ocho errores conceptuales que enfrentamos y cómo los resolvimos, más un apéndice de falsas alarmas                                                                 |
| [`AWS_EC2.md`](AWS_EC2.md)                      | Instancia, AMI, VPC, subred, Security Group y preparación de la EC2, con las capturas de la consola                                                                    |
| [`DEPLOY_PY.md`](DEPLOY_PY.md)                  | Uso de `create_ec2.py` y `deploy.py` paso a paso: credenciales del Learner Lab, creación de la instancia y despliegue                                                  |
| [`resultados-seguridad/`](resultados-seguridad) | Salida cruda de Trivy y Checkov, con los digests `sha256` de las imágenes analizadas                                                                                   |

---

## 9. Cómo levantarlo

### En local

Las siete imágenes se bajan de Docker Hub; no se construye nada.

```bash
# 1. Variables de interpolación del compose
cp env.example .env          # completar los dos usuarios y los siete tags

# 2. Un .env por servicio, a partir de su plantilla
cp db/env.example db/.env
cp api-clientes/env.example api-clientes/.env
# ... idem para pagos, facturas, transacciones y tarjetas

# 3. Validar la interpolación sin levantar nada
docker compose config

# 4. Levantar
docker compose pull
docker compose up -d
docker compose ps
```

El `DB_NAME` de cada API es el único valor que cambia entre servicios: `db_clientes`, `db_pagos`,
`db_facturas`, `db_transacciones` y `db_tarjetas`. `DB_USER` y `DB_PASSWORD` son los mismos
`MYSQL_USER` / `MYSQL_PASSWORD` de `db/.env`.

Las APIs esperan a que `db` esté `healthy`, así que durante el primer minuto figuran en `Created`.
Eso es lo esperado, no un cuelgue.

### Probar

```bash
curl -k https://localhost/
curl -k https://localhost/api/clientes
curl -k https://localhost/api/pagos
curl -k https://localhost/api/facturas
curl -k https://localhost/api/transacciones
curl -k https://localhost/api/tarjetas
```

El `-k` es obligatorio: sin él `curl` rechaza el certificado autofirmado y el error de TLS se
confunde con una caída del servicio.

### En AWS

```bash
python create_ec2.py --region us-east-1 --subnet-id <subred-publica> \
    --key-name <key-pair> --ssh-cidr <tu-ip>/32

python deploy.py <ip-publica> <ruta/clave.pem>
```

`deploy.py` instala Docker y el plugin de Compose en la instancia, construye y publica las siete
imágenes, transfiere el compose junto con los `.env` y los `init-scripts`, hace `pull` + `up -d` y
termina verificando por HTTPS la web y los cinco endpoints. Con `--skip-images` omite build, login
y push cuando las imágenes ya están publicadas. El detalle paso a paso está en
[`DEPLOY_PY.md`](DEPLOY_PY.md).

---

## 10. Estructura del repositorio

```
.
├── db/                     MariaDB 11.8.9 + init-scripts (5 bases)
├── api-clientes/           Python · Flask
├── api-pagos/              Node · Express      → API externa de tipo de cambio
├── api-facturas/           Java · Spring Boot
├── api-transacciones/      Go · net/http       → API externa de geolocalización
├── api-tarjetas/           .NET · Minimal API
├── web/                    Vite + NGINX (termina TLS, proxy a las 5 APIs)
├── docker-compose.yml      Orquestación: 7 servicios, solo pull
├── env.example             Variables de interpolación del compose
├── deploy.py               Despliegue de punta a punta (solo biblioteca estándar)
├── create_ec2.py           Creación de la EC2 y su Security Group
├── tests/                  Pruebas de los scripts, sin recursos reales
├── docs/evidencias/        Capturas de la consola de AWS
└── resultados-seguridad/   Salida de Trivy y Checkov
```

Cada servicio lleva su `Dockerfile`, su `.dockerignore` y el `README.md` original del enunciado,
que explica cómo correrlo en local sin Docker. Los seis que reciben credenciales traen además su
`env.example`; `web` no, porque no consume ninguna variable en runtime: su configuración de NGINX
y su certificado quedan horneados en la imagen.
