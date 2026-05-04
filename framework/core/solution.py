from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class Solution:
    """PSO + D4QN 框架中统一的解码调度解容器。

    后续所有模块都应围绕 `Solution` 传递调度解：PSO 生成动作向量，
    解码器生成加工历史，评价模块写入目标值和违反数，局部搜索算子和
    D4QN 也基于该结构读取当前解状态。
    """

    action_vector: List[float]
    schedule: List[Dict[str, Any]]
    wafer_histories: Dict[str, List[Dict[str, Any]]]
    machine_histories: List[List[Dict[str, Any]]]
    makespan: float
    total_energy_cost: float
    processing_violations: int = 0
    queue_time_violations: int = 0
    compatibility_violations: int = 0
    feasible: bool = True
    batches_by_stage: Dict[int, List[Dict[str, Any]]] = field(default_factory=dict)
    features: Dict[str, float] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
