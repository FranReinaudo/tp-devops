# Evidencia de la configuración de AWS EC2

## 1. Instancia utilizada en la última sesión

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

La IP y los identificadores corresponden a esta última sesión de pruebas. Como
se utilizó un sandbox y la instancia no tiene una Elastic IP asignada, estos
datos pueden cambiar al reiniciar o recrear los recursos. Las capturas conservan
la evidencia de la sesión documentada.

**Detalle de la instancia, IP, DNS, VPC y subred:**

![Detalle de la instancia EC2 utilizada en la última sesión](docs/evidencias/aws/01-instancia.png)

**AMI y par de claves asignado:**

![Detalle de la AMI Ubuntu Server 26.04 y del par de claves academy-g14](docs/evidencias/aws/02-ami.png)

## 2. VPC y subred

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

## 3. Security Group

La instancia tiene asociado el Security Group **`sg-0ea124947e5df41a5`**, llamado
**`tp1-g14-547ff5ae`**, perteneciente a la VPC `vpc-0b3e44671d61515c3`.

### Reglas de entrada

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

### Reglas de salida

| Tipo | Protocolo | Puertos | Destino |
| --- | --- | --- | --- |
| Todo el tráfico | Todos (`-1` en AWS CLI) | Todos | `0.0.0.0/0` |

Esta salida permite descargar paquetes de Ubuntu y Docker, obtener imágenes de
Docker Hub y consultar las APIs externas utilizadas por la aplicación.

**Security Group asociado a la instancia y sus reglas de entrada y salida:**

![Reglas finales: SSH desde 181.87.173.197/32, HTTPS 443 público y salida permitida](docs/evidencias/aws/04-security-group.png)

## 4. Conexión a la instancia mediante SSH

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

## 5. Preparación de la instancia y despliegue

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

## 6. Evidencia de acceso a la aplicación

La siguiente captura muestra el panel de la aplicación y los datos de clientes
en **https://54.242.64.16/**, sin indicar un puerto adicional.

![Aplicación desplegada y accesible mediante HTTPS en el puerto 443](docs/evidencias/aws/05-aplicacion-https.png)

El aviso del navegador corresponde al certificado TLS autofirmado utilizado en
el TP. El servicio web utiliza HTTPS; el certificado se genera durante la
construcción de la imagen, según [web/Dockerfile](web/Dockerfile).

## 7. Capturas complementarias del entorno AWS

Se incluyen también las otras cinco capturas de la carpeta original, de modo que
este documento contiene **las diez imágenes entregadas**. Las imágenes de esta
sección muestran otros recursos del entorno: el Security Group de los VPC
Endpoints y la VPC predeterminada. Las reglas y la VPC de la instancia del TP
son las documentadas en las secciones 2 y 3.

### 7.1. Security Group de los VPC Endpoints: entrada

Archivo original: `image.png`. Muestra el grupo `sg-0a6fa530ddb35f2f4`, descrito
como **Security group for VPC Endpoints**, en la VPC `vpc-0b3e44671d61515c3`.
Es un grupo diferente de `sg-0ea124947e5df41a5`, asociado a nuestra EC2.

![Detalle y regla de entrada del Security Group de los VPC Endpoints](docs/evidencias/aws/06-endpoints-sg-entrada.png)

### 7.2. Security Group de los VPC Endpoints: salida

Archivo original: `image2.png`. Muestra la pestaña de salida del mismo grupo de
VPC Endpoints, con una regla de todo el tráfico. La columna de destino no está
visible en esta captura.

![Regla de salida del Security Group de los VPC Endpoints](docs/evidencias/aws/07-endpoints-sg-salida.png)

### 7.3. Edición de la regla de entrada de los VPC Endpoints

Archivo original: `image3.png`. La pantalla de edición muestra HTTPS por TCP 443
con origen `10.0.0.0/16`. Al ser una pantalla de edición, por sí sola no acredita
que se hayan guardado cambios.

![Pantalla de edición de entrada HTTPS desde 10.0.0.0/16 para los VPC Endpoints](docs/evidencias/aws/08-endpoints-edicion-entrada.png)

### 7.4. Edición de la regla de salida de los VPC Endpoints

Archivo original: `image4.png`. La pantalla de edición muestra todo el tráfico
con destino `10.0.0.0/16`. Al igual que la anterior, documenta los valores
visibles en el formulario, sin confirmar su guardado.

![Pantalla de edición de salida hacia 10.0.0.0/16 para los VPC Endpoints](docs/evidencias/aws/09-endpoints-edicion-salida.png)

### 7.5. VPC predeterminada del entorno

Archivo original: `image9.png`. Muestra la VPC predeterminada
`vpc-05d9dce5cbb231d81`, con CIDR `172.31.0.0/16`, y su mapa de recursos.
La instancia documentada corre en **Lab VPC**, `vpc-0b3e44671d61515c3`, como
confirman las capturas de instancia y subred de las secciones anteriores.

![Detalle y mapa de recursos de la VPC predeterminada del entorno](docs/evidencias/aws/10-vpc-predeterminada.png)

### Índice de las diez capturas originales

Todas las imágenes se copiaron sin modificaciones a `docs/evidencias/aws/`.

| Archivo original | Copia incluida en el proyecto | Sección |
| --- | --- | --- |
| `image.png` | [06-endpoints-sg-entrada.png](docs/evidencias/aws/06-endpoints-sg-entrada.png) | 7.1 |
| `image2.png` | [07-endpoints-sg-salida.png](docs/evidencias/aws/07-endpoints-sg-salida.png) | 7.2 |
| `image3.png` | [08-endpoints-edicion-entrada.png](docs/evidencias/aws/08-endpoints-edicion-entrada.png) | 7.3 |
| `image4.png` | [09-endpoints-edicion-salida.png](docs/evidencias/aws/09-endpoints-edicion-salida.png) | 7.4 |
| `image5.png` | [01-instancia.png](docs/evidencias/aws/01-instancia.png) | 1 |
| `image6.png` | [02-ami.png](docs/evidencias/aws/02-ami.png) | 1 |
| `image7.png` | [04-security-group.png](docs/evidencias/aws/04-security-group.png) | 3 |
| `image8.png` | [05-aplicacion-https.png](docs/evidencias/aws/05-aplicacion-https.png) | 6 |
| `image9.png` | [10-vpc-predeterminada.png](docs/evidencias/aws/10-vpc-predeterminada.png) | 7.5 |
| `image10.png` | [03-subred-rutas.png](docs/evidencias/aws/03-subred-rutas.png) | 2 |
