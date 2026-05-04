"""正式工程框架中的 PSO 编码辅助函数。

当前项目使用 $2N$ 连续优先级编码：
- 前 $N$ 个值：批处理优先级
- 后 $N$ 个值：单件处理优先级
"""

from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import List, Sequence, Tuple


@dataclass(frozen=True)
class EncodingSpec:
    """当前 $2N$ PSO 优先级编码的配置。"""

    num_wafers: int
    lower_bound: float = 0.0
    upper_bound: float = 1.0

    @property
    def dimension(self) -> int:
        """返回动作向量维度，即 $2N$。"""

        return 2 * self.num_wafers


def validate_action_vector(action_vector: Sequence[float], spec: EncodingSpec) -> None:
    """检查动作向量长度是否符合当前编码规格。"""

    if len(action_vector) != spec.dimension:
        raise ValueError(
            f"动作向量长度必须为 {spec.dimension}，当前为 {len(action_vector)}。"
        )


def split_action_vector(
    action_vector: Sequence[float], spec: EncodingSpec
) -> Tuple[List[float], List[float]]:
    """将 $2N$ 动作向量拆分为批处理优先级和单件处理优先级。"""

    validate_action_vector(action_vector, spec)
    n = spec.num_wafers
    return list(action_vector[:n]), list(action_vector[n:])


def clip_action_vector(action_vector: Sequence[float], spec: EncodingSpec) -> List[float]:
    """将动作向量裁剪到设定的 PSO 边界范围内。"""

    validate_action_vector(action_vector, spec)
    return [
        min(spec.upper_bound, max(spec.lower_bound, float(value)))
        for value in action_vector
    ]


def random_action_vector(spec: EncodingSpec, rng: Random | None = None) -> List[float]:
    """在设定边界内生成一个随机 $2N$ 动作向量。"""

    random_source = rng or Random()
    width = spec.upper_bound - spec.lower_bound
    return [
        spec.lower_bound + random_source.random() * width
        for _ in range(spec.dimension)
    ]
