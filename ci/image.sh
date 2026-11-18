#!/bin/sh
set -eu

: "${SERVICE:?Falta SERVICE}"
: "${CI_COMMIT_SHA:?Falta CI_COMMIT_SHA}"

# Los nombres coinciden con docker-compose.yml y los repositorios de la Parte 1.
case "$SERVICE" in
  db) account=1; repository=db-fintech-g14 ;;
  web) account=1; repository=web-fintech-g14 ;;
  api-facturas|api-transacciones) account=1; repository="${SERVICE}-g14" ;;
  api-clientes|api-pagos|api-tarjetas) account=2; repository="${SERVICE}-g14" ;;
  *) echo "Servicio desconocido: $SERVICE" >&2; exit 1 ;;
esac

publish=false
# Nunca publicar desde merge requests, aunque provengan de una rama protegida.
if [ "${CI_COMMIT_REF_PROTECTED:-false}" = true ] &&
   [ -n "${CI_COMMIT_BRANCH:-}" ] &&
   [ "${CI_PIPELINE_SOURCE:-}" != merge_request_event ]; then
  publish=true
fi

if [ "$publish" = true ]; then
  if [ "$account" = 1 ]; then
    hub_user=${DOCKERHUB_USER_1:?Configurar DOCKERHUB_USER_1 en GitLab}
    hub_token=${DOCKERHUB_TOKEN_1:?Configurar DOCKERHUB_TOKEN_1 en GitLab}
  else
    hub_user=${DOCKERHUB_USER_2:?Configurar DOCKERHUB_USER_2 en GitLab}
    hub_token=${DOCKERHUB_TOKEN_2:?Configurar DOCKERHUB_TOKEN_2 en GitLab}
  fi
fi

report_dir="reports/$SERVICE"
mkdir -p "$report_dir"
image="fintech-ci/${SERVICE}:${CI_COMMIT_SHA}"
trivy_image=aquasec/trivy:0.74.0

echo "Construyendo $SERVICE"
docker build --pull --label "org.opencontainers.image.revision=$CI_COMMIT_SHA" \
  --tag "$image" "$SERVICE"
docker image inspect "$image" --format '{{.Id}}' > "$report_dir/image.id"
printf 'commit=%s\nservice=%s\nscanner=%s\n' "$CI_COMMIT_SHA" "$SERVICE" "$trivy_image" \
  > "$report_dir/build.txt"

# El socket pertenece al daemon DinD temporal. No montamos rutas del checkout:
# esas rutas no necesariamente existen dentro del contenedor DinD.
echo "Analizando $SERVICE con Trivy"
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
  "$trivy_image" image --image-src docker --scanners vuln \
  --timeout 15m --no-progress --format json --exit-code 0 "$image" \
  > "$report_dir/trivy.json"

# Convertir el mismo resultado evita repetir el escaneo o cambiar la DB de CVEs
# entre la generacion del reporte y la decision de publicar.
convert_report() {
  docker run --rm -i --entrypoint sh "$trivy_image" -c \
    'cat > /tmp/report.json; exec trivy convert --scanners vuln "$@" /tmp/report.json' sh "$@" \
    < "$report_dir/trivy.json"
}
convert_report --format table --exit-code 0 > "$report_dir/trivy.txt"
if convert_report --format table --severity CRITICAL --exit-code 1 \
    > "$report_dir/gate.txt"; then
  echo "Control aprobado: no se detectaron vulnerabilidades CRITICAL."
else
  cat "$report_dir/gate.txt"
  echo "Publicacion bloqueada: vulnerabilidades CRITICAL o error al evaluar el reporte." >&2
  exit 1
fi

if [ "$publish" != true ]; then
  echo "Analisis completado. Sin push: se publica solo desde ramas protegidas fuera de MR."
  exit 0
fi

# Configuracion temporal fuera del checkout y de los artifacts.
export DOCKER_CONFIG
DOCKER_CONFIG=$(mktemp -d)
trap 'rm -f "$DOCKER_CONFIG/config.json"; rmdir "$DOCKER_CONFIG"' EXIT
printf '%s' "$hub_token" | docker login --username "$hub_user" --password-stdin
unset hub_token
target="${hub_user}/${repository}:${CI_COMMIT_SHA}"
docker tag "$image" "$target"
docker push "$target"
printf '%s\n' "$target" > "$report_dir/published-image.txt"
docker image inspect "$target" --format '{{json .RepoDigests}}' > "$report_dir/published-digests.json"
echo "Publicada $target"
