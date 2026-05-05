"""算法主循环入口。

当前文件包含三类可运行基线：

1. `decode-only`：不做 PSO，只生成一个动作向量并直接解码；
2. `pso`：标准 `PSO-only` 双目标基线；
3. `pso-random-operator`：在 PSO 更新后，对每个粒子随机应用一个局部搜索算子。

这样可以把整体框架分成三个清晰层次：

$$
\text{动作向量} \rightarrow \text{解码}
$$

$$
PSO \rightarrow \text{解码}
$$

$$
PSO \rightarrow \text{解码} \rightarrow \text{随机算子}
$$

后续如果接入 `D4QN`，只需要把“随机算子选择”替换成“策略网络选择算子”。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from random import Random
from typing import Any, Dict, List, Sequence, Tuple

from framework.archive.pareto_archive import ParetoArchive, dominates
from framework.core.solution import Solution
from framework.data.baseline_factory import (
    build_default_factory_config,
    build_factory_config_from_problem,
    build_tou_periods_from_problem,
    build_wafers_from_problem,
)
from framework.data.baseline_types import MachineConfig, TouPeriodConfig, Wafer
from framework.data.instance_generator import build_baseline_wafers
from framework.data.problem_data import ProblemData
from framework.decoder.decoder_adapter import decode_to_solution
from framework.encoding.pso_encoding import (
    EncodingSpec,
    clip_action_vector,
    random_action_vector,
)
from framework.operators import apply_operator, apply_source_operator, list_operator_specs


@dataclass(frozen=True)
class PsoOptions:
    """PSO 基础参数。"""

    population_size: int = 20
    generations: int = 30
    inertia_weight: float = 0.72
    cognitive_weight: float = 1.49
    social_weight: float = 1.49
    velocity_limit: float = 0.25
    archive_max_size: int | None = 100
    seed: int | None = 42


@dataclass(frozen=True)
class RandomOperatorOptions:
    """随机算子基线参数。"""

    operator_action_ids: Tuple[int, ...] = ()
    use_source_ids: bool = False
    attempts_per_particle: int = 1


@dataclass
class PsoGenerationRecord:
    """每一代的运行摘要。"""

    generation: int
    archive_size: int
    feasible_count: int
    best_makespan: float | None
    best_energy_cost: float | None


@dataclass
class PsoRunResult:
    """PSO 类运行结果。"""

    archive: ParetoArchive
    final_population: List[Solution]
    history: List[PsoGenerationRecord] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DecodeOnlyResult:
    """仅解码模式的运行结果。"""

    solution: Solution
    action_vector: List[float]
    metadata: Dict[str, Any] = field(default_factory=dict)


def run_pso_only(
    wafers: List[Wafer],
    config: List[MachineConfig],
    options: PsoOptions | None = None,
    compatibility_matrix: Dict[Tuple[str, str], bool] | None = None,
    tou_periods: List[TouPeriodConfig] | None = None,
) -> PsoRunResult:
    """运行不含局部搜索和 `D4QN` 的 PSO 基线。"""

    return _run_pso_core(
        wafers=wafers,
        config=config,
        problem_data=None,
        options=options,
        compatibility_matrix=compatibility_matrix,
        tou_periods=tou_periods,
        random_operator_options=None,
    )


def run_pso_with_random_operator(
    wafers: List[Wafer],
    config: List[MachineConfig],
    problem_data: ProblemData,
    options: PsoOptions | None = None,
    compatibility_matrix: Dict[Tuple[str, str], bool] | None = None,
    tou_periods: List[TouPeriodConfig] | None = None,
    random_operator_options: RandomOperatorOptions | None = None,
) -> PsoRunResult:
    """运行 `PSO + 随机算子` 基线。"""

    return _run_pso_core(
        wafers=wafers,
        config=config,
        problem_data=problem_data,
        options=options,
        compatibility_matrix=compatibility_matrix,
        tou_periods=tou_periods,
        random_operator_options=random_operator_options or RandomOperatorOptions(),
    )


def run_demo_pso_only(
    num_wafers: int = 8,
    batch_capacity: int = 4,
    options: PsoOptions | None = None,
) -> PsoRunResult:
    """使用内置小规模演示实例运行 `PSO-only`。"""

    wafers = build_baseline_wafers(num_wafers)
    config = build_default_factory_config(batch_capacity=batch_capacity)
    return run_pso_only(wafers=wafers, config=config, options=options)


def run_pso_only_from_problem(
    problem_data: ProblemData,
    options: PsoOptions | None = None,
) -> PsoRunResult:
    """从结构化实例运行 `PSO-only`。"""

    wafers = build_wafers_from_problem(problem_data)
    config = build_factory_config_from_problem(problem_data)
    tou_periods = build_tou_periods_from_problem(problem_data)
    return run_pso_only(
        wafers=wafers,
        config=config,
        options=options,
        compatibility_matrix=problem_data.compatibility_matrix,
        tou_periods=tou_periods,
    )


def run_pso_with_random_operator_from_problem(
    problem_data: ProblemData,
    options: PsoOptions | None = None,
    random_operator_options: RandomOperatorOptions | None = None,
) -> PsoRunResult:
    """从结构化实例运行 `PSO + 随机算子` 基线。"""

    wafers = build_wafers_from_problem(problem_data)
    config = build_factory_config_from_problem(problem_data)
    tou_periods = build_tou_periods_from_problem(problem_data)
    return run_pso_with_random_operator(
        wafers=wafers,
        config=config,
        problem_data=problem_data,
        options=options,
        compatibility_matrix=problem_data.compatibility_matrix,
        tou_periods=tou_periods,
        random_operator_options=random_operator_options,
    )


def run_decode_only_from_problem(
    problem_data: ProblemData,
    seed: int | None = None,
    action_vector: Sequence[float] | None = None,
) -> DecodeOnlyResult:
    """不做 PSO，只生成一个动作向量并直接解码。

    这对应“没有 PSO，直接编码解码计算”的模式。
    如果未提供动作向量，则按随机种子生成一个 $2N$ 连续优先级向量。
    """

    wafers = build_wafers_from_problem(problem_data)
    config = build_factory_config_from_problem(problem_data)
    tou_periods = build_tou_periods_from_problem(problem_data)
    spec = EncodingSpec(num_wafers=len(wafers))
    rng = Random(seed)
    runtime_action_vector = (
        list(action_vector)
        if action_vector is not None
        else random_action_vector(spec, rng)
    )
    runtime_action_vector = clip_action_vector(runtime_action_vector, spec)
    solution = decode_to_solution(
        action_vector=runtime_action_vector,
        wafers=wafers,
        config=config,
        compatibility_matrix=problem_data.compatibility_matrix,
        tou_periods=tou_periods,
    )
    return DecodeOnlyResult(
        solution=solution,
        action_vector=runtime_action_vector,
        metadata={
            "mode": "decode-only",
            "seed": seed,
        },
    )


def _run_pso_core(
    wafers: List[Wafer],
    config: List[MachineConfig],
    problem_data: ProblemData | None,
    options: PsoOptions | None,
    compatibility_matrix: Dict[Tuple[str, str], bool] | None,
    tou_periods: List[TouPeriodConfig] | None,
    random_operator_options: RandomOperatorOptions | None,
) -> PsoRunResult:
    """统一的 PSO 主循环核心实现。"""

    if not wafers:
        raise ValueError("晶圆列表不能为空。")

    run_options = options or PsoOptions()
    rng = Random(run_options.seed)
    spec = EncodingSpec(num_wafers=len(wafers))
    archive = ParetoArchive(max_size=run_options.archive_max_size)

    positions = [
        random_action_vector(spec, rng)
        for _ in range(run_options.population_size)
    ]
    velocities = [
        _random_velocity(spec.dimension, run_options.velocity_limit, rng)
        for _ in range(run_options.population_size)
    ]
    population = [
        _decode(position, wafers, config, compatibility_matrix, tou_periods)
        for position in positions
    ]
    archive.extend(population)

    personal_best_positions = [list(position) for position in positions]
    personal_best_solutions = list(population)
    history = [_build_generation_record(0, population, archive)]
    operator_usage: Dict[int, int] = {}

    for generation in range(1, run_options.generations + 1):
        for index in range(run_options.population_size):
            leader_position = _select_leader_position(
                archive,
                personal_best_positions,
                rng,
            )
            velocities[index] = _update_velocity(
                position=positions[index],
                velocity=velocities[index],
                personal_best=personal_best_positions[index],
                leader=leader_position,
                options=run_options,
                rng=rng,
            )
            positions[index] = clip_action_vector(
                [
                    value + velocity
                    for value, velocity in zip(positions[index], velocities[index])
                ],
                spec,
            )
            current_solution = _decode(
                positions[index],
                wafers,
                config,
                compatibility_matrix,
                tou_periods,
            )
            archive.add(current_solution)

            if random_operator_options is not None:
                current_solution = _apply_random_operators(
                    solution=current_solution,
                    problem_data=problem_data,
                    options=random_operator_options,
                    rng=rng,
                    operator_usage=operator_usage,
                )
                positions[index] = list(current_solution.action_vector)
                archive.add(current_solution)

            population[index] = current_solution

            if _should_update_personal_best(
                current_solution,
                personal_best_solutions[index],
                rng,
            ):
                personal_best_solutions[index] = current_solution
                personal_best_positions[index] = list(positions[index])

        history.append(_build_generation_record(generation, population, archive))

    metadata = {
        "mode": "pso-random-operator" if random_operator_options is not None else "pso",
        "operator_usage": operator_usage,
        "population_size": run_options.population_size,
        "generations": run_options.generations,
        "seed": run_options.seed,
    }
    return PsoRunResult(
        archive=archive,
        final_population=population,
        history=history,
        metadata=metadata,
    )


def _apply_random_operators(
    solution: Solution,
    problem_data: ProblemData | None,
    options: RandomOperatorOptions,
    rng: Random,
    operator_usage: Dict[int, int],
) -> Solution:
    """对当前粒子随机应用若干次算子。"""

    if problem_data is None:
        return solution

    action_ids = (
        list(options.operator_action_ids)
        if options.operator_action_ids
        else [spec.action_id for spec in list_operator_specs()]
    )
    current_solution = solution
    for _ in range(max(1, options.attempts_per_particle)):
        chosen_action_id = rng.choice(action_ids)
        if options.use_source_ids:
            operator_result = apply_source_operator(
                current_solution,
                chosen_action_id,
                problem_data,
            )
            operator_usage[operator_result.source_operator_id] = (
                operator_usage.get(operator_result.source_operator_id, 0) + 1
            )
        else:
            operator_result = apply_operator(
                current_solution,
                chosen_action_id,
                problem_data,
            )
            operator_usage[operator_result.action_id] = (
                operator_usage.get(operator_result.action_id, 0) + 1
            )
        if operator_result.success:
            current_solution = operator_result.solution
    return current_solution


def _decode(
    action_vector: List[float],
    wafers: List[Wafer],
    config: List[MachineConfig],
    compatibility_matrix: Dict[Tuple[str, str], bool] | None,
    tou_periods: List[TouPeriodConfig] | None = None,
) -> Solution:
    """克隆晶圆并调用正式解码器。"""

    runtime_wafers = [_clone_wafer(wafer) for wafer in wafers]
    return decode_to_solution(
        action_vector=list(action_vector),
        wafers=runtime_wafers,
        config=config,
        compatibility_matrix=compatibility_matrix,
        tou_periods=tou_periods,
    )


def _clone_wafer(wafer: Wafer) -> Wafer:
    """复制一个干净的运行期晶圆对象。"""

    return Wafer(
        wafer_id=wafer.wafer_id,
        release_time=wafer.release_time,
        family=wafer.family,
        due_date=wafer.due_date,
        processing_times=dict(wafer.processing_times),
        queue_time_limits=dict(wafer.queue_time_limits),
    )


def _random_velocity(dimension: int, velocity_limit: float, rng: Random) -> List[float]:
    """生成初始粒子速度。"""

    return [
        rng.uniform(-velocity_limit, velocity_limit)
        for _ in range(dimension)
    ]


def _select_leader_position(
    archive: ParetoArchive,
    personal_best_positions: List[List[float]],
    rng: Random,
) -> List[float]:
    """从档案中随机选择社会学习引导者。"""

    if len(archive) > 0:
        return list(rng.choice(archive.solutions).action_vector)
    return list(rng.choice(personal_best_positions))


def _update_velocity(
    position: List[float],
    velocity: List[float],
    personal_best: List[float],
    leader: List[float],
    options: PsoOptions,
    rng: Random,
) -> List[float]:
    """按标准 PSO 公式更新速度。"""

    updated_velocity = []
    for current, current_velocity, pbest, guide in zip(
        position,
        velocity,
        personal_best,
        leader,
    ):
        cognitive = options.cognitive_weight * rng.random() * (pbest - current)
        social = options.social_weight * rng.random() * (guide - current)
        next_velocity = options.inertia_weight * current_velocity + cognitive + social
        next_velocity = max(
            -options.velocity_limit,
            min(options.velocity_limit, next_velocity),
        )
        updated_velocity.append(next_velocity)
    return updated_velocity


def _should_update_personal_best(
    candidate: Solution,
    current_best: Solution,
    rng: Random,
) -> bool:
    """判断是否更新粒子的个人最优。"""

    if dominates(candidate, current_best):
        return True
    if dominates(current_best, candidate):
        return False
    return rng.random() < 0.5


def _build_generation_record(
    generation: int,
    population: List[Solution],
    archive: ParetoArchive,
) -> PsoGenerationRecord:
    """生成每一代的摘要记录。"""

    feasible_count = sum(1 for solution in population if solution.feasible)
    return PsoGenerationRecord(
        generation=generation,
        archive_size=len(archive),
        feasible_count=feasible_count,
        best_makespan=archive.best_makespan(),
        best_energy_cost=archive.best_energy_cost(),
    )
