"""用于框架测试和批量实验的实例生成工具。"""

from __future__ import annotations

from random import Random
from typing import List, Sequence

from .baseline_types import Wafer
from .problem_data import ProblemData, StageData, TouPeriod, WaferData


def build_small_demo_instance(num_wafers: int = 8, batch_capacity: int = 4) -> ProblemData:
    """构造一个确定性小规模实例，用于早期集成测试。

    该实例用于验证 `ProblemData` 数据结构是否可用，不代表论文正式算例。
    """

    wafers = [
        WaferData(wafer_id=f"W{i + 1}", release_time=0.0, family="default")
        for i in range(num_wafers)
    ]
    machine_types = [
        "standard",
        "batch",
        "standard",
        "batch",
        "standard",
        "batch",
        "standard",
        "batch",
        "standard",
    ]
    processing_times = [12.0, 28.0, 10.0, 24.0, 14.0, 26.0, 11.0, 22.0, 16.0]
    power_consumptions = [5.0, 10.0, 5.0, 10.0, 5.0, 10.0, 5.0, 10.0, 5.0]
    stages = [
        StageData(
            stage_id=index,
            operation_name=f"Op{index + 1}",
            machine_type=machine_types[index],
            machine_count=1,
            min_batch_size=1,
            batch_capacity=batch_capacity if machine_types[index] == "batch" else 1,
            processing_time=processing_times[index],
            power_consumption=power_consumptions[index],
        )
        for index in range(len(machine_types))
    ]
    return ProblemData(wafers=wafers, stages=stages)


def build_random_problem_instance(
    stage_count: int,
    wafer_count: int,
    seed: int | None = None,
    family_count: int = 3,
    max_machine_count: int = 3,
    min_batch_capacity: int = 2,
    max_batch_capacity: int = 4,
) -> ProblemData:
    """按给定阶段数和晶圆数生成一个随机结构化实例。

    该函数用于替代固定 demo。生成内容包括：
    - 随机阶段类型：单件阶段或批处理阶段
    - 随机并行机数量
    - 随机阶段加工时间和功率
    - 随机晶圆释放时间、产品族和晶圆-阶段加工时间
    - 随机相邻阶段 queue time 限制
    - 按产品族自动生成兼容矩阵
    - 固定格式的 ToU 电价区间
    """

    if stage_count <= 0:
        raise ValueError("阶段数必须为正整数。")
    if wafer_count <= 0:
        raise ValueError("晶圆数必须为正整数。")
    if family_count <= 0:
        raise ValueError("产品族数量必须为正整数。")

    rng = Random(seed)
    family_names = [f"F{i + 1}" for i in range(family_count)]

    stage_types = _build_stage_types(stage_count, rng)
    stages = []
    base_processing_times: List[float] = []
    for stage_id in range(stage_count):
        machine_type = stage_types[stage_id]
        machine_count = rng.randint(1, max_machine_count)
        processing_time = float(rng.randint(4, 18) if machine_type == "standard" else rng.randint(8, 28))
        power_consumption = float(rng.randint(2, 6) if machine_type == "standard" else rng.randint(5, 12))
        batch_capacity = (
            rng.randint(min_batch_capacity, max_batch_capacity)
            if machine_type == "batch"
            else 1
        )
        # 随机实验阶段先固定为 1，避免因为批最小量过大导致整组样例全不可行。
        min_batch_size = 1
        stages.append(
            StageData(
                stage_id=stage_id,
                operation_name=f"Op{stage_id + 1}",
                machine_type=machine_type,
                machine_count=machine_count,
                min_batch_size=min_batch_size,
                batch_capacity=batch_capacity,
                processing_time=processing_time,
                power_consumption=power_consumption,
            )
        )
        base_processing_times.append(processing_time)

    wafers = []
    for wafer_index in range(wafer_count):
        family = rng.choice(family_names)
        release_time = float(rng.randint(0, max(2, stage_count)))
        processing_times = {}
        for stage_id, base_time in enumerate(base_processing_times):
            delta = rng.randint(-2, 2)
            processing_times[stage_id] = float(max(1.0, base_time + delta))
        queue_time_limits = _build_queue_time_limits(stage_count, processing_times, rng)
        due_date = release_time + sum(processing_times.values()) + rng.randint(stage_count, stage_count * 4)
        wafers.append(
            WaferData(
                wafer_id=f"W{wafer_index + 1}",
                release_time=release_time,
                family=family,
                due_date=float(due_date),
                processing_times=processing_times,
                queue_time_limits=queue_time_limits,
            )
        )

    compatibility_matrix = _build_compatibility_matrix(wafers)
    tou_periods = _build_default_tou_periods()
    return ProblemData(
        wafers=wafers,
        stages=stages,
        tou_periods=tou_periods,
        compatibility_matrix=compatibility_matrix,
    )


def build_random_problem_suite(
    stage_counts: Sequence[int],
    wafer_counts: Sequence[int],
    samples_per_setting: int = 1,
    base_seed: int | None = None,
    family_count: int = 3,
    max_machine_count: int = 3,
    min_batch_capacity: int = 2,
    max_batch_capacity: int = 4,
) -> List[ProblemData]:
    """按阶段数列表和晶圆数列表批量生成随机实例。"""

    if samples_per_setting <= 0:
        raise ValueError("每组样例数量必须为正整数。")

    suite: List[ProblemData] = []
    seed_offset = 0
    for stage_count in stage_counts:
        for wafer_count in wafer_counts:
            for _ in range(samples_per_setting):
                current_seed = None if base_seed is None else base_seed + seed_offset
                suite.append(
                    build_random_problem_instance(
                        stage_count=stage_count,
                        wafer_count=wafer_count,
                        seed=current_seed,
                        family_count=family_count,
                        max_machine_count=max_machine_count,
                        min_batch_capacity=min_batch_capacity,
                        max_batch_capacity=max_batch_capacity,
                    )
                )
                seed_offset += 1
    return suite


def build_baseline_wafers(num_wafers: int = 8) -> List[Wafer]:
    """为迁移后的基线解码器创建运行期 wafer 对象。

    该函数配合 `build_default_factory_config()` 使用，用于快速运行 demo。
    """

    return [
        Wafer(wafer_id=f"W{i + 1}", release_time=0.0, family="default")
        for i in range(num_wafers)
    ]


def _build_stage_types(stage_count: int, rng: Random) -> List[str]:
    """随机生成阶段类型，并保证至少有一个批处理阶段。"""

    if stage_count == 1:
        return ["standard"]
    stage_types = [
        "batch" if rng.random() < 0.4 else "standard"
        for _ in range(stage_count)
    ]
    if "batch" not in stage_types:
        stage_types[rng.randrange(stage_count)] = "batch"
    return stage_types


def _build_queue_time_limits(
    stage_count: int,
    processing_times: dict[int, float],
    rng: Random,
) -> dict[tuple[int, int], float]:
    """为部分相邻阶段生成 queue time 限制。"""

    limits: dict[tuple[int, int], float] = {}
    for stage_id in range(stage_count - 1):
        # 随机实验中的 queue time 只对少量相邻阶段生效，并放宽上限，
        # 避免生成器本身把大多数样例直接变成不可行。
        if rng.random() < 0.2:
            limit = (
                processing_times[stage_id]
                + processing_times[stage_id + 1]
                + rng.randint(6, 16)
            )
            limits[(stage_id, stage_id + 1)] = float(limit)
    return limits


def _build_compatibility_matrix(wafers: Sequence[WaferData]) -> dict[tuple[str, str], bool]:
    """根据产品族生成批兼容矩阵。

    同族晶圆兼容，不同族晶圆不兼容。这样既能满足论文兼容约束，也便于后续
    扩展更复杂的 recipe 兼容关系。
    """

    compatibility: dict[tuple[str, str], bool] = {}
    for left_index in range(len(wafers)):
        for right_index in range(left_index + 1, len(wafers)):
            left = wafers[left_index]
            right = wafers[right_index]
            compatibility[(left.wafer_id, right.wafer_id)] = left.family == right.family
    return compatibility


def _build_default_tou_periods() -> List[TouPeriod]:
    """生成默认的三段式 ToU 电价区间。"""

    return [
        TouPeriod(period_id=1, start=0.0, end=8.0, price=0.4),
        TouPeriod(period_id=2, start=8.0, end=16.0, price=1.0),
        TouPeriod(period_id=3, start=16.0, end=24.0, price=1.8),
    ]
