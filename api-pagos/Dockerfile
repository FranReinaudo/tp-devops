FROM node:24-trixie-slim

WORKDIR /imagen

COPY package.json package-lock.json ./

RUN npm ci

COPY . .

USER node

CMD ["npm", "start"]
