from pathlib import Path


def test_the_worker_does_not_load_one_model_per_cpu():
    compose = (Path(__file__).parent.parent / "docker-compose.yml").read_text(encoding="utf-8")
    worker = next(line for line in compose.splitlines() if "celery -A config worker" in line)
    assert "--concurrency=" in worker


def test_free_hosting_turns_the_model_off():
    render = (Path(__file__).parent.parent / "render.yaml").read_text(encoding="utf-8")
    assert 'key: SEMANTIC_SEARCH\n        value: "0"' in render
