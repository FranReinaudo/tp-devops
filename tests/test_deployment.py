"""Pruebas sin Docker, SSH ni recursos AWS reales: python -m unittest discover -s tests."""
from contextlib import redirect_stdout
import copy
import io
import json
from pathlib import Path
from types import SimpleNamespace
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

import create_ec2
import deploy


class DeploymentTests(unittest.TestCase):
    def config(self):
        services = {name: {"image": f"grupo/{name}:1.0.0"} for name in deploy.SERVICES}
        services["web-fintech-g14"]["ports"] = [{"target": 443, "published": "443"}]
        return {"services": services}

    def load(self, config):
        result = subprocess.CompletedProcess([], 0, json.dumps(config), "")
        with patch.object(deploy, "run", return_value=result):
            return deploy.load_images()

    def test_selects_exact_images_without_dependency_confusion(self):
        images = self.load(self.config())
        self.assertEqual(len(images), 7)
        self.assertEqual(images["api-clientes-g14"], "grupo/api-clientes-g14:1.0.0")

    def test_rejects_public_database_port(self):
        config = self.config()
        config["services"]["db-fintech-g14"]["ports"] = [{"target": 3306, "published": "3306"}]
        with self.assertRaises(ValueError):
            self.load(config)

    def test_rejects_http_port_and_remote_build(self):
        for change in ({"ports": [{"target": 80, "published": "80"}]},
                       {"ports": [{"target": 443, "published": "8443"}]}, {"build": "."}):
            config = self.config()
            config["services"]["web-fintech-g14"].update(change)
            with self.assertRaises(ValueError):
                self.load(config)

    def test_compose_secrets_are_not_printed(self):
        config = self.config()
        config["services"]["db-fintech-g14"]["environment"] = {"PASSWORD": "SECRET_SENTINEL"}
        stream = io.StringIO()
        with redirect_stdout(stream):
            self.load(config)
        self.assertNotIn("SECRET_SENTINEL", stream.getvalue())

    def test_checks_all_six_https_urls(self):
        class Response:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
        from unittest.mock import Mock
        opener = Mock()
        opener.open.return_value = Response()
        with patch.object(deploy.urllib.request, "build_opener", return_value=opener), redirect_stdout(io.StringIO()):
            deploy.verify("ec2.example", 1)
        self.assertEqual([call.args[0] for call in opener.open.call_args_list],
                         [f"https://ec2.example{path}" for path in deploy.ENDPOINTS])

    def test_http_error_does_not_count_as_success(self):
        from unittest.mock import Mock
        opener = Mock()
        opener.open.side_effect = urllib.error.HTTPError("url", 502, "Bad Gateway", {}, None)
        with patch.object(deploy.urllib.request, "build_opener", return_value=opener), \
                patch.object(deploy.time, "monotonic", side_effect=[0, 0, 0, 2, 2]):
            with self.assertRaisesRegex(RuntimeError, "HTTP 502"):
                deploy.verify("ec2.example", 1)

    def test_provision_retry_does_not_launch_second_instance(self):
        calls = []
        rules = []
        def fake_aws(args, *command):
            calls.append(command)
            service, operation = command[:2]
            if service == "sts":
                return {"Account": "123456789012"}
            if operation == "describe-subnets":
                return {"Subnets": [{"VpcId": "vpc-test"}]}
            if operation == "describe-route-tables":
                return {"RouteTables": [{"Routes": [{"DestinationCidrBlock": "0.0.0.0/0", "GatewayId": "igw-test", "State": "active"}]}]}
            if operation == "describe-images":
                return {"Images": [{"OwnerId": create_ec2.CANONICAL, "Name": "ubuntu-resolute-26.04-amd64-server-test", "State": "available", "Architecture": "x86_64", "CreationDate": "2026-10-10", "ImageId": "ami-test", "RootDeviceName": "/dev/sda1"}]}
            if operation == "describe-security-groups":
                if "--filters" in command:
                    return {"SecurityGroups": []}
                return {"SecurityGroups": [{"IpPermissions": copy.deepcopy(rules), "IpPermissionsEgress": []}]}
            if operation == "create-security-group":
                return {"GroupId": "sg-test"}
            if operation == "authorize-security-group-ingress":
                rules.extend(json.loads(command[command.index("--ip-permissions") + 1]))
            if operation == "revoke-security-group-ingress":
                permission = json.loads(command[command.index("--ip-permissions") + 1])[0]
                rules.remove(permission)
            if operation == "run-instances":
                return {"Instances": [{"InstanceId": "i-test"}]}
            if operation == "describe-instances":
                return {"Reservations": [{"Instances": [{"State": {"Name": "running"}, "PublicIpAddress": "203.0.113.10"}]}]}
            return {}
        with tempfile.TemporaryDirectory() as directory:
            state_file = Path(directory) / "state.json"
            argv = ["create_ec2.py", "--region", "us-east-1", "--subnet-id", "subnet-test", "--key-name", "key-test", "--ssh-cidr", "8.8.8.8/32", "--state", str(state_file)]
            with patch.object(create_ec2, "aws", side_effect=fake_aws), \
                    patch.object(create_ec2.shutil, "which", return_value="aws"), \
                    patch.object(create_ec2.sys, "argv", argv), redirect_stdout(io.StringIO()):
                create_ec2.main()
                # Simular una instancia existente del despliegue anterior en 8443.
                https = next(rule for rule in rules if rule["FromPort"] == 443)
                https.update(FromPort=8443, ToPort=8443)
                create_ec2.main()
                create_ec2.main()
                # Agregar acceso del runner al mismo estado no debe crear otra EC2.
                argv.extend(["--runner-ssh-cidr", "1.1.1.1/32"])
                create_ec2.main()
            self.assertEqual(sum(call[:2] == ("ec2", "run-instances") for call in calls), 1)
            self.assertEqual(sum(call[:2] == ("ec2", "create-security-group") for call in calls), 1)
            state = json.loads(state_file.read_text())
            self.assertEqual(state["instance_id"], "i-test")
            self.assertEqual(state["public_ip"], "203.0.113.10")
            self.assertEqual({rule["FromPort"] for rule in state["ingress"]}, {22, 443})
            self.assertEqual({source["CidrIp"] for rule in state["ingress"] if rule["FromPort"] == 22
                              for source in rule["IpRanges"]}, {"8.8.8.8/32", "1.1.1.1/32"})
            self.assertEqual(sum(call[:2] == ("ec2", "revoke-security-group-ingress") for call in calls), 1)

    def test_migration_preserves_8443_when_opening_443_fails(self):
        rules = [{"IpProtocol": "tcp", "FromPort": port, "ToPort": port,
                  "IpRanges": [{"CidrIp": cidr}]} for port, cidr in ((22, "8.8.8.8/32"), (8443, "0.0.0.0/0"))]
        def fake_aws(args, *command):
            if command[1] == "describe-security-groups":
                return {"SecurityGroups": [{"IpPermissions": copy.deepcopy(rules)}]}
            raise subprocess.CalledProcessError(1, command, stderr="UnauthorizedOperation")
        with patch.object(create_ec2, "aws", side_effect=fake_aws) as mocked:
            with self.assertRaises(subprocess.CalledProcessError):
                create_ec2.configure_ingress(SimpleNamespace(ssh_cidr="8.8.8.8/32"), "sg-test")
        self.assertFalse(any(call.args[2] == "revoke-security-group-ingress" for call in mocked.call_args_list))

    def test_migration_rejects_unexpected_rules_before_changes(self):
        rules = [{"IpProtocol": "tcp", "FromPort": 8443, "ToPort": 8443,
                  "IpRanges": [{"CidrIp": "10.0.0.0/8"}]}]
        with patch.object(create_ec2, "aws", return_value={"SecurityGroups": [{"IpPermissions": rules}]}) as mocked:
            with self.assertRaisesRegex(RuntimeError, "reglas adicionales"):
                create_ec2.configure_ingress(SimpleNamespace(ssh_cidr="8.8.8.8/32"), "sg-test")
        self.assertEqual(mocked.call_count, 1)

    def test_ssh_rejects_public_networks_and_private_addresses(self):
        for cidr in ("0.0.0.0/0", "8.8.8.0/24", "10.0.0.1/32", "127.0.0.1/32", "::/0"):
            with self.subTest(cidr=cidr), self.assertRaises(ValueError):
                create_ec2.public_ssh_cidr(cidr)
        self.assertEqual(create_ec2.public_ssh_cidr("1.1.1.1/32"), "1.1.1.1/32")


if __name__ == "__main__":
    unittest.main()
