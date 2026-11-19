# Despliegue desde GitLab a EC2

El job `desplegar-ec2` usa `runner-without-dind`. Espera las siete publicaciones,
comprueba que cada artifact corresponda al SHA y repositorio esperado y genera
un override de Compose con los digests publicados. No construye ni vuelve a
publicar imagenes. El Compose principal conserva recursos, red, volumen de DB,
reinicio automatico y HTTPS como unico puerto publicado.

## Estado de esta etapa

**Ejecutado y verificado contra AWS** en el pipeline
[#17376](https://labsys.frc.utn.edu.ar/gitlab/desarrollo-y-operaciones-devops/tps-2026/grupo-14/tp-1-devops/-/pipelines/17376)
(commit `bc5637c`, rama `feat/tomi`, 19/11/2026). El job desplego en la instancia
`i-0eea02e0997a84170` (`tp1-g14-918e4385`, IP `13.218.238.98`), creada con
`create_ec2.py` en la misma sesion del sandbox, y aprobo la verificacion HTTPS
de la web y las cinco APIs. Las capturas estan en la seccion 5 del
[README](../README.md#5-evidencias-pipeline-y-aplicación-en-aws-en-una-misma-sesión).

Funciona sobre una EC2 Ubuntu Server 26.04 amd64 accesible por SSH. Instala
Docker y Compose si faltan y despliega desde cero en `$HOME/tp1-devops`.
Este job no ejecuta `create_ec2.py` ni necesita credenciales de la API de AWS:
la instancia, el Security Group y la llave se crean antes, desde una PC.

El job solo aparece con `DEPLOY_ENABLED=true`, la rama seleccionada en
`DEPLOY_BRANCH` y proteccion de rama. Se ejecuta automaticamente al aprobar
los jobs anteriores. Para la verificacion se uso `DEPLOY_BRANCH=feat/tomi`;
para la entrega corresponde `main`. Fuera de una sesion activa del sandbox,
dejar `DEPLOY_ENABLED` sin definir: la EC2 anterior ya no existe y el job fallaria.
`resource_group` serializa despliegues; `interruptible: false` evita que una
pipeline nueva cancele automaticamente un despliegue en curso. No ejecutar
pipelines viejas para desplegar salvo rollback deliberado.

## Preparacion de cada sesion del sandbox

### Antes de crear la EC2: acceso del runner

1. Subir los cambios y ejecutar manualmente `diagnostico-red-runner` (boton Play).
   Usa el mismo tag `runner-without-dind` que el deploy y no necesita AWS.
2. Guardar la linea `RUNNER_SSH_CIDR=.../32` y el ID del runner. La IP observada
   por HTTPS sin proxy no garantiza salida SSH ni IP estatica; si hay NAT con
   varias salidas, confirmar las IP con el administrador del runner.
3. Preparar AWS CLI y las credenciales temporales localmente. Confirmar sesion,
   region, subred publica y key pair de esa sesion antes de crear recursos.
4. Ejecutar `create_ec2.py` con `--ssh-cidr IP_PC/32` y
   `--runner-ssh-cidr IP_RUNNER/32`, ademas de region, subnet y key name.
   Los valores `IP_PC` e `IP_RUNNER` son marcadores, no direcciones reales.
   El argumento del runner se puede repetir para varias salidas verificadas.
5. Usar el mismo `--state` al reintentar o agregar una IP de runner a la misma
   instancia. Solo usar otro estado para una nueva instancia/sesion deliberada.
   Quitar/cambiar una IP previamente autorizada exige revisar la regla anterior:
   el script rechaza reglas adicionales en lugar de borrarlas automaticamente.

El script mantiene HTTPS 443 publico y SSH 22 solo para las IPv4 `/32`
indicadas; no abre 80 ni los puertos de las APIs o DB. Agregar acceso de runner
a un estado existente no crea otra instancia. No ejecutar `deploy.py` local
despues de crear: el despliegue de Parte 2 lo hara GitLab.

Referencia: [reglas de Security Groups de AWS](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/security-group-rules-reference.html).

### Variables de GitLab

Todas deben estar protegidas. Los tokens deben estar enmascarados, sin expansion.
Los archivos multilinea pueden no admitir Masked: nunca imprimirlos en el log
ni habilitar CI_DEBUG_TRACE. Las variables deben estar disponibles para el
entorno `aws-sandbox` (o scope `*`).

| Variable | Tipo | Contenido |
|---|---|---|
| `DEPLOY_ENABLED` | Variable | `true` solo al tener todo preparado |
| `DEPLOY_BRANCH` | Variable | `feat/tomi` inicialmente; `main` para la entrega |
| `EC2_HOST` | Variable | IP publica o DNS de la instancia de la sesion |
| `EC2_USER` | Variable | `ubuntu` (valor predeterminado) |
| `SSH_PRIVATE_KEY` | File | Clave privada de esa EC2, terminada en salto de linea |
| `SSH_KNOWN_HOSTS` | File | Clave publica SSH del servidor verificada por un canal confiable |
| `DB_ENV` | File | Contenido completo del `.env` de DB |
| `API_CLIENTES_ENV` | File | Contenido completo del `.env` de clientes |
| `API_PAGOS_ENV` | File | Contenido completo del `.env` de pagos |
| `API_FACTURAS_ENV` | File | Contenido completo del `.env` de facturas |
| `API_TRANSACCIONES_ENV` | File | Contenido completo del `.env` de transacciones |
| `API_TARJETAS_ENV` | File | Contenido completo del `.env` de tarjetas |
| `DOCKERHUB_PULL_USER` | Variable | Cuenta para descargar las siete imagenes |
| `DOCKERHUB_PULL_TOKEN` | Variable | PAT de solo lectura de esa cuenta |

Se reutilizan `DOCKERHUB_USER_1` y `DOCKERHUB_USER_2` para validar repositorios.
La cuenta de pull debe poder leer los siete repositorios: si son publicos basta
una cuenta; si se privatizan debe tener acceso a todos. No se envian los tokens
de escritura de los builds a EC2. El login remoto recibe el PAT por stdin y su
configuracion temporal se borra al terminar esa sesion, tambien ante errores.

Los `.env` deben conservar los nombres de bases y credenciales coherentes con
`db/init-scripts` y los ejemplos por servicio. Cambiar passwords en variables
no cambia automaticamente los usuarios de una DB ya inicializada.
Los secretos se transfieren por SSH y quedan con permisos 600. No se guardan
como artifacts. El paquete contiene solo Compose, su override y los `.env`;
los scripts de inicializacion ya forman parte de la imagen de DB.

El Security Group debe permitir 443 y SSH desde la salida publica del runner,
no solo desde la PC del integrante. Mantener 80 y los puertos de DB/APIs cerrados.
Cada sesion del sandbox requiere revisar IP, llave y clave de host. No obtener
`known_hosts` con un `ssh-keyscan` sin verificar dentro del job y no desactivar
`StrictHostKeyChecking`. Procedimiento de referencia:
[SSH en GitLab CI](https://docs.gitlab.com/ci/jobs/ssh_keys/).

## Comprobacion

1. Sin `DEPLOY_ENABLED`, el push ejecuta los controles e imagenes como antes.
2. Con variables completas, activar la variable y lanzar una pipeline nueva
   de la rama elegida. No usar artifacts expirados de una pipeline anterior.
3. `desplegar-ec2` debe validar los siete artifacts, instalar dependencias,
   descargar los digests y ejecutar `compose up --wait` sin reconstruir.
4. El mismo job prueba `/`, `/api/clientes`, `/api/pagos`, `/api/facturas`,
   `/api/transacciones` y `/api/tarjetas` por HTTPS. Un redirect o error no pasa.
5. Solo despues de las seis respuestas exitosas genera
   `reports/deploy/deployment.json` con commit, destino y digests, sin secretos.
6. En AWS comprobar contenedores y probar CRUD y persistencia para completar
   la evidencia funcional. Las respuestas HTTP solas no prueban todo el negocio.

Se conserva por ahora el certificado autofirmado de la imagen web y la
verificacion equivalente a `curl -k` del script de Parte 1. Prueba HTTPS, pero
no valida identidad TLS. Generar y montar una clave exclusiva por instancia
en lugar de incluirla en la imagen queda pendiente de mejora.

Un fallo de pull impide ejecutar `up`; un fallo de arranque o HTTPS deja el job
rojo. No hay rollback automatico ni garantia de cero downtime. No se ejecuta
`down -v` ni se eliminan volumenes; conservar datos depende de la vida del disco
de EC2. Las sesiones nuevas del sandbox requieren datos nuevos o restauracion.

Pruebas locales sin AWS: `python -m unittest discover -s tests -p test_ci_deploy.py`.
Validan publicaciones completas, SHA, digest, repositorio y bloqueo de ramas
no protegidas. No sustituyen la ejecucion real del job.
