FROM node:24-bookworm-slim

WORKDIR /imagen

COPY package.json package-lock.json .

RUN npm ci

COPY . .

CMD ["npm", "start"]