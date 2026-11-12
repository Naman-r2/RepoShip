import json
import logging
import os
import shutil
import subprocess
import time
from typing import Optional, Tuple
import docker
from docker.errors import DockerException

logger = logging.getLogger(__name__)


def run_smoke_test(tag: str, client: Optional[docker.DockerClient] = None) -> str:
    """Runs the image detached for 6 seconds as a smoke test.
    
    Always removes the container afterwards. This check is informational
    and must NEVER fail the parent job.
    """
    docker_client = client or docker.from_env()
    container = None
    try:
        container = docker_client.containers.run(tag, detach=True)
        time.sleep(6)
        container.reload()
        status = container.status  # e.g., 'running', 'exited'
        
        try:
            tail_logs = container.logs(tail=10).decode("utf-8", errors="replace").strip()
        except Exception:
            tail_logs = "(could not retrieve logs)"

        result_summary = f"Container status: {status}\nLast 10 log lines:\n{tail_logs}"
        return result_summary

    except DockerException as e:
        return f"Smoke test container error: {e}"
    except Exception as e:
        return f"Smoke test error: {e}"
    finally:
        if container is not None:
            try:
                container.remove(force=True)
            except Exception as e:
                logger.warning(f"Failed to remove smoke test container: {e}")


def _find_trivy() -> Optional[str]:
    """Locates the trivy executable, refreshing Windows User PATH if necessary."""
    p = shutil.which("trivy")
    if p:
        return p
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
                user_path, _ = winreg.QueryValueEx(key, "Path")
                candidate = shutil.which("trivy", path=f"{os.environ.get('PATH', '')};{user_path}")
                if candidate:
                    os.environ["PATH"] = f"{os.environ.get('PATH', '')};{user_path}"
                    return candidate
        except Exception:
            pass
    return None


def run_trivy_scan(tag: str) -> Tuple[str, str, str]:
    """Runs a Trivy security scan if installed on the host system.
    
    Returns:
        (vuln_critical, vuln_high, summary_text)
        If not installed, returns ("scanner not installed", "scanner not installed", "scanner not installed")
    """
    trivy_bin = _find_trivy()
    if not trivy_bin:
        return "scanner not installed", "scanner not installed", "scanner not installed"

    try:
        cmd = [
            trivy_bin,
            "image",
            "--severity",
            "HIGH,CRITICAL",
            "--format",
            "json",
            "--quiet",
            tag,
        ]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=120,
            check=False,
        )

        if proc.returncode != 0:
            err_msg = proc.stderr.strip() or "Trivy exited with non-zero status"
            return "error", "error", f"Trivy scan failed: {err_msg}"

        data = json.loads(proc.stdout)
        critical_count = 0
        high_count = 0

        # Trivy json results can contain multiple Target result items
        results = data.get("Results", [])
        for target in results:
            vulnerabilities = target.get("Vulnerabilities", [])
            for vuln in vulnerabilities:
                sev = vuln.get("Severity", "").upper()
                if sev == "CRITICAL":
                    critical_count += 1
                elif sev == "HIGH":
                    high_count += 1

        summary = f"Vulnerabilities found: Critical={critical_count}, High={high_count}"
        return str(critical_count), str(high_count), summary

    except subprocess.TimeoutExpired:
        return "timeout", "timeout", "Trivy scan timed out after 120s"
    except Exception as e:
        return "error", "error", f"Trivy scan error: {e}"
