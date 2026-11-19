#!/usr/bin/env python3
"""Crea una EC2 Ubuntu 26.04 y su Security Group usando AWS CLI v2."""
import argparse
import ipaddress
import json
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parent
CANONICAL = "099720109477"


def aws(args, *command):
    cli = ["aws", "--region", args.region, "--output", "json", "--no-cli-pager"]
    if args.profile:
        cli += ["--profile", args.profile]
    result = subprocess.run(cli + list(command), check=True, capture_output=True,
                            text=True, encoding="utf-8")
    return json.loads(result.stdout) if result.stdout.strip() else {}


def save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def public_ssh_cidr(value):
    """Solo una IPv4 publica por regla SSH; nunca una red abierta."""
    cidr = ipaddress.IPv4Network(value, strict=True)
    if cidr.prefixlen != 32 or not cidr.network_address.is_global:
        raise ValueError("SSH requiere una IPv4 publica con /32")
    return str(cidr)


def configure_ingress(args, group_id):
    """Configura SSH y HTTPS; migra la antigua regla publica 8443 a 443."""
    expected = {("tcp", 22, 22, args.ssh_cidr), ("tcp", 443, 443, "0.0.0.0/0")}
    expected.update(("tcp", 22, 22, public_ssh_cidr(cidr))
                    for cidr in getattr(args, "runner_ssh_cidr", []))
    legacy = ("tcp", 8443, 8443, "0.0.0.0/0")

    def inspect():
        group = aws(args, "ec2", "describe-security-groups", "--group-ids", group_id)["SecurityGroups"][0]
        actual = set()
        for permission in group["IpPermissions"]:
            if permission.get("Ipv6Ranges") or permission.get("UserIdGroupPairs") or permission.get("PrefixListIds"):
                raise RuntimeError("El Security Group tiene entradas adicionales; revisar en AWS.")
            for source in permission.get("IpRanges", []):
                actual.add((permission["IpProtocol"], permission.get("FromPort"),
                            permission.get("ToPort"), source["CidrIp"]))
        if actual - (expected | {legacy}):
            raise RuntimeError("El Security Group tiene reglas adicionales; revisar en AWS.")
        return group, actual

    def change(operation, rule):
        protocol, start, end, source = rule
        permission = [{"IpProtocol": protocol, "FromPort": start, "ToPort": end,
                       "IpRanges": [{"CidrIp": source}]}]
        return aws(args, "ec2", operation, "--group-id", group_id,
                   "--ip-permissions", json.dumps(permission))

    _, actual = inspect()
    for rule in sorted(expected - actual):
        try:
            change("authorize-security-group-ingress", rule)
        except subprocess.CalledProcessError as error:
            if "InvalidPermission.Duplicate" not in (error.stderr or ""):
                raise
    # Confirmar que 443 esta habilitado antes de retirar el puerto anterior.
    group, actual = inspect()
    if not expected <= actual:
        raise RuntimeError("No se confirmaron las reglas SSH y HTTPS 443; reintentar.")
    if legacy in actual:
        print("Migrando el Security Group de HTTPS 8443 a 443; ejecutar deploy.py a continuacion.", flush=True)
        change("revoke-security-group-ingress", legacy)
        group, actual = inspect()
    if actual != expected:
        raise RuntimeError("El Security Group tiene reglas diferentes a las esperadas.")
    return group


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument("--profile", help="Perfil AWS CLI con credenciales del Lab")
    parser.add_argument("--subnet-id", required=True, help="Subred publica existente")
    parser.add_argument("--key-name", required=True, help="Key pair existente en AWS")
    parser.add_argument("--ssh-cidr", required=True, help="Tu IP publica/32")
    parser.add_argument("--runner-ssh-cidr", action="append", default=[],
                        help="IP publica/32 de salida del runner; repetible si hay varias verificadas")
    parser.add_argument("--ami-id", help="AMI oficial Ubuntu 26.04; si se omite se busca")
    parser.add_argument("--state", type=Path, default=ROOT / ".local/aws-ec2.json",
                        help="Estado local para reanudar sin duplicar instancias")
    args = parser.parse_args()
    try:
        args.ssh_cidr = public_ssh_cidr(args.ssh_cidr)
        args.runner_ssh_cidr = sorted({public_ssh_cidr(value) for value in args.runner_ssh_cidr})
    except ValueError as error:
        parser.error(str(error))
    if not shutil.which("aws"):
        raise RuntimeError("Instalar AWS CLI v2 y agregar aws al PATH.")
    args.state = args.state.expanduser().resolve()
    identity = aws(args, "sts", "get-caller-identity")
    print(f"Cuenta AWS: {identity['Account']}; region: {args.region}", flush=True)
    settings = {"account": identity["Account"], "region": args.region,
                "subnet_id": args.subnet_id, "key_name": args.key_name,
                "ssh_cidr": args.ssh_cidr, "requested_ami": args.ami_id}
    if args.runner_ssh_cidr:
        settings["runner_ssh_cidr"] = args.runner_ssh_cidr
    if args.state.exists():
        state = json.loads(args.state.read_text(encoding="utf-8"))
        previous = {key: value for key, value in state["settings"].items() if key != "runner_ssh_cidr"}
        current = {key: value for key, value in settings.items() if key != "runner_ssh_cidr"}
        if previous != current:
            raise RuntimeError("Parametros distintos del estado guardado. Usar otro --state para una nueva EC2.")
    else:
        state = {"settings": settings, "token": str(uuid.uuid4())}
        save(args.state, state)
    subnet = aws(args, "ec2", "describe-subnets", "--subnet-ids", args.subnet_id)["Subnets"][0]
    vpc = subnet["VpcId"]
    # Comprobar ruta publica directa a Internet Gateway; no crear VPC ni NAT.
    tables = aws(args, "ec2", "describe-route-tables", "--filters",
                 f"Name=association.subnet-id,Values={args.subnet_id}")["RouteTables"]
    if not tables:
        tables = aws(args, "ec2", "describe-route-tables", "--filters",
                     f"Name=vpc-id,Values={vpc}", "Name=association.main,Values=true")["RouteTables"]
    if not any(route.get("DestinationCidrBlock") == "0.0.0.0/0"
               and route.get("GatewayId", "").startswith("igw-")
               and route.get("State") == "active"
               for table in tables for route in table["Routes"]):
        raise RuntimeError("La subred no tiene una ruta activa 0.0.0.0/0 a Internet Gateway.")
    aws(args, "ec2", "describe-key-pairs", "--key-names", args.key_name)
    if "ami_id" not in state:
        query = ["--image-ids", args.ami_id] if args.ami_id else [
            "--owners", CANONICAL, "--filters",
            "Name=name,Values=ubuntu/images/hvm-ssd-gp3/ubuntu-resolute-26.04-amd64-server-*",
            "Name=architecture,Values=x86_64", "Name=state,Values=available"]
        images = aws(args, "ec2", "describe-images", *query)["Images"]
        images = [image for image in images if image.get("OwnerId") == CANONICAL
                  and "26.04-amd64-server" in image.get("Name", "")
                  and image.get("State") == "available" and image.get("Architecture") == "x86_64"]
        if not images:
            raise RuntimeError("No hay AMI oficial Ubuntu 26.04 disponible. Revisar region o pasar --ami-id.")
        image = max(images, key=lambda item: item["CreationDate"])
        state.update(ami_id=image["ImageId"], root_device=image["RootDeviceName"], vpc_id=vpc)
        save(args.state, state)
    group_name = "tp1-g14-" + state["token"][:8]
    if "security_group_id" not in state:
        # Recuperar un grupo creado aunque el proceso se haya cortado al guardar.
        groups = aws(args, "ec2", "describe-security-groups", "--filters",
                     f"Name=vpc-id,Values={vpc}", f"Name=group-name,Values={group_name}")["SecurityGroups"]
        if groups:
            group_id = groups[0]["GroupId"]
        else:
            group_id = aws(args, "ec2", "create-security-group", "--vpc-id", vpc,
                           "--group-name", group_name, "--description",
                           "TP1 G14: SSH restringido y HTTPS 443")["GroupId"]
        state["security_group_id"] = group_id
        save(args.state, state)
    group_id = state["security_group_id"]
    group = configure_ingress(args, group_id)
    state["settings"] = settings
    save(args.state, state)
    if "instance_id" not in state:
        print("Creando una t3.medium con IP publica y disco gp3 de 20 GiB...", flush=True)
        disk = [{"DeviceName": state["root_device"], "Ebs": {
            "VolumeSize": 20, "VolumeType": "gp3", "DeleteOnTermination": True}}]
        tags = [{"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": group_name}]}]
        result = aws(args, "ec2", "run-instances", "--image-id", state["ami_id"],
                     "--instance-type", "t3.medium", "--count", "1", "--key-name", args.key_name,
                     "--subnet-id", args.subnet_id, "--security-group-ids", group_id,
                     "--associate-public-ip-address", "--client-token", state["token"],
                     "--block-device-mappings", json.dumps(disk),
                     "--metadata-options", "HttpTokens=required,HttpEndpoint=enabled",
                     "--tag-specifications", json.dumps(tags))
        state["instance_id"] = result["Instances"][0]["InstanceId"]
        save(args.state, state)
    instance_id = state["instance_id"]
    instance = aws(args, "ec2", "describe-instances", "--instance-ids", instance_id)["Reservations"][0]["Instances"][0]
    if instance["State"]["Name"] not in ("pending", "running"):
        raise RuntimeError(f"La instancia guardada esta {instance['State']['Name']}; revisar AWS antes de crear otra.")
    print(f"Esperando instance-running e instance-status-ok para {instance_id}...", flush=True)
    aws(args, "ec2", "wait", "instance-running", "--instance-ids", instance_id)
    aws(args, "ec2", "wait", "instance-status-ok", "--instance-ids", instance_id)
    instance = aws(args, "ec2", "describe-instances", "--instance-ids", instance_id)["Reservations"][0]["Instances"][0]
    ip = instance.get("PublicIpAddress")
    if not ip:
        raise RuntimeError("La EC2 no tiene IP publica; revisar la red.")
    state.update(public_ip=ip, public_dns=instance.get("PublicDnsName", ""),
                 ingress=group["IpPermissions"], egress=group["IpPermissionsEgress"])
    save(args.state, state)
    print(f"EC2 lista: {instance_id}; IP: {ip}; SG: {group_id}")
    print(f"Estado y reglas: {args.state}")
    print(f"Para CI: configurar EC2_HOST={ip}, SSH_PRIVATE_KEY y SSH_KNOWN_HOSTS en GitLab.")
    if not args.runner_ssh_cidr:
        print("No se habilito SSH del runner. Este modo solo permite el acceso desde --ssh-cidr.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        print(f"ERROR AWS CLI: {error.stderr.strip()}", file=sys.stderr)
        print("Revisar credenciales temporales, region y permisos del Lab. Se conserva el estado local.", file=sys.stderr)
        sys.exit(1)
    except (ValueError, RuntimeError, OSError, KeyError, IndexError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("Interrumpido. Revisar el estado local y AWS: puede haber recursos creados.", file=sys.stderr)
        sys.exit(130)
