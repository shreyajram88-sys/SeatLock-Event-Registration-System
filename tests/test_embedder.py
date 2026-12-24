import sys
import threading
import time
from types import SimpleNamespace

from search import embedder


def test_simultaneous_first_uses_load_the_model_once(monkeypatch):
    loads = []

    def slow_model(*args, **kwargs):
        time.sleep(0.05)
        loads.append(kwargs)
        return object()

    monkeypatch.setitem(sys.modules, "fastembed", SimpleNamespace(TextEmbedding=slow_model))
    monkeypatch.setattr(embedder, "_loaded", {})
    threads = [threading.Thread(target=embedder._model, args=(False,)) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(loads) == 1
