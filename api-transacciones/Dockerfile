# Etapa 1: Construccion o compilacion
FROM golang:1.26-alpine3.23 AS build

WORKDIR /app

COPY go.mod go.sum ./

RUN go mod download

COPY . .


RUN CGO_ENABLED=0 GOOS=linux go build -o api-transacciones .


FROM alpine:3.23

WORKDIR /app

# ca-certificates instala los certificados para conexiones HTTPS. Esta API llama a https://ipapi.co
RUN apk add --no-cache ca-certificates && \
    addgroup -S -g 10001 app && \
    adduser -S -D -H -u 10001 -G app app

COPY --from=build /app/api-transacciones .

USER app

EXPOSE 8080

ENTRYPOINT ["./api-transacciones"]
