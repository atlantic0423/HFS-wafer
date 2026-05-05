"""基线事件驱动解码器使用的运行期数据类型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple


@dataclass
class Wafer:
    """运行期晶圆对象。

    该对象会在解码过程中不断更新当前阶段、ready time、各阶段开始/完成
    时间和加工历史。它对应论文中的 wafer $w$。
    """

    wafer_id: str
    release_time: float = 0.0
    family: str = "default"
    due_date: float | None = None
    processing_times: Dict[int, float] = field(default_factory=dict)
    # 排队时间限制使用 0 基阶段索引：(前序阶段, 后续阶段) -> 最大等待时间。
    queue_time_limits: Dict[Tuple[int, int], float] = field(default_factory=dict)
    next_op_index: int = 0
    ready_time: float = 0.0
    history: List[Dict[str, Any]] = field(default_factory=list)
    stage_start_times: Dict[int, float] = field(default_factory=dict)
    stage_completion_times: Dict[int, float] = field(default_factory=dict)

    def is_complete(self, num_operations: int) -> bool:
        """判断晶圆是否已经完成全部阶段。

        对应论文约束 (1)(2)：每个晶圆必须被完整加工。若返回 `False`，
        最终会计入 `processing_violations`。
        """

        return self.next_op_index >= num_operations

    def record_operation(
        self,
        operation_index: int,
        op_name: str,
        machine_name: str,
        start: float,
        end: float,
    ) -> None:
        """记录晶圆在某阶段的一次加工。

        该函数同时写入 `stage_start_times` 和 `stage_completion_times`，
        后续 queue time 检查会直接读取这两个字典。
        """

        self.stage_start_times[operation_index] = start
        self.stage_completion_times[operation_index] = end
        self.history.append(
            {
                "wafer_id": self.wafer_id,
                "operation_index": operation_index,
                "operation": op_name,
                "machine": machine_name,
                "start": start,
                "end": end,
            }
        )


@dataclass
class TouPeriodConfig:
    """运行期分时电价区间，对应论文中的时间区间集合 $T$ 和电价 $e_t$。"""

    period_id: int
    start: float
    end: float
    price: float


@dataclass
class MachineConfig:
    """运行期机器配置。

    每个对象代表一台具体机器。同一阶段多台并行机通过相同的
    `operation_index` 表示，对应论文中的机器集合 $M_s$。
    """

    machine_id: str
    operation_index: int
    operation_name: str
    machine_type: str
    min_batch_size: int = 1
    batch_capacity: int = 1
    processing_time: float = 0.0
    power_consumption: float = 0.0


@dataclass
class ScheduledBatch:
    """已经排定的批次对象。

    当前主流程主要使用 `machine_histories` 保存批次历史，该类保留给后续
    局部搜索算子或更结构化的批次操作使用。
    """

    machine_config: MachineConfig
    jobs: List[Wafer]
    start_time: float
    end_time: float


@dataclass
class SimulationResult:
    """解码器的原始运行结果。

    `processing_violations`、`queue_time_violations` 和
    `compatibility_violations` 分别对应“未完成全部阶段”、queue time 约束、
    Batch Compatibility 约束的违反数量。
    """

    makespan: float
    schedule: List[Dict[str, Any]]
    wafer_histories: Dict[str, List[Dict[str, Any]]]
    machine_histories: List[List[Dict[str, Any]]]
    total_energy_cost: float
    processing_violations: int
    queue_time_violations: int
    compatibility_violations: int
    feasible: bool
