"""多目标结果指标。"""

from __future__ import annotations

from typing import Iterable, Tuple

from framework.core.solution import Solution


ObjectivePair = Tuple[float, float]


def best_objectives(objectives: Iterable[ObjectivePair]) -> ObjectivePair:
    """返回目标集合中的最小 $C_{max}$ 和最小 $TEC$。"""

    values = list(objectives)
    if not values:
        raise ValueError("目标值集合为空，无法计算最优目标值。")
    return min(cmax for cmax, _ in values), min(tec for _, tec in values)


def count_solutions(objectives: Iterable[ObjectivePair]) -> int:
    """统计目标值数量。"""

    return len(list(objectives))


def solution_objectives(solution: Solution) -> ObjectivePair:
    """提取单个解的 $C_{max}$ 和 $TEC$。"""

    return solution.makespan, solution.total_energy_cost


def feasible_ratio(solutions: Iterable[Solution]) -> float:
    """计算解集合中的可行解比例。"""

    values = list(solutions)
    if not values:
        return 0.0
    feasible_count = sum(1 for solution in values if solution.feasible)
    return feasible_count / len(values)
