"""将基线解码器输出转换为 Solution 的适配层。"""

from __future__ import annotations

from typing import Dict, List, Tuple

from framework.core.solution import Solution
from framework.data.baseline_types import MachineConfig, TouPeriodConfig, Wafer
from framework.decoder.baseline_decoder import BaselineDecoder
from framework.evaluation.evaluator import build_basic_features


def decode_to_solution(
    action_vector: List[float],
    wafers: List[Wafer],
    config: List[MachineConfig],
    compatibility_matrix: Dict[Tuple[str, str], bool] | None = None,
    tou_periods: List[TouPeriodConfig] | None = None,
    initial_time: float = 0.0,
) -> Solution:
    """把动作向量解码为统一 `Solution`。

    该函数是算法层和解码器之间的适配层：算法层只需要处理 `Solution`，
    不需要关心 `BaselineDecoder` 返回的原始 `SimulationResult`。
    """

    decoder = BaselineDecoder(
        config=config,
        compatibility_matrix=compatibility_matrix,
        tou_periods=tou_periods,
    )
    result = decoder.decode(action_vector, wafers, initial_time=initial_time)
    features = build_basic_features(result.machine_histories)
    return Solution(
        action_vector=list(action_vector),
        schedule=result.schedule,
        wafer_histories=result.wafer_histories,
        machine_histories=result.machine_histories,
        makespan=result.makespan,
        total_energy_cost=result.total_energy_cost,
        processing_violations=result.processing_violations,
        queue_time_violations=result.queue_time_violations,
        compatibility_violations=result.compatibility_violations,
        feasible=result.feasible,
        batches_by_stage=_build_batches_by_stage(result.machine_histories, config),
        features=features,
        metadata={"decoder": "baseline"},
    )


def _build_batches_by_stage(
    machine_histories: List[List[dict]],
    config: List[MachineConfig],
) -> Dict[int, List[dict]]:
    """从机器加工历史中整理批处理阶段的批次列表。

    后续局部搜索算子需要知道每个批处理阶段有哪些批次、每批包含哪些晶圆，
    因此这里把批处理机器历史按阶段重新组织到 `batches_by_stage`。
    """

    batches_by_stage: Dict[int, List[dict]] = {}
    for machine_index, history in enumerate(machine_histories):
        machine = config[machine_index]
        if machine.machine_type != "batch":
            continue
        stage_batches = batches_by_stage.setdefault(machine.operation_index, [])
        for entry in history:
            stage_batches.append(dict(entry))
    return batches_by_stage
