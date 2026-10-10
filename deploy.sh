#!/usr/bin/env bash
# Ejecutar localmente desde WSL/Linux con Docker, Compose, SSH, tar y curl.
set -Eeuo pipefail
umask 077

usage() {
  echo "Uso: bash deploy.sh <IP-o-DNS-EC2> <ruta-clave.pem> [usuario-SSH]"
  echo "Ubuntu 26.04; usuario predeterminado: ubuntu. HTTPS: 8443."
}
[[ $# -ge 2 && $# -le 3 ]] || { usage; exit 1; }
host=$1
key=$2
user=${3:-ubuntu}
[[ $host =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ && $user =~ ^[a-z_][a-z0-9_-]*$ ]] || {
  echo "IP/DNS o usuario SSH invalido." >&2; exit 1;
}
[[ -f $key ]] || { echo "No existe la clave SSH: $key" >&2; exit 1; }
cd "$(dirname "${BASH_SOURCE[0]}")"
for command in docker ssh tar curl; do
  command -v "$command" >/dev/null || { echo "Falta instalar $command" >&2; exit 1; }
done
docker info >/dev/null
docker compose version

directories=(db api-clientes api-pagos api-facturas api-transacciones api-tarjetas web)
services=(db-fintech-g14 api-clientes-g14 api-pagos-g14 api-facturas-g14 api-transacciones-g14 api-tarjetas-g14 web-fintech-g14)
files=(docker-compose.yml .env)
for directory in "${directories[@]:0:6}"; do
  files+=("$directory/.env")
done
for file in "${files[@]}"; do
  [[ -s $file ]] || { echo "Falta completar $file" >&2; exit 1; }
done
# Valida sin imprimir las credenciales interpoladas.
docker compose config --quiet
ssh_options=(-i "$key" -o ConnectTimeout=15 -o ServerAliveInterval=30)
remote="$user@$host"
echo "Verificando SSH y sistema operativo..."
ssh "${ssh_options[@]}" "$remote" 'bash -s' <<'REMOTE'
set -euo pipefail
. /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 26.04 ]] || {
  echo "Este script requiere Ubuntu Server 26.04." >&2; exit 1;
}
sudo -n true
REMOTE

declare -A logged_in=()
for index in "${!services[@]}"; do
  # config puede incluir tambien las imagenes de las dependencias (DB).
  image=''
  candidates=$(docker compose config --images "${services[$index]}")
  while IFS= read -r candidate; do
    candidate=${candidate%$'\r'}
    if [[ $candidate == */"${services[$index]}":* ]]; then
      image=$candidate
    fi
  done <<< "$candidates"
  [[ $image =~ ^([a-z0-9_-]+)/[a-z0-9._-]+:[a-zA-Z0-9._-]+$ ]] || {
    echo "Referencia de Docker Hub invalida para ${services[$index]}" >&2; exit 1;
  }
  account=${BASH_REMATCH[1]}
  if [[ -z ${logged_in[$account]:-} ]]; then
    echo "Inicia sesion en Docker Hub como $account (usar un token de acceso)."
    docker login --username "$account"
    logged_in[$account]=yes
  fi
  echo "Construyendo y publicando $image..."
  docker build --platform linux/amd64 -t "$image" -f "${directories[$index]}/Dockerfile" "${directories[$index]}"
  docker push "$image"
done

echo "Instalando Docker y Compose en la EC2..."
ssh "${ssh_options[@]}" "$remote" 'bash -s' <<'REMOTE'
set -euo pipefail
if ! command -v docker >/dev/null || ! sudo docker compose version >/dev/null 2>&1; then
  sudo apt-get update
  sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  . /etc/os-release
  printf 'Types: deb\nURIs: https://download.docker.com/linux/ubuntu\nSuites: %s\nComponents: stable\nArchitectures: %s\nSigned-By: /etc/apt/keyrings/docker.asc\n' \
    "${UBUNTU_CODENAME:-$VERSION_CODENAME}" "$(dpkg --print-architecture)" |
    sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null
  sudo apt-get update
  sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y \
    docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo systemctl enable --now docker
install -d -m 700 "$HOME/tp1-devops"
REMOTE

echo "Copiando Compose, variables privadas e init-scripts por SSH..."
tar -czf - "${files[@]}" db/init-scripts |
  ssh "${ssh_options[@]}" "$remote" 'umask 077; tar -xzf - -C "$HOME/tp1-devops"'

echo "Descargando imagenes publicas y levantando los siete servicios..."
ssh "${ssh_options[@]}" "$remote" 'bash -s' <<'REMOTE'
set -euo pipefail
cd "$HOME/tp1-devops"
chmod 600 .env db/.env api-*/.env
sudo docker compose config --quiet
sudo docker compose pull
sudo docker compose up -d --wait --wait-timeout 300
sudo docker compose ps
REMOTE

echo "Probando HTTPS desde tu maquina (espera de hasta 5 minutos por endpoint)..."
for endpoint in / /api/clientes /api/pagos /api/facturas /api/transacciones /api/tarjetas; do
  passed=false
  for ((attempt=1; attempt<=30; attempt++)); do
    status=$(curl -k -s -o /dev/null -w '%{http_code}' --connect-timeout 5 --max-time 10 \
      "https://$host:8443$endpoint") || status=000
    if [[ $status =~ ^2[0-9][0-9]$ ]]; then
      echo "OK HTTP $status: https://$host:8443$endpoint"
      passed=true
      break
    fi
    sleep 10
  done
  if [[ $passed != true ]]; then
    echo "Fallo $endpoint (HTTP $status). Revisar Security Group y logs en la EC2." >&2
    ssh "${ssh_options[@]}" "$remote" 'cd "$HOME/tp1-devops" && sudo docker compose ps' || true
    exit 1
  fi
done
echo "Despliegue verificado: https://$host:8443"
