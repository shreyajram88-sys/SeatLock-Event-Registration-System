from pathlib import Path


def test_the_worker_does_not_load_one_model_per_cpu():
    compose = (Path(__file__).parent.parent / "docker-compose.yml").read_text(encoding="utf-8")
    worker = next(line for line in compose.splitlines() if "celery -A config worker" in line)
    assert "--concurrency=" in worker
