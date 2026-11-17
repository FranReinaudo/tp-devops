FROM node:24-bookworm-slim AS dependencies

WORKDIR /imagen

COPY package.json package-lock.json ./

RUN npm ci --omit=dev

FROM node:24-bookworm-slim

WORKDIR /imagen

COPY --from=dependencies /imagen/node_modules ./node_modules
COPY package.json ./
COPY src/ ./src/

USER node

CMD ["npm", "start"]
