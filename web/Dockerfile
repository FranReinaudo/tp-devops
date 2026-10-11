FROM node:20-alpine AS build

WORKDIR /app

COPY package*.json ./

RUN npm ci

COPY . .
RUN npm run build

FROM nginx:alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx/nginx.conf /etc/nginx/conf.d/default.conf

RUN apk add --no-cache openssl && \
    mkdir -p /etc/nginx/certs && \
    openssl req -x509 -newkey rsa:2048 -nodes \
      -keyout /etc/nginx/certs/server.key \
      -out /etc/nginx/certs/server.crt \
      -days 365 \
      -subj "/CN=fintech-nova-g14" && \
    chown -R nginx:nginx /etc/nginx/certs && \
    chmod 600 /etc/nginx/certs/server.key && \
    chown -R nginx:nginx /var/cache/nginx && \
    sed -i \
      -e '/^[[:space:]]*user[[:space:]]/d' \
      -e 's@/var/run/nginx.pid@/tmp/nginx.pid@g' \
      -e 's@/run/nginx.pid@/tmp/nginx.pid@g' \
      /etc/nginx/nginx.conf

USER nginx

EXPOSE 443