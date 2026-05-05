"""调度实例的问题数据结构。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class TouPeriod:
    """结构化输入中的 ToU 电价区间。"""

    period_id: int
    start: float
    end: float
    price: float


@dataclass(frozen=True)
class WaferData:
    """结构化输入中的晶圆参数。"""

    wafer_id: str
    release_time: float = 0.0
    family: str = "default"
    due_date: float | None = None
    processing_times: Dict[int, float] = field(default_factory=dict)
    queue_time_limits: Dict[Tuple[int, int], float] = field(default_factory=dict)


@dataclass(frozen=True)
class StageData:
    """结构化输入中的阶段参数。

    `machine_count` 对应同阶段并行机数量，`min_batch_size` 和
    `batch_capacity` 对应批处理阶段的批量下限和上限。
    """

    stage_id: int
    operation_name: str
    machine_type: str
    machine_count: int
    min_batch_size: int = 1
    batch_capacity: int = 1
    processing_time: float = 0.0
    power_consumption: float = 0.0


@dataclass(frozen=True)
class ProblemData:
    """正式工程框架使用的结构化调度实例。

    该结构用于承接论文模型数据：晶圆集合、阶段集合、分时电价区间和
    Batch Compatibility 兼容矩阵。
    """

    wafers: List[WaferData]
    stages: List[StageData]
    tou_periods: List[TouPeriod] = field(default_factory=list)
    compatibility_matrix: Dict[Tuple[str, str], bool] = field(default_factory=dict)
