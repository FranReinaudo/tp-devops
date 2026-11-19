"""Impide desplegar imagenes ajenas o publicaciones incompletas, sin usar AWS."""
import json
import io
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import tarfile
import unittest
from unittest.mock import patch

from ci import deploy_ec2


class CiDeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.env = {"CI_COMMIT_SHA": "a" * 40, "DOCKERHUB_USER_1": "account1",
                    "DOCKERHUB_USER_2": "account2"}
        for service, directory in deploy_ec2.deploy.SERVICES.items():
            account = "account2" if directory in {"api-clientes", "api-pagos", "api-tarjetas"} else "account1"
            repository = f"{account}/{service}"
            report = self.root / "reports" / directory
            report.mkdir(parents=True)
            (report / "published-image.txt").write_text(repository + ":" + "a" * 40)
            (report / "published-digests.json").write_text(json.dumps([repository + "@sha256:" + "b" * 64]))

    def test_all_seven_images_are_pinned_to_digest(self):
        manifest = deploy_ec2.publication_manifest(self.root, self.env)
        self.assertEqual(set(manifest["services"]), set(deploy_ec2.deploy.SERVICES))
        for service in manifest["services"].values():
            self.assertIn("@sha256:", service["image"])

    def test_different_commit_is_rejected(self):
        self.env["CI_COMMIT_SHA"] = "c" * 40
        with self.assertRaisesRegex(ValueError, "otro commit"):
            deploy_ec2.publication_manifest(self.root, self.env)

    def test_missing_publication_is_rejected(self):
        (self.root / "reports/db/published-image.txt").unlink()
        with self.assertRaises(OSError):
            deploy_ec2.publication_manifest(self.root, self.env)

    def test_foreign_or_ambiguous_digest_is_rejected(self):
        path = self.root / "reports/db/published-digests.json"
        for digests in (["other/db@sha256:" + "b" * 64], [],
                        ["account1/db-fintech-g14@sha256:" + char * 64 for char in ("b", "c")]):
            with self.subTest(digests=digests):
                path.write_text(json.dumps(digests))
                with self.assertRaises(ValueError):
                    deploy_ec2.publication_manifest(self.root, self.env)

    def test_unprotected_branch_never_calls_ssh(self):
        with patch.dict(deploy_ec2.os.environ, self.env, clear=True), \
                patch.object(deploy_ec2.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "protegida"):
                deploy_ec2.main()
            run.assert_not_called()

    def test_transfer_and_success_evidence_exclude_secrets(self):
        self.env.update(CI_COMMIT_REF_PROTECTED="true", CI_COMMIT_BRANCH="feat/tomi",
                        EC2_HOST="ec2.example.test", DOCKERHUB_PULL_USER="reader",
                        DOCKERHUB_PULL_TOKEN="TOKEN_SENTINEL")
        variables = ["SSH_PRIVATE_KEY", "SSH_KNOWN_HOSTS", "DB_ENV", "API_CLIENTES_ENV",
                     "API_PAGOS_ENV", "API_FACTURAS_ENV", "API_TRANSACCIONES_ENV", "API_TARJETAS_ENV"]
        for name in variables:
            path = self.root / name
            path.write_text("SECRET_SENTINEL")
            self.env[name] = str(path)
        (self.root / "docker-compose.yml").write_text("services: {}")
        bundles = []
        commands = []

        def execute(command, **kwargs):
            commands.append(command)
            if "stdin" in kwargs:
                with tarfile.open(fileobj=kwargs["stdin"], mode="r:gz") as archive:
                    bundles.append({entry.name: archive.extractfile(entry).read() for entry in archive})

        with patch.dict(deploy_ec2.os.environ, self.env, clear=True), \
                patch.object(deploy_ec2.deploy, "ROOT", self.root), \
                patch.object(deploy_ec2.subprocess, "run", side_effect=execute), \
                patch.object(deploy_ec2.deploy, "verify") as verify, redirect_stdout(io.StringIO()):
            deploy_ec2.main()
            verify.assert_called_once_with("ec2.example.test", 120)
        self.assertEqual(len(bundles), 1)
        self.assertEqual(len(bundles[0]), 9)  # Compose, override, .env y seis secretos.
        self.assertIn(b"version_api_transacciones=" + b"a" * 40, bundles[0][".env"])
        self.assertNotIn("TOKEN_SENTINEL", str(commands))
        evidence = (self.root / "reports/deploy/deployment.json").read_text()
        self.assertNotIn("SECRET_SENTINEL", evidence)
        self.assertNotIn("TOKEN_SENTINEL", evidence)
        self.assertTrue(json.loads(evidence)["verified"])

        (self.root / "reports/deploy/deployment.json").unlink()
        with patch.dict(deploy_ec2.os.environ, self.env, clear=True), \
                patch.object(deploy_ec2.deploy, "ROOT", self.root), \
                patch.object(deploy_ec2.subprocess, "run"), \
                patch.object(deploy_ec2.deploy, "verify", side_effect=RuntimeError("HTTP 502")), \
                redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "HTTP 502"):
                deploy_ec2.main()
        self.assertFalse((self.root / "reports/deploy/deployment.json").exists())


if __name__ == "__main__":
    unittest.main()
