"""基线调度实例的工厂配置辅助函数。"""

from __future__ import annotations

from typing import List

from .baseline_types import MachineConfig, TouPeriodConfig, Wafer
from .problem_data import ProblemData


def build_default_factory_config(batch_capacity: int = 4) -> List[MachineConfig]:
    """生成内置 demo 使用的 9 阶段工厂配置。

    该函数用于快速 smoke test，不代表论文完整实例。正式论文模型数据应通过
    `build_factory_config_from_problem()` 从 `ProblemData` 展开。
    """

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
    return [
        MachineConfig(
            machine_id=f"M{k + 1}",
            operation_index=k,
            operation_name=f"Op{k + 1}",
            machine_type=machine_types[k],
            min_batch_size=1,
            batch_capacity=batch_capacity if machine_types[k] == "batch" else 1,
            processing_time=processing_times[k],
            power_consumption=power_consumptions[k],
        )
        for k in range(9)
    ]


def build_factory_config_from_problem(problem_data: ProblemData) -> List[MachineConfig]:
    """根据结构化模型数据展开每个阶段的并行机器。

    该函数实现论文模型中的机器集合 $M_s$：每个阶段的 `machine_count`
    会被展开为多台具体机器，后续解码器按这些机器进行调度。
    """

    configs: List[MachineConfig] = []
    for stage in problem_data.stages:
        for machine_index in range(stage.machine_count):
            configs.append(
                MachineConfig(
                    machine_id=f"S{stage.stage_id + 1}_M{machine_index + 1}",
                    operation_index=stage.stage_id,
                    operation_name=stage.operation_name,
                    machine_type=stage.machine_type,
                    min_batch_size=stage.min_batch_size,
                    batch_capacity=stage.batch_capacity,
                    processing_time=stage.processing_time,
                    power_consumption=stage.power_consumption,
                )
            )
    return configs


def build_wafers_from_problem(problem_data: ProblemData) -> List[Wafer]:
    """根据结构化模型数据创建运行期晶圆对象。

    这里把输入层的释放时间、产品族、due date、阶段加工时间和 queue time
    参数复制到运行期对象中，供解码器动态更新。
    """

    return [
        Wafer(
            wafer_id=wafer.wafer_id,
            release_time=wafer.release_time,
            family=wafer.family,
            due_date=wafer.due_date,
            processing_times=dict(wafer.processing_times),
            queue_time_limits=dict(wafer.queue_time_limits),
        )
        for wafer in problem_data.wafers
    ]


def build_tou_periods_from_problem(problem_data: ProblemData) -> List[TouPeriodConfig]:
    """根据结构化模型数据创建分时电价区间。

    对应论文中的时间区间集合 $T$ 和电价 $e_t$，后续由评价函数计算 $TEC$。
    """

    return [
        TouPeriodConfig(
            period_id=period.period_id,
            start=period.start,
            end=period.end,
            price=period.price,
        )
        for period in problem_data.tou_periods
    ]
