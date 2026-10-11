# Deploy con Python y creación de EC2 con AWS CLI

Hay dos scripts independientes:

| Archivo | Responsabilidad | Dónde se ejecuta |
| --- | --- | --- |
| `create_ec2.py` | Crear una EC2 y su Security Group mediante AWS CLI | Tu computadora |
| `deploy.py` | Build, push, instalación, copia, despliegue y pruebas | Tu computadora; ejecuta comandos en la EC2 por SSH |

Podés crear la EC2 desde la consola y usar solamente `deploy.py`. Automatizar
también la infraestructura es conveniente cuando repetís sesiones del sandbox:
evita repetir la configuración del Security Group y permite registrar los IDs.
No es necesario ejecutar `deploy.sh` además de `deploy.py`: son alternativas.

Ambos scripts usan la biblioteca estándar de **Python 3.10 o superior**, sin
`pip install` ni boto3. `deploy.py` invoca Docker y OpenSSH; `create_ec2.py` invoca
AWS CLI v2. Ubuntu ejecuta Bash remotamente porque sus comandos de instalación
son Linux, aunque el script local sea Python.

## 1. Preparar tu computadora

Necesitás Python, Docker Desktop en modo contenedores Linux y OpenSSH Client.
Para crear la instancia por CLI, también necesitás AWS CLI v2. Comprobá:

```powershell
python --version
docker info
docker compose version
ssh -V
aws --version
```

Abrí PowerShell en la carpeta del proyecto. Si `python` no está disponible pero
tenés el lanzador de Windows, podés reemplazarlo por `py -3`.

Completá `.env` de la raíz con los usuarios Docker Hub y tags del Compose, y
`db/.env` y los cinco `api-*/.env` con las credenciales reales. El nombre de las
bases, el usuario y las contraseñas deben coincidir entre DB y APIs. Los scripts
no inventan valores ni modifican estos archivos.

Las siete imágenes deben ser públicas. El Compose actual distribuye las imágenes
entre dos cuentas Docker Hub: necesitás poder hacer push a ambas. Durante el
build, el script pide `docker login --username` para cada cuenta; ingresá un token
de acceso cuando Docker pida la contraseña. No se pasa el token como argumento.

Guardá la clave SSH fuera del repositorio. En Linux/WSL aplicá `chmod 600` a la
clave. En Windows, si OpenSSH informa permisos demasiado amplios, restringí
la herencia y el acceso desde Propiedades → Seguridad → Opciones avanzadas,
dejando acceso para tu usuario. `.gitignore` ignora `.pem` y otras claves, pero
eso no sustituye guardarlas en una carpeta privada.

## 2. Crear la EC2 manualmente o con el script

La instancia objetivo es **Ubuntu Server 26.04, x86_64, t3.medium**. Amazon Linux
2023 requiere otros comandos de instalación y no está implementado aquí.

Si la creás desde la consola, configurá solamente estas entradas:

| Puerto TCP | Origen | Uso |
| --- | --- | --- |
| 22 | Tu IP pública `/32` | SSH |
| 443 | `0.0.0.0/0` | HTTPS de la aplicación |

No agregues entradas para 80, 8080 o 3306. La instancia debe tener IP pública,
una subred con ruta al Internet Gateway y salida a internet para descargar
paquetes/imágenes y consultar las APIs externas.

### Credenciales de AWS Academy

Iniciá la sesión del Lab y obtené sus credenciales temporales desde la opción
de detalles de AWS que te habilite el curso. Incluyen access key, secret key y
**session token**. Podés cargar estas variables en tu PowerShell actual:

```powershell
$env:AWS_ACCESS_KEY_ID = "VALOR_DEL_LAB"
$env:AWS_SECRET_ACCESS_KEY = "VALOR_DEL_LAB"
$env:AWS_SESSION_TOKEN = "VALOR_DEL_LAB"
aws sts get-caller-identity --region us-east-1
```

Son marcadores: reemplazalos localmente, nunca en los scripts ni en Git. Evitá
guardar comandos con credenciales reales en historiales compartidos; alternativamente
usá el archivo de credenciales privado que indica el Lab. Si usás un perfil,
pasá `--profile academy` a `create_ec2.py`. Variables AWS exportadas previamente
pueden afectar la selección de credenciales: comprobá la cuenta con STS.

Las credenciales temporales se renuevan cuando corresponde a tu sesión. Un
`ExpiredToken` requiere actualizar las tres credenciales. Un `AccessDenied` o
`UnauthorizedOperation` requiere revisar los permisos del Lab; el script no
intenta ampliarlos ni crear roles IAM.

### Datos que recibe create_ec2.py

- `--region`: región habilitada por tu Lab, por ejemplo `us-east-1`.
- `--subnet-id`: ID de una subred pública existente en esa región.
- `--key-name`: nombre de un key pair existente en AWS, del que tengas la clave privada.
- `--ssh-cidr`: tu IP pública actual seguida de `/32`.
- `--ami-id`: opcional; debe ser una AMI oficial de Canonical para Ubuntu 26.04 amd64.
- `--state`: opcional; archivo donde recordar los recursos, por defecto `.local/aws-ec2.json`.
- `--profile`: opcional; perfil de AWS CLI.

El script no crea la VPC, la subred ni el par de claves. Elegí la subred en la
consola de EC2/VPC. El key pair se puede crear desde EC2 → Key Pairs y descargar
su `.pem` una sola vez. **El nombre del key pair en AWS y la ruta local del `.pem`
son datos distintos**: el primero se usa al crear la EC2 y el segundo al desplegar.

Ejemplo desde PowerShell (reemplazá todos los valores de ejemplo):

```powershell
python create_ec2.py --region us-east-1 --subnet-id subnet-REEMPLAZAR --key-name academy-g14 --ssh-cidr TU_IP_PUBLICA/32
```

No ejecutes este comando hasta tener los datos reales: crea recursos en tu
cuenta y consume el presupuesto disponible del Lab. No necesita un `aws configure`
adicional si las variables de sesión ya están cargadas.

### Qué hace create_ec2.py, paso a paso

1. **Valida los argumentos**: SSH debe estar acotado a una IPv4 pública `/32`.
   Rechaza `0.0.0.0/0` para SSH y verifica que `aws` esté disponible.
2. **Verifica identidad** con `sts get-caller-identity`. Muestra cuenta y región,
   para saber dónde se crearán los recursos.
3. **Carga o crea el estado local**. Guarda parámetros y un UUID; si reintentás
   con el mismo estado exige la misma cuenta, región, subred, clave y origen SSH.
4. **Inspecciona la subred y su tabla de rutas**, incluida la tabla principal si
   no hay una asociación explícita. Exige una ruta activa `0.0.0.0/0` a un
   Internet Gateway. Esto no verifica todos los posibles bloqueos de una NACL.
5. **Verifica que exista el key pair** en la región.
6. **Busca una AMI oficial** con `describe-images`, propietario Canonical
   `099720109477`, Ubuntu 26.04 amd64 y estado available. Elige la más reciente
   y guarda su ID para que los reintentos usen la misma imagen. También valida
   el propietario y la versión si pasás `--ami-id`.
7. **Crea un Security Group dedicado en la VPC** de la subred. Su nombre contiene
   parte del UUID. Guarda el ID inmediatamente y puede recuperar el grupo por
   nombre si el proceso se interrumpe entre la creación y el guardado.
8. **Configura las dos reglas de entrada**: 22 desde tu IP y 443 desde cualquier
   IPv4. Reutiliza las reglas existentes. Si encuentra la antigua regla pública
   TCP 8443, confirma primero que 443 esté habilitado y luego retira 8443.
   Cualquier otra regla adicional hace que se detenga antes de modificar el grupo.
   Conserva la salida que AWS asigna al crear el grupo y registra las reglas reales.
9. **Lanza una única EC2**: `t3.medium`, IP pública, disco raíz `gp3` de 20 GiB,
   borrado del disco al terminar la instancia y metadatos con IMDSv2 obligatorio.
   Solo conecta el Security Group creado. Usa `--client-token` para que un
   reintento de la misma solicitud no lance una segunda instancia.
10. **Espera running y status-ok**, consulta su IP y guarda IDs, AMI, VPC, DNS y
    reglas en el estado. Muestra el comando de despliegue que sigue.

`instance-status-ok` puede tardar varios minutos. No significa que la aplicación
ya esté instalada: la instalación viene con `deploy.py`. Puede ser necesario
esperar unos segundos más hasta que SSH acepte conexiones.

`aws()` ejecuta AWS CLI con argumentos separados, región explícita, salida JSON
y sin paginador interactivo. `save()` escribe un temporal y lo reemplaza para
reducir el riesgo de dejar un JSON truncado. El estado no contiene credenciales
ni claves privadas y está ignorado por Git.

### Reintentos y sesiones nuevas

Repetir el mismo comando con el mismo estado reutiliza la EC2 registrada y
actualiza la IP consultada. No crea otra si la instancia guardada está detenida
o terminada: se detiene para que revises qué pasó. No ejecutes simultáneamente
dos copias contra el mismo estado.

Para otra sesión del sandbox, si los recursos anteriores ya no están disponibles,
usá otro archivo de estado, por ejemplo `--state .local/sesion-2.json`, junto con
la subred, clave e IP correspondientes. **Un archivo nuevo representa una nueva
creación**, no elimina la EC2 anterior. Consultá y terminá desde la consola los
recursos que ya no uses, conforme a las reglas del Lab. No hay borrado automático.

### Migrar un despliegue existente de 8443 a 443

Repetí `create_ec2.py` con los mismos parámetros y el mismo `--state` que usaste
para la instancia actual. El script reutiliza esa EC2 y su Security Group, habilita
TCP 443 y retira la regla pública TCP 8443. No borres el estado ni uses uno nuevo
para esta migración, porque un estado nuevo corresponde a otra creación.

Después ejecutá `deploy.py IP_PUBLICA_EC2 "RUTA_A_TU_CLAVE.pem" --skip-images`.
El Compose publica `443:443` y recrea el contenedor web con ese mapeo, conservando
el volumen de la base de datos. No es necesario reconstruir imágenes por este cambio.
Entre ambos comandos habrá un corte de acceso web: ejecutá el deploy a continuación.
La dirección final es `https://IP_PUBLICA_EC2/`, sin indicar puerto.

## 3. Ejecutar deploy.py

Con la IP que devuelve AWS y la ruta de la clave:

```powershell
python deploy.py IP_PUBLICA_EC2 "C:\Users\TU_USUARIO\.ssh\academy-g14.pem"
```

En WSL/Linux:

```bash
python3 deploy.py IP_PUBLICA_EC2 "$HOME/.ssh/academy-g14.pem"
```

Opciones:

| Opción | Efecto |
| --- | --- |
| `--user ubuntu` | Usuario SSH; ubuntu es el valor predeterminado |
| `--skip-images` | Omite build, login y push; usa imágenes ya publicadas |
| `--verify-timeout 300` | Tiempo máximo de reintentos por URL, en segundos |

Por defecto hace el flujo completo exigido en la entrega. `--skip-images` sirve
para repetir únicamente el despliegue cuando ya publicaste las imágenes.

### Qué hace deploy.py, paso a paso

1. **Prepara y valida**: obtiene la raíz desde la ubicación del propio script,
   comprueba la clave, las herramientas y los archivos. `docker info` confirma
   que Docker Desktop esté funcionando; `compose version` confirma el plugin.
2. **Resuelve el Compose**: `load_images()` ejecuta
   `docker compose config --format json` y toma la imagen exacta de cada servicio.
   El JSON puede incluir contraseñas: se captura en memoria y no se imprime ni
   se guarda. Rechaza `build:`, servicios inesperados y puertos publicados fuera
   de la configuración prevista (únicamente web con `443:443`).
3. **Comprueba SSH y Ubuntu**: se conecta con la clave y ejecuta `CHECK_OS`, que
   valida Ubuntu 26.04 y disponibilidad de sudo sin contraseña. La primera
   conexión puede pedir confirmar la huella del servidor; verificá que sea la
   de tu instancia. No desactiva el control de identidad SSH.
4. **Construye y publica**: recorre los siete servicios. Pide login una vez por
   cuenta Docker Hub y usa los tags del Compose. Cada build usa la carpeta del
   servicio como contexto y `--platform linux/amd64`, compatible con `t3.medium`.
   Ejecuta un `docker push` después de cada build y se detiene ante un error.
5. **Instala Docker remoto**: `INSTALL` configura la clave GPG y el repositorio
   oficial de Docker para Ubuntu si faltan Docker o Compose. Instala Engine,
   CLI, containerd, Buildx y Compose. Usa `systemctl enable --now docker` para
   iniciarlo y habilitarlo al arrancar. Usa sudo para Docker remoto, sin depender
   de cerrar y abrir sesión para aplicar pertenencia al grupo docker.
6. **Copia archivos privados**: Python crea un tar.gz temporal con Compose,
   `.env` de raíz, los seis `.env` de DB/APIs y `db/init-scripts`. Lo envía por
   la entrada de SSH; no requiere tar local ni scp. El tar temporal se cierra y
   elimina al salir del bloque. En POSIX tiene permisos privados; en Windows
   se guarda en el directorio temporal del usuario, sujeto a sus permisos.
   La carpeta remota es `~/tp1-devops`, con permisos 700; los `.env` quedan 600.
7. **Arranca el stack**: `START` valida el Compose remoto, hace
   `docker compose pull`, `docker compose up -d --wait --wait-timeout 300` y
   muestra `docker compose ps`. No usa `--build` en la EC2 ni borra volúmenes.
   Las imágenes públicas no requieren login Docker Hub en la EC2.
8. **Prueba por HTTPS**: `verify()` consulta desde tu computadora `/` y las cinco
   rutas `/api/...`. Solo acepta HTTP 2xx; rechaza redirects y errores. Reintenta
   hasta el tiempo configurado por cada endpoint. Desactiva la validación del
   certificado para estas pruebas por ser autofirmado, equivalente a `curl -k`.
   El tráfico sigue cifrado con TLS.
9. **Informa el resultado**: termina con código 0 solo cuando todas las URLs
   responden bien; errores terminan con código 1 e interrupciones con 130.

`run()` usa `subprocess.run(..., check=True)` y listas de argumentos: un comando
fallido detiene el flujo y no se usa un shell local para interpretar argumentos.
Los fallos de Compose capturados no imprimen el JSON con secretos. `main()`
coordina las etapas y `NoRedirect` evita contar una redirección como una API sana.

## 4. Particularidades de este proyecto

Aunque la consigna menciona seis, hay **siete contenedores e imágenes**: DB, cinco
APIs y web. Los dos scripts respetan el Compose actual y HTTPS en 443.

Los init-scripts ya están dentro de la imagen MariaDB. También se copian como
indica la consigna, pero no se agrega un bind mount: copiar esos archivos no
reemplaza los que usa la imagen. MariaDB inicializa bases/usuarios solo cuando
su volumen está vacío. Modificar un `.env` no cambia automáticamente las
contraseñas guardadas en una DB existente.

El Dockerfile de web genera el certificado y la clave durante el build. Por eso
no hay un par TLS local que transferir. La clave puede extraerse de la imagen
pública: documentá esta decisión en `SEGURIDAD.md`, tal como pide la consigna.
Generarlos al iniciar el contenedor sería una mejora que requiere cambiar web.

Los scripts no escriben ni suben secretos al repositorio. Los comandos de build
respetan los `.dockerignore` existentes: revisalos para que excluyan `.env`,
claves, dependencias locales y `.git`. Los logs de aplicaciones y herramientas
también deben evitar mostrar credenciales.

## 5. Verificación, errores y evidencia

Si falla, revisá la etapa indicada:

| Error | Qué revisar |
| --- | --- |
| Docker no responde | Docker Desktop iniciado y modo Linux |
| Login/push rechazado | Cuenta, token, permisos del repositorio y tag |
| SSH timeout | IP actual, puerto 22, tu IP `/32`, subred y NACL |
| Permission denied (publickey) | Usuario ubuntu y clave del key pair utilizado |
| AWS ExpiredToken | Renovar credenciales temporales, incluido session token |
| AWS AccessDenied | Permisos habilitados por el Lab y región permitida |
| HTTP timeout | Entrada TCP 443, IP actual y estado del contenedor web |
| HTTP 502 o 500 | API, conexión DB, límites de memoria y logs |

Para revisar remotamente desde una sesión SSH:

```bash
cd ~/tp1-devops
sudo docker compose ps
sudo docker compose logs --tail=100
```

No publiques logs con secretos. Las pruebas GET comprueban accesibilidad y
respuestas HTTP; después probá el ABM de las cinco entidades en el navegador.
Tomá las capturas reales de la web, endpoints, instancia y Security Group dentro
de la sesión del Lab. El estado JSON sirve como referencia para `AWS_EC2.md`,
pero no reemplaza la evidencia ni la explicación del grupo.

### Pruebas locales de los scripts

```powershell
python -m unittest discover -s tests -v
```

Las pruebas simulan Docker, HTTP y AWS. Comprueban selección de imágenes,
rechazo de puertos extra y `build:`, que no se impriman secretos del Compose,
consulta de los seis endpoints, rechazo de un HTTP 502 y reutilización de una
instancia al repetir la creación o migrar de 8443 a 443. También comprueban que
un fallo al abrir 443 no retire 8443 y que no se modifiquen reglas inesperadas.
No hacen llamadas reales a AWS ni crean EC2.
También se validó la lectura del Compose real del proyecto. La prueba completa
contra una EC2 de AWS Academy queda pendiente de una sesión activa del Lab.

## Referencias oficiales

- [Instalar Docker en Ubuntu](https://docs.docker.com/engine/install/ubuntu/).
- [Credenciales mediante variables de entorno](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-envvars.html).
- [Lanzar instancias con AWS CLI](https://docs.aws.amazon.com/cli/latest/reference/ec2/run-instances.html).
- [Crear Security Groups](https://docs.aws.amazon.com/cli/latest/reference/ec2/create-security-group.html).
- [Autorizar reglas de entrada](https://docs.aws.amazon.com/cli/latest/reference/ec2/authorize-security-group-ingress.html).
- [Buscar AMIs oficiales Ubuntu](https://ubuntu.com/aws/docs/aws-how-to/instances/find-ubuntu-images/).
