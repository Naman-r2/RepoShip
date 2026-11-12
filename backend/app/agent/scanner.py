import os
import re
import shutil
import subprocess
from typing import Callable, Optional

# Strict regex matching https://github.com/<owner>/<repo> (optional .git)
GITHUB_URL_REGEX = re.compile(
    r"^https://github\.com/([a-zA-Z0-9_.-]+)/([a-zA-Z0-9_.-]+?)(?:\.git)?/?$"
)

# Ignored directories for file tree and context collection
IGNORED_DIRS = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    "dist",
    "build",
    ".next",
}

# Key candidate entry and dependency files to inspect across diverse stacks
STACK_DEPS = {
    "python": ["requirements.txt", "pyproject.toml", "Pipfile", "setup.py", "environment.yml"],
    "node": ["package.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb"],
    "go": ["go.mod", "go.sum"],
    "rust": ["Cargo.toml", "Cargo.lock"],
    "java": ["pom.xml", "build.gradle", "build.gradle.kts", "mvnw", "gradlew"],
    "ruby": ["Gemfile", "Gemfile.lock"],
    "php": ["composer.json", "composer.lock"],
    "dotnet": ["global.json"],
    "cpp": ["CMakeLists.txt", "Makefile", "meson.build"],
}

PYTHON_DEPS = STACK_DEPS["python"]
NODE_DEPS = STACK_DEPS["node"]
README_FILES = ["README.md", "README.txt", "README"]
ENTRY_FILES = [
    "main.py",
    "app.py",
    "server.py",
    "manage.py",
    "index.js",
    "server.js",
    "app.js",
    "src/index.js",
    "src/main.js",
    "src/index.ts",
    "src/main.ts",
    "src/main.py",
    "src/app.py",
    "src/server.js",
    "main.go",
    "cmd/main.go",
    "src/main.rs",
    "index.php",
    "app.rb",
    "main.cpp",
    "main.c",
]


def validate_github_url(url: str) -> bool:
    """Validates that a URL is a public GitHub repository link."""
    if not url or not isinstance(url, str):
        return False
    return bool(GITHUB_URL_REGEX.match(url.strip()))


def clone_repo(repo_url: str, target_dir: str, timeout: int = 60) -> None:
    """Clones a GitHub repository shallowly with depth 1."""
    if os.path.exists(target_dir):
        shutil.rmtree(target_dir, ignore_errors=True)
    os.makedirs(target_dir, exist_ok=True)

    cmd = ["git", "clone", "--depth", "1", repo_url.strip(), target_dir]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Cloning timed out after {timeout} seconds")
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"Git clone failed: {e.stderr.strip() or e.stdout.strip()}")

    # Enforce 300 MB limit
    size_mb = get_dir_size_mb(target_dir)
    if size_mb > 300.0:
        raise ValueError(f"Cloned repository exceeds 300 MB limit ({size_mb:.1f} MB)")


def get_dir_size_mb(directory: str) -> float:
    """Calculates the total size of a directory in Megabytes."""
    total_bytes = 0
    for root, _, files in os.walk(directory):
        for f in files:
            fp = os.path.join(root, f)
            try:
                if not os.path.islink(fp):
                    total_bytes += os.path.getsize(fp)
            except OSError:
                pass
    return total_bytes / (1024 * 1024)


def detect_stack(repo_dir: str) -> str:
    """Detects the tech stack of the repository across Python, Node, Go, Rust, Java, and more,
    falling back to 'generic' without failing on unlisted stacks."""
    for stack_name, manifest_files in STACK_DEPS.items():
        for mf in manifest_files:
            if os.path.exists(os.path.join(repo_dir, mf)):
                return stack_name

    for root, dirs, files in os.walk(repo_dir):
        rel_path = os.path.relpath(root, repo_dir)
        depth = 0 if rel_path == "." else rel_path.count(os.sep) + 1
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
        if depth == 0:
            continue
        if depth > 3:
            dirs.clear()
            continue
        for stack_name, manifest_files in STACK_DEPS.items():
            if any(mf in files for mf in manifest_files):
                return stack_name

    # Check for dotnet .csproj or .sln
    for fname in os.listdir(repo_dir):
        if fname.endswith(".csproj") or fname.endswith(".sln"):
            return "dotnet"

    # Secondary check by common file extensions in repo root
    ext_map = {
        ".py": "python",
        ".js": "node",
        ".ts": "node",
        ".go": "go",
        ".rs": "rust",
        ".java": "java",
        ".rb": "ruby",
        ".php": "php",
        ".cs": "dotnet",
        ".cpp": "cpp",
        ".c": "cpp",
        ".html": "static",
    }
    for fname in os.listdir(repo_dir):
        _, ext = os.path.splitext(fname)
        if ext.lower() in ext_map:
            return ext_map[ext.lower()]

    # Graceful fallback: allows LLM to Dockerize any arbitrary repository
    return "generic"


def handle_existing_dockerfile(repo_dir: str, log_fn: Optional[Callable[[str], None]] = None) -> bool:
    """Renames existing Dockerfile to Dockerfile.original to avoid conflicts."""
    dockerfile_path = os.path.join(repo_dir, "Dockerfile")
    if os.path.exists(dockerfile_path):
        target_path = os.path.join(repo_dir, "Dockerfile.original")
        try:
            if os.path.exists(target_path):
                os.remove(target_path)
            os.rename(dockerfile_path, target_path)
            msg = "Existing Dockerfile found and renamed to Dockerfile.original"
            if log_fn:
                log_fn(msg)
            return True
        except OSError as e:
            if log_fn:
                log_fn(f"Failed to rename existing Dockerfile: {e}")
    return False


def build_llm_context(repo_dir: str, stack: str) -> str:
    """Collects file tree and key file snippets up to 12000 total characters."""
    tree_lines = []
    max_depth = 3
    max_tree_entries = 150
    entries_count = 0

    repo_abs = os.path.abspath(repo_dir)

    for root, dirs, files in os.walk(repo_abs):
        # Calculate current depth relative to repo root
        rel_path = os.path.relpath(root, repo_abs)
        depth = 0 if rel_path == "." else rel_path.count(os.sep) + 1

        # Prune ignored directories
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]

        if depth > max_depth:
            dirs.clear()
            continue

        if rel_path != ".":
            tree_lines.append(f"{'  ' * (depth - 1)}[dir] {os.path.basename(root)}/")
            entries_count += 1
            if entries_count >= max_tree_entries:
                tree_lines.append("... [tree truncated]")
                break

        for f in sorted(files):
            tree_lines.append(f"{'  ' * depth}{f}")
            entries_count += 1
            if entries_count >= max_tree_entries:
                tree_lines.append("... [tree truncated]")
                break

        if entries_count >= max_tree_entries:
            break

    file_tree_str = "\n".join(tree_lines)

    # Gather key files
    files_to_read = []
    if stack in STACK_DEPS:
        files_to_read.extend(STACK_DEPS[stack])
    else:
        for deps in STACK_DEPS.values():
            files_to_read.extend(deps[:2])

    files_to_read.extend(["Dockerfile.original", "docker-compose.yml"])
    files_to_read.extend(README_FILES)
    files_to_read.extend(ENTRY_FILES)

    candidate_names = set(files_to_read)
    for root, dirs, files in os.walk(repo_abs):
        rel_path = os.path.relpath(root, repo_abs)
        depth = 0 if rel_path == "." else rel_path.count(os.sep) + 1
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
        if depth >= max_depth:
            dirs.clear()
        for filename in files:
            if filename in candidate_names:
                candidate_path = os.path.relpath(os.path.join(root, filename), repo_abs)
                if candidate_path != filename:
                    files_to_read.append(candidate_path)

    file_snippets = []
    read_paths = set()

    for rel_f in files_to_read:
        norm_rel = os.path.normpath(rel_f)
        if norm_rel in read_paths:
            continue
        read_paths.add(norm_rel)

        full_p = os.path.join(repo_abs, norm_rel)
        if os.path.isfile(full_p):
            try:
                with open(full_p, "r", encoding="utf-8", errors="replace") as fh:
                    content = fh.read(3000)
                    file_snippets.append(
                        f"--- File: {norm_rel} ---\n{content.strip()}\n"
                    )
            except Exception:
                pass

    context = (
        f"Detected Stack: {stack}\n\n"
        f"File Tree (max depth 3):\n{file_tree_str}\n\n"
        f"Key File Contents:\n" + "\n".join(file_snippets)
    )

    # Truncate total context to 12000 characters
    if len(context) > 12000:
        context = context[:12000] + "\n... [context truncated at 12000 chars]"

    return context
