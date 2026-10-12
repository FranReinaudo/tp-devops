# Etapa de compilacion

FROM maven:3.9.9-eclipse-temurin-21 AS build

WORKDIR /app

#
COPY pom.xml .

# Descargar dependencias de maven
RUN mvn dependency:go-offline -B 

# Copiar codigo fuente en el contenedor de docker
COPY src ./src

# Compilacion: Borrar compilaciones anteriores, generamos el .jar y no ejecutamos test durante el build
RUN mvn clean package -DskipTests

# Etapa de ejecucion (Multistaging)
# Solo traemos la imagen de java para poder ejecutar codigo, pero ya no traemos maven
FROM eclipse-temurin:21-jre-jammy

# No confundir, no es el mismo file de la primera etapa
WORKDIR /app

# A la etapa de compilacion la llamamos build ( AS build ), buscamos el .jar generado y lo copiamos en esta nueva imagen
COPY --from=build /app/target/*.jar app.jar

RUN groupadd --gid 10001 app && \
    useradd --uid 10001 --gid app --create-home \
      --shell /usr/sbin/nologin app

# Sacamos el usuario root
USER app

# La aplicacion dentro del contenedor escucha en el puerto 8080
EXPOSE 8080

ENTRYPOINT ["java", "-jar", "app.jar"]