FROM golang:1.26-alpine3.23 AS gosu-build

# Commit de gosu 1.19; recompilar evita heredar Go 1.24.6 del binario publicado.
# Go verifica el modulo y sus dependencias mediante sum.golang.org.
RUN CGO_ENABLED=0 GOBIN=/out go install -trimpath github.com/tianon/gosu@6456aaa
RUN go version -m /out/gosu && /out/gosu --version

FROM mariadb:11.8.9-ubi9

COPY --from=gosu-build /out/gosu /usr/local/bin/gosu
# Verificar el cambio de usuario que necesita el entrypoint de MariaDB.
RUN gosu --version && \
    test "$(gosu mysql id -u)" = "$(id -u mysql)" && \
    gosu mysql mariadbd --version

COPY init-scripts/ /docker-entrypoint-initdb.d/
