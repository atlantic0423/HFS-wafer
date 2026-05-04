"""排队时间与批兼容硬约束检查。"""

from __future__ import annotations

from typing import Dict, List, Tuple

from framework.data.baseline_types import MachineConfig, Wafer


def are_compatible(
    left: Wafer,
    right: Wafer,
    compatibility_matrix: Dict[Tuple[str, str], bool] | None = None,
) -> bool:
    """判断两个晶圆是否允许进入同一批。

    对应新增约束 2：Batch Compatibility。优先读取显式兼容矩阵
    $Comp_{w,w'}$；如果矩阵没有给出，则默认同一 `family` 的晶圆兼容。
    """

    if left.wafer_id == right.wafer_id:
        return True
    matrix = compatibility_matrix or {}
    direct_key = (left.wafer_id, right.wafer_id)
    reverse_key = (right.wafer_id, left.wafer_id)
    if direct_key in matrix:
        return matrix[direct_key]
    if reverse_key in matrix:
        return matrix[reverse_key]
    return left.family == right.family


def count_queue_time_violations(wafers: List[Wafer]) -> int:
    """统计 queue time 约束违反数量。

    对应新增约束 1：若晶圆在阶段 $s$ 完成后进入阶段 $s'$ 的等待时间超过
    $Q^{max}_{w,s,s'}$，则计为一次违反。
    """

    violations = 0
    for wafer in wafers:
        for (from_stage, to_stage), limit in wafer.queue_time_limits.items():
            completion_time = wafer.stage_completion_times.get(from_stage)
            start_time = wafer.stage_start_times.get(to_stage)
            if completion_time is None or start_time is None:
                continue
            if start_time - completion_time > limit:
                violations += 1
    return violations


def count_compatibility_violations(
    machine_histories: List[List[dict]],
    machine_configs: List[MachineConfig],
    wafers: List[Wafer],
    compatibility_matrix: Dict[Tuple[str, str], bool] | None = None,
) -> int:
    """统计批处理历史中的批兼容违反数量。

    该函数在解码结束后复查所有批处理机器历史，确保同一批内任意两个
    晶圆都满足兼容规则。
    """

    wafer_map = {wafer.wafer_id: wafer for wafer in wafers}
    violations = 0
    for machine_index, history in enumerate(machine_histories):
        if machine_configs[machine_index].machine_type != "batch":
            continue
        for entry in history:
            wafer_ids = entry.get("wafer_ids", [])
            for left_index in range(len(wafer_ids)):
                for right_index in range(left_index + 1, len(wafer_ids)):
                    left = wafer_map[wafer_ids[left_index]]
                    right = wafer_map[wafer_ids[right_index]]
                    if not are_compatible(left, right, compatibility_matrix):
                        violations += 1
    return violations
