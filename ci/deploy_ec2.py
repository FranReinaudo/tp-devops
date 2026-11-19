"""Despliega exclusivamente las siete publicaciones de esta pipeline por SSH."""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import deploy


def required(env, name):
    value = env.get(name, "")
    if not value.strip():
        raise ValueError(f"Falta configurar {name}")
    return value


def publication_manifest(root, env):
    sha = required(env, "CI_COMMIT_SHA")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("CI_COMMIT_SHA invalido")
    accounts = {n: required(env, f"DOCKERHUB_USER_{n}") for n in (1, 2)}
    if any(not re.fullmatch(r"[a-z0-9_-]+", user) for user in accounts.values()):
        raise ValueError("Cuenta Docker Hub invalida")
    images = {}
    for service, directory in deploy.SERVICES.items():
        account = 2 if directory in {"api-clientes", "api-pagos", "api-tarjetas"} else 1
        repository = f"{accounts[account]}/{service}"
        report = root / "reports" / directory
        if (report / "published-image.txt").read_text().strip() != f"{repository}:{sha}":
            raise ValueError(f"Publicacion de otro commit o repositorio: {directory}")
        digests = json.loads((report / "published-digests.json").read_text())
        if not isinstance(digests, list):
            raise ValueError(f"Reporte de digests invalido: {directory}")
        matches = {item for item in digests if isinstance(item, str)
                   and re.fullmatch(re.escape(repository) + r"@sha256:[0-9a-f]{64}", item)}
        if len(matches) != 1:
            raise ValueError(f"Falta un digest inequivoco para {directory}")
        images[service] = {"image": matches.pop()}
    return {"services": images}


def add_bytes(archive, name, data):
    entry = tarfile.TarInfo(name)
    entry.size = len(data)
    entry.mode = 0o600
    archive.addfile(entry, io.BytesIO(data))


def main():
    env = os.environ
    if env.get("CI_COMMIT_REF_PROTECTED") != "true" or not env.get("CI_COMMIT_BRANCH"):
        raise ValueError("Deploy requiere una rama protegida")
    if env.get("CI_PIPELINE_SOURCE") == "merge_request_event":
        raise ValueError("No se despliega desde merge requests")
    manifest = publication_manifest(deploy.ROOT, env)
    host = required(env, "EC2_HOST")
    user = env.get("EC2_USER", "ubuntu")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", host):
        raise ValueError("EC2_HOST invalido")
    if not re.fullmatch(r"[a-z_][a-z0-9_-]*", user):
        raise ValueError("EC2_USER invalido")
    files = {}
    for variable in ("SSH_PRIVATE_KEY", "SSH_KNOWN_HOSTS"):
        path = Path(required(env, variable))
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"{variable} debe ser una variable File no vacia")
        files[variable] = path
    secrets = {}
    for directory in deploy.SERVICES.values():
        if directory == "web":
            continue
        variable = directory.upper().replace("-", "_") + "_ENV"
        path = Path(required(env, variable))
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"{variable} debe ser una variable File no vacia")
        secrets[f"{directory}/.env"] = path.read_bytes()
    pull_user = required(env, "DOCKERHUB_PULL_USER")
    pull_token = required(env, "DOCKERHUB_PULL_TOKEN")
    if not re.fullmatch(r"[a-z0-9_-]+", pull_user):
        raise ValueError("DOCKERHUB_PULL_USER invalido")
    report = deploy.ROOT / "reports/deploy"
    report.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tp2-deploy-") as temporary:
        temporary = Path(temporary)
        for variable, filename in (("SSH_PRIVATE_KEY", "key"), ("SSH_KNOWN_HOSTS", "known_hosts")):
            shutil.copyfile(files[variable], temporary / filename)
            (temporary / filename).chmod(0o600)
        ssh = ["ssh", "-i", str(temporary / "key"), "-o", "BatchMode=yes",
               "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", f"UserKnownHostsFile={temporary / 'known_hosts'}",
               "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=30", f"{user}@{host}"]

        def remote(command, **kwargs):
            return subprocess.run(ssh + [command], check=True, **kwargs)

        print("Preparando Docker y Compose en EC2...", flush=True)
        remote("bash -s", input=deploy.INSTALL.encode())
        # Unicamente Compose y secretos necesarios; nunca el checkout entero.
        with tempfile.TemporaryFile() as bundle:
            with tarfile.open(fileobj=bundle, mode="w:gz") as archive:
                add_bytes(archive, "docker-compose.yml", (deploy.ROOT / "docker-compose.yml").read_bytes())
                add_bytes(archive, "compose.images.json", json.dumps(manifest).encode())
                values = [f"DOCKERHUB_USER_{n}={env[f'DOCKERHUB_USER_{n}']}" for n in (1, 2)]
                values += [f"version_{directory.replace('api-', 'api_')}={env['CI_COMMIT_SHA']}"
                           for directory in deploy.SERVICES.values()]
                add_bytes(archive, ".env", ("\n".join(values) + "\n").encode())
                for name, data in secrets.items():
                    add_bytes(archive, name, data)
            bundle.seek(0)
            remote('umask 077; tar -xzf - -C "$HOME/tp1-devops"', stdin=bundle)
        # Token por stdin, config efimera y borrado en la misma sesion SSH.
        script = '''set -euo pipefail
cd "$HOME/tp1-devops"
registry_config=$(mktemp -d)
trap 'sudo rm -f "$registry_config/config.json"; rmdir "$registry_config"' EXIT
sudo docker --config "$registry_config" login --username ''' + pull_user + ''' --password-stdin
compose() { sudo docker --config "$registry_config" compose -f docker-compose.yml -f compose.images.json "$@"; }
compose config --quiet
compose pull
compose up -d --no-build --pull never --wait --wait-timeout 300
compose ps
'''
        import shlex
        print("Descargando y levantando las siete imagenes por digest...", flush=True)
        remote("bash -c " + shlex.quote(script), input=(pull_token + "\n").encode())
        print("Verificando web y cinco APIs por HTTPS...", flush=True)
        deploy.verify(host, 120)
    evidence = {"commit": env["CI_COMMIT_SHA"], "host": host,
                "images": manifest["services"], "https_endpoints": list(deploy.ENDPOINTS),
                "verified": True}
    (report / "deployment.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(f"Despliegue verificado: https://{host}/")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        print(f"Deploy fallo: comando externo termino con codigo {error.returncode}", file=sys.stderr)
        sys.exit(1)
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Deploy fallo: {error}", file=sys.stderr)
        sys.exit(1)
