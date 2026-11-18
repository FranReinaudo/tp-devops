"""Pruebas del control de publicacion sin Docker ni credenciales reales."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
if not BASH and Path("C:/Program Files/Git/bin/bash.exe").exists():
    BASH = "C:/Program Files/Git/bin/bash.exe"

FAKE_DOCKER = r'''#!/bin/sh
echo "$*" >> calls.txt
case "$1" in
  build) [ "$SCENARIO" != build_error ] ;;
  run)
    case "$*" in
      *--entrypoint*)
        cat >/dev/null
        case "$*" in
          *--severity*)
            echo 'Gate report'
            [ "$SCENARIO" != critical ] ;;
          *) echo 'Readable report' ;;
        esac ;;
      *)
        [ "$SCENARIO" != scan_error ] || exit 2
        echo '{"Results":[]}' ;;
    esac ;;
  login) cat >/dev/null ;;
  image) echo 'sha256:test-image' ;;
  push) [ "$SCENARIO" != push_error ] ;;
  tag) exit 0 ;;
  *) exit 99 ;;
esac
'''


@unittest.skipUnless(BASH, "Requiere bash (Git Bash en Windows)")
class ImagePipelineTests(unittest.TestCase):
    def run_pipeline(self, scenario="ok", protected=True, source="push", service="db"):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            (work / "bin").mkdir()
            (work / "bin/docker").write_text(FAKE_DOCKER, encoding="utf-8", newline="\n")
            (work / "image.sh").write_bytes((ROOT / "ci/image.sh").read_bytes())
            env = os.environ.copy()
            env.update(
                SERVICE=service, CI_COMMIT_SHA="a" * 40,
                CI_COMMIT_REF_PROTECTED=str(protected).lower(),
                CI_COMMIT_BRANCH="test", CI_PIPELINE_SOURCE=source,
                DOCKERHUB_USER_1="account-one", DOCKERHUB_USER_2="account-two",
                DOCKERHUB_TOKEN_1="dummy-one", DOCKERHUB_TOKEN_2="dummy-two",
                SCENARIO=scenario, MSYS_NO_PATHCONV="1",
            )
            result = subprocess.run(
                [BASH, "-c", 'chmod +x bin/docker; export PATH="$PWD/bin:$PATH"; sh image.sh'],
                cwd=work, env=env, capture_output=True, text=True,
            )
            calls = (work / "calls.txt").read_text() if (work / "calls.txt").exists() else ""
            reports = [p.name for p in (work / "reports").rglob("*") if p.is_file()]
            self.assertNotIn("dummy-one", result.stdout + result.stderr + calls)
            self.assertNotIn("dummy-two", result.stdout + result.stderr + calls)
            return result, calls, reports

    def test_failures_prevent_login_and_push(self):
        for failure in ("build_error", "scan_error", "critical"):
            with self.subTest(failure=failure):
                result, calls, reports = self.run_pipeline(scenario=failure)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("login ", calls)
                self.assertNotIn("push ", calls)
                if failure == "critical":
                    self.assertIn("trivy.json", reports)
                    self.assertIn("gate.txt", reports)

    def test_unprotected_branch_scans_without_push(self):
        result, calls, reports = self.run_pipeline(protected=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("trivy.json", reports)
        self.assertNotIn("login ", calls)
        self.assertNotIn("push ", calls)

    def test_merge_request_never_pushes(self):
        result, calls, _ = self.run_pipeline(source="merge_request_event")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("push ", calls)

    def test_correct_repository_for_all_services(self):
        targets = {
            "db": "account-one/db-fintech-g14", "web": "account-one/web-fintech-g14",
            "api-facturas": "account-one/api-facturas-g14",
            "api-transacciones": "account-one/api-transacciones-g14",
            "api-clientes": "account-two/api-clientes-g14",
            "api-pagos": "account-two/api-pagos-g14",
            "api-tarjetas": "account-two/api-tarjetas-g14",
        }
        for service, target in targets.items():
            with self.subTest(service=service):
                result, calls, reports = self.run_pipeline(service=service)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"push {target}:{'a' * 40}", calls)
                self.assertEqual(sum(line.startswith("build ") for line in calls.splitlines()), 1)
                self.assertLess(calls.index("--severity CRITICAL"), calls.index("login "))
                self.assertIn("published-image.txt", reports)

    def test_push_failure_is_not_reported_as_publication(self):
        result, _, reports = self.run_pipeline(scenario="push_error")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("published-image.txt", reports)


if __name__ == "__main__":
    unittest.main()
