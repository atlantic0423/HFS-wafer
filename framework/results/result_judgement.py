"""最终结果判定辅助函数。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ResultSummary:
    """最终结果摘要。

    当前阶段只保留最基础的结果字段：Pareto 档案大小、可行解数量、最优
    $C_{max}$ 和最优 $TEC$。
    """

    archive_size: int
    feasible_count: int
    best_makespan: float | None
    best_energy_cost: float | None

    @property
    def has_feasible_solution(self) -> bool:
        """判断本次运行是否得到至少一个可行解。"""

        return self.feasible_count > 0


def summarize_pso_result(result: Any) -> ResultSummary:
    """从 PSO 运行结果生成基础摘要。"""

    feasible_count = sum(
        1 for solution in result.final_population if solution.feasible
    )
    return ResultSummary(
        archive_size=len(result.archive),
        feasible_count=feasible_count,
        best_makespan=result.archive.best_makespan(),
        best_energy_cost=result.archive.best_energy_cost(),
    )
