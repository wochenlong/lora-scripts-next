import subprocess
from unittest.mock import patch

import pytest

from mikazuki.engines import install_routes as routes

ENV = {"NEXT_TRAINER_AUTO_SOURCES": "1"}
BASE = ["uv", "pip", "install", "--python", "engine.exe"]
CUDA = ["--extra-index-url", routes.TORCH[0] + "/cu130"]
PIP = ["--index-url", routes.PIP[0]]


def route(cmd, run, env=ENV, pip=True, torch=True):
    return routes.run_install(cmd, env, run, lambda _: None, auto_pip=pip, auto_torch=torch)


@pytest.mark.parametrize("exit_code", [1, 2])
def test_only_failed_step_retried_with_same_cuda_and_pins(exit_code):
    cmd = BASE + PIP + CUDA + ["torch==2.13.0"]
    attempts = []

    def run(args):
        attempts.append(args)
        if len(attempts) == 1:
            raise subprocess.CalledProcessError(exit_code, args)

    with patch.object(routes, "_probe", side_effect=lambda base, pkg, env: "nju" in base):
        route(cmd, run)
    assert attempts == [BASE + PIP + ["--extra-index-url", routes.TORCH[1] + "/cu130", "torch==2.13.0"], cmd]


def test_custom_and_manual_channels_unchanged():
    calls = []
    with patch.object(routes, "_probe") as probe:
        for args in [BASE + PIP + CUDA, BASE + ["--index-url", "https://private.example/simple"]]:
            route(args, calls.append, pip=False, torch=False)
            assert calls[-1] == args
        route(BASE, calls.append, env={**ENV, "UV_DEFAULT_INDEX": "https://custom.example/simple"})
        route(BASE + PIP, calls.append, env={})
        route(["uv", "venv", "--clear"], calls.append)
        probe.assert_not_called()
    assert len(calls) == 5


def test_timeout_keeps_official_and_abort_is_not_retried():
    calls = []
    with patch.object(routes, "_probe", side_effect=TimeoutError):
        route(BASE, calls.append)
    assert calls == [BASE + PIP]
    with patch.object(routes, "_probe", return_value=True):
        with patch("subprocess.run", side_effect=subprocess.CalledProcessError(-9, BASE)) as run:
            with pytest.raises(subprocess.CalledProcessError):
                route(BASE, run)
            run.assert_called_once()
