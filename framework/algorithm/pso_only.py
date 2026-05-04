"""PSO-only 双目标基线主循环。"""

from __future__ import annotations

from dataclasses import dataclass, field
from random import Random
from typing import Dict, List, Tuple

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


@dataclass(frozen=True)
class PsoOptions:
    """PSO-only 基线算法参数。"""

    population_size: int = 20
    generations: int = 30
    inertia_weight: float = 0.72
    cognitive_weight: float = 1.49
    social_weight: float = 1.49
    velocity_limit: float = 0.25
    archive_max_size: int | None = 100
    seed: int | None = 42


@dataclass
class PsoGenerationRecord:
    """每一代的基础运行记录。"""

    generation: int
    archive_size: int
    feasible_count: int
    best_makespan: float | None
    best_energy_cost: float | None


@dataclass
class PsoRunResult:
    """PSO-only 运行结果。"""

    archive: ParetoArchive
    final_population: List[Solution]
    history: List[PsoGenerationRecord] = field(default_factory=list)


def run_pso_only(
    wafers: List[Wafer],
    config: List[MachineConfig],
    options: PsoOptions | None = None,
    compatibility_matrix: Dict[Tuple[str, str], bool] | None = None,
    tou_periods: List[TouPeriodConfig] | None = None,
) -> PsoRunResult:
    """运行不含局部搜索和 D4QN 的基础多目标 PSO。

    这是当前能完整跑通的主算法入口：初始化粒子，调用解码器生成
    `Solution`，用 Pareto 档案保存非支配解，并记录每代最优 $C_{max}$ 和
    $TEC$。后续接入局部搜索和 D4QN 时，会在这个循环后半段扩展。
    """

    if not wafers:
        raise ValueError("晶圆列表不能为空。")

    run_options = options or PsoOptions()
    rng = Random(run_options.seed)
    spec = EncodingSpec(num_wafers=len(wafers))
    archive = ParetoArchive(max_size=run_options.archive_max_size)

    # 初始化粒子位置和速度，位置就是当前项目的 $2N$ 连续优先级编码。
    positions = [
        random_action_vector(spec, rng)
        for _ in range(run_options.population_size)
    ]
    velocities = [
        _random_velocity(spec.dimension, run_options.velocity_limit, rng)
        for _ in range(run_options.population_size)
    ]
    # 初始种群先全部解码一次，形成可评价的调度解。
    population = [
        _decode(position, wafers, config, compatibility_matrix, tou_periods)
        for position in positions
    ]
    archive.extend(population)

    personal_best_positions = [list(position) for position in positions]
    personal_best_solutions = list(population)
    history = [_build_generation_record(0, population, archive)]

    for generation in range(1, run_options.generations + 1):
        for index in range(run_options.population_size):
            # 当前采用档案中的非支配解作为社会学习引导者。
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
            candidate = _decode(
                positions[index],
                wafers,
                config,
                compatibility_matrix,
                tou_periods,
            )
            population[index] = candidate
            archive.add(candidate)

            if _should_update_personal_best(
                candidate,
                personal_best_solutions[index],
                rng,
            ):
                personal_best_solutions[index] = candidate
                personal_best_positions[index] = list(positions[index])

        history.append(_build_generation_record(generation, population, archive))

    return PsoRunResult(
        archive=archive,
        final_population=population,
        history=history,
    )


def run_demo_pso_only(
    num_wafers: int = 8,
    batch_capacity: int = 4,
    options: PsoOptions | None = None,
) -> PsoRunResult:
    """使用框架内置小规模实例运行 PSO-only。

    该函数用于快速验证代码链路是否能跑通，不用于代表论文正式算例。
    """

    wafers = build_baseline_wafers(num_wafers)
    config = build_default_factory_config(batch_capacity=batch_capacity)
    return run_pso_only(wafers=wafers, config=config, options=options)


def run_pso_only_from_problem(
    problem_data: ProblemData,
    options: PsoOptions | None = None,
) -> PsoRunResult:
    """使用结构化论文模型数据运行 PSO-only。

    该函数把 `ProblemData` 转成运行期晶圆、机器和 ToU 电价区间，是后续
    从论文实例或 JSON 文件运行完整模型的推荐入口。
    """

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


def _decode(
    action_vector: List[float],
    wafers: List[Wafer],
    config: List[MachineConfig],
    compatibility_matrix: Dict[Tuple[str, str], bool] | None,
    tou_periods: List[TouPeriodConfig] | None = None,
) -> Solution:
    """克隆晶圆并调用解码适配器。

    每个粒子解码前都必须克隆晶圆对象，因为解码过程会修改晶圆的阶段、
    ready time 和加工历史；直接复用对象会污染其他粒子的结果。
    """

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
    """选择 PSO 社会学习项使用的引导位置。

    若 Pareto 档案非空，则从非支配解中随机选一个；否则从个人最优中随机选。
    """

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
    """按标准 PSO 公式更新速度并限制速度范围。"""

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
    """判断是否更新粒子的个人最优。

    若候选解支配当前个人最优，则更新；若被当前个人最优支配，则不更新；
    若互不支配，则随机保留一个，维持多目标搜索多样性。
    """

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
