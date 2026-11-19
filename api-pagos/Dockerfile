# Etapa 1: instalacion de dependencias de produccion
FROM node:24-trixie-slim AS dependencies

WORKDIR /imagen

COPY package.json package-lock.json ./

# La cache de npm queda en esta etapa y no llega a la imagen final.
RUN npm ci --omit=dev

# Etapa 2: ejecucion (Multistaging)
FROM node:24-trixie-slim

WORKDIR /imagen

COPY --from=dependencies /imagen/node_modules ./node_modules
COPY package.json ./
COPY src/ ./src/

USER node

CMD ["npm", "start"]
