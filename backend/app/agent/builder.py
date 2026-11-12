import time
from typing import Callable, Optional, Tuple, List
import docker
from docker.errors import DockerException


def get_docker_client() -> docker.DockerClient:
    """Returns standard Docker client from environment."""
    return docker.from_env()


def build_image(
    repo_dir: str,
    job_id: str,
    log_fn: Optional[Callable[[str], None]] = None,
    timeout_seconds: int = 600,
    client: Optional[docker.DockerClient] = None,
) -> Tuple[bool, Optional[str]]:
    """Builds a Docker image using low-level API, streaming logs with a 10-minute timeout.
    
    Returns:
        (ok, error_tail): Tuple where ok is True on success, and error_tail
        is the last 40 lines of build logs on failure.
    """
    tag = f"reposhipp/{job_id.lower()}"
    start_time = time.time()
    all_log_lines: List[str] = []

    def record_log(msg: str):
        cleaned = msg.rstrip("\r\n")
        if cleaned:
            all_log_lines.append(cleaned)
        if log_fn:
            log_fn(msg)

    record_log(f"--- Starting docker build for tag: {tag} ---")

    try:
        docker_client = client or get_docker_client()
        # docker-py low level API client.api.build
        build_stream = docker_client.api.build(
            path=repo_dir,
            tag=tag,
            rm=True,
            decode=True,
        )

        for chunk in build_stream:
            # Check timeout (10 minutes)
            if time.time() - start_time > timeout_seconds:
                timeout_msg = f"Build failed: exceeded {timeout_seconds}s timeout"
                record_log(timeout_msg)
                error_tail = "\n".join(all_log_lines[-40:])
                return False, error_tail

            if "stream" in chunk:
                stream_text = chunk["stream"]
                record_log(stream_text)

            if "error" in chunk:
                err_text = chunk["error"]
                record_log(f"Build Error: {err_text}")
                error_tail = "\n".join(all_log_lines[-40:])
                return False, error_tail

            if "status" in chunk:
                status_text = chunk["status"]
                progress = chunk.get("progress", "")
                full_status = f"{status_text} {progress}".strip()
                record_log(full_status)

        record_log(f"--- Successfully built image {tag} in {time.time() - start_time:.2f}s ---")
        return True, None

    except DockerException as e:
        record_log(f"Docker engine error: {e}")
        error_tail = "\n".join(all_log_lines[-40:]) if all_log_lines else str(e)
        return False, error_tail
    except Exception as e:
        record_log(f"Unexpected build error: {e}")
        error_tail = "\n".join(all_log_lines[-40:]) if all_log_lines else str(e)
        return False, error_tail
