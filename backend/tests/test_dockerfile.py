import ast
from pathlib import Path


def test_prod_dockerfile_runs_single_worker() -> None:
    dockerfile = Path(__file__).resolve().parents[1] / "Dockerfile"
    prod_section = dockerfile.read_text(encoding="utf-8").split("# --- prod ---", maxsplit=1)[1]
    cmd_line = next(line for line in prod_section.splitlines() if line.startswith("CMD "))
    cmd = ast.literal_eval(cmd_line.removeprefix("CMD "))

    worker_flags = [part for part in cmd if part == "--workers" or part.startswith("--workers=")]
    assert worker_flags == ["--workers"]
    assert cmd[cmd.index("--workers") + 1] == "1"
