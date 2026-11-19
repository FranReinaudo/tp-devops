# ERRORES.md

**Trabajo Práctico 2026 — Parte 1: Dockerización y despliegue en AWS EC2 · Parte 2: CI/CD con GitLab**

Las entradas 1 a 10 son de la Parte 1; de la 11 en adelante, de la Parte 2.
Grupo 14 — _FinTech Nova_

Glosario de los errores que se nos presentaron durante el desarrollo y cómo los resolvimos.
Cada entrada registra el síntoma textual, la causa raíz y la solución aplicada.

> 📝 **Documento colaborativo.** Si te topaste con un error que no está acá, agregalo siguiendo el
> formato descrito al final.

---

## 1. CRLF: el script de inicialización de la DB no se ejecutaba

**Quién / cuándo:** Joaquín, 04/10 (Windows + WSL)

**Síntoma:**

```
/docker-entrypoint-initdb.d/00-databases.sh: /bin/bash^M: bad interpreter: No such file or directory
```

Efecto visible: de las 5 bases, **solo se creaba `db_clientes`**.

**Cómo lo encontramos:** leyendo `docker logs`. El build pasaba sin errores, así que desde afuera
todo parecía correcto.

**Causa raíz:** `00-databases.sh` estaba guardado con fines de línea de Windows (CRLF = `\r\n`) en
vez de Unix (LF = `\n`). El shebang `#!/bin/bash` quedaba como `#!/bin/bash\r`, y el kernel buscaba
un intérprete llamado literalmente `/bin/bash\r`. El `^M` del error **es** ese `\r`.

**Por qué solo se creaba una base:** `db_clientes` la crea sola la imagen oficial de MariaDB a
partir de `MYSQL_DATABASE`. Las otras 4 dependían del script, que moría antes de ejecutarse.

**Solución:** convertir el archivo a LF y rebuildear. Y, para que no vuelva a pasar, se agregó un
`.gitattributes` en la raíz:

```
*.sh text eol=lf
```

Eso fuerza LF en el working tree de **cualquiera** que clone, sin importar su sistema operativo ni
su configuración local de `core.autocrlf`. Sin ese archivo, el arreglo vivía solo en la máquina de
quien lo hizo: un clone nuevo en Windows habría traído el archivo en CRLF otra vez.

### Hallazgo adicional: el mismo bug se ve distinto según la máquina

Comparando los logs de dos integrantes con el mismo repo y el mismo Dockerfile:

|                   | Log                        | Por qué                                                              |
| ----------------- | -------------------------- | -------------------------------------------------------------------- |
| Joaquín (Windows) | `running 00-databases.sh`  | NTFS fabrica permisos `0777` al montar → el archivo quedó ejecutable |
| Consti (Linux)    | `sourcing 00-databases.sh` | git lo tiene como `100644` → no ejecutable                           |

El entrypoint de MariaDB decide según el bit de ejecución:

```bash
if [ -x "$f" ]; then "$f"    # ejecutable     → lo CORRE, usa el shebang
else . "$f"                   # no ejecutable  → lo SOURCEA, ignora el shebang
```

Probado con scripts de prueba:

- Ejecutable + CRLF → `/bin/bash^M: bad interpreter` — **falla fuerte y claro**
- Sourceado + CRLF → `set: -: invalid option` **pero el script sigue corriendo**: `set -e` deja de
  funcionar en silencio y el script pierde su red de seguridad
- Una variable asignada con CRLF guarda el `\r` dentro del valor: `db_pagos\r` (invisible)

**Conclusión:** el error ruidoso fue el escenario afortunado. El camino silencioso es peor.

---

## 2. El `.env` entraba a la imagen pese a tener `.dockerignore`

**Quién / cuándo:** Joaquín, 05/10

**Síntoma:** los `.dockerignore` de cada servicio listaban `.env`, pero el archivo terminaba igual
dentro de la imagen. Ninguna advertencia, ningún error: el build pasaba limpio.

**Causa raíz:** **Docker busca el `.dockerignore` en la raíz del _contexto de build_, no al lado del
`Dockerfile`.** Los builds se hacían desde la raíz del repositorio:

```sh
docker build -t api-clientes-g14:1.0.0 -f api-clientes/Dockerfile .
                                                                  ↑ contexto = raíz
```

Con ese contexto, Docker buscaba un `.dockerignore` en la raíz del repositorio. Como no existía,
los `api-clientes/.dockerignore`, `db/.dockerignore`, etc. quedaban **ignorados en silencio**, y el
`COPY . .` arrastraba el `.env` con las credenciales reales a la imagen.

**Las dos salidas posibles:**

1. Un único `.dockerignore` en la raíz del repositorio, manteniendo el contexto en la raíz.
2. Cambiar el contexto a la carpeta de cada servicio, para que su `.dockerignore` quede en la raíz
   de _su_ contexto.

**Solución elegida: la opción 2** (commit `febd012`). Se reescribieron los `COPY` con rutas
relativas al servicio:

```diff
- COPY api-clientes/requirements.txt .
+ COPY requirements.txt .

- COPY db/init-scripts/ /docker-entrypoint-initdb.d/
+ COPY init-scripts/ /docker-entrypoint-initdb.d/
```

y los builds pasaron a usar la carpeta del servicio como contexto. Así quedó en el `deploy.py`:

```python
run(["docker", "build", "--platform", "linux/amd64", "-t", image,
     "-f", f"{directory}/Dockerfile", directory])
```

El último argumento es el contexto: `directory`, la carpeta del servicio, no la raíz.

**Verificación:** se comprobó que la imagen publicada ya no contuviera ningún `.env`:

```sh
$ docker run --rm -it --entrypoint sh <usuario>/api-clientes-g14:1.0.0 -c "find / -type f -name '.env*' 2>/dev/null"
(sin resultados)
```

**Consecuencia para el resto del proyecto:** la convención quedó fijada en "un contexto por
servicio". Si alguien vuelve a buildear desde la raíz, los siete `.dockerignore` dejan de aplicarse
sin que nada lo avise, y el `.env` vuelve a colarse. Es un acoplamiento entre el comando de build y
la ubicación de los archivos que ninguna herramienta valida.

---

## 3. `npm ci` fallaba por falta de `package-lock.json`

**Quién / cuándo:** detectado por Consti el 05/10; afectaba a todo el equipo salvo a quien lo
había generado localmente.

**Síntoma:** `docker build api-pagos` fallaba en

```dockerfile
COPY package.json package-lock.json .
```

```
failed to compute cache key: "/package-lock.json": not found
```

**Causa raíz:** el `.gitignore` de la raíz tenía `package-lock.json` en la línea 5, así que el
archivo nunca llegó al repositorio. A Tomás le funcionaba porque lo tenía generado localmente
(`npm install --package-lock-only`) y el `.dockerignore` no lo excluye, de modo que entraba al
build context desde su disco. En un clon limpio no existía.

**Por qué el lockfile importa:** fija las versiones exactas de todo el árbol de dependencias.
Es lo que garantiza que el build de cada integrante y el de la EC2 instalen exactamente lo mismo.
`npm ci` lo exige justamente por eso, a diferencia de `npm install`, que vuelve a resolver versiones.

**Solución:** quitar la línea del `.gitignore`, generar el lockfile y commitearlo. Commit `9f0eb5b`.

---

## 4. NGINX servía HTTP plano aunque el certificado estaba bien generado

**Quién:** Consti, 05/10, armando el Dockerfile de `web`

**Síntoma:** ninguno aparente. El contenedor arrancaba sin errores, los logs limpios, y
`curl http://localhost:8443/` devolvía **200 OK**. Parecía funcionar.

Solo se vio al probar las dos formas:

```
curl  http://localhost:8443/  → 200    ← responde en texto plano
curl -k https://localhost:8443/ → 000  ← TLS no funciona
```

Y los logs de NGINX dejaron la prueba:

```
"GET / HTTP/1.1" 200
"\x16\x03\x01\x06\x1C\x01\x00\x06\x18\x03\x03..." 400
```

Ese `\x16\x03\x01` es el handshake de TLS (`0x16` = record de handshake, `0x03 0x01` = versión).
NGINX recibió los bytes binarios del ClientHello, intentó parsearlos como texto HTTP y devolvió 400.

**Causa raíz:** faltaba el parámetro `ssl` en la directiva listen:

```nginx
listen       443;        ← mal: escucha, pero habla HTTP plano
listen       443 ssl;    ← bien
```

Las directivas `ssl_certificate` y `ssl_certificate_key` estaban correctas pero **quedaban
ignoradas**: sin `ssl` en el `listen` no hay nada que las use. NGINX no emite ninguna advertencia.

**Solución:** agregar `ssl` al `listen`.

**Cómo evitarlo:** probar siempre **las dos** formas. Que algo responda 200 no significa que
responda como uno espera. Un `curl http://` que funciona cuando debería fallar es tan informativo
como un `curl https://` que falla. Con el arreglo, los códigos se invierten:

```
HTTP  → 400   (NGINX rechaza texto plano en un puerto SSL)
HTTPS → 200
```

---

## 5. El contenedor de api-tarjetas buildeaba pero no arrancaba

**Síntoma:** el `docker build` pasaba sin problemas, pero el contenedor arrancaba y moría de
inmediato. En un `docker compose up -d` se ve como un contenedor reiniciándose en loop.

**Causa:** el `ENTRYPOINT` decía

```dockerfile
ENTRYPOINT ["dotnet", "apiTarjetas.dll"]
```

pero `ApiTarjetas.csproj` no define `<AssemblyName>`, así que `dotnet publish` genera el assembly
con el nombre del proyecto: **`ApiTarjetas.dll`**, con A mayúscula. Linux distingue mayúsculas y
minúsculas en los nombres de archivo, de modo que `apiTarjetas.dll` simplemente no existe.

**Por qué es traicionero:** el `ENTRYPOINT` no se valida durante el build. Docker reporta
`FINISHED` sin errores y el fallo aparece recién al ejecutar.

**Solución:** corregir la capitalización a `ApiTarjetas.dll`.

---

## 6. La interfaz cargaba pero no mostraba datos (502 en todos los `/api/`)

**Quién / cuándo:** Joaquín, 05-06/10

**Síntoma:** el navegador abría el panel correctamente, pero ninguna entidad mostraba datos. Por
`curl` directo a las APIs sí se veían los datos de la base.

**Cómo lo encontramos:** desde el propio contenedor web consultamos la API de facturas usando
su nombre real en la red Docker:

```sh
docker exec web-fintech-g14 wget -qO- http://api-facturas-g14:8080/facturas
```

El comando devolvía las facturas, pero el frontend no las mostraba. Eso confirmó que la API de
facturas y su acceso a la DB funcionaban para esa consulta, y que el contenedor web podía llegar
a ella usando `api-facturas-g14`. La prueba accedía directamente a la API, sin pasar por las
reglas `location` de NGINX: el problema estaba en la configuración del proxy que usaba el frontend.

Además, `curl -k -i` contra `/api/clientes` devolvía **502**, lo que apuntaba a un fallo entre
NGINX y el upstream. El código 502 por sí solo no identifica la causa exacta; la comparación
entre el acceso directo y la configuración permitió encontrar los nombres incorrectos.

**Causa raíz:** los upstreams del `nginx.conf` venían con los nombres del enunciado:

```nginx
set $upstream api-clientes:8080;
```

pero nuestros contenedores se llaman con el sufijo del grupo: `api-clientes-g14`. NGINX no podía
resolver el nombre y devolvía 502 en cada pedido.

**Solución aplicada:** alinear los cinco upstreams con los nombres de los servicios/contenedores
del Compose, incluyendo el sufijo `-g14` (commit `1cec70e`):

```nginx
set $upstream api-clientes-g14:8080;
set $upstream api-facturas-g14:8080;
```

Cada línea corresponde al bloque `location` de su API; el mismo ajuste se aplicó a pagos,
transacciones y tarjetas. La captura tomada durante la corrección muestra los upstreams de
clientes y pagos ya con el sufijo `-g14`; el `listen 8443 ssl` corresponde a esa configuración
histórica, no necesariamente al puerto del despliegue actual.

**Por qué NGINX arrancaba igual:** el `nginx.conf` usa `resolver 127.0.0.11` junto con
`set $upstream`, lo que fuerza la resolución DNS **en cada pedido** en vez de al arrancar. Por eso
el contenedor levantaba normal y la interfaz cargaba, y solo fallaba al pedir `/api/...`. Con un
`proxy_pass` directo sin variable, NGINX se habría negado a arrancar y el problema habría sido
evidente desde el primer segundo.

**Cómo evitarlo a futuro:** comprobar que cada nombre de upstream se pueda resolver en la red
compartida de Docker y coincida con el nombre del servicio, del contenedor o un alias configurado
en Compose. Probar tanto la API directamente desde web como la ruta pública HTTPS `/api/...`:
que funcione la primera no garantiza que el proxy esté bien configurado. Revisar los cinco
upstreams cada vez que se renombren los servicios.

---

## 7. `USER app` sin crear el usuario: el contenedor no arrancaba

**Quién / cuándo:** detectado por Consti el 12/10, al revisar los Dockerfile tras el cambio a
usuarios no-root.

**Estado:** resuelto y verificado el 12/10.

**Síntoma:** el `docker build` termina en `FINISHED` sin una sola advertencia, pero el contenedor
no llega a ejecutarse:

```
docker: Error response from daemon: unable to find user app: no matching entries in passwd file
```

**Causa raíz:** `api-transacciones/Dockerfile` declara `USER app`, pero nunca crea ese usuario y la
imagen base `alpine:3.20` no lo incluye.

El contraste con `api-tarjetas` explica por qué el mismo `USER app` funciona allí:

```sh
$ docker run --rm --user root --entrypoint sh transacciones-test -c "getent passwd app"
NO EXISTE                                    # alpine:3.20

$ docker run --rm --entrypoint sh mcr.microsoft.com/dotnet/aspnet:8.0 -c "getent passwd app"
app:x:1654:1654::/home/app:/bin/sh           # aspnet:8.0 ya lo trae
```

**Por qué el build no lo detecta:** la instrucción `USER` no se valida durante la construcción.
Docker intenta cambiar de usuario recién al lanzar el proceso, y ahí falla.

**Solución:** crear el grupo y el usuario antes del `USER app`. En Alpine las herramientas son
`addgroup` y `adduser` (BusyBox), **no** `groupadd`/`useradd` como en `api-clientes` y
`api-facturas`, que están basados en Debian/Ubuntu y por eso sí funcionan.

**Impacto si no se hubiera corregido:** `/api/transacciones` habría devuelto 502, porque el
contenedor nunca llega a escuchar y NGINX no encuentra el upstream.

### Segundo error, al aplicar el arreglo: la etapa equivocada

El primer intento agregó el `RUN addgroup`/`adduser` **antes** del segundo `FROM`, es decir al final
de la etapa de compilación. El build pasó sin errores pero el problema seguía igual, porque esa
etapa se descarta entera.

La salida del build lo indicaba:

```
=> [build 7/7]   RUN addgroup -g 10001 app && adduser ...     ← cayó en la etapa "build"
=> CACHED [stage-1 4/4] COPY --from=build ...                 ← stage-1 sin cambios, 4 pasos
```

Tras moverlo debajo del `FROM alpine:3.20`:

```
=> [stage-1 4/5] RUN addgroup -g 10001 app && adduser ...     ← ahora sí, y stage-1 pasó a 5 pasos
```

**Regla:** en un Dockerfile multistage, cada instrucción pertenece a la etapa del `FROM` que tiene
más arriba. Solo lo posterior al último `FROM` llega a la imagen final, más lo que se traiga
explícitamente con `COPY --from=`. El prefijo `[etapa n/total]` de la salida del build es la
herramienta para diagnosticarlo.

**Verificación final:**

```sh
$ docker exec tr-ok ps -o user,pid,comm
USER     PID   COMMAND
app        1   api-transaccion

$ docker exec tr-ok wget -qO- http://localhost:8080/transacciones
[{"id":1,"origen_ip":"8.8.8.8","pais":"","monto":3000,"tipo":"compra"}, ...]
```

---

## 8. Errores con Docker Hub y Docker Desktop

**Quién / cuándo:** Joaquín Acosta, 04/10/2026 a las 19:57 (PowerShell en Windows).

**Síntoma:** el login en Docker Hub terminó correctamente, pero al intentar etiquetar la imagen
de la DB para publicarla falló la conexión con Docker Desktop. La salida registrada fue:

```text
Waiting for authentication in the browser…
Login Succeeded
```

```powershell
docker tag db-fintech-g14:1.0.0 joaquinacosta/db-fintech-g14:1.0.0
```

```text
failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.
```

Además, se anotó que todavía no se había hecho el build de la imagen antes de intentar
publicarla. No se conservó una salida separada de Docker para esa falta de imagen local.

**Causa raíz:** había dos requisitos independientes sin resolver:

- El motor Linux de Docker Desktop no estaba disponible para la CLI. El pipe que aparece
  en el error es la vía local de comunicación con ese motor; sin ella, `docker tag` no
  puede consultar ni etiquetar las imágenes. El mensaje por sí solo no distingue entre
  Docker Desktop cerrado, motor aún iniciándose u otro problema de disponibilidad.
- Faltaba construir la imagen local. `docker tag` solo asigna otra referencia a una imagen
  existente; no ejecuta el Dockerfile. Tampoco `docker push` construye una imagen.

`Login Succeeded` solo confirma la autenticación en Docker Hub: no demuestra que el motor
local esté disponible ni que la imagen exista. El error textual registrado corresponde
al acceso al motor, no a la ausencia de un build.

**Solución aplicada:** se identificó la necesidad de tener Docker Desktop funcionando y
construir la imagen antes de publicarla. No quedó registrada la secuencia final ejecutada
ni su verificación; el procedimiento para resolver ambos requisitos es:

```powershell
docker info
docker build -t joaquinacosta/db-fintech-g14:1.0.0 db
docker image inspect joaquinacosta/db-fintech-g14:1.0.0 --format '{{.Id}}'
docker push joaquinacosta/db-fintech-g14:1.0.0
```

Primero hay que iniciar Docker Desktop en modo contenedores Linux y esperar a que
`docker info` responda correctamente. Después, continuar solo si cada comando termina
sin errores. Construir directamente con el nombre completo evita necesitar un `docker tag`
adicional. El tag `1.0.0` de este ejemplo corresponde al incidente original.

**Cómo evitarlo a futuro:** comprobar el motor con `docker info` antes de trabajar y seguir
el orden build → verificación de imagen local → push. No confundir el inicio de sesión
en Docker Hub con el arranque de Docker Desktop ni con la construcción de la imagen.

---

## 9. Conflicto de nombre al levantar la DB con Docker Compose

**Quién / cuándo:** Joaquín, en PowerShell sobre Windows. Fecha no registrada.

**Síntoma:** al ejecutar `docker compose up -d`, Docker creó recursos del proyecto,
pero no pudo crear el contenedor de la base de datos. El mensaje fue:

```text
Error response from daemon: Conflict. The container name "/db-fintech-g14" is already in use by container "762717e252e7a29322547ce000f9ef11c1515023df36c1f5106ce5f5e39838b6". You have to remove (or rename) that container to be able to reuse that name.
```

**Causa raíz:** el Compose declara `container_name: db-fintech-g14`, pero ese nombre
ya estaba asignado a otro contenedor en el mismo daemon de Docker. Los nombres de
contenedor son únicos, incluso si el contenedor anterior está detenido. Compose no
adopta automáticamente un contenedor ajeno a la identidad del servicio/proyecto
que está levantando. El mensaje confirma la colisión, pero no permite determinar
si el contenedor anterior se creó manualmente o desde otro proyecto Compose.

**Solución aplicada:** detuvimos el contenedor anterior, lo eliminamos para liberar
el nombre `db-fintech-g14` y volvimos a levantar el stack con Docker Compose.
La secuencia equivalente por consola es:

```powershell
docker stop db-fintech-g14
docker rm db-fintech-g14
docker compose up -d
```

Detenerlo por sí solo no alcanzaba: el contenedor detenido seguía reservando el
nombre. Al eliminarlo, Compose pudo crear el nuevo contenedor sin la colisión.
`docker rm` sin `-v` no elimina los volúmenes asociados, aunque los datos que estuvieran
solo en la capa escribible del contenedor sí se pierden. Para reutilizar los datos de
MariaDB, el nuevo contenedor debe montar el mismo volumen. No es necesario usar
`docker compose down -v` para resolver este conflicto.

**Cómo evitarlo a futuro:** administrar el stack con el mismo proyecto Compose y
evitar crear contenedores manuales con los mismos nombres. Para actualizar un stack
ya administrado por Compose, usar `docker compose up -d` o `--force-recreate` en ese
proyecto. Si se necesitan varias copias simultáneas, evitar `container_name` fijos
compartidos: cambiar solo el nombre del proyecto no elimina esa colisión.

---

## 10. Las APIs usaban el puerto publicado del host para conectarse a MariaDB

**Quién / cuándo:** Joaquín Acosta, 05/10/2026 a las 14:11 (Windows y contenedores Docker).

**Síntoma:** las APIs tenían configurado `DB_PORT=33306` para conectarse a la base de datos.
No se conservó un mensaje textual del error de conexión. La anotación original fue:

> En las variables de entorno de los contenedores de las api, al DB_PORT le asignabamos el
> valor del 33306, esto es incorrecto, ya que las api estan en la misma network que la base
> de datos, ellas internamente se comunican con 3306. El 33306 es por si me quiero comunicar
> desde windows

**Causa raíz:** se confundió el puerto publicado en Windows con el puerto donde MariaDB
escucha dentro del contenedor. En un mapeo `33306:3306`, el primer número es el puerto del
host y el segundo es el puerto del contenedor. Las APIs, al conectarse directamente a
`db-fintech-g14` en la red compartida de Docker, deben usar `3306`; publicar un puerto no
cambia el puerto en el que escucha MariaDB.

**Solución aplicada:** corregir la configuración de conexión de las APIs para usar el nombre
de la DB y su puerto interno:

```env
DB_HOST=db-fintech-g14
DB_PORT=3306
```

Los contenedores deben recrearse para tomar los cambios de sus archivos `env_file`; un
simple reinicio no recarga esas variables.

| Origen de la conexión                               | Destino          | Puerto  |
| --------------------------------------------------- | ---------------- | ------- |
| API en la misma red Docker                          | `db-fintech-g14` | `3306`  |
| Cliente en Windows, si existe el mapeo `33306:3306` | `localhost`      | `33306` |

El acceso desde Windows describe la configuración local de ese momento. No implica que
deba publicarse MariaDB en el despliegue final: para el TP solo web publica el puerto HTTPS,
y las APIs acceden a MariaDB por la red interna.

**Cómo evitarlo a futuro:** distinguir siempre `PUERTO_HOST:PUERTO_CONTENEDOR`. Para la
comunicación entre servicios de la misma red, usar el nombre del servicio/contenedor y el
puerto interno. Reservar el puerto publicado para conexiones desde fuera de esa red y no
publicar la DB cuando solo necesitan acceder a ella las APIs.

---

## 11. El registro de imágenes de GitLab no estaba disponible para el proyecto

**Quién / cuándo:** Joaquín, 17/11 (rama `feature/tp2`, commit `c13d0e0`)

**Síntoma:** el job de prueba `consultar_registry` imprimió:

```
Registry: registry-alumnos.labsis.frc.utn.edu.ar:8443
Ruta de imágenes: NO DEFINIDA
```

Al abrir el registro del proyecto en el navegador, la respuesta fue `404`, y la opción *Container
Registry* no figuraba en la configuración del proyecto. Además, durante el sprint el GitLab del
laboratorio estuvo dos días fuera de servicio.

**Causa raíz:** GitLab solo define `CI_REGISTRY_IMAGE` cuando el Container Registry está habilitado
para el proyecto. `CI_REGISTRY` sí aparecía porque es una variable de la instancia: que exista no
significa que el proyecto pueda publicar imágenes. El registro no estaba habilitado para nuestro
proyecto.

**Solución aplicada:** publicar en Docker Hub, con las mismas cuentas y repositorios de la Parte 1.
Lo acordamos con la cátedra para el despliegue en AWS. Los tokens están en variables protegidas y
enmascaradas, y el push solo ocurre desde ramas protegidas (commit `98cd5ca`).

**Cómo evitarlo a futuro:** comprobar la infraestructura con un job mínimo antes de diseñar el
pipeline sobre ella. Este job de dos líneas evitó que construyéramos la publicación contra un
registro que no existía. Para saber si un proyecto tiene registro, mirar `CI_REGISTRY_IMAGE`, no
`CI_REGISTRY`.

---

## 12. Las imágenes de Facturas y DB no pasaban de un job a otro como artifacts

**Quién / cuándo:** Tomás, 18/11 (pipeline del commit `2460730`)

**Síntoma:** las siete imágenes se construían correctamente, pero la subida del artifact fallaba
en `db` y `api-facturas`:

```
502 Bad Gateway
FATAL: invalid argument
```

Los otros cinco servicios recibían `201 Created`. Reintentar los jobs no lo resolvía.

**Causa raíz:** el diseño inicial separaba construir, escanear y publicar en jobs distintos. Para
pasar la imagen de uno a otro, se exportaba con `docker save`, se comprimía y se subía como
artifact al GitLab. Las imágenes de Facturas y DB son las más pesadas (unos 500 y 700 MB sin
comprimir) y su transferencia tardaba tanto que se cortaba por tiempo. El problema no estaba en el
build, sino en hacer depender el pipeline de mover cientos de megas a través de un servidor
compartido.

**Solución aplicada:** un único job por servicio, `construir-escanear-publicar` (con
`ci/image.sh`), que construye, escanea con Trivy y publica la misma imagen sin que salga del
runner. Como artifacts solo quedan los reportes (commit `98cd5ca`). Ganamos además una garantía:
se publica exactamente la imagen que se escaneó, sin reconstruirla.

**Cómo evitarlo a futuro:** no usar artifacts para transportar imágenes. Si hace falta separar
etapas, usar un registro como paso intermedio y promover la imagen por digest. Y al probar un
diseño nuevo, empezar por la imagen más pesada, no por la más liviana.

---

## 13. En la primera corrida completa, Trivy frenó seis de las siete imágenes

**Quién / cuándo:** Tomás, 18/11 (pipeline del commit `98cd5ca`)

**Síntoma:** seis jobs `construir-escanear-publicar` terminaron en rojo con:

```
Publicacion bloqueada: vulnerabilidades CRITICAL o error al evaluar el reporte.
```

Solo `web` se publicó. Las imágenes se construían bien: el corte venía del control.

**Causa raíz:** versiones con vulnerabilidades críticas conocidas. Ninguna era nueva: el escaneo
manual de la Parte 1 ya las había encontrado, pero no bloqueaba nada. El pipeline las convirtió en
un corte.

| Imagen | Origen de la vulnerabilidad | Corrección |
| --- | --- | --- |
| `api-facturas` | 9 críticas en Tomcat embebido y Spring Web MVC, una de ellas de ejecución remota de código | Spring Boot 3.3.4 → 4.0.9, con una prueba HTTP que corre en el build (`mvn clean verify`) |
| `api-clientes` | PyMySQL 1.1.0 (inyección SQL) | PyMySQL 1.1.1 |
| `api-transacciones` | Biblioteca estándar de Go 1.22, compilada dentro del binario | Imagen de compilación `golang:1.26-alpine3.23` y base `alpine:3.23` |
| `db` | gosu de la imagen oficial, compilado con Go 1.24.6 | Recompilar gosu con Go 1.26 (ver entrada 14) |
| `api-pagos` | zlib de Debian bookworm, sin parche (`will_not_fix`) | Base `node:24-trixie-slim` |
| `api-tarjetas` | La misma zlib | Variantes `8.0-noble` (Ubuntu) del SDK y del runtime |

**Solución aplicada:** actualizar cada versión sin agregar excepciones al escáner (commits
`18b7489` y `54b6625`). En el pipeline #17376 las siete imágenes pasaron el control y se
publicaron.

**Cómo evitarlo a futuro:** escanear desde el primer pipeline, no al final. Cuando una
vulnerabilidad no tiene parche en una imagen base, buscar otra variante oficial antes de aceptar una
excepción. Y recordar que cambiar la imagen final no actualiza lo que quedó compilado dentro de un
binario: en Go hay que actualizar la imagen de compilación.

---

## 14. La prueba de gosu fallaba durante el build de la DB

**Quién / cuándo:** Tomás, 18/11 (corrección en el commit `54b6625`)

**Síntoma:** la recompilación de gosu terminaba bien (el log confirmaba gosu 1.19 con Go 1.26.11),
pero la prueba agregada en el `Dockerfile` fallaba:

```
error: failed switching to 'mysql': operation not permitted
```

El build no llegaba al escaneo.

**Causa raíz:** la imagen oficial `mariadb:11.8.9-ubi9` termina con `USER mysql`, y nuestro `FROM`
hereda ese usuario. La prueba `gosu mysql id -u` corría como `mysql`, y un usuario sin privilegios no
puede cambiar de UID ni de grupos. gosu funcionaba: la prueba se ejecutaba con un usuario distinto
del que suponíamos. Es el mismo mecanismo de la entrada 7 visto desde el otro lado: allá el usuario
no existía; acá el usuario heredado no era el que creíamos.

**Solución aplicada:** `USER root` solo para copiar y probar gosu, y `USER mysql` al final para
restaurar el usuario de la imagen oficial, con una comprobación de que el UID final es el de
`mysql`. Verificado en el pipeline #17376.

**Cómo evitarlo a futuro:** antes de agregar instrucciones sobre una imagen oficial, mirar con qué
usuario termina:

```bash
docker inspect --format '{{.Config.User}}' <imagen>
```

---

## 15. Los controles previos frenaron el pipeline por dos Dockerfiles

**Quién / cuándo:** Tomás, 18/11 (pipeline #17348, commit `c669bbc`)

**Síntoma:** el job `sast` terminó en rojo (Semgrep salió con código 3) y, como los controles son
requisito de las imágenes, los siete jobs `construir-escanear-publicar` quedaron en `Skipped`. El
log del job no mostraba el motivo: recién en `reports/controles/sast/semgrep.json` aparecía un error
`PartialParsing` sobre las instrucciones `RUN` de `api-clientes/Dockerfile`.

**Causa raíz:** Semgrep no pudo interpretar completo ese `Dockerfile`, que tenía las `RUN` en
formato shell (una de ellas encadenada con `&&` en varias líneas). Con `--strict`, un archivo que no
se puede analizar del todo cuenta como error: preferimos que el control corte antes que dé verde sin
haber leído el archivo. La imagen se construía perfectamente; el problema era del analizador, no de
Docker.

**Solución aplicada:** reescribir esas `RUN` en formato exec (JSON), con los mismos comandos y el
mismo usuario final. Además, el job ahora imprime en el log los errores del reporte, para no tener
que abrir el JSON (commit `75593d8`). No se desactivó `--strict` ni se excluyó el archivo.

### Segundo hallazgo: Hadolint y el `COPY` de Pagos

Al correr Hadolint sobre los siete `Dockerfile`:

```
api-pagos/Dockerfile:5 DL3021 error: COPY with more than 2 arguments requires the last argument to end with /
```

`COPY package.json package-lock.json .` funcionaba en Docker, pero con varios orígenes el destino
tiene que declararse explícitamente como directorio. Se cambió a `./`. Las dos advertencias
**DL3018** (paquetes `apk` sin versión fijada en web y transacciones) quedaron como informativas: no
bloquean.

**Cómo evitarlo a futuro:** correr Hadolint y Semgrep localmente antes de pushear y preferir el
formato exec en las `RUN`. El riesgo reapareció al integrar la versión multietapa de Clientes desde
`feature/tp2`, que traía una `RUN` encadenada con `&&`: al unirla en `main` (commit `e46a6c2`) se
llevaron todas sus `RUN` al formato exec, así que el control no vuelve a cortar por este motivo.

---

## Apéndice: falsas alarmas (mensajes que parecen errores y no lo son)

Documentarlas tiene el mismo valor que documentar los errores: evitan que alguien del equipo
pierda una hora persiguiendo algo que no está roto.

### Warning de io_uring en los logs de MariaDB

```
[Warning] mariadbd: io_uring_queue_init() failed with EPERM: sysctl kernel.io_uring_disabled
has the value 2 ... create_uring failed: falling back to libaio
```

MariaDB no puede usar `io_uring` por una restricción del kernel (habitual en WSL y Docker Desktop)
y **usa `libaio` en su lugar**. Funciona perfectamente. No investigar.

### "Shutdown complete" en medio de un arranque exitoso

La imagen de MariaDB arranca en **dos fases** a propósito:

1. Levanta un **servidor temporal** que solo escucha por socket Unix (`port: 0`), para correr los
   init-scripts sin que nadie pueda conectarse a una base a medio construir.
2. Ejecuta los scripts (crea las 5 bases y las tablas).
3. **Apaga** el servidor temporal de forma limpia → de ahí el `Normal shutdown` / `Shutdown complete`.
4. Arranca el **servidor real** como proceso `1`, ahora sí en red:
   `Server socket created on IP: '0.0.0.0', port: '3306'`.

La línea que confirma que está vivo es la última: `ready for connections` con `port: 3306`.

### 502 en `/api/...` cuando solo está levantado `web`

Es el comportamiento esperado: significa que NGINX **sí** está proxeando y no encuentra el
upstream porque las APIs no están corriendo. Si el proxy no estuviera configurado, el error sería
**404** (NGINX buscaría un archivo llamado `/api/clientes`). El 502 confirma que el reverse proxy
funciona.

---

## Patrón que atraviesa casi todos estos errores

De las primeras ocho entradas, **seis fallaron en silencio**: el build pasaba, el contenedor levantaba y los logs se
veían limpios, pero el comportamiento era incorrecto (el CRLF sourceado, el `.dockerignore`
ignorado, el `listen` sin `ssl`, el `ENTRYPOINT` con la capitalización mal, el 502 por nombres de
upstream, y el `USER app` inexistente).

Tres de ellos comparten exactamente el mismo mecanismo: **`docker build` no valida el resultado,
solo que las instrucciones se ejecuten.** El `ENTRYPOINT` con el nombre del DLL mal capitalizado,
el `USER` apuntando a un usuario que no existe y el `listen` sin `ssl` terminan todos en una imagen
construida sin una sola advertencia.

La conclusión práctica: **un build exitoso no prueba nada**. Lo único que prueba que algo funciona
es ejercitarlo y verificar la respuesta esperada — y probar también el caso que _debería_ fallar.

En la Parte 2 el patrón se invierte. Tres de las cinco entradas nuevas (13, 14 y 15) son el
pipeline haciendo su trabajo: problemas que antes habrían pasado en silencio, como vulnerabilidades
conocidas, una prueba de usuario mal planteada o un Dockerfile que el analizador no podía leer,
ahora cortan **antes** de publicar. Las vulnerabilidades de la entrada 13 ya estaban en la Parte 1;
lo único que cambió es que ahora frenan la entrega.

---

## Cómo agregar una entrada

Para que el documento se mantenga consistente a medida que lo completamos entre todos:

**Numerá la entrada** con el siguiente número disponible y agregala al final, antes del apéndice.

**Incluí estos cinco campos.** El quinto es el que diferencia un glosario útil de una lista de
quejas:

1. **Quién / cuándo** — y en qué sistema operativo, si es relevante
2. **Síntoma** — el mensaje de error **textual**, copiado tal cual, no parafraseado
3. **Causa raíz** — no "estaba mal el archivo", sino _por qué_ estaba mal
4. **Solución aplicada** — con el commit si corresponde
5. **Cómo evitarlo a futuro**

**Qué entra y qué no.** Este documento registra problemas de los que se aprendió algo: fallas de
configuración, de arquitectura, de entorno o de concepto. Los errores de tipeo y de copiar y pegar
se resuelven solos y no aportan nada al leerlos después.

**Si es una falsa alarma** —un mensaje que parece un error y no lo es— va al apéndice, no a la
lista numerada. Documentarlas evita que alguien pierda una hora persiguiendo algo que no está roto.

**Si cambia la conclusión de una entrada existente**, actualizala en vez de agregar una nueva. Por
ejemplo, la entrada 2 documenta la resolución que finalmente adoptamos, que no fue la que
discutimos el primer día.
