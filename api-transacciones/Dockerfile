# Etapa 1: Construccion o compilacion
FROM golang:1.22-alpine AS build

WORKDIR /app

COPY go.mod go.sum ./

RUN go mod download

COPY . .


RUN CGO_ENABLED=0 GOOS=linux go build -o api-transacciones .


FROM alpine:3.20

WORKDIR /app


RUN apk add --no-cache ca-certificates


RUN addgroup -g 10001 app && \
    adduser -D -u 10001 -G app -s /sbin/nologin app

COPY --from=build /app/api-transacciones .

USER app

EXPOSE 8080

ENTRYPOINT ["./api-transacciones"]
