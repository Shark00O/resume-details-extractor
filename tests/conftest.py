"""Shared test set-up. Every test runs with a guard that fails it if anything in this process tries to use the network."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_watching = [False]
_caught: list[str] = []


def _hook(event, args):
    if _watching[0] and event in ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.bind", "socket.sendto", "urllib.Request"):
        _caught.append(f"{event} {args!r}"[:200])
        raise RuntimeError(f"network use: {event}")


sys.addaudithook(_hook)


@pytest.fixture(autouse=True)
def no_network(request):
    if request.node.get_closest_marker("allow_local_socket"):  # only the sandbox test, which needs something for the helper to fail to reach
        yield
        return
    _caught.clear()
    _watching[0] = True
    yield
    _watching[0] = False
    assert not _caught, _caught


@pytest.fixture
def vault(tmp_path):
    from resume_extractor.security.vault import Vault
    v = Vault(tmp_path)
    v.create()
    return v


@pytest.fixture
def store(tmp_path, vault):
    from resume_extractor.store.db import Store
    s = Store(tmp_path, vault)
    yield s
    s.close()


def pytest_configure(config):
    config.addinivalue_line("markers", "allow_local_socket: test opens a local listening socket on purpose")
    config.addinivalue_line("markers", "model: needs the AI model and takes longer")
