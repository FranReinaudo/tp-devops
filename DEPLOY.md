# Despliegue en AWS Academy

`deploy.sh` se ejecuta en tu computadora, desde Bash en WSL o Linux. Instala Docker
y Compose en una EC2 nueva, construye y publica las siete imagenes, copia los
archivos privados por SSH, hace pull/up y verifica la web y las cinco APIs por HTTPS.
La instalacion remota sigue el repositorio oficial de Docker para Ubuntu.

## Antes de ejecutarlo

1. Crear una EC2 **t3.medium, Ubuntu Server 26.04, x86_64**, con IP publica y
   conectividad a internet en AWS Academy.
2. Configurar el Security Group: TCP 22 desde tu IP publica `/32`, TCP 8443 desde
   `0.0.0.0/0`. No abrir 80, 8080 ni 3306. Permitir salida a internet para los
   repositorios, Docker Hub y las APIs externas.
3. Descargar la clave SSH de esa instancia y guardarla fuera del repositorio.
4. En WSL, disponer de Docker Desktop con integracion WSL y contenedores Linux,
   Docker Compose, `ssh`, `tar` y `curl`. Ejecutar como tu usuario, sin sudo local.
5. Completar `.env` de la raiz (usuarios Docker Hub y versiones) y los seis `.env`
   de DB/APIs. Verificar que las credenciales coincidan entre DB y APIs. El script
   no carga estos archivos como codigo shell ni imprime su contenido.
6. Tener permisos de push para ambos usuarios Docker Hub definidos en el Compose;
   el script solicita login para cada cuenta. Las siete imagenes deben ser publicas.

## Ejecucion desde WSL

Copiar la clave a una carpeta privada de WSL y aplicar `chmod 600` a esa copia.
Desde la carpeta del proyecto:

```bash
bash deploy.sh 203.0.113.10 "$HOME/.ssh/academy.pem" ubuntu
```

Reemplazar la IP del ejemplo por la IP o DNS de la instancia actual. La primera
conexion SSH pide aceptar la huella del servidor: comprobar que corresponde a tu
instancia. El script no desactiva la verificacion de identidad SSH.

Los Dockerfiles usan como contexto **la carpeta de cada servicio**; por ejemplo:

```bash
docker build --platform linux/amd64 -t usuario/api-clientes-g14:1.0.0 -f api-clientes/Dockerfile api-clientes
```

El nombre y tag reales se obtienen del Compose. Los archivos remotos se guardan
en `~/tp1-devops`. Los secretos se transfieren cifrados por SSH y con permisos
restringidos. No se necesita login en la EC2 para descargar imagenes publicas.
Los scripts SQL ya estan incluidos en la imagen DB; tambien se copian como pide
la consigna. No necesitan un bind mount adicional.

El certificado y la clave TLS actuales estan incluidos en la imagen web porque
su Dockerfile los genera durante el build. No hay archivos TLS locales que copiar.
Documentar esa decision y su riesgo en `SEGURIDAD.md`: una imagen publica permite
extraer la clave privada. Una mejora es generarlos al iniciar el contenedor.

## Verificacion y repeticion

El script termina correctamente solo si las seis URLs devuelven HTTP 2xx desde
tu computadora. Usa `-k` por el certificado autofirmado y reintenta mientras
arrancan las APIs. `compose --wait` verifica la salud de DB y que los demas
contenedores esten ejecutandose; las pruebas HTTPS comprueban los endpoints.

Se puede repetir sobre la misma EC2 sin borrar el volumen de MariaDB. Cambiar las
passwords en `.env` no cambia automaticamente los usuarios de una DB ya inicializada.
Para una nueva sesion, actualizar IP y clave en el comando. El script crea imagenes
y hace push en cada ejecucion: usar tags nuevos si desean conservar una entrega anterior.

Crear la instancia y el Security Group se hace previamente en la consola; el
script no administra recursos AWS. Las capturas, el ABM desde el navegador y
la documentacion de AWS siguen siendo tareas de entrega despues del despliegue.

Esta implementacion admite Ubuntu 26.04; no Amazon Linux 2023. No ejecutar desde
PowerShell directamente ni desde una EC2 para compilar todas las imagenes alli.
