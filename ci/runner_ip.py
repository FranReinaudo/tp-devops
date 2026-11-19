"""Muestra la IPv4 de salida observada del runner, sin consultar credenciales."""
import ipaddress
import os
import urllib.request


def main():
    # Sin proxy HTTP: interesa la salida directa que usara SSH.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open("https://checkip.amazonaws.com", timeout=20) as response:
        address = ipaddress.IPv4Address(response.read(128).decode("ascii").strip())
    if not address.is_global:
        raise ValueError("La respuesta no es una IPv4 publica")
    print(f"Runner ID: {os.environ.get('CI_RUNNER_ID', 'local')}")
    print(f"RUNNER_SSH_CIDR={address}/32")
    print("IP observada para esta ejecucion; no demuestra que sea fija ni que SSH saliente este permitido.")


if __name__ == "__main__":
    main()
