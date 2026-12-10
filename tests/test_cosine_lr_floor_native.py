"""Real optimizer/scheduler checks; optional pinned plugin sources via env vars."""
import ast
import copy
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor/sd-scripts"))


def factory(engine, ratio, warmup):
    from library import train_util
    args = SimpleNamespace(lr_scheduler="cosine_with_min_lr", max_train_steps=20,
        lr_warmup_steps=warmup, lr_decay_steps=0, lr_scheduler_num_cycles=1,
        lr_scheduler_power=1, lr_scheduler_timescale=None, lr_scheduler_min_lr_ratio=ratio,
        lr_scheduler_args=[], lr_scheduler_type=None, optimizer_type="SGD")
    if engine == "kohya":
        return lambda opt: train_util.get_scheduler_fix(args, opt, 1)
    if engine == "musubi":
        path = os.environ.get("MUSUBI_TRAINER_SOURCE")
        if not path:
            pytest.skip("Set MUSUBI_TRAINER_SOURCE to the pinned trainer_base.py")
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "NetworkTrainer")
        method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "get_lr_scheduler")
        scope = dict(vars(train_util))
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), scope)
        trainer = SimpleNamespace(is_schedulefree_optimizer=lambda *_: False)
        return lambda opt: scope["get_lr_scheduler"](trainer, args, opt, 1)
    path = os.environ.get("KOHAKU_SCHEDULE_SOURCE")
    if not path:
        pytest.skip("Set KOHAKU_SCHEDULE_SOURCE to the pinned optim/schedule.py")
    pytest.importorskip("anyschedule")
    scope = {}
    exec(compile(Path(path).read_text(encoding="utf-8"), path, "exec"), scope)
    return lambda opt: scope["build_schedule"](opt, {"mode": "cosine", "min_value": ratio, "warmup": warmup, "end": -1}, 20)


@pytest.mark.parametrize("engine", ["kohya", "musubi", "kohaku"])
@pytest.mark.parametrize("ratio", [0, 0.1, 1])
@pytest.mark.parametrize("warmup", [0, 2])
def test_real_lr_floor_and_resume(engine, ratio, warmup):
    build = factory(engine, ratio, warmup)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    def make():
        weights = [torch.nn.Parameter(torch.ones(2, device=device)) for _ in range(2)]
        opt = torch.optim.SGD([{"params": [weights[0]], "lr": 1e-3}, {"params": [weights[1]], "lr": 1e-4}])
        return weights, opt, build(opt)
    def advance(weights, opt, schedule):
        # Two microbatches, one optimizer update and one scheduler update.
        opt.zero_grad()
        for _ in range(2):
            sum(w.square().mean() / 2 for w in weights).backward()
        opt.step()
        schedule.step()
        return [g["lr"] for g in opt.param_groups]
    weights, opt, schedule = make()
    trace = [[g["lr"] for g in opt.param_groups]]
    for step in range(20):
        trace.append(advance(weights, opt, schedule))
        if step == 9:
            checkpoint = copy.deepcopy((opt.state_dict(), schedule.state_dict()))
    assert trace[0][0] == pytest.approx(0 if warmup else 1e-3)
    assert trace[warmup][0] == pytest.approx(1e-3)
    assert trace[-1] == pytest.approx([1e-3 * ratio, 1e-4 * ratio])
    assert all(a[0] >= b[0] - 1e-12 for a, b in zip(trace[warmup:], trace[warmup + 1:]))
    assert all(row[0] >= 1e-3 * ratio - 1e-12 for row in trace[warmup:])
    assert all(row[0] == pytest.approx(row[1] * 10) for row in trace)
    rw, ropt, resumed = make()
    ropt.load_state_dict(checkpoint[0])
    resumed.load_state_dict(checkpoint[1])
    continuation = [advance(rw, ropt, resumed) for _ in range(10)]
    for actual, expected in zip(continuation, trace[11:]):
        assert actual == pytest.approx(expected)
