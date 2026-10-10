#!/usr/bin/env python3
"""Build/push local y despliegue remoto; solo usa la biblioteca estandar."""
import argparse
import json
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
SERVICES = {
    "db-fintech-g14": "db",
    "api-clientes-g14": "api-clientes",
    "api-pagos-g14": "api-pagos",
    "api-facturas-g14": "api-facturas",
    "api-transacciones-g14": "api-transacciones",
    "api-tarjetas-g14": "api-tarjetas",
    "web-fintech-g14": "web",
}
ENDPOINTS = ("/", "/api/clientes", "/api/pagos", "/api/facturas",
             "/api/transacciones", "/api/tarjetas")

# Bash se ejecuta solamente en Ubuntu remoto, no en Windows.
CHECK_OS = """set -euo pipefail
. /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 26.04 ]] || {
  echo 'Se requiere Ubuntu Server 26.04.' >&2; exit 1;
}
sudo -n true
"""
INSTALL = CHECK_OS + """
if ! command -v docker >/dev/null || ! sudo docker compose version >/dev/null 2>&1; then
  sudo apt-get update
  sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  printf 'Types: deb\\nURIs: https://download.docker.com/linux/ubuntu\\nSuites: %s\\nComponents: stable\\nArchitectures: %s\\nSigned-By: /etc/apt/keyrings/docker.asc\\n' \\
    "${UBUNTU_CODENAME:-$VERSION_CODENAME}" "$(dpkg --print-architecture)" |
    sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null
  sudo apt-get update
  sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y \\
    docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo systemctl enable --now docker
install -d -m 700 "$HOME/tp1-devops"
"""
START = """set -euo pipefail
cd "$HOME/tp1-devops"
chmod 600 .env db/.env api-*/.env
sudo docker compose config --quiet
sudo docker compose pull
sudo docker compose up -d --wait --wait-timeout 300
sudo docker compose ps
"""


def run(command, **kwargs):
    """Listas de argumentos: sin shell local ni interpolacion de secretos."""
    return subprocess.run(command, cwd=ROOT, check=True, **kwargs)


def load_images():
    # config incluye secretos: capturar en memoria, nunca mostrar ni guardar JSON.
    result = run(["docker", "compose", "config", "--format", "json"],
                 capture_output=True, text=True, encoding="utf-8")
    config = json.loads(result.stdout)
    if set(config["services"]) != set(SERVICES):
        raise ValueError("Los servicios del Compose no coinciden con este deploy.py.")
    images = {}
    for name in SERVICES:
        service = config["services"][name]
        if "build" in service:
            raise ValueError("El Compose remoto debe usar image, sin build.")
        image = service.get("image", "")
        if not re.fullmatch(r"[a-z0-9_-]+/[a-z0-9._-]+:[A-Za-z0-9._-]+", image):
            raise ValueError(f"Imagen Docker Hub invalida para {name}.")
        images[name] = image
    # Este script y create_ec2.py se corresponden con el puerto actual del TP.
    ports = config["services"]["web-fintech-g14"].get("ports", [])
    if len(ports) != 1 or str(ports[0]["published"]) != "8443" or ports[0]["target"] != 443:
        raise ValueError("Se espera exclusivamente el mapeo HTTPS 8443:443 en web.")
    if any(config["services"][name].get("ports") for name in SERVICES if name != "web-fintech-g14"):
        raise ValueError("Solo web puede publicar puertos.")
    return images


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Un redirect no cuenta como un endpoint funcionando.


def verify(host, timeout):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE  # Equivalente a curl -k para este TP.
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=context), NoRedirect())
    for endpoint in ENDPOINTS:
        url = f"https://{host}:8443{endpoint}"
        deadline = time.monotonic() + timeout
        last_error = "sin respuesta"
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            try:
                with opener.open(url, timeout=min(10, max(0.1, remaining))) as response:
                    if 200 <= response.status < 300:
                        print(f"OK HTTP {response.status}: {url}", flush=True)
                        break
                    last_error = f"HTTP {response.status}"
            except urllib.error.HTTPError as error:
                last_error = f"HTTP {error.code}"
                error.close()
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                last_error = str(error)
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(10, remaining))
        else:
            raise RuntimeError(f"Fallo {url}: {last_error}. Revisar Security Group y logs.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="IP publica o DNS de la EC2")
    parser.add_argument("key", type=Path, help="Clave privada SSH .pem")
    parser.add_argument("--user", default="ubuntu")
    parser.add_argument("--skip-images", action="store_true",
                        help="Reutilizar imagenes publicadas, sin build/push/login local")
    parser.add_argument("--verify-timeout", type=int, default=300,
                        help="Segundos de espera maxima por endpoint (300)")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", args.host):
        parser.error("IP/DNS invalido.")
    if not re.fullmatch(r"[a-z_][a-z0-9_-]*", args.user):
        parser.error("Usuario SSH invalido.")
    key = args.key.expanduser().resolve()
    if not key.is_file():
        parser.error("No existe la clave SSH.")
    if args.verify_timeout <= 0:
        parser.error("--verify-timeout debe ser positivo.")
    for executable in ("docker", "ssh"):
        if not shutil.which(executable):
            raise RuntimeError(f"Falta instalar {executable} o agregarlo al PATH.")
    files = ["docker-compose.yml", ".env"] + [
        f"{directory}/.env" for directory in SERVICES.values() if directory != "web"]
    for name in files:
        if not (ROOT / name).is_file() or not (ROOT / name).stat().st_size:
            raise RuntimeError(f"Falta completar {name}.")
    if not (ROOT / "db/init-scripts").is_dir():
        raise RuntimeError("Falta db/init-scripts.")
    run(["docker", "info"], stdout=subprocess.DEVNULL)
    run(["docker", "compose", "version"])
    images = load_images()
    ssh = ["ssh", "-i", str(key), "-o", "ConnectTimeout=15", "-o",
           "ServerAliveInterval=30", f"{args.user}@{args.host}"]
    print("1. Verificando SSH y Ubuntu 26.04...", flush=True)
    run(ssh + ["bash -s"], input=CHECK_OS.encode())
    if not args.skip_images:
        print("2. Construyendo y publicando las siete imagenes...", flush=True)
        logged_in = set()
        for name, directory in SERVICES.items():
            image = images[name]
            account = image.split("/", 1)[0]
            if account not in logged_in:
                print(f"Login Docker Hub: {account}. Usar un token de acceso.", flush=True)
                run(["docker", "login", "--username", account])
                logged_in.add(account)
            run(["docker", "build", "--platform", "linux/amd64", "-t", image,
                 "-f", f"{directory}/Dockerfile", directory])
            run(["docker", "push", image])
    print("3. Instalando Docker y Compose en Ubuntu remoto...", flush=True)
    run(ssh + ["bash -s"], input=INSTALL.encode())
    print("4. Copiando Compose, .env e init-scripts por SSH...", flush=True)
    # El archivo temporal incluye secretos; permisos 600 en POSIX y eliminacion
    # automatica al salir. En Windows queda en la carpeta temporal del usuario.
    with tempfile.TemporaryFile() as bundle:
        with tarfile.open(fileobj=bundle, mode="w:gz") as archive:
            for name in files + ["db/init-scripts"]:
                archive.add(ROOT / name, arcname=name)
        bundle.seek(0)
        run(ssh + ['umask 077; tar -xzf - -C "$HOME/tp1-devops"'], stdin=bundle)
    print("5. Pull y up de imagenes publicas...", flush=True)
    run(ssh + ["bash -s"], input=START.encode())
    print("6. Probando web y cinco APIs por HTTPS desde tu computadora...", flush=True)
    verify(args.host, args.verify_timeout)
    print(f"Despliegue verificado: https://{args.host}:8443")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        # No mostrar stdout capturado de Compose: puede contener passwords.
        print(f"ERROR: {error.cmd[0]} termino con codigo {error.returncode}.", file=sys.stderr)
        sys.exit(1)
    except (ValueError, RuntimeError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("Interrumpido. Los recursos remotos existentes se conservan.", file=sys.stderr)
        sys.exit(130)
