"""结构化调度实例读取工具。"""

from __future__ import annotations

import json
from pathlib import Path

from .problem_data import ProblemData, StageData, TouPeriod, WaferData


def load_problem_data(path: str | Path) -> ProblemData:
    """从 JSON 文件读取结构化问题实例。

    JSON 文件用于承接论文模型参数，包括晶圆、阶段、ToU 电价区间和兼容矩阵。
    `queue_time_limits` 的键使用 `"from_stage,to_stage"` 格式，例如 `"0,2"`。
    """

    instance_path = Path(path)
    with instance_path.open("r", encoding="utf-8") as file:
        raw_data = json.load(file)

    wafers = [
        WaferData(
            wafer_id=str(item["wafer_id"]),
            release_time=float(item.get("release_time", 0.0)),
            family=str(item.get("family", "default")),
            due_date=_optional_float(item.get("due_date")),
            processing_times={
                int(stage): float(value)
                for stage, value in item.get("processing_times", {}).items()
            },
            queue_time_limits={
                (int(key.split(",")[0]), int(key.split(",")[1])): float(value)
                for key, value in item.get("queue_time_limits", {}).items()
            },
        )
        for item in raw_data.get("wafers", [])
    ]
    stages = [
        StageData(
            stage_id=int(item["stage_id"]),
            operation_name=str(item.get("operation_name", f"Op{item['stage_id']}")),
            machine_type=str(item["machine_type"]),
            machine_count=int(item.get("machine_count", 1)),
            min_batch_size=int(item.get("min_batch_size", 1)),
            batch_capacity=int(item.get("batch_capacity", 1)),
            processing_time=float(item["processing_time"]),
            power_consumption=float(item["power_consumption"]),
        )
        for item in raw_data.get("stages", [])
    ]
    tou_periods = [
        TouPeriod(
            period_id=int(item["period_id"]),
            start=float(item["start"]),
            end=float(item["end"]),
            price=float(item["price"]),
        )
        for item in raw_data.get("tou_periods", [])
    ]
    compatibility_matrix = {
        (str(key.split(",")[0]), str(key.split(",")[1])): bool(value)
        for key, value in raw_data.get("compatibility_matrix", {}).items()
    }
    return ProblemData(
        wafers=wafers,
        stages=stages,
        tou_periods=tou_periods,
        compatibility_matrix=compatibility_matrix,
    )


def _optional_float(value: object) -> float | None:
    """把 JSON 中可选数值转换为浮点数。"""

    if value is None:
        return None
    return float(value)
