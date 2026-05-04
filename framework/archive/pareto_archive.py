"""Pareto 非支配解档案。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Sequence, Tuple

from framework.core.solution import Solution


ObjectivePair = Tuple[float, float]


def solution_objectives(solution: Solution) -> ObjectivePair:
    """返回当前项目的双目标值：$C_{max}$ 与 $TEC$。"""

    return solution.makespan, solution.total_energy_cost


def dominates_objectives(left: ObjectivePair, right: ObjectivePair) -> bool:
    """判断第一个目标向量是否支配第二个目标向量。"""

    return (
        left[0] <= right[0]
        and left[1] <= right[1]
        and (left[0] < right[0] or left[1] < right[1])
    )


def dominates(left: Solution, right: Solution) -> bool:
    """判断解 `left` 是否支配解 `right`。"""

    if left.feasible and not right.feasible:
        return True
    if right.feasible and not left.feasible:
        return False
    if not left.feasible and not right.feasible:
        left_violation = (
            left.processing_violations
            + left.queue_time_violations
            + left.compatibility_violations
        )
        right_violation = (
            right.processing_violations
            + right.queue_time_violations
            + right.compatibility_violations
        )
        if left_violation != right_violation:
            return left_violation < right_violation
    return dominates_objectives(solution_objectives(left), solution_objectives(right))


@dataclass
class ParetoArchive:
    """维护双目标最小化问题的非支配解集合。"""

    max_size: int | None = None
    accept_infeasible: bool = False
    _solutions: List[Solution] = field(default_factory=list)

    def __len__(self) -> int:
        """返回当前档案中的非支配解数量。"""

        return len(self._solutions)

    def __iter__(self):
        """允许直接遍历档案中的解。"""

        return iter(self._solutions)

    @property
    def solutions(self) -> List[Solution]:
        """返回档案解列表的副本，避免外部直接修改内部状态。"""

        return list(self._solutions)

    @property
    def objectives(self) -> List[ObjectivePair]:
        """返回档案中所有解的目标值 $(C_{max}, TEC)$。"""

        return [solution_objectives(solution) for solution in self._solutions]

    def add(self, solution: Solution) -> bool:
        """尝试插入一个新解，返回该解是否进入档案。"""

        if not self.accept_infeasible and not solution.feasible:
            return False

        if any(dominates(existing, solution) for existing in self._solutions):
            return False

        self._solutions = [
            existing
            for existing in self._solutions
            if not dominates(solution, existing)
        ]

        if not self._contains_same_objectives(solution):
            self._solutions.append(solution)
            self._sort()
            self._truncate_if_needed()
            return True

        return False

    def extend(self, solutions: Iterable[Solution]) -> int:
        """批量插入解，返回成功进入档案的数量。"""

        accepted = 0
        for solution in solutions:
            if self.add(solution):
                accepted += 1
        return accepted

    def best_makespan(self) -> float | None:
        """返回当前档案中最小的 $C_{max}$。"""

        if not self._solutions:
            return None
        return min(solution.makespan for solution in self._solutions)

    def best_energy_cost(self) -> float | None:
        """返回当前档案中最小的 $TEC$。"""

        if not self._solutions:
            return None
        return min(solution.total_energy_cost for solution in self._solutions)

    def _contains_same_objectives(self, solution: Solution) -> bool:
        """判断档案中是否已经存在目标值完全相同的解。"""

        target = solution_objectives(solution)
        return any(solution_objectives(existing) == target for existing in self._solutions)

    def _sort(self) -> None:
        """按 $C_{max}$ 和 $TEC$ 对档案排序，方便稳定输出。"""

        self._solutions.sort(key=lambda item: (item.makespan, item.total_energy_cost))

    def _truncate_if_needed(self) -> None:
        """当档案超过上限时，使用拥挤距离保留分布性。"""

        if self.max_size is None or len(self._solutions) <= self.max_size:
            return
        self._solutions = _select_by_crowding_distance(
            self._solutions,
            self.max_size,
        )
        self._sort()


def _select_by_crowding_distance(
    solutions: Sequence[Solution],
    max_size: int,
) -> List[Solution]:
    """用拥挤距离保留分布性，避免档案过大。"""

    if max_size <= 0:
        return []
    if len(solutions) <= max_size:
        return list(solutions)

    distances = {index: 0.0 for index in range(len(solutions))}
    objective_getters = [
        lambda solution: solution.makespan,
        lambda solution: solution.total_energy_cost,
    ]

    for getter in objective_getters:
        ordered = sorted(range(len(solutions)), key=lambda index: getter(solutions[index]))
        distances[ordered[0]] = float("inf")
        distances[ordered[-1]] = float("inf")
        min_value = getter(solutions[ordered[0]])
        max_value = getter(solutions[ordered[-1]])
        if max_value == min_value:
            continue
        for position in range(1, len(ordered) - 1):
            previous_value = getter(solutions[ordered[position - 1]])
            next_value = getter(solutions[ordered[position + 1]])
            distances[ordered[position]] += (next_value - previous_value) / (
                max_value - min_value
            )

    selected_indexes = sorted(
        range(len(solutions)),
        key=lambda index: distances[index],
        reverse=True,
    )[:max_size]
    return [solutions[index] for index in selected_indexes]
