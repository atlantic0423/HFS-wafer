"""用于框架 smoke test 的小规模实例生成工具。"""

from __future__ import annotations

from typing import List

from .baseline_types import Wafer
from .problem_data import ProblemData, StageData, WaferData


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


def build_baseline_wafers(num_wafers: int = 8) -> List[Wafer]:
    """为迁移后的基线解码器创建运行期 wafer 对象。

    该函数配合 `build_default_factory_config()` 使用，用于快速运行 demo。
    """

    return [
        Wafer(wafer_id=f"W{i + 1}", release_time=0.0, family="default")
        for i in range(num_wafers)
    ]
