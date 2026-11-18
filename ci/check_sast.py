"""Aplica la politica sobre el reporte completo de Semgrep, sin repetir el scan."""
import json
from pathlib import Path
import sys

SERVICES = (
    "api-clientes", "api-pagos", "api-facturas", "api-transacciones", "api-tarjetas", "web",
)


def check_report(report):
    if not isinstance(report, dict) or not isinstance(report.get("results"), list):
        raise ValueError("Reporte SAST incompleto: falta la lista results")
    if report.get("errors"):
        details = "; ".join(
            f"{error.get('path', '(sin ruta)')}: {error.get('message', error)}"
            if isinstance(error, dict) else str(error)
            for error in report["errors"]
        )
        raise ValueError("Semgrep reporto errores: " + details)
    scanned = report.get("paths", {}).get("scanned", [])
    missing = [service for service in SERVICES
               if not any(str(path).replace("\\", "/").removeprefix("./").startswith(service + "/")
                          for path in scanned)]
    if missing:
        raise ValueError("No hay archivos analizados para: " + ", ".join(missing))
    blocking = []
    for finding in report["results"]:
        severity = finding.get("extra", {}).get("severity", "").upper()
        if severity not in {"INFO", "WARNING", "ERROR", "LOW", "MEDIUM", "HIGH", "CRITICAL", "INVENTORY", "EXPERIMENT"}:
            raise ValueError("Severidad desconocida en el reporte SAST")
        if severity in {"ERROR", "HIGH", "CRITICAL"}:
            blocking.append(finding)
    return blocking


def main():
    try:
        report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        blocking = check_report(report)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
        print(f"Control SAST bloqueado: {error}", file=sys.stderr)
        return 1
    for finding in blocking:
        print(f"{finding.get('path')}:{finding.get('start', {}).get('line')} "
              f"{finding.get('check_id')}: {finding.get('extra', {}).get('message')}")
    print(f"SAST: {len(report['results'])} hallazgos, {len(blocking)} bloqueantes.")
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
