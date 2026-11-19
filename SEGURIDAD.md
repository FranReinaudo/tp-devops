# SEGURIDAD.md

**Trabajo Práctico 2026 — Parte 1: Dockerización y despliegue en AWS EC2**
Grupo 14 — *FinTech Nova*

> Avance Parte 2: el pipeline ahora ejecuta Trivy antes de publicar cada imagen.
> Cualquier vulnerabilidad CRITICAL, incluso sin parche, o error del escáner
> bloquea la publicación. El reporte incluye todas las severidades; las restantes
> se informan para revisión. No hay excepciones configuradas. Los reportes se
> guardan siete días incluso al fallar el control. Los resultados históricos de
> este documento corresponden a la Parte 1, no a una nueva ejecución de CI.
>
> Docker Hub usa tokens de lectura/escritura en variables enmascaradas y
> protegidas; el push se limita a ramas protegidas fuera de merge requests.
> Configuración y pruebas: [Parte 2](docs/PARTE_2.md). Se agregaron SAST, revisión de
> Dockerfiles y linting como controles previos a las imágenes. El warning de
> MySqlConnector 2.3.7 observado en el build de tarjetas queda pendiente de
> análisis y corrección.
>
> **Verificado en el pipeline #17376** (commit `bc5637c`, 19/11/2026): aprobaron
> `sast`, `dockerfiles` y `lint`, y **las siete imágenes pasaron el control de
> CRITICAL de Trivy** y se publicaron. Las correcciones descritas en las secciones
> "Hallazgo de CI" de abajo quedan así confirmadas por build y reescaneo reales.
> El job `desplegar-ec2` desplegó esas mismas imágenes en AWS y verificó la web y
> las cinco APIs por HTTPS. Los textos "pendiente de build y reescaneo" de cada
> hallazgo se conservan como registro de cómo se llegó a la corrección.

---

## Hallazgo de CI en api-clientes (Parte 2)

El pipeline del commit `98cd5ca53fd4e1ae05a108b3e47351693822dd60` construyó
`api-clientes`, pero Trivy detectó **CVE-2024-36039**, CRITICAL, en PyMySQL 1.1.0.
El control bloqueó la publicación y los reportes se subieron con HTTP 201.
El problema afecta el tratamiento de diccionarios de entrada no confiable en
consultas SQL. Los endpoints reciben valores desde JSON, por lo que no se acepta
el hallazgo como riesgo sin corregir.

Se actualizó la dependencia a **1.1.1**, versión que corrige este CVE según las
[notas oficiales](https://github.com/PyMySQL/PyMySQL/releases/tag/v1.1.1).
La corrección está aplicada en el repositorio; falta reconstruir y reescanear
en GitLab y probar las operaciones de clientes contra la DB desplegada.
Esto no implica que se hayan corregido todos los hallazgos de otras severidades.

## Hallazgo de CI en api-pagos (Parte 2)

En el mismo commit `98cd5ca53fd4e1ae05a108b3e47351693822dd60`, Trivy bloqueó
`api-pagos` por **CVE-2023-45853** en `zlib1g` `1:1.2.13.dfsg-1`, heredado de
`node:24-bookworm-slim`. El reporte mostró CRITICAL y `will_not_fix`; los
artifacts se guardaron correctamente con HTTP 201 y no se ejecutó el push.

El [tracker oficial de Debian](https://security-tracker.debian.org/tracker/CVE-2023-45853)
aclara que el código afectado es `contrib/minizip` y que no se compila ni se
distribuye en los binarios de ese paquete fuente en Bookworm. Por tanto,
`will_not_fix` no demuestra por sí solo que la API sea explotable. Esta precisión
complementa el análisis histórico de la Parte 1 más abajo.

Se cambia la base a `node:24-trixie-slim`, variante oficial que conserva Node 24
y usa Debian Trixie, cuyo paquete zlib figura corregido para este CVE. No se
agregan exclusiones al escáner ni se relaja el control de críticos. La migración
está aplicada, pero falta verificar build, nuevo escaneo, arranque y operaciones
de pagos (DB y consulta externa) en el pipeline y la instancia desplegada.

## Hallazgo de CI en api-transacciones (Parte 2)

En el commit `98cd5ca53fd4e1ae05a108b3e47351693822dd60`, el build terminó y
Trivy bloqueó la publicación por **CVE-2025-68121**, CRITICAL, en la biblioteca
estándar Go **1.22.12** integrada en `app/api-transacciones`. Los reportes se
subieron correctamente con HTTP 201. No fue un fallo de autenticación o push.

El [aviso oficial de Go](https://pkg.go.dev/vuln/GO-2026-4337) describe una
validación incorrecta al reanudar sesiones TLS cuando cambia la configuración
de autoridades certificadoras. La detección por versión no demuestra por sí
sola que la aplicación use las condiciones necesarias para explotar el fallo.

Se cambia el builder a `golang:1.26-alpine3.23` para recompilar con una biblioteca
estándar corregida. Cambiar únicamente la imagen final no actualizaría esa
biblioteca dentro del binario estático. `go.mod` conserva su versión mínima 1.22;
el compilador usado por CI queda definido por el Dockerfile.

También se actualiza la base final de Alpine 3.20 a 3.23: el log advierte que
3.20 está fuera de soporte regular, mientras que la rama 3.23 tiene soporte
para `main` hasta noviembre de 2027 según el
[calendario oficial](https://alpinelinux.org/releases/).
La actualización está aplicada; faltan build, reescaneo y pruebas de arranque,
acceso a DB y consulta HTTPS externa. No se agregan excepciones al control.

## Hallazgo de CI en api-tarjetas (Parte 2)

El pipeline del commit `98cd5ca53fd4e1ae05a108b3e47351693822dd60` bloqueó
`api-tarjetas` por **CVE-2023-45853**, CRITICAL, en `zlib1g`
`1:1.2.13.dfsg-1` de Debian Bookworm. La construcción terminó correctamente y
los reportes se subieron con HTTP 201. Es el mismo hallazgo de paquete fuente
analizado para pagos; no demuestra por sí solo explotación de la API.

Se cambian SDK y ASP.NET a las variantes `8.0-noble` (Ubuntu 24.04). Ubuntu
registra zlib de Noble como **no afectado** por este CVE en su
[aviso oficial](https://ubuntu.com/security/CVE-2023-45853).
Se conserva el framework `net8.0` y el usuario `app`; este cambio de distribución
no extiende el ciclo de soporte de .NET 8. La actualización mayor del framework
queda pendiente de evaluación aparte. No se agregan exclusiones de seguridad.

La modificación está aplicada; faltan reconstrucción, reescaneo y pruebas de
arranque y CRUD contra MariaDB. El aviso moderado de MySqlConnector observado
en la compilación no causó este bloqueo y sigue pendiente de revisión con el
reporte completo; no se declara corregido por cambiar la imagen base.

## Hallazgos de CI en api-facturas y DB (Parte 2)

En el pipeline `98cd5ca53fd4e1ae05a108b3e47351693822dd60`, facturas presentó
nueve hallazgos CRITICAL: ocho en Tomcat embebido 10.1.30 y uno en Spring Web MVC
6.1.13. Incluyen CVE-2025-24813, CVE-2026-41293, CVE-2026-43512,
CVE-2026-43515, CVE-2026-55276, CVE-2026-65182, CVE-2026-65905,
CVE-2026-68525 y CVE-2026-47884. El control bloqueó el push y los reportes
se guardaron con HTTP 201.

Se migra el parent de Spring Boot 3.3.4 a **4.0.9**, cuyo conjunto administrado
incluye Spring Framework **7.0.10** y Tomcat **11.0.27**, según las
[notas oficiales](https://github.com/spring-projects/spring-boot/releases/tag/v4.0.9).
Se usa el starter `spring-boot-starter-webmvc` de Boot 4 y se conserva Java 21.
No se mezclan versiones mayores de Spring mediante overrides individuales.
El build ahora ejecuta `mvn clean verify`, con una prueba HTTP de alta, consulta,
listado, modificación y baja, incluida serialización de fechas y persistencia
JPA. Usa H2 en modo MySQL solo para tests; no reemplaza la prueba con MariaDB.

En DB, el bloqueo provino de **CVE-2025-68121** en Go **1.24.6** integrado en
`/usr/local/bin/gosu`, no del motor MariaDB. Los reportes también se subieron con
HTTP 201. La publicación oficial de gosu 1.19 usa Go 1.24.6. Su
[política de seguridad](https://github.com/tianon/gosu/blob/1.19/SECURITY.md)
advierte que los CVE de bibliotecas no usadas no implican explotación de gosu;
no se ha demostrado alcanzabilidad del fallo TLS en este ejecutable.

Para conservar la política sin exclusiones, se recompila el código de gosu 1.19
(commit `6456aaa`) con Go 1.26 y se copia el binario estático a la imagen de
MariaDB 11.8.9-ubi9. No se cambia el motor, el volumen ni el entrypoint. El build
comprueba que gosu cambia al UID de mysql y puede ejecutar `mariadbd --version`.
La imagen final no incluye el compilador Go.

**Estado:** cambios aplicados, pendientes de build y reescaneo real en GitLab.
El entorno local no dispone de Docker, Java/Maven ni Go para ejecutar estas
comprobaciones. Las pruebas HTTP y de gosu están incorporadas al build y deberán
pasar antes del escaneo y del push. No se declara todavía una ejecución limpia
de Trivy ni funcionamiento completo contra la base desplegada.

## 1. Gestión de secretos

### Controles automáticos previos a las imágenes (Parte 2)

Los jobs `sast`, `dockerfiles` y `lint` corren en paralelo en el stage `controles`,
con `runner-without-dind`. Todos deben aprobar antes de construir, escanear o
publicar imágenes. No usan tokens de servicios externos. Los reportes completos
se guardan siete días, incluso si el control falla.

| Control | Herramienta y alcance | Política |
| --- | --- | --- |
| SAST | Semgrep CE 1.145.0, reglas `p/default`; cinco APIs, web, scripts de despliegue y CI | Bloquea ERROR/HIGH/CRITICAL, errores de análisis o ausencia de archivos analizados de algún servicio. WARNING/INFO y niveles bajos se reportan para revisión. |
| Dockerfiles | Hadolint 2.12.0, los siete Dockerfiles | Bloquea errores. Advertencias y recomendaciones se conservan en JSON y texto. |
| Lint | yamllint 1.37.1 en YAML; Ruff 0.14.6 en Python; `sh -n` en el script de imágenes | Cualquier incumplimiento de las reglas seleccionadas bloquea. |
| Imágenes | Trivy, dentro del job de cada imagen | Se mantiene el bloqueo de CRITICAL y fallos del escáner. |

Semgrep analiza código fuente con reglas de seguridad; sus severidades no son
equivalentes a CVSS. Se conserva JSON, SARIF, texto y log del escáner. No se usa
la plataforma de pago ni análisis entre archivos de Semgrep Pro. El conjunto
`p/default` se descarga del registry de reglas, por lo que puede cambiar entre
ejecuciones aunque el motor esté fijado. La cobertura depende de las reglas
disponibles para cada lenguaje; verificar un archivo no prueba ausencia de fallos.

Hadolint sustituye a Checkov para este control del pipeline por su enfoque en
Dockerfiles y bajo costo de ejecución. El análisis histórico de Checkov de la
Parte 1 sigue conservado. En la ejecución local de Hadolint se encontró y corrigió
**DL3021** en pagos: el destino de `COPY package.json package-lock.json` debe
terminar en `/`. Quedan dos advertencias **DL3018** por paquetes `apk` sin versión
fijada en web y transacciones. Se reportan sin bloquear: se prioriza recibir
actualizaciones de los repositorios y analizarlas con Trivy; fijar paquetes y
automatizar su actualización queda como mejora de reproducibilidad.

El lint de Python bloquea errores de sintaxis, nombres sin definir y otras
construcciones probablemente incorrectas (E9, F63, F7, F82). No impone todavía
reformateo general ni reemplaza el SAST. El YAML exige claves únicas, indentación,
booleanos claros y otras reglas de estilo. Se admiten LF/CRLF por el desarrollo
en Windows y no se exige `---` inicial.

Validación local: yamllint y Ruff aprobados; Hadolint aprobado tras corregir DL3021
con las dos advertencias descritas. Semgrep no se ejecutó localmente: falta su
primera corrida real en GitLab y la revisión de sus hallazgos. No se declara un
resultado de SAST limpio. Las pruebas del evaluador usan reportes simulados y no
reemplazan esa ejecución.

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
