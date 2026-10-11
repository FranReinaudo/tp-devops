# Etapa 1: Construccion o compilacion
FROM golang:1.22-alpine AS build

WORKDIR /app

COPY go.mod go.sum ./

RUN go mod download

COPY . .

# Convertir a binario ejecutable, lo compilamos para linux ya que nuestro contenedor ejecuta linux
RUN CGO_ENABLED=0 GOOS=linux go build -o api-transacciones .


# Etapa 2: Ejecucion
FROM alpine:3.20

WORKDIR /app

# ca-certificates instala los certificados para conexiones HTTPS. Esta API llama a https://ipapi.co
RUN apk add --no-cache ca-certificates

COPY --from=build /app/api-transacciones .

USER app

EXPOSE 8080

ENTRYPOINT ["./api-transacciones"]
