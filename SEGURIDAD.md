# SEGURIDAD.md

**Trabajo Práctico 2026 — Parte 1: Dockerización y despliegue en AWS EC2 · Parte 2: CI/CD con GitLab**
Grupo 14 — *FinTech Nova*

## Parte 2: seguridad integrada en el pipeline

Desde la Parte 2, los controles de seguridad corren solos en cada ejecución del pipeline de GitLab,
antes de publicar y desplegar. Esta sección responde a lo que pide la Parte 2. Las secciones 1 a 8
documentan la Parte 1 y se conservan como registro; donde algo cambió, lo indicamos ahí.

**Verificado en el pipeline #17376** (commit `bc5637c`, 19/11/2026): aprobaron los tres controles
previos, las siete imágenes pasaron el control de Trivy y se publicaron, y el job `desplegar-ec2`
desplegó esas mismas imágenes en AWS y verificó por HTTPS la web y las cinco APIs.

### P2.1. Herramientas elegidas y por qué

| Categoría | Herramienta | Qué analiza | Por qué esta |
| --- | --- | --- | --- |
| Análisis estático de código (SAST) | **Semgrep** CE, reglas `p/default` | Las cinco APIs, la web, los scripts de despliegue y los de CI | Un solo motor para los cinco lenguajes del proyecto (Python, JavaScript, Java, Go y C#). Corre sin cuenta ni servicio externo y deja reportes en JSON y SARIF. |
| Buenas prácticas en Dockerfiles | **Hadolint** | Los siete `Dockerfile` | Está hecho específicamente para Dockerfiles, es rápido y permite fijar desde qué nivel corta. Reemplaza en el pipeline a Checkov, que usamos a mano en la Parte 1 y abarca muchas tecnologías que acá no necesitamos. |
| Linting | **yamllint**, **Ruff** y `sh -n` | `.gitlab-ci.yml`, `docker-compose.yml`, los scripts de Python y el script de imágenes | El pipeline y el compose son YAML: una clave duplicada o una indentación mal puesta rompe el despliegue sin un error claro. Ruff revisa los scripts de despliegue. El mismo job corre las pruebas de la política de SAST y del despliegue. |
| Vulnerabilidades en imágenes | **Trivy** | Cada imagen, dentro de su propio job, antes de publicarla | Ya lo usábamos en la Parte 1. Cubre los paquetes del sistema y las dependencias de cada lenguaje, y la decisión de publicar se toma sobre el mismo reporte, sin volver a escanear. |

Límites que tenemos presentes: las reglas `p/default` de Semgrep se descargan en cada ejecución y
pueden cambiar aunque el motor esté fijado; la cobertura depende de las reglas que existen para cada
lenguaje; y que un archivo pase el análisis no prueba que no tenga fallas.

### P2.2. Política del pipeline ante vulnerabilidades

**Lo crítico corta siempre, aunque no tenga parche; lo menor se informa.** No hay excepciones
configuradas. Todos los reportes quedan descargables siete días, incluso cuando el control falla.

| Control | Corta el pipeline | Se informa sin cortar | Consecuencia del corte |
| --- | --- | --- | --- |
| Semgrep | Hallazgos `ERROR`, `HIGH` o `CRITICAL`; error del analizador; algún servicio sin archivos analizados | `WARNING`, `INFO` y niveles bajos | No se construye **ninguna** imagen |
| Hadolint | Reglas de nivel `error` | `warning`, `info` y `style` | No se construye ninguna imagen |
| Lint | Cualquier incumplimiento, o una falla en las pruebas de la política y del despliegue | — | No se construye ninguna imagen |
| Trivy | Cualquier `CRITICAL`, **con o sin parche**; error del escáner | `HIGH`, `MEDIUM` y `LOW` | **Esa imagen no se publica** |
| Despliegue | Falta alguna de las siete publicaciones, o no coincide el commit o el repositorio; falla alguna de las seis verificaciones HTTPS | — | El job queda en rojo |

**Por qué cortamos aunque no haya parche.** En una fintech preferimos frenar una entrega antes que
publicar una imagen con una vulnerabilidad crítica conocida. Cuando la falla viene de una imagen base
y el proveedor no la va a corregir, lo primero es buscar otra variante oficial donde ya esté
resuelta: es lo que hicimos con Pagos y Tarjetas (P2.3). Si no existiera ninguna, la única salida
sería una excepción documentada para ese hallazgo, con análisis de si el componente se usa de verdad,
un responsable y una fecha de revisión. Hoy no hay ninguna.

**La contrapartida, asumida:** un hallazgo que tal vez no sea explotable puede frenar una entrega.
Fue el caso de zlib en Pagos y Tarjetas: según Debian, el código afectado (`contrib/minizip`) ni
siquiera se compila en ese paquete. Igual cambiamos la imagen base en lugar de abrir una excepción.

### P2.3. Hallazgos: qué encontramos y qué corregimos

La primera corrida completa del pipeline (commit `98cd5ca`, 18/11/2026) **frenó seis de las siete
imágenes**, con 14 vulnerabilidades críticas. Todas se corrigieron, sin excepciones, y en el pipeline
#17376 las siete se publicaron sin críticas. Cómo lo vivimos está en [`ERRORES.md`](ERRORES.md),
entradas 13 y 15.

| Imagen | Vulnerabilidad crítica | Dónde estaba | Corrección |
| --- | --- | --- | --- |
| `api-facturas` | 9: `CVE-2025-24813`, `CVE-2026-41293`, `CVE-2026-43512`, `CVE-2026-43515`, `CVE-2026-55276`, `CVE-2026-65182`, `CVE-2026-65905`, `CVE-2026-68525` (Tomcat embebido 10.1.30) y `CVE-2026-47884` (Spring Web MVC 6.1.13). Incluye ejecución remota de código | Dependencias de la aplicación | Spring Boot 3.3.4 → 4.0.9 (Spring Framework 7.0.10, Tomcat 11.0.27). Por ser un cambio mayor, el build ahora corre una prueba HTTP de alta, consulta, listado, modificación y baja (`mvn clean verify`) antes de generar la imagen |
| `api-clientes` | `CVE-2024-36039` en PyMySQL 1.1.0: inyección SQL con diccionarios de entrada no confiable | Dependencia de la aplicación | PyMySQL 1.1.1. No se aceptó como riesgo: los endpoints reciben JSON |
| `api-transacciones` | `CVE-2025-68121` en la biblioteca estándar de Go 1.22.12 (`crypto/tls`) | Compilada dentro de nuestro binario | Imagen de compilación `golang:1.26-alpine3.23` y base `alpine:3.23`. Cambiar solo la imagen final no habría actualizado la biblioteca del binario |
| `db` | `CVE-2025-68121` en Go 1.24.6, dentro de `gosu` | Imagen base oficial (no el motor MariaDB) | Recompilar gosu 1.19 con Go 1.26 y copiarlo a la imagen, sin tocar el motor, el volumen ni el entrypoint. El build prueba el cambio de usuario |
| `api-pagos` | `CVE-2023-45853` en zlib de Debian bookworm, marcada `will_not_fix` | Imagen base oficial | Base `node:24-trixie-slim`, con zlib corregida |
| `api-tarjetas` | La misma `CVE-2023-45853` | Imagen base oficial | Variantes `8.0-noble` (Ubuntu 24.04) del SDK y del runtime, donde zlib no está afectada |
| `web` | Ninguna | — | Se publicó sin cambios |

**Controles previos:**

- **Semgrep** cortó la primera ejecución con controles (pipeline #17348) por un error `PartialParsing`
  en `api-clientes/Dockerfile`. Se reescribieron sus `RUN` en formato exec, sin desactivar el modo
  estricto ni excluir el archivo. Su primer reporte registró además 13 alertas `WARNING` y una
  `INFO`, ninguna por encima del umbral (ver P2.4).
- **Hadolint** encontró `DL3021` en el `COPY` de Pagos, que se corrigió, y dos `DL3018` en web y
  transacciones, que quedan informadas (ver P2.4).

> **Corrección del análisis de la Parte 1.** La sección 5.1 dice que ninguna vulnerabilidad provenía
> de código propio y cuenta solo la capa del sistema operativo de algunas imágenes. No era así: las
> críticas de Tomcat y Spring en Facturas, de PyMySQL en Clientes y de la biblioteca de Go en
> Transacciones están en dependencias que elegimos nosotros. Los reportes crudos de
> `resultados-seguridad/` ya las listaban. El pipeline las convirtió en un corte y las corregimos.

### P2.4. Riesgos aceptados

| Riesgo | Por qué lo aceptamos | Cómo lo mitigamos o qué falta |
| --- | --- | --- |
| Alertas `WARNING` e `INFO` de Semgrep: sobre Flask, HTTP interno entre servicios, CSRF y configuración de NGINX | No superan el umbral de corte. Algunas responden a decisiones de diseño: el tráfico entre NGINX y las APIs es HTTP porque nunca sale de la red interna de Docker (sección 3.3) | Quedan en el reporte de cada ejecución. Que no corten no prueba que no haya riesgo: falta revisarlas una por una |
| `DL3018` de Hadolint: paquetes `apk` sin versión fija en web y transacciones | Preferimos recibir los parches de los repositorios y que Trivy analice el resultado | Fijar versiones y automatizar su actualización queda como mejora de reproducibilidad |
| Vulnerabilidades `HIGH`, `MEDIUM` y `LOW` | Cortar por ellas, sin analizar si son alcanzables, frenaría casi toda entrega: en la Parte 1 eran decenas por imagen | Quedan en el reporte de cada imagen. Reducirlas con bases más chicas es el próximo paso |
| Aviso moderado de MySqlConnector 2.3.7 en el build de Tarjetas | No es crítico, así que no corta | Pendiente de análisis con el reporte completo. No se declara corregido |
| Certificado autofirmado generado en el build, con la clave privada dentro de la imagen | Decisión de la Parte 1, analizada en la sección 2. El despliegue verifica HTTPS, pero sin validar la identidad del certificado | Generar una clave propia por instancia al desplegar, en lugar de incluirla en la imagen |
| Variables de tipo archivo (llave SSH y `.env`) que GitLab no puede enmascarar porque son multilínea | Es una limitación de GitLab | Son protegidas, nunca se imprimen, no se habilita el modo de depuración del runner y no se guardan como artifacts |
| Dependencia de Docker Hub, un proveedor externo con límites de descarga | El registro de GitLab no estaba disponible para el proyecto y el servidor del laboratorio estuvo dos días caído. Lo acordamos con la cátedra para el despliegue en AWS | Cada imagen se etiqueta con su commit y se despliega por digest, así que no puede desplegarse una imagen distinta de la analizada |

### P2.5. Secretos en GitLab y acceso a la EC2

Ningún secreto está en el repositorio, en `.gitlab-ci.yml`, en las imágenes, en los logs ni en los
artifacts. Todos son variables de CI/CD del proyecto:

| Variable | Tipo | Protegida | Enmascarada | Para qué |
| --- | --- | :---: | :---: | --- |
| `DOCKERHUB_USER_1`, `DOCKERHUB_USER_2` | Variable | Sí | No (no es secreto) | Cuentas que publican las imágenes |
| `DOCKERHUB_TOKEN_1`, `DOCKERHUB_TOKEN_2` | Variable | Sí | Sí | Tokens de lectura y escritura, usados solo por los jobs de imagen |
| `DOCKERHUB_PULL_USER` | Variable | Sí | — | Cuenta con la que la instancia descarga las imágenes |
| `DOCKERHUB_PULL_TOKEN` | Variable | Sí | Sí | Token de **solo lectura** para la instancia |
| `EC2_HOST`, `EC2_USER` | Variable | Sí | No | Destino del despliegue de cada sesión |
| `SSH_PRIVATE_KEY` | Archivo | Sí | No (multilínea) | Llave de acceso a la instancia de la sesión |
| `SSH_KNOWN_HOSTS` | Archivo | Sí | No (multilínea) | Clave pública del servidor, verificada por un canal confiable |
| `DB_ENV` y `API_*_ENV` (seis en total) | Archivo | Sí | No (multilínea) | Contenido del `.env` de cada servicio |
| `DEPLOY_ENABLED`, `DEPLOY_BRANCH` | Variable | — | No | Habilitan el despliegue y eligen la rama |

**Por qué la rama está protegida.** GitLab solo entrega las variables protegidas a ramas protegidas.
Por eso la rama de trabajo se protegió desde el principio, y además el script de imágenes publica solo
si la rama es protegida y la ejecución no viene de un merge request. Cualquier otra rama construye y
escanea igual, pero sin credenciales: no publica ni despliega. El despliegue exige además
`DEPLOY_ENABLED=true` y que la rama sea la indicada en `DEPLOY_BRANCH`, y dos despliegues nunca corren
a la vez (`resource_group`).

**Login a Docker Hub sin dejar rastros.** Los tokens se pasan por entrada estándar
(`--password-stdin`), así que no aparecen en la línea de comandos ni en el log. La sesión se guarda
en un directorio temporal, fuera del checkout y de los artifacts, que se borra al terminar el job.

**Cómo se autentica la EC2 contra el registro.** El job de despliegue se conecta por SSH y, en la
instancia, hace el login con el token de **solo lectura**, también por entrada estándar. La sesión se
borra al terminar, incluso si hay un error. Los tokens de escritura nunca llegan a la instancia: si
alguien la comprometiera, podría descargar las imágenes, pero no modificarlas.

**Cómo llegan los secretos a la instancia.** Los `.env` viajan por SSH y quedan con permisos `600`.
No se guardan como artifacts. El paquete que se envía contiene solo el compose, su override con los
digests y los `.env`: los scripts de inicialización ya están dentro de la imagen de la base.

**Acceso SSH acotado y verificado.** El Security Group abre el 443 al público y el 22 solo para dos
direcciones `/32`: la de un integrante y la de salida del runner. Esta última se obtuvo con el job
manual `diagnostico-red-runner`, y `create_ec2.py` rechaza cualquier rango que no sea una única IPv4
pública. El 80 sigue cerrado. Antes de conectarse, el job verifica la identidad del servidor contra
`SSH_KNOWN_HOSTS`: no se desactiva esa comprobación ni se obtiene la clave dentro del propio job.

**Se despliega exactamente lo que se analizó.** El job de despliegue toma los digests de las siete
publicaciones de la misma ejecución, comprueba que correspondan al commit y al repositorio esperados,
y levanta esas imágenes sin reconstruirlas.

El procedimiento completo de cada sesión del sandbox está en
[`docs/DESPLIEGUE_CI.md`](docs/DESPLIEGUE_CI.md).

---

## 1. Gestión de secretos

### 1.1. Ningún secreto en el repositorio ni en las imágenes

No hay credenciales escritas en los `Dockerfile`, en el `docker-compose.yml` ni en el código.
Todas las credenciales viven en archivos `.env` que nunca se versionan.

Cada servicio tiene un `env.example` **sí versionado**, con las claves y sin valores. Sirve como
plantilla y documenta qué variables necesita cada microservicio.

`.gitignore` (raíz):

```
.env
**/.env

*.pem
*.key
*.crt
*.p12
*.pfx
```

El patrón `**/.env` cubre los `.env` de todas las subcarpetas, no solo el de la raíz. Las entradas
de certificados y claves están presentes aunque hoy no generemos esos archivos en disco (ver
sección 2), como resguardo si en el futuro se cambia la estrategia de generación del certificado.

### 1.2. Los `.env` tampoco entran a las imágenes

Además del `.gitignore`, cada servicio tiene un `.dockerignore` que excluye el `.env` del build
context. Esto evita que un `COPY . .` lo incorpore a la imagen sin que nadie lo note:

| Servicio | `.dockerignore` |
|---|---|
| `db` | `.env`, `env.example` |
| `api-clientes` | `.env`, `env.example`, `__pycache__/`, `*.pyc` |
| `api-pagos` | `node_modules/`, `.env`, `env.example` |
| `api-facturas` | `.env`, `env.example` |
| `api-transacciones` | `.env`, `env.example` |
| `api-tarjetas` | `**/bin/`, `**/obj/`, `.env`, `.git/`, `.vs/` |
| `web` | `node_modules`, `dist/` |

Se puede verificar que ninguna imagen contiene un `.env`:

```sh
docker run --rm -it --entrypoint sh <imagen> -c "find / -name '.env*' 2>/dev/null"
```

### 1.3. Inyección en runtime

El `docker-compose.yml` consume cada `.env` con `env_file`, de modo que las credenciales se
inyectan como variables de entorno al arrancar el contenedor y no forman parte de la imagen:

```yaml
api-clientes-g14:
  env_file: ./api-clientes/.env
  environment:
    DB_HOST: db-fintech-g14
```

**Decisión de diseño:** `DB_HOST` se fija en el compose y no en el `.env` de cada API. El nombre del
contenedor de la base es parte de la topología del stack, no una credencial, y definirlo junto a los
servicios evita que cada integrante escriba un valor distinto en su archivo local.

Esto es relevante porque `api-clientes/db_config.py` tiene un valor por defecto silencioso:

```python
app.config['MYSQL_DATABASE_HOST'] = os.environ.get('DB_HOST') or 'localhost'
```

Si la variable faltara, la API arrancaría sin ningún error y fallaría recién al consultar la base,
porque dentro de un contenedor `localhost` apunta a ese mismo contenedor. Fijar `DB_HOST` en el
compose elimina esa posibilidad.

### 1.4. Cómo llegan los secretos a la EC2

> **En la Parte 2 esto cambió:** ya no se despliega con `deploy.py` desde una PC, sino desde el
> pipeline, con los `.env` guardados como variables protegidas de GitLab. Ver P2.5, al principio de
> este documento. Lo que sigue describe la Parte 1.

**Nunca por el repositorio.** El `deploy.py` los empaqueta y los transfiere por **tar sobre SSH**,
sin que el archivo intermedio llegue a tocar el disco:

```python
with tempfile.TemporaryFile() as bundle:                  # solo en memoria/temporal
    with tarfile.open(fileobj=bundle, mode="w:gz") as archive:
        for name in files + ["db/init-scripts"]:          # compose, .env y los init-scripts
            archive.add(ROOT / name, arcname=name)
    bundle.seek(0)
    run(ssh + ['umask 077; tar -xzf - -C "$HOME/tp1-devops"'], stdin=bundle)
```

Ya en la instancia, antes de levantar nada:

```bash
chmod 600 .env db/.env api-*/.env
```

Tres medidas concretas:

- El canal es **SSH**, cifrado de punta a punta, con autenticación por par de llaves.
- El `umask 077` en la extracción hace que los archivos nazcan sin permisos para grupo ni otros.
- El `chmod 600` posterior lo refuerza explícitamente sobre los `.env` ya escritos.

Además, la validación previa del compose usa:

```bash
docker compose config --quiet
```

El `--quiet` verifica que el archivo sea válido y que todas las variables estén definidas **sin
imprimir las credenciales interpoladas** en la salida del script ni en los logs de la terminal.

---

## 2. Certificado TLS

### 2.1. Decisión: generación en build-time

El certificado autofirmado y su clave privada se generan dentro del `Dockerfile` de `web`, con
OpenSSL, en un único `RUN`:

```dockerfile
RUN apk add --no-cache openssl && \
    mkdir -p /etc/nginx/certs && \
    openssl req -x509 -newkey rsa:2048 -nodes \
      -keyout /etc/nginx/certs/server.key \
      -out /etc/nginx/certs/server.crt \
      -days 365 \
      -subj "/CN=fintech-nova-g14" && \
    chown -R nginx:nginx /etc/nginx/certs && \
    chmod 600 /etc/nginx/certs/server.key && \
    ...
```

Los parámetros que importan:

| Flag | Por qué |
|---|---|
| `-x509` | Genera un certificado autofirmado directo, no un CSR. No hay autoridad certificante. |
| `-newkey rsa:2048` | Crea la clave privada en el mismo comando. |
| `-nodes` | Deja la clave sin passphrase. Sin esto, NGINX la pediría por consola al arrancar y el contenedor quedaría colgado indefinidamente esperando una entrada que nunca llega. |
| `-subj` | Evita las preguntas interactivas de OpenSSL. Un `docker build` no tiene entrada estándar y se bloquearía. |

El `chmod 600` sobre la clave y el `chown` a `nginx` garantizan que, dentro del contenedor, solo el
usuario que ejecuta NGINX pueda leerla.

**Por qué build-time:** la imagen queda autocontenida y el despliegue no requiere ningún paso previo
de preparación. Esto pesa porque cada sesión del AWS Academy Learner Lab entrega una instancia nueva
con una ventana de solo dos horas, y cualquier paso manual adicional es una fuente de error en ese
contexto.

### 2.2. Qué implica esta decisión, asumida conscientemente

La clave privada queda **embebida en la imagen**, y esa imagen es pública en Docker Hub. Cualquiera
puede extraerla, incluso sin ejecutar el contenedor:

```sh
docker save <usuario>/web-fintech-g14:1.0.0 -o img.tar
tar xf img.tar
# la clave aparece en una de las capas:
#   -rw-------  1704 bytes  etc/nginx/certs/server.key
```

Hay un detalle que lo vuelve irreversible: **las capas de una imagen son inmutables**. Agregar un
`RUN rm /etc/nginx/certs/server.key` al final del Dockerfile *no* eliminaría la clave; solo la
ocultaría de la vista del sistema de archivos. Los bytes seguirían viajando en la capa anterior con
cada `docker pull`. Una vez publicada la imagen, no se puede deshacer: habría que reconstruirla con
otra estrategia y reemplazar el tag.

Por la misma razón, todo el bloque se encadena con `&&` en un **único `RUN`**: si el `apk add` y el
`openssl` estuvieran en capas separadas, una eventual desinstalación posterior de OpenSSL no
reduciría el tamaño final de la imagen.

### 2.3. Por qué el riesgo es aceptable en este contexto

- Es un certificado **autofirmado**: ningún cliente confía en él de antemano, por lo que
  comprometer la clave no permite suplantar nada que alguien estuviera confiando.
- No hay datos ni usuarios reales en el sistema.
- El despliegue vive en un sandbox que se destruye al cerrar la sesión.

Si se tratara de un certificado emitido por una autoridad certificante real, la misma práctica
constituiría una filtración grave. La decisión es válida **por el contexto**, no por la práctica en
sí misma.

### 2.4. Alternativas evaluadas

| Opción | Ventaja | Desventaja |
|---|---|---|
| **Build-time** (elegida) | Autocontenida, sin pasos extra en el despliegue | La clave privada queda en una imagen pública |
| **Runtime** (entrypoint) | La clave se crea en la capa de escritura del contenedor, que no se distribuye | Certificado distinto en cada reinicio; requiere un script adicional |
| **Montada desde el host** | No está ni en la imagen ni en el repositorio | El `deploy.py` debe generarla y copiarla; más pasos dentro de la ventana de dos horas |

### 2.5. Cómo evitamos subir la clave privada al repositorio

Al generarse dentro de la imagen, **no existe ningún archivo de certificado ni de clave en el
árbol de trabajo**, por lo que no hay nada que pueda commitearse por accidente. Se puede verificar:

```sh
find . -name '*.key' -o -name '*.crt' -o -name '*.pem'    # sin resultados
```

Como resguardo adicional, el `.gitignore` incluye `*.key`, `*.crt`, `*.pem`, `*.p12` y `*.pfx`, de
modo que si en el futuro se migra a generación en runtime o a un certificado montado desde el host,
la protección ya está en su lugar.

### 2.6. Sobre el Common Name

Se utilizó `CN=fintech-nova-g14`, un nombre genérico. No coincide con la IP pública de la instancia
y no puede coincidir, porque esa IP cambia en cada sesión del sandbox. El enunciado contempla
explícitamente este caso y aclara que la advertencia del navegador es esperada.

Los navegadores modernos ya no validan el campo `CN` sino el campo **SAN** (*Subject Alternative
Name*), que lo reemplazó como estándar. Nuestro certificado solo declara `CN`. En la práctica no
cambia el resultado —la advertencia aparece igual por tratarse de un certificado autofirmado— pero
se identifica como mejora posible.

---

## 3. Arquitectura de exposición

### 3.1. Una sola puerta de entrada

De los siete contenedores, **únicamente `web` publica un puerto al host**:

```yaml
web-fintech-g14:
  ports:
    - "443:443"
```

Los otros seis —las cinco APIs y la base de datos— no declaran `ports` y solo son alcanzables desde
la red interna de Docker (`network-fintech-g14`). No existe ninguna forma de llegar a ellos desde
fuera de la instancia.

En particular, **la base de datos no publica el 3306**. Las APIs la alcanzan por el nombre del
contenedor dentro de la red compartida.

### 3.2. El puerto 80 no se usa en ningún punto

El `nginx.conf` provisto por la cátedra escuchaba originalmente en el puerto 80. Se modificó a:

```nginx
listen 443 ssl;
```

No existe redirección de HTTP a HTTPS, porque implementarla exigiría abrir el puerto 80. El stack
responde exclusivamente por HTTPS.

### 3.3. Terminación TLS en el borde

El cifrado se termina en NGINX. Las cinco APIs se comunican por HTTP plano dentro de la red de
Docker, sin certificado propio. Ese tráfico nunca abandona la instancia EC2, por lo que no está
expuesto a la red pública.

### 3.4. Security Group acotado

La instancia tiene asociado el Security Group `sg-0ea124947e5df41a5`:

**Reglas de entrada**

| Uso | Protocolo | Puerto | Origen |
|---|---|---|---|
| SSH | TCP | 22 | `181.87.173.197/32` (únicamente la IP desde la que administramos) |
| HTTPS | TCP | 443 | `0.0.0.0/0` |

**El puerto 80 está cerrado**: no existe ninguna regla de entrada que lo permita. Tampoco se
habilitaron 8080, 3306 ni 8443.

**Reglas de salida**

| Tipo | Protocolo | Puertos | Destino |
|---|---|---|---|
| Todo el tráfico | Todos | Todos | `0.0.0.0/0` |

La salida abierta es necesaria para descargar paquetes del sistema, obtener las imágenes desde
Docker Hub y permitir que `api-pagos` y `api-transacciones` consulten sus APIs externas
(`open.er-api.com` e `ipapi.co`). Restringirla por destino no es viable: esos servicios no publican
rangos de IP estables.

El detalle completo, con capturas de la consola de AWS, está en [`AWS_EC2.md`](AWS_EC2.md).

---

## 4. Usuarios no-root en los contenedores

Ningún contenedor ejecuta su proceso principal como `root`.

| Servicio | Usuario | Mecanismo |
|---|---|---|
| `db` | `mysql` | La imagen oficial de MariaDB inicializa como root y **baja privilegios sola**; no requiere `USER` |
| `api-clientes` | `app` (uid 10001) | `groupadd` + `useradd --shell /usr/sbin/nologin` + `USER app` |
| `api-pagos` | `node` (uid 1000) | `USER node` — la imagen oficial de Node ya provee el usuario |
| `api-facturas` | `app` (uid 10001) | `groupadd` + `useradd` + `USER app` |
| `api-transacciones` | `app` (uid 10001) | `addgroup` + `adduser` + `USER app` (BusyBox, no `useradd`) |
| `api-tarjetas` | `app` (uid 1654) | `USER app` — la imagen `aspnet:8.0` ya provee el usuario |
| `web` | `nginx` | `USER nginx`, con preparación previa (ver abajo) |

Los usuarios creados explícitamente usan `--shell /usr/sbin/nologin`: no pueden iniciar sesión
interactiva, solo ejecutar el proceso del servicio.

### 4.1. El caso de `db`

La imagen oficial de MariaDB no necesita una instrucción `USER`. Su *entrypoint* arranca como root
para inicializar el directorio de datos y luego abandona privilegios. Verificable en el contenedor
en ejecución:

```sh
$ docker exec db-fintech-g14 ps -o user,pid,comm
USER         PID COMMAND
mysql          1 mariadbd
```

El proceso `1` —que *es* el contenedor— corre como `mysql`.

### 4.2. El caso de `web`

Hacer que NGINX funcione como no-root requirió tres ajustes además del `USER nginx`:

```dockerfile
chown -R nginx:nginx /etc/nginx/certs && \
chmod 600 /etc/nginx/certs/server.key && \
chown -R nginx:nginx /var/cache/nginx && \
sed -i \
  -e '/^[[:space:]]*user[[:space:]]/d' \
  -e 's@/var/run/nginx.pid@/tmp/nginx.pid@g' \
  -e 's@/run/nginx.pid@/tmp/nginx.pid@g' \
  /etc/nginx/nginx.conf
```

1. **Permisos sobre el certificado y la caché**, para que el usuario `nginx` pueda leer la clave y
   escribir sus archivos temporales.
2. **Eliminación de la directiva `user`** de la configuración principal: solo tiene sentido cuando
   el proceso maestro corre como root y necesita degradar a los workers.
3. **Traslado del archivo PID a `/tmp`**, porque `/var/run` no es escribible por un usuario sin
   privilegios.

**Sobre el puerto 443:** en Linux, los puertos por debajo de 1024 están reservados a procesos
privilegiados, lo que en principio impediría que un NGINX no-root escuche en el 443. Dentro de un
contenedor esto no aplica, porque Docker establece por defecto:

```
net.ipv4.ip_unprivileged_port_start = 0
```

frente al valor `1024` del host. Dentro del contenedor no existen puertos privilegiados, de modo
que el proceso puede escuchar en el 443 sin ser root. Verificable:

```sh
$ docker exec web-fintech-g14 ps -o user,pid,comm
USER     PID   COMMAND
nginx      1   nginx
```

---

## 5. Escaneos de seguridad

Se analizaron las siete imágenes con **Trivy 0.75.0** y los siete `Dockerfile` con
**Checkov 3.3.27**, el 11/10/2026 23:30 UTC. Los resultados completos están en
[`resultados-seguridad/`](resultados-seguridad/).

El archivo `resultados-seguridad/imagenes-analizadas.txt` registra cada imagen escaneada **por tag
y por digest `sha256`**, de modo que los resultados son trazables a un artefacto concreto. Los
hallazgos corresponden a esos digests publicados en Docker Hub al momento del escaneo; cualquier
reconstrucción posterior produce un digest distinto y requeriría volver a analizar.

### 5.1. Trivy — vulnerabilidades por imagen

| Imagen | Base final | Total | CRITICAL | HIGH |
|---|---|---:|---:|---:|
| `web-fintech-g14` | `nginx:alpine` (multistage) | **6** | 0 | 3 |
| `api-facturas-g14` | `eclipse-temurin:21-jre-jammy` (multistage) | 37 | 0 | 1 |
| `api-transacciones-g14` | `alpine:3.20` (multistage) | 66 | 1 | 24 |
| `api-clientes-g14` | `python:3.12-slim` | 167 | 0 | 45 |
| `api-pagos-g14` | `node:24-bookworm-slim` | 243 | 4 | 55 |
| `api-tarjetas-g14` | `aspnet:8.0` | 255 | 4 | 56 |
| `db-fintech-g14` | `mariadb:11.8.9-ubi9` | 444 | 0 | 21 |

**Lectura de los resultados.** Las tres imágenes con menos hallazgos son exactamente las tres
construidas con multistage sobre bases mínimas. `web` registra 6 vulnerabilidades; `api-tarjetas`,
255. La diferencia es de más de cuarenta veces y no es casual: cada paquete que una imagen arrastra
es superficie de ataque, y una imagen que solo contiene NGINX y archivos estáticos arrastra muy
poco, mientras que las basadas en distribuciones Debian completas incorporan cientos de paquetes que
el servicio no utiliza.

Esto constituye evidencia empírica, medida sobre nuestras propias imágenes, de que el uso de
multistage e imágenes base mínimas reduce la superficie de ataque. No lo aplicamos solo porque el
enunciado lo pedía: el escaneo lo confirma.

Ninguna de las vulnerabilidades reportadas proviene de código propio: todas están en paquetes de
las imágenes base oficiales.

> **Corregido en la Parte 2:** esta afirmación era incorrecta. Varias críticas estaban en
> dependencias que elegimos nosotros (Tomcat y Spring en Facturas, PyMySQL en Clientes, la
> biblioteca de Go en Transacciones). Ver P2.3.

### 5.2. Las vulnerabilidades CRITICAL en detalle

Los nueve hallazgos CRITICAL se concentran en tres imágenes y corresponden a **tres CVE distintas**:

| CVE | Paquete | Imágenes | Estado en el repositorio | Remediable |
|---|---|---|---|---|
| `CVE-2026-13221` | `perl-base` 5.36.0-7+deb12u3 | api-pagos, api-tarjetas | corregida en `5.36.0-7+deb12u4` | **Sí** |
| `CVE-2023-45853` | `zlib1g` 1:1.2.13.dfsg-1 | api-pagos, api-tarjetas | `will_not_fix` | No |
| `CVE-2025-68121` | Go `stdlib` v1.22.12 | api-transacciones | corregida en Go 1.24.13 / 1.25.7 | **Sí** |

**`CVE-2025-68121` es la más relevante de las tres.** Afecta a `crypto/tls` de la biblioteca
estándar de Go y consiste en una validación incorrecta de certificados. No es un hallazgo teórico
en un componente que el servicio no utiliza: `api-transacciones` realiza una llamada HTTPS saliente
a `https://ipapi.co` para enriquecer las transacciones con el país de origen, de modo que ejercita
exactamente ese código.

La corrección no requiere modificar el código de la aplicación. El binario se compila con
`golang:1.22-alpine` y la biblioteca estándar queda enlazada estáticamente; basta con elevar la
versión de la imagen de compilación. El `go.mod` declara `go 1.22`, pero Go mantiene
compatibilidad hacia atrás, por lo que un compilador más reciente produce el mismo programa contra
una biblioteca estándar corregida.

**`CVE-2026-13221` (perl-base)** tiene corrección publicada en el repositorio de Debian. Afecta a
`api-pagos` y `api-tarjetas`, cuyas bases (`node:24-bookworm-slim` y `aspnet:8.0`) derivan de
Debian bookworm. Reconstruir las imágenes volviendo a descargar la base incorporaría el paquete
corregido.

**`CVE-2023-45853` (zlib1g)** está marcada `will_not_fix`: Debian no publicó una versión corregida
para bookworm, por lo que no existe paquete que instalar. Se documenta como riesgo aceptado por
ausencia de parche en el canal oficial de la distribución, no por omisión.

Ninguna de las tres se remedió en esta entrega. Las dos de Debian desaparecerían migrando
`api-pagos` y `api-tarjetas` a variantes Alpine; la de Go, elevando la imagen de compilación. Ambas
acciones figuran entre las mejoras identificadas (sección 7).

> **Nota sobre el conteo.** El resumen de Trivy informa `CRITICAL: 4` para `api-pagos` y para
> `api-tarjetas`, mientras que la tabla de resultados enumera dos CVE en cada una. El propio log
> advierte: *"Using severities from other vendors for some vulnerabilities"*. Trivy recurre a la
> clasificación de otros proveedores cuando el mantenedor de la distribución no asignó severidad, y
> el total agregado y la tabla no siempre coinciden. Se reportan aquí las CVE efectivamente
> enumeradas.

### 5.3. Checkov — análisis estático de los Dockerfile

**252 verificaciones superadas, 8 fallidas.** Las ocho son de dos tipos:

**`CKV_DOCKER_2` — "Ensure that HEALTHCHECK instructions have been added" (7 ocurrencias).**

Ninguno de los `Dockerfile` declara `HEALTHCHECK`. La verificación de salud está resuelta en la
capa de orquestación: el `docker-compose.yml` define un `healthcheck` sobre la base de datos y las
cinco APIs esperan con `depends_on: condition: service_healthy` antes de arrancar.

Es una decisión válida pero menos portable: un `HEALTHCHECK` en la imagen funcionaría también con
`docker run` suelto, sin depender de Compose. Se identifica como mejora posible.

Que `CKV_DOCKER_3` falle en **un solo** archivo es, en sí mismo, un dato: confirma que el análisis
se ejecutó después de incorporar los usuarios no-root. De lo contrario habría fallado en seis.

**`CKV_DOCKER_3` — "Ensure that a user for the container has been created" (1 ocurrencia, en
`db/Dockerfile`).**

**Es un falso positivo.** Checkov realiza análisis estático y señala la ausencia de una instrucción
`USER` en el `Dockerfile`. Sin embargo, el contenedor no ejecuta como root: la imagen oficial de
MariaDB abandona privilegios en su propio entrypoint, como se documentó en la sección 4.1 y se
comprueba con `docker exec db-fintech-g14 ps -o user,pid,comm`.

La herramienta no puede detectarlo porque el cambio de usuario ocurre en tiempo de ejecución y no
está declarado en el `Dockerfile`. Agregar un `USER mysql` para silenciar el hallazgo sería
redundante y podría interferir con la fase de inicialización, que sí requiere privilegios.

---

## 6. Otras prácticas aplicadas

**En las imágenes**

- **Imágenes base oficiales** en los siete servicios.
- **Tags fijos, nunca `latest`** (`mariadb:11.8.9-ubi9`, `node:20-alpine`, `golang:1.22-alpine`,
  `alpine:3.20`, `eclipse-temurin:21-jre-jammy`), de modo que el build sea reproducible y no cambie
  entre integrantes o entre despliegues.
- **Multistage** en Java, Go, .NET y la web: la imagen final no contiene compiladores, SDKs ni
  código fuente. Solo el artefacto necesario para ejecutar.
- **`--platform linux/amd64`** en el build del `deploy.py`, para que las imágenes construidas en
  equipos con otra arquitectura funcionen en la instancia EC2.

**En la orquestación**

- **Límites de CPU y memoria** (`deploy.resources.limits`) en los siete servicios, dimensionados
  para que el conjunto entre en una instancia `t3.medium`.
- **Heap de la JVM acotado explícitamente** en `api-facturas`, para que no exceda el límite del
  contenedor:
  ```yaml
  JAVA_TOOL_OPTIONS: "-Xms128m -Xmx256m -XX:MaxMetaspaceSize=96m -Xss512k -XX:+UseSerialGC"
  ```
- **`restart: always`** en los siete servicios.
- **Un único volumen con nombre** para la persistencia de la base de datos.

**En el repositorio**

- **`.gitattributes`** con `*.sh text eol=lf`. Garantiza que ningún script llegue con finales de
  línea de Windows (CRLF) al ejecutarse en Linux, sin importar el sistema operativo ni la
  configuración local de quien clone. Esto cierra un error que efectivamente nos ocurrió durante el
  desarrollo (documentado en [`ERRORES.md`](ERRORES.md)) y protege sobre todo a
  `db/init-scripts/00-databases.sh`: ese script viaja dentro de la imagen de `db` y lo ejecuta el
  entrypoint de MariaDB en la instancia, donde un `\r` al final del shebang hace que el intérprete
  no exista y el script se ignore en silencio.
- **Reproducibilidad verificada**: se compararon los digests `sha256` de una misma imagen construida
  en dos equipos distintos y coincidieron, confirmando que el build no depende del entorno.

---

## 7. Deudas identificadas y mejoras posibles

Lo que sigue no está implementado. Se documenta porque identificarlo es parte del análisis.

> **Estado en la Parte 2:** el punto 1 está resuelto: las críticas se corrigieron con otras variantes
> oficiales de las imágenes base y con dependencias actualizadas, y hoy ninguna imagen se publica con
> críticas (P2.3). El punto 6 mejoró: las credenciales de cada servicio ahora viven en variables
> protegidas de GitLab y llegan a la instancia solo por el pipeline (P2.5). El punto 7 también está
> resuelto: existe [`env.example`](env.example) en la raíz. Los puntos 2, 3, 4, 5 y 8 siguen pendientes.

1. **Vulnerabilidades heredadas de las imágenes base.** Nueve hallazgos CRITICAL de Trivy, todos
   provenientes de bases oficiales. Migrar `api-pagos` y `api-tarjetas` a variantes Alpine
   reduciría significativamente el conteo, al costo de verificar compatibilidad.
2. **`HEALTHCHECK` en los Dockerfile.** Hoy la verificación vive solo en el `docker-compose.yml`
   (hallazgo `CKV_DOCKER_2`).
3. **El certificado se genera en build-time**, con la clave embebida en una imagen pública
   (sección 2.2). Migrar a generación en runtime eliminaría esa exposición.
4. **El certificado solo declara `CN`, no `SAN`** (sección 2.6).
5. **El acoplamiento entre `nginx.conf` y `docker-compose.yml` no está validado por ninguna
   herramienta.** Los nombres de los upstreams deben coincidir exactamente con los `container_name`.
   Esa inconsistencia ya nos provocó un error durante el desarrollo
   (ver [`ERRORES.md`](ERRORES.md)) y nada impide que vuelva a ocurrir si se renombra un servicio.
6. **Las credenciales de la base de datos circularon por el canal de comunicación del grupo** durante
   el desarrollo. Son contraseñas descartables de un entorno de laboratorio, pero la práctica
   correcta sería distribuirlas por un canal dedicado o generarlas en la instancia.
7. **No existe un `env.example` en la raíz** que documente las variables que consume el
   `docker-compose.yml` (`DOCKERHUB_USER_1`, `DOCKERHUB_USER_2` y las variables `version_*`). Quien
   clone el repositorio no tiene forma de conocerlas sin leer el YAML.
8. **Artefactos de compilación versionados por error:** `api-facturas/target/` y
   `api-tarjetas/obj/`. Deben destrackearse y agregarse `target/`, `bin/`, `obj/` y `dist/` al
   `.gitignore`.

---

## 8. Referencias

- [OWASP Docker Top 10](https://owasp.org/www-project-docker-top-10/)
- [`AWS_EC2.md`](AWS_EC2.md) — configuración de la instancia y del Security Group, con capturas
- [`ERRORES.md`](ERRORES.md) — errores encontrados durante el desarrollo y su resolución
- [`resultados-seguridad/`](resultados-seguridad/) — salidas completas de Trivy y Checkov
