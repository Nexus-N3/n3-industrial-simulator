from pathlib import Path
import socket
import pytest
from industrial_simulator.configuration import load
from industrial_simulator.engine import Engine

ROOT = Path(__file__).resolve().parents[1]

@pytest.fixture
def config(): return load(ROOT / 'simulations/chiller/simulation.yaml')

@pytest.fixture
def engine(config): return Engine(config)

@pytest.fixture
def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]
