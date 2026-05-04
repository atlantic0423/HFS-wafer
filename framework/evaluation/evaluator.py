"""目标函数计算与特征提取的评价辅助函数。"""

from __future__ import annotations

import math
from typing import Any, Dict, List

from framework.data.baseline_types import MachineConfig, TouPeriodConfig


def get_tou_price(hour: float, tou_periods: List[TouPeriodConfig] | None = None) -> float:
    """根据时刻返回分时电价，单位为 CNY/kWh。

    若传入结构化实例中的 ToU 区间，则使用实例给定电价；否则使用当前
    demo 的默认峰平谷电价。该函数对应论文中的电价参数 $e_t$。
    """

    if tou_periods:
        for period in tou_periods:
            if period.start <= hour < period.end:
                return period.price
        normalized_hour = hour % 24
        for period in tou_periods:
            if period.start <= normalized_hour < period.end:
                return period.price
        return tou_periods[-1].price

    hour_mod = hour % 24
    if 0 <= hour_mod < 6:
        return 0.4
    if 6 <= hour_mod < 8 or 12 <= hour_mod < 18 or 22 <= hour_mod < 24:
        return 0.8
    if 8 <= hour_mod < 12 or 18 <= hour_mod < 22:
        return 1.2
    return 0.8


def calculate_energy_cost(
    machine_histories: List[List[Dict[str, Any]]],
    machine_configs: List[MachineConfig],
    tou_periods: List[TouPeriodConfig] | None = None,
) -> float:
    """根据机器加工历史和分时电价计算加工状态电费。

    对应论文约束 (19)、(26)、(28)：批处理对象和单件对象的加工区间都会
    按机器功率和 ToU 电价累计进 $TEC$。
    """

    total_cost = 0.0
    for machine_index, history in enumerate(machine_histories):
        config = machine_configs[machine_index]
        power = config.power_consumption
        for entry in history:
            start = entry["start"]
            end = entry["end"]
            t = start
            while t < end:
                next_hour = math.floor(t) + 1.0
                hour_end = min(end, next_hour)
                duration = hour_end - t
                total_cost += get_tou_price(t, tou_periods) * power * duration
                t = hour_end
    return total_cost


def build_basic_features(machine_histories: List[List[Dict[str, Any]]]) -> Dict[str, float]:
    """从机器历史中提取基础状态特征。

    当前只计算机器负载差，用于后续 D4QN 状态或结果分析；它不改变目标值。
    """

    loads = [
        sum(entry["end"] - entry["start"] for entry in history)
        for history in machine_histories
    ]
    if not loads:
        return {"machine_load_gap": 0.0}
    return {"machine_load_gap": max(loads) - min(loads)}
