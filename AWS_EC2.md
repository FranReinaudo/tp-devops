# Evidencia de la configuración de AWS EC2

Este documento registra dos sesiones del sandbox de AWS Academy:

| Sesión | Fecha | Cómo se desplegó | Secciones |
| --- | --- | --- | --- |
| **Última sesión: pipeline completo (Parte 2)** | **19 de noviembre de 2026** | Job `desplegar-ec2` del pipeline [#17376](https://labsys.frc.utn.edu.ar/gitlab/desarrollo-y-operaciones-devops/tps-2026/grupo-14/tp-1-devops/-/pipelines/17376) | 1 a 6 |
| Sesión de la Parte 1 | 11 de octubre de 2026 | `deploy.py` ejecutado desde una PC | 7 |

Cada sesión del sandbox entrega recursos nuevos: cambian la IP, los identificadores de la
instancia y del Security Group, y en este caso también la VPC. Por eso los datos de una sesión
no sirven para la siguiente, y las capturas son la evidencia de cada una.

## 1. Instancia de la última sesión

El **19 de noviembre de 2026** creamos la instancia con [`create_ec2.py`](create_ec2.py) y el
pipeline #17376 (commit `bc5637c`, rama `feat/tomi`) desplegó en ella la aplicación de punta a
punta. Quedó accesible en **[https://13.218.238.98/](https://13.218.238.98/)**, por el puerto
HTTPS estándar **443**, en la región **us-east-1 (Norte de Virginia)**.

| Dato | Valor |
| --- | --- |
| Nombre de la instancia | `tp1-g14-918e4385` |
| ID de instancia | `i-0eea02e0997a84170` |
| Hora de lanzamiento | 19/11/2026 00:54:19 (GMT-3) |
| Tipo de instancia | `t3.medium` |
| Estado en la captura | En ejecución, 3/3 comprobaciones de estado aprobadas |
| Zona de disponibilidad | `us-east-1a` |
| IPv4 pública | `13.218.238.98` (asignada automáticamente; sin Elastic IP) |
| DNS público | `ec2-13-218-238-98.compute-1.amazonaws.com` |
| IPv4 privada | `10.0.1.11` |
| DNS privado | `ip-10-0-1-11.ec2.internal` |
| VPC | `vpc-0302b82fbfe735602` |
| Security Group | `sg-0bf229e407e326402` (`tp1-g14-918e4385`) |
| Rol de IAM | Ninguno |
| Sistema operativo | Ubuntu Server 26.04, x86_64 / amd64 |
| Disco raíz | gp3 de 20 GiB, eliminado al terminar la instancia |
| ID de AMI y par de claves | No visibles en las capturas de esta sesión |

**Sistema operativo y disco.** No aparecen en las capturas, pero los fija el código:
`create_ec2.py` busca la AMI oficial más reciente que cumpla
`ubuntu/images/hvm-ssd-gp3/ubuntu-resolute-26.04-amd64-server-*` y lanza la `t3.medium` con un
volumen gp3 de 20 GiB. Además, el job de despliegue comprueba que el sistema sea Ubuntu 26.04
antes de instalar nada (paso 1 de la sección 4.2).

**El nombre de la instancia y el del Security Group coinciden.** Los dos salen del mismo
identificador de ejecución de `create_ec2.py` (`tp1-g14-` más ocho caracteres). Eso permite
reanudar el script sin duplicar recursos si el sandbox corta la sesión.

**Instancias de la sesión.** `Bastion Host` y `Lab Instance` son propias del Learner Lab; la
nuestra es `tp1-g14-918e4385`:

![Listado de instancias EC2 con tp1-g14-918e4385 en ejecución, t3.medium en us-east-1a e IP 13.218.238.98](docs/e2-evidencias/03-ec2-instancias.jpeg)

**Detalle de la instancia, con IP pública y privada, DNS y VPC:**

![Resumen de la instancia i-0eea02e0997a84170 con su IP pública, IP privada, DNS y VPC](docs/e2-evidencias/04-ec2-detalle-instancia.jpeg)

## 2. VPC y subred

| Recurso | Configuración en la última sesión |
| --- | --- |
| VPC | `vpc-0302b82fbfe735602`, distinta de la `Lab VPC` de la sesión de octubre |
| Subred | Subred pública del laboratorio; la IP privada `10.0.1.11` corresponde al rango `10.0.1.0/24` que documentamos en la sesión de octubre. El ID de subred no quedó en las capturas |
| Zona de disponibilidad | `us-east-1a` |
| Salida a Internet | Ruta `0.0.0.0/0` hacia un Internet Gateway, verificada por `create_ec2.py` antes de lanzar la instancia |

`create_ec2.py` no lanza la instancia si la tabla de rutas de la subred (o, en su defecto, la
principal de la VPC) no tiene una ruta activa hacia un Internet Gateway. La IP pública se asigna
con `--associate-public-ip-address`, sin depender de la configuración de la subred.

Las capturas de la subred, la tabla de rutas y el Internet Gateway son de la sesión de octubre
(sección 7.2). La topología es la misma; cambian los identificadores.

## 3. Security Group

La instancia tiene asociado el Security Group **`sg-0bf229e407e326402`**, llamado
**`tp1-g14-918e4385`**.

### Reglas de entrada

| ID de la regla | Uso | Protocolo | Puerto | Origen |
| --- | --- | --- | --- | --- |
| `sgr-01ac8d3ef9c048a92` | SSH | TCP | 22 | `200.10.191.20/32` |
| `sgr-0eef9bd1f01539418` | SSH | TCP | 22 | `181.0.169.116/32` |
| `sgr-03d63faba09daba3d` | HTTPS | TCP | 443 | `0.0.0.0/0` |

**Qué cambió respecto de la Parte 1: el 22 tiene ahora dos orígenes.** En la Parte 1 desplegaba
una PC, así que alcanzaba con su IP. En esta sesión despliega GitLab, así que también tiene que
entrar la IP pública de salida del runner `runner-without-dind`. `create_ec2.py` crea una regla
con `--ssh-cidr` (administración) y otra con `--runner-ssh-cidr` (runner). Las dos son IPv4
públicas `/32`: el script rechaza cualquier rango más amplio. La captura no indica cuál de las
dos IP corresponde a cada uso. La IP del runner se obtiene con el job manual
`diagnostico-red-runner` del pipeline.

**El puerto TCP 80 está cerrado:** no hay ninguna regla que lo permita. Tampoco hay reglas para
8080, 3306 ni 8443. Las APIs y la base de datos se comunican dentro de la red de Docker, y solo el
servicio web publica un puerto en la instancia (`443:443` en
[docker-compose.yml](docker-compose.yml)).

![Reglas de entrada del Security Group tp1-g14-918e4385: SSH desde dos IP /32 y HTTPS 443 abierto](docs/e2-evidencias/05-security-group-entrada.jpeg)

### Reglas de salida

No tomamos captura de la salida en esta sesión. `create_ec2.py` crea el Security Group y solo
configura reglas de **entrada**, así que la salida es la predeterminada de AWS: todo el tráfico
hacia `0.0.0.0/0`. Esa salida permite instalar paquetes de Ubuntu y Docker, descargar las imágenes
de Docker Hub y consultar las APIs externas de tipo de cambio y geolocalización. La captura de
la regla equivalente de la sesión de octubre está en la sección 7.3.

## 4. Conexión SSH y despliegue desde GitLab CI

### 4.1. Conexión

En esta sesión **la conexión SSH la abrió el runner de GitLab**, no una PC. El job
`desplegar-ec2` ejecuta [`ci/deploy_ec2.py`](ci/deploy_ec2.py), que se conecta como
**`ubuntu`** a la IP indicada en la variable `EC2_HOST`:

| Elemento | Origen |
| --- | --- |
| Clave privada | Variable *File* protegida `SSH_PRIVATE_KEY`, copiada a un directorio temporal con permisos `600` |
| Verificación del host | Variable *File* `SSH_KNOWN_HOSTS`, con la clave pública del servidor verificada por fuera del job. SSH corre con `StrictHostKeyChecking=yes`: si la clave no coincide, no se conecta |
| Otras opciones | `BatchMode=yes` (nunca pide contraseña), `IdentitiesOnly=yes`, `ConnectTimeout=15` |

Para una sesión nueva hay que actualizar `EC2_HOST`, `SSH_PRIVATE_KEY` y `SSH_KNOWN_HOSTS`, porque
cambian la IP, el par de claves y la clave de host. El procedimiento está en
[`docs/DESPLIEGUE_CI.md`](docs/DESPLIEGUE_CI.md).

Para revisar la instancia a mano, el integrante que administra entra desde la IP autorizada:

```powershell
ssh -i "RUTA\A\LA\CLAVE.pem" ubuntu@13.218.238.98
```

### 4.2. Preparación de la instancia

El job reutiliza la instalación de [`deploy.py`](deploy.py), la misma de la Parte 1:

1. Comprueba que el sistema sea Ubuntu 26.04 y que `ubuntu` pueda usar `sudo` sin contraseña.
2. Si Docker o el plugin de Compose faltan, agrega el repositorio oficial de Docker e instala
   `docker-ce`, `docker-ce-cli`, `containerd.io`, `docker-buildx-plugin` y
   `docker-compose-plugin`.
3. Habilita e inicia Docker con `sudo systemctl enable --now docker`.
4. Crea `~/tp1-devops` con permisos `700`.

### 4.3. Qué se envía a la instancia

Un único paquete, descomprimido con `umask 077`, con **solo** lo necesario:

| Archivo | Contenido |
| --- | --- |
| `docker-compose.yml` | El Compose del repositorio, sin cambios |
| `compose.images.json` | Override que fija cada servicio a `repositorio@sha256:...`, el digest publicado por el mismo pipeline |
| `.env` | Interpolación: las dos cuentas de Docker Hub y el SHA del commit como versión de las siete imágenes |
| `db/.env` y los cinco `api-*/.env` | Contenido de las variables *File* protegidas `DB_ENV`, `API_CLIENTES_ENV`, etc. |

Los scripts de inicialización de la base ya no se envían, porque están dentro de la imagen de `db`.

### 4.4. Descarga y arranque

A diferencia de la Parte 1, **en esta sesión la instancia sí ejecutó `docker login`**. Lo hace con
un token de Docker Hub de **solo lectura** (`DOCKERHUB_PULL_TOKEN`), distinto de los tokens de
escritura que usa el build, que nunca llegan a la EC2. El token entra por `stdin` a una
configuración temporal, que se borra al cerrar la sesión SSH aunque haya un error. Luego:

```bash
cd ~/tp1-devops
compose() { sudo docker --config "$registry_config" compose \
              -f docker-compose.yml -f compose.images.json "$@"; }
compose config --quiet
compose pull
compose up -d --no-build --pull never --wait --wait-timeout 300
compose ps
```

`--no-build --pull never` garantiza que corran las imágenes recién descargadas por digest, que
son las mismas que Trivy escaneó en ese pipeline, y no otras. `--wait` espera a que la base esté
*healthy* y el resto de los servicios en ejecución.

### 4.5. Verificación

Después del `up`, el job pide por HTTPS `/`, `/api/clientes`, `/api/pagos`, `/api/facturas`,
`/api/transacciones` y `/api/tarjetas` a `13.218.238.98`. Solo si las seis responden
correctamente escribe `reports/deploy/deployment.json`, con el commit, el host y el digest de cada
imagen. En el pipeline #17376 el job terminó en verde:

![Pipeline #17376 en estado Passed, con desplegar-ec2 aprobado en el stage despliegue](docs/e2-evidencias/01-pipeline-17376-stages.jpeg)

## 5. Evidencia de acceso a la aplicación

El panel de la aplicación, con los cuatro integrantes y los datos de clientes cargados desde la
base, en **https://13.218.238.98/**, sin indicar un puerto adicional:

![Aplicación desplegada y accesible mediante HTTPS en el puerto 443 de 13.218.238.98](docs/e2-evidencias/06-aplicacion-https.jpeg)

El aviso "No es seguro" del navegador se debe al certificado TLS autofirmado, que se genera al
construir la imagen ([web/Dockerfile](web/Dockerfile)). La conexión es HTTPS igual. La
verificación del job también acepta ese certificado, como hace `curl -k`: comprueba que haya HTTPS,
pero no la identidad del servidor.

## 6. Cómo se relacionan las capturas de la última sesión

Todas las capturas son de la misma sesión del sandbox:

| Captura | Hora aprox. (GMT-3) | Qué la vincula a la sesión |
| --- | --- | --- |
| [Pipeline #17376](docs/e2-evidencias/01-pipeline-17376-stages.jpeg) y [matriz de imágenes](docs/e2-evidencias/02-pipeline-17376-matriz-imagenes.jpeg) | 01:58 | `desplegar-ec2` aprobado contra `EC2_HOST` de esta sesión |
| [Instancias EC2](docs/e2-evidencias/03-ec2-instancias.jpeg) | 01:58 | `tp1-g14-918e4385` con IP `13.218.238.98` |
| [Aplicación](docs/e2-evidencias/06-aplicacion-https.jpeg) | 02:01 | `https://13.218.238.98` |
| [Detalle de la instancia](docs/e2-evidencias/04-ec2-detalle-instancia.jpeg) | 02:14 | `i-0eea02e0997a84170`, lanzada a las 00:54:19 |
| [Security Group](docs/e2-evidencias/05-security-group-entrada.jpeg) | 02:16 | `sg-0bf229e407e326402` asociado a `i-0eea02e0997a84170` |

---

## 7. Sesión de la Parte 1 (11 de octubre de 2026)

Esta sesión se desplegó a mano con `deploy.py`. Se conserva porque sus capturas cubren partes de
la consola que no volvimos a fotografiar en la última sesión: AMI, par de claves, subred, tabla de
rutas, reglas de salida y VPC Endpoints. **Ninguno de sus identificadores ni su IP sigue vigente.**

### 7.1. Instancia utilizada

La sesión documentada corresponde al **11 de octubre de 2026**. Desplegamos la
aplicación del TP en una instancia EC2 de AWS Academy, en la región **us-east-1
(Norte de Virginia)**. La dirección utilizada fue
**[https://54.242.64.16/](https://54.242.64.16/)**, mediante el puerto HTTPS estándar
**443**.

| Dato | Valor |
| --- | --- |
| Nombre de la instancia | `tp1-g14-547ff5ae` |
| ID de instancia | `i-0cce85c2ee98f25c6` |
| Tipo de instancia | `t3.medium` |
| Estado en la captura | En ejecución |
| IPv4 pública | `54.242.64.16` |
| DNS público | `ec2-54-242-64-16.compute-1.amazonaws.com` |
| IPv4 privada | `10.0.1.190` |
| Sistema operativo | Ubuntu Server 26.04 |
| Arquitectura | x86_64 / amd64 |
| ID de AMI | `ami-080341f184b848d0b` |
| Nombre de AMI | `ubuntu/images/hvm-ssd-gp3/ubuntu-resolute-26.04-amd64-server-20261003` |
| Par de claves | `academy-g14` — RSA |

La IP y los identificadores corresponden a esa sesión de pruebas. Como
se utilizó un sandbox y la instancia no tiene una Elastic IP asignada, estos
datos pueden cambiar al reiniciar o recrear los recursos. Las capturas conservan
la evidencia de la sesión documentada.

**Detalle de la instancia, IP, DNS, VPC y subred:**

![Detalle de la instancia EC2 utilizada en la sesión de octubre](docs/evidencias/aws/01-instancia.png)

**AMI y par de claves asignado:**

![Detalle de la AMI Ubuntu Server 26.04 y del par de claves academy-g14](docs/evidencias/aws/02-ami.png)

### 7.2. VPC y subred

Utilizamos la VPC y la subred pública existentes del laboratorio. El script de
creación de la EC2 verificó que la subred tuviera una ruta activa hacia un
Internet Gateway antes de lanzar la instancia.

| Recurso | Configuración |
| --- | --- |
| VPC | `vpc-0b3e44671d61515c3` — `Lab VPC` |
| Red IPv4 de la VPC | `10.0.0.0/16`, visible como ruta local |
| Subred | `subnet-0dbfd1cdf37367b79` — `Public Subnet` |
| CIDR IPv4 de la subred | `10.0.1.0/24` |
| Zona de disponibilidad | `us-east-1a` (`use1-az6`) |
| Tabla de rutas | `rtb-0ccb0da7159b086bf` — `Public Route Table` |
| Ruta de salida a Internet | `0.0.0.0/0` → `igw-040c725505d18e73d` |

Aunque la asignación automática de IPv4 pública está desactivada en la subred,
la instancia recibió una IP pública porque `create_ec2.py` especificó
`--associate-public-ip-address` al ejecutar `aws ec2 run-instances`.

**Detalle de la subred, su VPC y la tabla de rutas:**

![Subred pública con su VPC, CIDR y ruta hacia el Internet Gateway](docs/evidencias/aws/03-subred-rutas.png)

### 7.3. Security Group

La instancia tiene asociado el Security Group **`sg-0ea124947e5df41a5`**, llamado
**`tp1-g14-547ff5ae`**, perteneciente a la VPC `vpc-0b3e44671d61515c3`.

#### Reglas de entrada

| Uso | Protocolo | Puerto | Origen | Alcance |
| --- | --- | --- | --- | --- |
| SSH | TCP | 22 | `181.87.173.197/32` | Únicamente la IP pública desde la que administramos la instancia |
| HTTPS | TCP | 443 | `0.0.0.0/0` | Acceso público a la aplicación por IPv4 |

**El puerto TCP 80 está cerrado:** no existe una regla de entrada que lo permita.
Tampoco se habilitaron entradas para 8080, 3306 ni 8443. La base de datos y las
APIs se comunican dentro de la red de Docker; únicamente el servicio web publica
un puerto en la EC2.

La configuración final de [docker-compose.yml](docker-compose.yml) utiliza:

```yaml
ports:
  - "443:443"
```

Durante la configuración inicial se utilizó 8443. Luego lo reemplazamos por 443
tanto en el Security Group como en Docker Compose, para acceder por HTTPS sin
escribir el puerto en la URL. La captura siguiente corresponde a la configuración
final.

#### Reglas de salida

| Tipo | Protocolo | Puertos | Destino |
| --- | --- | --- | --- |
| Todo el tráfico | Todos (`-1` en AWS CLI) | Todos | `0.0.0.0/0` |

Esta salida permite descargar paquetes de Ubuntu y Docker, obtener imágenes de
Docker Hub y consultar las APIs externas utilizadas por la aplicación.

**Security Group asociado a la instancia y sus reglas de entrada y salida:**

![Reglas finales: SSH desde 181.87.173.197/32, HTTPS 443 público y salida permitida](docs/evidencias/aws/04-security-group.png)

### 7.4. Conexión a la instancia mediante SSH

Nos conectamos mediante **SSH**, con el usuario **`ubuntu`**, utilizando la clave
privada **`academy-g14.pem`**, correspondiente al par de claves RSA `academy-g14`.
La conexión se realizó desde PowerShell en Windows:

```powershell
ssh -i "C:\Users\franr\.ssh\academy-g14.pem" ubuntu@54.242.64.16
```

El acceso utilizó el puerto TCP 22, restringido a nuestra IP pública
`181.87.173.197/32`. Ajustamos los permisos del archivo de clave privada para que
solo nuestro usuario local pudiera leerlo, ya que OpenSSH inicialmente lo
rechazaba por tener permisos demasiado amplios. La clave se guardó fuera del
repositorio.

El script [deploy.py](deploy.py) utilizó esa misma conexión SSH y el usuario
`ubuntu` para transferir archivos y ejecutar comandos remotos. Las operaciones
administrativas y los comandos de Docker en la instancia se ejecutaron con
`sudo`.

### 7.5. Preparación de la instancia y despliegue

Antes de levantar los contenedores, `deploy.py` realizó la siguiente preparación
por SSH:

1. Verificó que el sistema operativo fuera Ubuntu 26.04 y que el usuario `ubuntu`
   pudiera utilizar `sudo` sin una contraseña interactiva.
2. Actualizó los índices de paquetes con `sudo apt-get update` y verificó la
   instalación de `ca-certificates` y `curl`.
3. Agregó la clave de firma y el repositorio oficial de Docker para Ubuntu.
4. Instaló `docker-ce`, `docker-ce-cli`, `containerd.io`, `docker-buildx-plugin` y
   **`docker-compose-plugin`**. Se utilizó Compose como plugin: `docker compose`.
5. Habilitó e inició Docker con `sudo systemctl enable --now docker`.
6. Creó `~/tp1-devops` y transfirió por SSH el Compose, los archivos `.env` de la
   aplicación y los scripts de inicialización de la base de datos. Los archivos
   `.env` quedaron con permisos `600` en la instancia.

**No fue necesario ejecutar `docker login` en la EC2**, porque las imágenes
utilizadas están publicadas en repositorios públicos de Docker Hub. Para esta
ejecución usamos `--skip-images`, dado que las imágenes ya estaban publicadas;
se omitieron la construcción, el login local y el push.

Desde PowerShell ejecutamos:

```powershell
python deploy.py 54.242.64.16 "C:\Users\franr\.ssh\academy-g14.pem" --skip-images
```

Una vez transferidos los archivos, el script ejecutó en la instancia:

```bash
cd ~/tp1-devops
chmod 600 .env db/.env api-*/.env
sudo docker compose config --quiet
sudo docker compose pull
sudo docker compose up -d --wait --wait-timeout 300
sudo docker compose ps
```

El script incluye comprobaciones de acceso a la web y a los endpoints
`/api/clientes`, `/api/pagos`, `/api/facturas`, `/api/transacciones` y
`/api/tarjetas` por HTTPS desde la computadora local.

### 7.6. Evidencia de acceso a la aplicación

La siguiente captura muestra el panel de la aplicación y los datos de clientes
en **https://54.242.64.16/**, sin indicar un puerto adicional.

![Aplicación desplegada y accesible mediante HTTPS en el puerto 443](docs/evidencias/aws/05-aplicacion-https.png)

El aviso del navegador corresponde al certificado TLS autofirmado utilizado en
el TP. El servicio web utiliza HTTPS; el certificado se genera durante la
construcción de la imagen, según [web/Dockerfile](web/Dockerfile).

### 7.7. Capturas complementarias del entorno AWS

#### 7.7.1. Security Group de los VPC Endpoints: entrada

Muestra el grupo `sg-0a6fa530ddb35f2f4`, descrito
como **Security group for VPC Endpoints**, en la VPC `vpc-0b3e44671d61515c3`.
Es un grupo diferente de `sg-0ea124947e5df41a5`, asociado a nuestra EC2.

![Detalle y regla de entrada del Security Group de los VPC Endpoints](docs/evidencias/aws/06-endpoints-sg-entrada.png)

#### 7.7.2. Security Group de los VPC Endpoints: salida

Muestra la pestaña de salida del mismo grupo de
VPC Endpoints, con una regla de todo el tráfico. La columna de destino no está
visible en esta captura.

![Regla de salida del Security Group de los VPC Endpoints](docs/evidencias/aws/07-endpoints-sg-salida.png)

#### 7.7.3. Edición de la regla de entrada de los VPC Endpoints

La pantalla de edición muestra HTTPS por TCP 443
con origen `10.0.0.0/16`. Al ser una pantalla de edición, por sí sola no acredita
que se hayan guardado cambios.

![Pantalla de edición de entrada HTTPS desde 10.0.0.0/16 para los VPC Endpoints](docs/evidencias/aws/08-endpoints-edicion-entrada.png)

#### 7.7.4. Edición de la regla de salida de los VPC Endpoints

La pantalla de edición muestra todo el tráfico
con destino `10.0.0.0/16`. Al igual que la anterior, documenta los valores
visibles en el formulario, sin confirmar su guardado.

![Pantalla de edición de salida hacia 10.0.0.0/16 para los VPC Endpoints](docs/evidencias/aws/09-endpoints-edicion-salida.png)

#### 7.7.5. VPC predeterminada del entorno

Muestra la VPC predeterminada
`vpc-05d9dce5cbb231d81`, con CIDR `172.31.0.0/16`, y su mapa de recursos.
La instancia documentada corre en **Lab VPC**, `vpc-0b3e44671d61515c3`, como
confirman las capturas de instancia y subred de las secciones 7.1 y 7.2.

![Detalle y mapa de recursos de la VPC predeterminada del entorno](docs/evidencias/aws/10-vpc-predeterminada.png)
