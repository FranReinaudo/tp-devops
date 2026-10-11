# web (Vite)

Panel único que consume las 5 APIs del TP (clientes, pagos, facturas, transacciones, tarjetas).
Es JavaScript vanilla + Vite (sin framework), pensado para mantener el ejercicio de Docker en
foco. Todas las llamadas van a rutas relativas `/api/<servicio>/...`.

## Cómo levantar en LOCAL (sin Docker)

### Opción A: con `npm run dev` (recomendado para desarrollar el front)
Vite trae un proxy configurado en `vite.config.js` que redirige cada `/api/<servicio>` al puerto
correspondiente en tu máquina. Para que funcione, corran las 5 APIs sueltas (ver el `README.md`
de cada `api-*`) en estos puertos:

| Servicio            | Puerto sugerido en local |
|----------------------|--------------------------|
| api-clientes         | 8081                     |
| api-pagos            | 8082                     |
| api-facturas         | 8083                     |
| api-transacciones    | 8084                     |
| api-tarjetas         | 8085                     |

```sh
cd web
npm install
npm run dev
```
Abrir `http://localhost:5173`.

### Opción B: build + servir estático (simula producción)
```sh
cd web
npm install
npm run build      # genera dist/
npm run preview    # sirve dist/ en un puerto local, PERO sin el proxy de /api
```
Para probar `/api/...` de verdad como en producción hace falta el reverse proxy de NGINX — por
eso el flujo real de este TP es dockerizar `web/` con NGINX sirviendo `dist/` (ver Dockerfile a
crear) y usando `nginx/nginx.conf`, que ya viene armado con los 5 proxys.

## Portada del grupo

La portada está en `index.html`, antes del panel de las APIs. Incluye los cuatro
integrantes y sus legajos, y permanece visible al cambiar de pestaña:

| Integrante | Legajo |
| --- | --- |
| Acosta, Joaquin Ezequiel | 86591 |
| Bottero, Constantino | 400892 |
| Mina, Tomás | 87680 |
| Reinaudo, Francisco | 400281 |

## Docker y actualización de la portada

El `Dockerfile` construye el frontend con Node y Vite, y sirve el resultado con
NGINX por HTTPS. Para publicar la versión con la portada, ejecutar desde la raíz
del proyecto con una cuenta autorizada para el repositorio de Docker Hub:

```powershell
docker build --platform linux/amd64 -t joaquinacosta/web-fintech-g14:1.0.1 -f web/Dockerfile web
docker login --username joaquinacosta
docker push joaquinacosta/web-fintech-g14:1.0.1
```

Después de que el push termine correctamente, usar `version_web=1.0.1` en el
`.env` de la raíz y actualizar la instancia:

```powershell
python deploy.py 54.242.64.16 "C:\Users\franr\.ssh\academy-g14.pem" --skip-images
```

En otra sesión del sandbox, reemplazar la IP por la correspondiente a esa sesión.
Abrir la aplicación desplegada y tomar una nueva captura que muestre la URL,
la portada con los cuatro integrantes y el panel. Una captura anterior a esta
actualización no acredita la portada.
