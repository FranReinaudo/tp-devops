# ERRORES.md

**Trabajo Práctico 2026 — Parte 1: Dockerización y despliegue en AWS EC2**
Grupo 14 — *FinTech Nova*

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

| | Log | Por qué |
|---|---|---|
| Joaquín (Windows) | `running 00-databases.sh` | NTFS fabrica permisos `0777` al montar → el archivo quedó ejecutable |
| Consti (Linux) | `sourcing 00-databases.sh` | git lo tiene como `100644` → no ejecutable |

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

**Causa raíz:** **Docker busca el `.dockerignore` en la raíz del *contexto de build*, no al lado del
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
   de *su* contexto.

**Solución elegida: la opción 2** (commit `febd012`). Se reescribieron los `COPY` con rutas
relativas al servicio:

```diff
- COPY api-clientes/requirements.txt .
+ COPY requirements.txt .

- COPY db/init-scripts/ /docker-entrypoint-initdb.d/
+ COPY init-scripts/ /docker-entrypoint-initdb.d/
```

y los builds pasaron a usar la carpeta del servicio como contexto. Así quedó en el `deploy.sh`:

```bash
docker build --platform linux/amd64 -t "$image" -f "${directories[$index]}/Dockerfile" "${directories[$index]}"
```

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

**Diagnóstico:** el código de estado distingue las dos causas posibles. `curl -k -i` contra
`/api/clientes` devolvía **502**, lo que descartaba un problema de conexión a la base (ese habría
dado 500) y apuntaba a que NGINX no llegaba al contenedor.

**Causa raíz:** los upstreams del `nginx.conf` venían con los nombres del enunciado:
```nginx
set $upstream api-clientes:8080;
```
pero nuestros contenedores se llaman con el sufijo del grupo: `api-clientes-g14`. NGINX no podía
resolver el nombre y devolvía 502 en cada pedido.

**Solución:** alinear los cinco upstreams con los `container_name` del compose (commit `1cec70e`):
```nginx
set $upstream api-clientes-g14:8080;
```

**Por qué NGINX arrancaba igual:** el `nginx.conf` usa `resolver 127.0.0.11` junto con
`set $upstream`, lo que fuerza la resolución DNS **en cada pedido** en vez de al arrancar. Por eso
el contenedor levantaba normal y la interfaz cargaba, y solo fallaba al pedir `/api/...`. Con un
`proxy_pass` directo sin variable, NGINX se habría negado a arrancar y el problema habría sido
evidente desde el primer segundo.

**Lección:** cualquier nombre que aparezca en el `nginx.conf` tiene que coincidir **exactamente**
con el `container_name` (o el nombre del servicio) del `docker-compose.yml`. Es un acoplamiento
entre dos archivos que nada valida automáticamente.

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

**Quién:** Joaquín, 04/10

- **Push sin haber buildeado:** se intentó `docker push` de una imagen que no existía localmente.
  Hay que buildear y taguear primero.
- **Daemon caído:**
  ```
  failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine;
  check if the path is correct and if the daemon is running
  ```
  Docker Desktop no estaba corriendo.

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

De los ocho, **seis fallaron en silencio**: el build pasaba, el contenedor levantaba y los logs se
veían limpios, pero el comportamiento era incorrecto (el CRLF sourceado, el `.dockerignore`
ignorado, el `listen` sin `ssl`, el `ENTRYPOINT` con la capitalización mal, el 502 por nombres de
upstream, y el `USER app` inexistente).

Tres de ellos comparten exactamente el mismo mecanismo: **`docker build` no valida el resultado,
solo que las instrucciones se ejecuten.** El `ENTRYPOINT` con el nombre del DLL mal capitalizado,
el `USER` apuntando a un usuario que no existe y el `listen` sin `ssl` terminan todos en una imagen
construida sin una sola advertencia.

La conclusión práctica: **un build exitoso no prueba nada**. Lo único que prueba que algo funciona
es ejercitarlo y verificar la respuesta esperada — y probar también el caso que *debería* fallar.

---

## Cómo agregar una entrada

Para que el documento se mantenga consistente a medida que lo completamos entre todos:

**Numerá la entrada** con el siguiente número disponible y agregala al final, antes del apéndice.

**Incluí estos cinco campos.** El quinto es el que diferencia un glosario útil de una lista de
quejas:

1. **Quién / cuándo** — y en qué sistema operativo, si es relevante
2. **Síntoma** — el mensaje de error **textual**, copiado tal cual, no parafraseado
3. **Causa raíz** — no "estaba mal el archivo", sino *por qué* estaba mal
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
