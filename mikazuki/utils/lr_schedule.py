"""Validated native cosine-floor parameters shared by Kohya and Musubi."""
import math


def unit_ratio(value, name):
    if isinstance(value, bool):
        raise ValueError(f"{name}: 必须是 0~1 的有限数值")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name}: 必须是 0~1 的有限数值") from exc
    if not math.isfinite(result) or not 0 <= result <= 1:
        raise ValueError(f"{name}: 必须是 0~1 的有限数值")
    return result


def normalize_cosine_floor(config):
    if config.get("lr_scheduler") != "cosine_with_min_lr":
        return
    if "schedulefree" in str(config.get("optimizer_type", "")).lower():
        raise ValueError("cosine_with_min_lr 不适用于 Schedule-Free 优化器；请使用普通优化器")
    if config.get("lr_scheduler_type"):
        raise ValueError("cosine_with_min_lr 不能与自定义 lr_scheduler_type 同时使用")
    config["lr_scheduler_min_lr_ratio"] = unit_ratio(
        config.get("lr_scheduler_min_lr_ratio", 0.1), "lr_scheduler_min_lr_ratio"
    )
    cycles = config.get("lr_scheduler_num_cycles", 1)
    if isinstance(cycles, bool):
        raise ValueError("lr_scheduler_num_cycles: 必须为正有限数值")
    try:
        cycles = float(cycles)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("lr_scheduler_num_cycles: 必须为正有限数值") from exc
    if not math.isfinite(cycles) or cycles <= 0:
        raise ValueError("lr_scheduler_num_cycles: 必须为正有限数值")
    config["lr_scheduler_num_cycles"] = cycles
