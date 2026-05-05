r"""D4QN 局部搜索算子的统一注册表与执行入口。

当前正式工程仍使用 $2N$ 连续优先级编码：

$$
X=(x_1,\ldots,x_N,\ x_{N+1},\ldots,x_{2N})
$$

其中前 $N$ 维对应批处理优先级，后 $N$ 维对应单件处理优先级。

因此本模块中的局部搜索算子并不是直接改写完整调度表，而是：

$$
Sol \rightarrow \text{修改动作向量 } X \rightarrow \text{重新解码} \rightarrow Sol'
$$

这样可以保证算子与当前正式编码、解码器和约束检查保持一致，便于后续接入
`PSO + 算子` 与 `PSO + D4QN` 主循环。
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from framework.archive.pareto_archive import dominates
from framework.core.solution import Solution
from framework.data.baseline_factory import (
    build_factory_config_from_problem,
    build_tou_periods_from_problem,
    build_wafers_from_problem,
)
from framework.data.problem_data import ProblemData
from framework.decoder.decoder_adapter import decode_to_solution
from framework.encoding.pso_encoding import EncodingSpec, clip_action_vector
from framework.evaluation.evaluator import get_tou_price


SOURCE_OPERATOR_IDS: Tuple[int, ...] = (1, 3, 5, 7, 8, 9, 10, 11, 12, 13)
COMPACT_TO_SOURCE: Dict[int, int] = {
    1: 1,
    2: 3,
    3: 5,
    4: 7,
    5: 8,
    6: 9,
    7: 10,
    8: 11,
    9: 12,
    10: 13,
}
SOURCE_TO_COMPACT: Dict[int, int] = {
    source_id: compact_id for compact_id, source_id in COMPACT_TO_SOURCE.items()
}
_EPSILON = 1e-9


@dataclass(frozen=True)
class OperatorSpec:
    """局部搜索算子的静态定义。"""

    action_id: int
    source_operator_id: int
    name: str
    focus: str


@dataclass(frozen=True)
class OperatorContext:
    """执行算子时所需的静态问题上下文。

    这里缓存了 `ProblemData`、运行期机器配置、ToU 电价区间和晶圆索引映射，
    便于一个算子在一次执行中多次重解码候选动作向量。
    """

    problem_data: ProblemData
    config: List[Any]
    tou_periods: List[Any]
    wafer_index: Dict[str, int]


@dataclass
class OperatorResult:
    """一次算子执行的结构化返回结果。"""

    solution: Solution
    success: bool
    action_id: int
    source_operator_id: int
    operator_name: str
    target_object: Dict[str, Any]
    delta_makespan: float
    delta_energy_cost: float
    feasible_before: bool
    feasible_after: bool
    info: Dict[str, Any]


def list_operator_specs() -> List[OperatorSpec]:
    """返回当前动作池中的 10 个正式算子定义。"""

    return [
        OperatorSpec(1, 1, "关键工序前插一格", "Cmax"),
        OperatorSpec(2, 3, "邻域相邻交换", "局部扰动"),
        OperatorSpec(3, 5, "瓶颈机器工序迁移", "负载均衡"),
        OperatorSpec(4, 7, "高能耗对象右移", "TEC"),
        OperatorSpec(5, 8, "低价窗口优先填充", "TEC"),
        OperatorSpec(6, 9, "高价暴露最小化", "TEC"),
        OperatorSpec(7, 10, "最晚释放工件优先推进", "Cmax"),
        OperatorSpec(8, 11, "最少批次数保持", "批处理结构"),
        OperatorSpec(9, 12, "前序完工时间接近工件聚拢", "组批质量"),
        OperatorSpec(10, 13, "批内最长工件拖累削减", "批内结构"),
    ]


def get_operator_spec(action_id: int) -> OperatorSpec:
    r"""根据紧凑动作编号 $1\sim 10$ 返回算子定义。"""

    normalized_id = _normalize_compact_action_id(action_id)
    for spec in list_operator_specs():
        if spec.action_id == normalized_id:
            return spec
    raise KeyError(f"未知算子编号: {action_id}")


def get_operator_spec_by_source_id(source_operator_id: int) -> OperatorSpec:
    r"""根据原始文档编号 $\{1,3,5,7,8,9,10,11,12,13\}$ 返回算子定义。"""

    normalized_id = _normalize_source_action_id(source_operator_id)
    for spec in list_operator_specs():
        if spec.action_id == normalized_id:
            return spec
    raise KeyError(f"未知原始算子编号: {source_operator_id}")


def build_operator_context(problem_data: ProblemData) -> OperatorContext:
    """从结构化实例构造算子执行上下文。"""

    return OperatorContext(
        problem_data=problem_data,
        config=build_factory_config_from_problem(problem_data),
        tou_periods=build_tou_periods_from_problem(problem_data),
        wafer_index={
            wafer.wafer_id: index for index, wafer in enumerate(problem_data.wafers)
        },
    )


def apply_operator(
    solution: Solution,
    action_id: int,
    problem_data: ProblemData,
) -> OperatorResult:
    """按紧凑动作编号执行一个局部搜索算子并返回新解与执行信息。

    当前所有算子都遵循统一流程：

    1. 基于当前 `Solution` 识别调整对象；
    2. 在当前动作向量上做小幅优先级修改；
    3. 重新调用正式解码器；
    4. 返回新 `Solution` 与结构化信息。
    """

    context = build_operator_context(problem_data)
    spec = get_operator_spec(action_id)
    handler = _HANDLERS[spec.action_id]
    return handler(solution, spec, context)


def apply_source_operator(
    solution: Solution,
    source_operator_id: int,
    problem_data: ProblemData,
) -> OperatorResult:
    """按原始文档编号执行一个局部搜索算子。"""

    context = build_operator_context(problem_data)
    spec = get_operator_spec_by_source_id(source_operator_id)
    handler = _HANDLERS[spec.action_id]
    return handler(solution, spec, context)


def _normalize_compact_action_id(action_id: int) -> int:
    """检查并规范化紧凑动作编号。"""

    if action_id in COMPACT_TO_SOURCE:
        return action_id
    raise KeyError(f"未知算子编号: {action_id}")


def _normalize_source_action_id(source_operator_id: int) -> int:
    """把原始文档编号映射为内部紧凑编号。"""

    if source_operator_id in SOURCE_TO_COMPACT:
        return SOURCE_TO_COMPACT[source_operator_id]
    raise KeyError(f"未知原始算子编号: {source_operator_id}")


def _build_result(
    base_solution: Solution,
    new_solution: Solution,
    spec: OperatorSpec,
    success: bool,
    target_object: Optional[Dict[str, Any]] = None,
    **extra_info: Any,
) -> OperatorResult:
    """把算子执行结果整理成统一结构。"""

    return OperatorResult(
        solution=new_solution,
        success=success,
        action_id=spec.action_id,
        source_operator_id=spec.source_operator_id,
        operator_name=spec.name,
        target_object=target_object or {},
        delta_makespan=new_solution.makespan - base_solution.makespan,
        delta_energy_cost=new_solution.total_energy_cost - base_solution.total_energy_cost,
        feasible_before=base_solution.feasible,
        feasible_after=new_solution.feasible,
        info=extra_info,
    )


def _total_violations(solution: Solution) -> int:
    """返回当前解的总硬约束违反数。"""

    return (
        solution.processing_violations
        + solution.queue_time_violations
        + solution.compatibility_violations
    )


def _decode_action_vector(
    action_vector: Sequence[float],
    context: OperatorContext,
) -> Solution:
    """使用正式解码器把动作向量重新解码为 `Solution`。"""

    runtime_wafers = build_wafers_from_problem(context.problem_data)
    spec = EncodingSpec(num_wafers=len(runtime_wafers))
    clipped_vector = clip_action_vector(list(action_vector), spec)
    return decode_to_solution(
        action_vector=clipped_vector,
        wafers=runtime_wafers,
        config=context.config,
        compatibility_matrix=context.problem_data.compatibility_matrix,
        tou_periods=context.tou_periods,
    )


def _candidate_better(
    left: Solution,
    right: Optional[Solution],
    tie_key: Callable[[Solution], Tuple[Any, ...]],
) -> bool:
    """判断左侧候选解是否优于右侧候选解。"""

    if right is None:
        return True
    if dominates(left, right):
        return True
    if dominates(right, left):
        return False
    return tie_key(left) < tie_key(right)


def _best_candidate(
    base_solution: Solution,
    context: OperatorContext,
    candidates: Iterable[Sequence[float]],
    tie_key: Callable[[Solution], Tuple[Any, ...]],
) -> Optional[Solution]:
    """对候选动作向量逐一重解码，返回最优候选解。"""

    seen: set[Tuple[float, ...]] = set()
    best_solution: Optional[Solution] = None
    for candidate_vector in candidates:
        vector_key = tuple(round(value, 10) for value in candidate_vector)
        if vector_key in seen:
            continue
        seen.add(vector_key)
        candidate_solution = _decode_action_vector(candidate_vector, context)
        if _candidate_better(candidate_solution, best_solution, tie_key):
            best_solution = candidate_solution
    if best_solution is None:
        return None
    if _candidate_better(best_solution, base_solution, tie_key):
        return best_solution
    return best_solution


def _single_offset(num_wafers: int) -> int:
    """返回单件优先级段在动作向量中的起点。"""

    return num_wafers


def _stage_type(context: OperatorContext, stage_index: int) -> str:
    """返回指定阶段的机器类型。"""

    return context.problem_data.stages[stage_index].machine_type


def _stage_machine_count(context: OperatorContext, stage_index: int) -> int:
    """返回指定阶段的并行机器数量。"""

    return context.problem_data.stages[stage_index].machine_count


def _machine_power(context: OperatorContext, stage_index: int) -> float:
    """返回指定阶段的加工功率。"""

    return context.problem_data.stages[stage_index].power_consumption


def _wafer_data(context: OperatorContext, wafer_id: str) -> Any:
    """根据晶圆编号读取结构化输入参数。"""

    return context.problem_data.wafers[context.wafer_index[wafer_id]]


def _wafer_stage_entry(
    solution: Solution,
    wafer_id: str,
    stage_index: int,
) -> Optional[Dict[str, Any]]:
    """读取某个晶圆在指定阶段的调度记录。"""

    for entry in solution.wafer_histories.get(wafer_id, []):
        if entry["operation_index"] == stage_index:
            return entry
    return None


def _stage_entries(
    solution: Solution,
    stage_index: int,
) -> List[Dict[str, Any]]:
    """返回某个阶段的全部工序记录，并按开始时间排序。"""

    entries: List[Dict[str, Any]] = []
    for history in solution.wafer_histories.values():
        for entry in history:
            if entry["operation_index"] == stage_index:
                entries.append(entry)
    return sorted(entries, key=lambda item: (item["start"], item["machine"], item["wafer_id"]))


def _ready_time(
    solution: Solution,
    context: OperatorContext,
    wafer_id: str,
    stage_index: int,
) -> float:
    """返回某个工序满足前序约束后的可开始时刻。"""

    if stage_index == 0:
        return _wafer_data(context, wafer_id).release_time
    previous_entry = _wafer_stage_entry(solution, wafer_id, stage_index - 1)
    if previous_entry is None:
        return _wafer_data(context, wafer_id).release_time
    return previous_entry["end"]


def _wait_time(
    solution: Solution,
    context: OperatorContext,
    wafer_id: str,
    stage_index: int,
) -> float:
    """返回某个工序在当前阶段的等待时间。"""

    entry = _wafer_stage_entry(solution, wafer_id, stage_index)
    if entry is None:
        return 0.0
    return max(0.0, entry["start"] - _ready_time(solution, context, wafer_id, stage_index))


def _operation_nodes(solution: Solution) -> Dict[Tuple[str, int], Dict[str, Any]]:
    """把晶圆历史整理为按 `(wafer_id, stage)` 索引的节点字典。"""

    nodes: Dict[Tuple[str, int], Dict[str, Any]] = {}
    for wafer_id, history in solution.wafer_histories.items():
        for entry in history:
            nodes[(wafer_id, entry["operation_index"])] = entry
    return nodes


def _critical_operations(solution: Solution) -> List[Tuple[str, int]]:
    """基于工件先后关系与机器先后关系识别当前零时差工序。

    该函数对应文档中的“关键路径上工序识别”。当前没有单独的关键路径缓存，
    因此这里直接根据已解码调度表重建调度 DAG，再计算零时差工序。
    """

    nodes = _operation_nodes(solution)
    successors: Dict[Tuple[str, int], set[Tuple[str, int]]] = {
        key: set() for key in nodes
    }

    for wafer_id, history in solution.wafer_histories.items():
        ordered = sorted(history, key=lambda item: item["operation_index"])
        for current, nxt in zip(ordered, ordered[1:]):
            successors[(wafer_id, current["operation_index"])].add(
                (wafer_id, nxt["operation_index"])
            )

    for machine_history in solution.machine_histories:
        for previous_batch, next_batch in zip(machine_history, machine_history[1:]):
            previous_stage = previous_batch["operation_index"]
            next_stage = next_batch["operation_index"]
            for previous_wafer in previous_batch["wafer_ids"]:
                for next_wafer in next_batch["wafer_ids"]:
                    previous_key = (previous_wafer, previous_stage)
                    next_key = (next_wafer, next_stage)
                    if previous_key in successors and next_key in nodes:
                        successors[previous_key].add(next_key)

    latest_start: Dict[Tuple[str, int], float] = {}
    ordered_nodes = sorted(
        nodes,
        key=lambda key: (nodes[key]["end"], nodes[key]["start"]),
        reverse=True,
    )
    for key in ordered_nodes:
        entry = nodes[key]
        duration = entry["end"] - entry["start"]
        if not successors[key]:
            latest_finish = solution.makespan
        else:
            latest_finish = min(latest_start[successor] for successor in successors[key])
        latest_start[key] = latest_finish - duration

    critical_nodes = [
        key
        for key, entry in nodes.items()
        if abs(latest_start[key] - entry["start"]) <= 1e-6
    ]
    critical_nodes.sort(key=lambda item: nodes[item]["start"])
    return critical_nodes


def _section_order(action_vector: Sequence[float], num_wafers: int, stage_type: str) -> List[int]:
    """返回单件段或批处理段的当前优先级排序。"""

    start = 0 if stage_type == "batch" else _single_offset(num_wafers)
    section = list(action_vector[start:start + num_wafers])
    return sorted(range(num_wafers), key=lambda index: (section[index], index))


def _rewrite_section(
    action_vector: Sequence[float],
    num_wafers: int,
    stage_type: str,
    new_order: Sequence[int],
) -> List[float]:
    """按新的排名顺序重写指定优先级段。

    这里保留原优先级数值集合，仅改变“谁排在第几名”，这样不会破坏当前动作向量
    的边界分布，也更符合“局部微调”的算子语义。
    """

    start = 0 if stage_type == "batch" else _single_offset(num_wafers)
    updated_vector = list(action_vector)
    current_values = sorted(updated_vector[start:start + num_wafers])
    for rank, wafer_index in enumerate(new_order):
        updated_vector[start + wafer_index] = current_values[rank]
    return updated_vector


def _shift_wafer_by_rank(
    action_vector: Sequence[float],
    num_wafers: int,
    wafer_index: int,
    stage_type: str,
    delta_rank: int,
) -> List[float]:
    """把某个晶圆在指定优先级段中前移或后移若干名。"""

    order = _section_order(action_vector, num_wafers, stage_type)
    current_position = order.index(wafer_index)
    new_position = max(0, min(len(order) - 1, current_position + delta_rank))
    if new_position == current_position:
        return list(action_vector)
    order.pop(current_position)
    order.insert(new_position, wafer_index)
    return _rewrite_section(action_vector, num_wafers, stage_type, order)


def _shift_wafer_block_by_rank(
    action_vector: Sequence[float],
    num_wafers: int,
    wafer_indexes: Sequence[int],
    stage_type: str,
    delta_rank: int,
) -> List[float]:
    """把一组晶圆在指定优先级段中整体前移或后移。"""

    block_set = set(wafer_indexes)
    if not block_set:
        return list(action_vector)
    order = _section_order(action_vector, num_wafers, stage_type)
    block = [index for index in order if index in block_set]
    if not block:
        return list(action_vector)
    others = [index for index in order if index not in block_set]
    start_position = min(order.index(index) for index in block)
    new_position = max(0, min(len(others), start_position + delta_rank))
    new_order = others[:new_position] + block + others[new_position:]
    return _rewrite_section(action_vector, num_wafers, stage_type, new_order)


def _swap_wafer_priority(
    action_vector: Sequence[float],
    num_wafers: int,
    left_wafer_index: int,
    right_wafer_index: int,
    stage_type: str,
) -> List[float]:
    """交换两个晶圆在指定优先级段中的优先级值。

    这里交换的是编码向量中的优先级值，而不是直接改写调度表中的阶段顺序。
    因此该函数对应的是“编码级交换”：

    - 当 `stage_type == "single"` 时，交换单件优先级段中的两个位置；
    - 当 `stage_type == "batch"` 时，交换批处理优先级段中的两个位置。

    该设计与当前正式工程的 $2N$ 连续优先级编码保持一致。
    """

    start = 0 if stage_type == "batch" else _single_offset(num_wafers)
    updated_vector = list(action_vector)
    left_position = start + left_wafer_index
    right_position = start + right_wafer_index
    updated_vector[left_position], updated_vector[right_position] = (
        updated_vector[right_position],
        updated_vector[left_position],
    )
    return updated_vector


def _move_block_next_to_block(
    action_vector: Sequence[float],
    num_wafers: int,
    moving_indexes: Sequence[int],
    anchor_indexes: Sequence[int],
    stage_type: str,
    place_before: bool,
) -> List[float]:
    """把一组晶圆整体移动到另一组晶圆附近。"""

    moving_set = set(moving_indexes)
    anchor_set = set(anchor_indexes)
    if not moving_set or not anchor_set:
        return list(action_vector)
    order = _section_order(action_vector, num_wafers, stage_type)
    moving_block = [index for index in order if index in moving_set]
    remaining = [index for index in order if index not in moving_set]
    anchor_positions = [position for position, index in enumerate(remaining) if index in anchor_set]
    if not anchor_positions:
        return list(action_vector)
    insert_position = min(anchor_positions) if place_before else max(anchor_positions) + 1
    new_order = remaining[:insert_position] + moving_block + remaining[insert_position:]
    return _rewrite_section(action_vector, num_wafers, stage_type, new_order)


def _candidate_interval_cost(
    start: float,
    end: float,
    power: float,
    tou_periods: Sequence[Any],
    price_filter: Optional[Callable[[float], bool]] = None,
) -> float:
    """计算单个加工区间在指定电价过滤条件下的电费。"""

    total_cost = 0.0
    current_time = start
    while current_time < end:
        next_hour = math.floor(current_time) + 1.0
        interval_end = min(end, next_hour)
        duration = interval_end - current_time
        price = get_tou_price(current_time, list(tou_periods))
        if price_filter is None or price_filter(price):
            total_cost += price * power * duration
        current_time = interval_end
    return total_cost


def _average_tou_price(context: OperatorContext) -> float:
    """返回当前 ToU 价格的平均值。"""

    if not context.tou_periods:
        return 0.8
    return sum(period.price for period in context.tou_periods) / len(context.tou_periods)


def _lowest_price_period(context: OperatorContext) -> Optional[Any]:
    """返回最低电价窗口。"""

    if not context.tou_periods:
        return None
    return min(context.tou_periods, key=lambda period: period.price)


def _entry_total_cost(entry: Dict[str, Any], context: OperatorContext) -> float:
    """计算某个工序或批次的总电费。"""

    return _candidate_interval_cost(
        start=entry["start"],
        end=entry["end"],
        power=_machine_power(context, entry["operation_index"]),
        tou_periods=context.tou_periods,
    )


def _entry_peak_cost(entry: Dict[str, Any], context: OperatorContext) -> float:
    """计算某个工序或批次在高电价区间内的电费。"""

    threshold = _average_tou_price(context)
    return _candidate_interval_cost(
        start=entry["start"],
        end=entry["end"],
        power=_machine_power(context, entry["operation_index"]),
        tou_periods=context.tou_periods,
        price_filter=lambda price: price > threshold,
    )


def _entry_peak_ratio(entry: Dict[str, Any], context: OperatorContext) -> float:
    """返回某个工序或批次的高价暴露比例。"""

    total_cost = _entry_total_cost(entry, context)
    if total_cost <= _EPSILON:
        return 0.0
    return _entry_peak_cost(entry, context) / total_cost


def _entry_stage_type(context: OperatorContext, entry: Dict[str, Any]) -> str:
    """读取调度记录所属阶段的机器类型。"""

    return _stage_type(context, entry["operation_index"])


def _target_indexes_from_entry(
    entry: Dict[str, Any],
    context: OperatorContext,
) -> List[int]:
    """把记录中的晶圆编号转换为编码中的索引列表。"""

    return [context.wafer_index[wafer_id] for wafer_id in entry["wafer_ids"]]


def _solution_machine_loads(
    solution: Solution,
    stage_index: int,
) -> Dict[str, float]:
    """计算某个阶段内各台机器的负载。"""

    loads: Dict[str, float] = {}
    for machine_history in solution.machine_histories:
        for entry in machine_history:
            if entry["operation_index"] != stage_index:
                continue
            machine_id = entry["machine"]
            loads[machine_id] = loads.get(machine_id, 0.0) + (entry["end"] - entry["start"])
    return loads


def _stage_machine_entries(
    solution: Solution,
    stage_index: int,
) -> Dict[str, List[Dict[str, Any]]]:
    """按机器返回某阶段的加工记录。"""

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for machine_history in solution.machine_histories:
        for entry in machine_history:
            if entry["operation_index"] != stage_index:
                continue
            grouped.setdefault(entry["machine"], []).append(entry)
    for entries in grouped.values():
        entries.sort(key=lambda item: (item["start"], item["end"]))
    return grouped


def _batch_spread_score(
    solution: Solution,
    context: OperatorContext,
    stage_index: int,
) -> float:
    """返回某个批处理阶段内批次到达时间离散程度。"""

    spread = 0.0
    for batch in solution.batches_by_stage.get(stage_index, []):
        ready_times = [
            _ready_time(solution, context, wafer_id, stage_index)
            for wafer_id in batch["wafer_ids"]
        ]
        if ready_times:
            spread += max(ready_times) - min(ready_times)
    return spread


def _batch_drag_score(
    solution: Solution,
    context: OperatorContext,
    stage_index: int,
) -> float:
    """返回某个批处理阶段内全部批次的总拖累程度。"""

    total_drag = 0.0
    for batch in solution.batches_by_stage.get(stage_index, []):
        durations = [
            _wafer_data(context, wafer_id).processing_times.get(
                stage_index,
                context.problem_data.stages[stage_index].processing_time,
            )
            for wafer_id in batch["wafer_ids"]
        ]
        if len(durations) <= 1:
            continue
        longest = max(durations)
        average_of_others = (sum(durations) - longest) / (len(durations) - 1)
        total_drag += longest - average_of_others
    return total_drag


def _operator1_critical_forward(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 1：关键工序前插一格。"""

    critical_nodes = _critical_operations(solution)
    if not critical_nodes:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="未识别到关键工序",
        )

    target_node = max(
        critical_nodes,
        key=lambda node: _wait_time(solution, context, node[0], node[1]),
    )
    wafer_id, stage_index = target_node
    wait_score = _wait_time(solution, context, wafer_id, stage_index)
    stage_type = "batch" if _stage_type(context, stage_index) == "batch" else "single"
    target_index = context.wafer_index[wafer_id]
    num_wafers = len(context.problem_data.wafers)
    candidate_vector = _shift_wafer_by_rank(
        action_vector=solution.action_vector,
        num_wafers=num_wafers,
        wafer_index=target_index,
        stage_type=stage_type,
        delta_rank=-1,
    )
    candidate_solution = _decode_action_vector(candidate_vector, context)
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={
            "wafer_id": wafer_id,
            "stage_index": stage_index,
            "stage_type": stage_type,
        },
        score=wait_score,
    )


def _operator2_adjacent_swap(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 3：相邻对象编码优先级交换。

    当前正式编码不是显式阶段序列编码，因此这里不直接交换调度表中的局部顺序，
    而是采用两步式动作：

    1. 先在当前已解码的阶段序列中识别一对相邻对象；
    2. 再交换这两个对象在对应编码段中的优先级值，并重新解码。

    这样既保留了“相邻扰动”的动作语义，又能保证动作结果可直接回写到当前编码。
    """

    best_pair: Optional[Tuple[str, str, int, str]] = None
    best_score = -1.0
    for stage in context.problem_data.stages:
        stage_entries = _stage_entries(solution, stage.stage_id)
        if len(stage_entries) < 2:
            continue
        for left, right in zip(stage_entries, stage_entries[1:]):
            if stage.machine_type == "batch" and left["machine"] == right["machine"]:
                if abs(left["start"] - right["start"]) <= _EPSILON:
                    continue
            wait_score = (
                _wait_time(solution, context, left["wafer_id"], stage.stage_id)
                + _wait_time(solution, context, right["wafer_id"], stage.stage_id)
            )
            if wait_score > best_score:
                best_score = wait_score
                best_pair = (
                    left["wafer_id"],
                    right["wafer_id"],
                    stage.stage_id,
                    "batch" if stage.machine_type == "batch" else "single",
                )

    if best_pair is None:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="没有可交换的相邻对象",
        )

    left_wafer, right_wafer, stage_index, stage_type = best_pair
    num_wafers = len(context.problem_data.wafers)
    candidate_vector = _swap_wafer_priority(
        action_vector=solution.action_vector,
        num_wafers=num_wafers,
        left_wafer_index=context.wafer_index[left_wafer],
        right_wafer_index=context.wafer_index[right_wafer],
        stage_type=stage_type,
    )
    candidate_solution = _decode_action_vector(candidate_vector, context)
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={
            "left_wafer": left_wafer,
            "right_wafer": right_wafer,
            "stage_index": stage_index,
            "stage_type": stage_type,
            "swap_mode": "adjacent_priority_swap",
        },
        score=best_score,
    )


def _operator3_bottleneck_machine_migration(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 5：瓶颈机器工序迁移。"""

    candidate_stage: Optional[int] = None
    max_gap = -1.0
    source_machine = ""
    target_machine = ""
    for stage in context.problem_data.stages:
        if stage.machine_count <= 1:
            continue
        loads = _solution_machine_loads(solution, stage.stage_id)
        if len(loads) <= 1:
            continue
        max_load_machine = max(loads, key=loads.get)
        min_load_machine = min(loads, key=loads.get)
        gap = loads[max_load_machine] - loads[min_load_machine]
        if gap > max_gap:
            max_gap = gap
            candidate_stage = stage.stage_id
            source_machine = max_load_machine
            target_machine = min_load_machine

    if candidate_stage is None:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="没有可迁移的并行机阶段",
        )

    stage_histories = _stage_machine_entries(solution, candidate_stage)
    source_entries = stage_histories.get(source_machine, [])
    if not source_entries:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="瓶颈机器上没有可迁移对象",
        )

    target_entry = source_entries[-1]
    stage_type = "batch" if _stage_type(context, candidate_stage) == "batch" else "single"
    wafer_indexes = _target_indexes_from_entry(target_entry, context)
    num_wafers = len(context.problem_data.wafers)

    candidate_vectors = [
        _shift_wafer_block_by_rank(solution.action_vector, num_wafers, wafer_indexes, stage_type, delta)
        for delta in (-2, -1, 1, 2, 3)
    ]
    candidate_solution = _best_candidate(
        solution,
        context,
        candidate_vectors,
        tie_key=lambda item: (
            item.makespan,
            item.features.get("machine_load_gap", 0.0),
            item.total_energy_cost,
            _total_violations(item),
        ),
    )
    if candidate_solution is None:
        candidate_solution = solution
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={
            "stage_index": candidate_stage,
            "source_machine": source_machine,
            "target_machine": target_machine,
            "wafer_ids": target_entry["wafer_ids"],
        },
        load_gap=max_gap,
    )


def _energy_candidate_entries(solution: Solution) -> List[Dict[str, Any]]:
    """返回全部单件工序和批次记录，供电价类算子筛选。"""

    entries: List[Dict[str, Any]] = []
    for machine_history in solution.machine_histories:
        for entry in machine_history:
            entries.append(entry)
    return entries


def _operator4_high_energy_right_shift(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 7：高能耗对象右移。"""

    entries = [entry for entry in _energy_candidate_entries(solution) if _entry_peak_cost(entry, context) > _EPSILON]
    if not entries:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="不存在高价暴露对象",
        )
    target_entry = max(entries, key=lambda entry: _entry_peak_ratio(entry, context))
    stage_type = "batch" if _entry_stage_type(context, target_entry) == "batch" else "single"
    wafer_indexes = _target_indexes_from_entry(target_entry, context)
    num_wafers = len(context.problem_data.wafers)
    candidate_vectors = [
        _shift_wafer_block_by_rank(solution.action_vector, num_wafers, wafer_indexes, stage_type, delta)
        for delta in (1, 2, 3)
    ]
    candidate_solution = _best_candidate(
        solution,
        context,
        candidate_vectors,
        tie_key=lambda item: (
            item.total_energy_cost,
            item.makespan,
            _total_violations(item),
        ),
    )
    if candidate_solution is None:
        candidate_solution = solution
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={
            "stage_index": target_entry["operation_index"],
            "wafer_ids": target_entry["wafer_ids"],
            "machine": target_entry["machine"],
        },
        peak_ratio=_entry_peak_ratio(target_entry, context),
    )


def _operator5_low_price_fill(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 8：低价窗口优先填充。"""

    low_period = _lowest_price_period(context)
    if low_period is None:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="没有可用的 ToU 电价窗口",
        )

    def occupancy_gain(entry: Dict[str, Any]) -> float:
        current_cost = _entry_total_cost(entry, context)
        duration = entry["end"] - entry["start"]
        return current_cost - low_period.price * _machine_power(context, entry["operation_index"]) * duration

    candidates = []
    for entry in _energy_candidate_entries(solution):
        duration = entry["end"] - entry["start"]
        if duration > (low_period.end - low_period.start) + _EPSILON:
            continue
        if low_period.start <= entry["start"] and entry["end"] <= low_period.end:
            continue
        candidates.append(entry)

    if not candidates:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="没有可完整移入低价窗口的对象",
        )

    target_entry = max(candidates, key=occupancy_gain)
    stage_type = "batch" if _entry_stage_type(context, target_entry) == "batch" else "single"
    wafer_indexes = _target_indexes_from_entry(target_entry, context)
    num_wafers = len(context.problem_data.wafers)
    center = 0.5 * (low_period.start + low_period.end)
    direction_set = (1, 2, 3) if target_entry["start"] < center else (-3, -2, -1)
    candidate_vectors = [
        _shift_wafer_block_by_rank(solution.action_vector, num_wafers, wafer_indexes, stage_type, delta)
        for delta in direction_set
    ]
    candidate_solution = _best_candidate(
        solution,
        context,
        candidate_vectors,
        tie_key=lambda item: (
            item.total_energy_cost,
            item.makespan,
            _total_violations(item),
        ),
    )
    if candidate_solution is None:
        candidate_solution = solution
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={
            "stage_index": target_entry["operation_index"],
            "wafer_ids": target_entry["wafer_ids"],
            "target_low_period": {
                "period_id": low_period.period_id,
                "start": low_period.start,
                "end": low_period.end,
                "price": low_period.price,
            },
        },
        occupancy_gain=occupancy_gain(target_entry),
    )


def _operator6_peak_exposure_minimize(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 9：不可避免高价暴露最小化。"""

    low_period = _lowest_price_period(context)
    if low_period is None:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="没有可用的 ToU 电价窗口",
        )

    candidates = []
    for entry in _energy_candidate_entries(solution):
        if _entry_peak_cost(entry, context) <= _EPSILON:
            continue
        duration = entry["end"] - entry["start"]
        if duration <= (low_period.end - low_period.start) + _EPSILON:
            continue
        candidates.append(entry)

    if not candidates:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="没有不可避免高价暴露对象",
        )

    target_entry = max(candidates, key=lambda entry: _entry_peak_cost(entry, context))
    stage_type = "batch" if _entry_stage_type(context, target_entry) == "batch" else "single"
    wafer_indexes = _target_indexes_from_entry(target_entry, context)
    num_wafers = len(context.problem_data.wafers)
    candidate_vectors = [
        _shift_wafer_block_by_rank(solution.action_vector, num_wafers, wafer_indexes, stage_type, delta)
        for delta in (-3, -2, -1, 1, 2, 3)
    ]
    candidate_solution = _best_candidate(
        solution,
        context,
        candidate_vectors,
        tie_key=lambda item: (
            _total_peak_cost(item, context),
            item.total_energy_cost,
            item.makespan,
            _total_violations(item),
        ),
    )
    if candidate_solution is None:
        candidate_solution = solution
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={
            "stage_index": target_entry["operation_index"],
            "wafer_ids": target_entry["wafer_ids"],
        },
        peak_cost=_entry_peak_cost(target_entry, context),
    )


def _total_peak_cost(solution: Solution, context: OperatorContext) -> float:
    """计算当前解所有记录在高电价区间的总电费。"""

    return sum(_entry_peak_cost(entry, context) for entry in _energy_candidate_entries(solution))


def _release_lower_bound(context: OperatorContext, wafer_id: str) -> float:
    """返回工件的释放驱动下界。"""

    wafer = _wafer_data(context, wafer_id)
    return wafer.release_time + sum(
        wafer.processing_times.get(stage.stage_id, stage.processing_time)
        for stage in context.problem_data.stages
    )


def _normalize(values: Dict[str, float]) -> Dict[str, float]:
    """把一个数值字典归一化到 $[0,1]$。"""

    if not values:
        return {}
    minimum = min(values.values())
    maximum = max(values.values())
    if abs(maximum - minimum) <= _EPSILON:
        return {key: 0.0 for key in values}
    return {
        key: (value - minimum) / (maximum - minimum)
        for key, value in values.items()
    }


def _operator7_late_release_push(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 10：最晚释放工件优先推进。"""

    lower_bounds = {
        wafer.wafer_id: _release_lower_bound(context, wafer.wafer_id)
        for wafer in context.problem_data.wafers
    }
    completion_times = {
        wafer_id: max(entry["end"] for entry in history)
        for wafer_id, history in solution.wafer_histories.items()
        if history
    }
    normalized_lb = _normalize(lower_bounds)
    normalized_completion = _normalize(completion_times)

    def risk(wafer_id: str) -> float:
        return 0.7 * normalized_lb.get(wafer_id, 0.0) + 0.3 * normalized_completion.get(wafer_id, 0.0)

    target_wafer = max(completion_times, key=risk)
    target_index = context.wafer_index[target_wafer]
    num_wafers = len(context.problem_data.wafers)
    candidate_vectors = []
    for stage_type in ("single", "batch"):
        candidate_vectors.append(
            _shift_wafer_by_rank(solution.action_vector, num_wafers, target_index, stage_type, -1)
        )
        candidate_vectors.append(
            _shift_wafer_by_rank(solution.action_vector, num_wafers, target_index, stage_type, -2)
        )
    vector_both = _shift_wafer_by_rank(solution.action_vector, num_wafers, target_index, "single", -1)
    vector_both = _shift_wafer_by_rank(vector_both, num_wafers, target_index, "batch", -1)
    candidate_vectors.append(vector_both)
    candidate_solution = _best_candidate(
        solution,
        context,
        candidate_vectors,
        tie_key=lambda item: (
            item.makespan,
            item.total_energy_cost,
            _total_violations(item),
        ),
    )
    if candidate_solution is None:
        candidate_solution = solution
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={"wafer_id": target_wafer},
        risk=risk(target_wafer),
    )


def _operator8_min_batch_count_hold(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 11：最少批次数保持。"""

    best_stage = None
    best_excess = 0.0
    for stage in context.problem_data.stages:
        if stage.machine_type != "batch":
            continue
        actual_batches = len(solution.batches_by_stage.get(stage.stage_id, []))
        theoretical_batches = math.ceil(len(context.problem_data.wafers) / stage.batch_capacity)
        excess = actual_batches - theoretical_batches
        if excess > best_excess:
            best_excess = excess
            best_stage = stage.stage_id

    if best_stage is None:
        batch_stages = [stage.stage_id for stage in context.problem_data.stages if stage.machine_type == "batch"]
        if not batch_stages:
            return _build_result(
                solution,
                solution,
                spec,
                False,
                reason="不存在批处理阶段",
            )
        best_stage = batch_stages[0]

    batches = list(solution.batches_by_stage.get(best_stage, []))
    if len(batches) < 2:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="目标阶段批次数不足，无法压缩",
        )

    batches.sort(key=lambda batch: (len(batch["wafer_ids"]), batch["start"]))
    small_batch = batches[0]
    anchor_batch = min(
        (batch for batch in batches if batch is not small_batch),
        key=lambda batch: abs(batch["start"] - small_batch["start"]),
    )
    num_wafers = len(context.problem_data.wafers)
    moving_indexes = _target_indexes_from_entry(small_batch, context)
    anchor_indexes = _target_indexes_from_entry(anchor_batch, context)
    candidate_vectors = [
        _move_block_next_to_block(solution.action_vector, num_wafers, moving_indexes, anchor_indexes, "batch", True),
        _move_block_next_to_block(solution.action_vector, num_wafers, moving_indexes, anchor_indexes, "batch", False),
    ]
    candidate_solution = _best_candidate(
        solution,
        context,
        candidate_vectors,
        tie_key=lambda item: (
            len(item.batches_by_stage.get(best_stage, [])),
            item.makespan,
            item.total_energy_cost,
            _total_violations(item),
        ),
    )
    if candidate_solution is None:
        candidate_solution = solution
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={
            "stage_index": best_stage,
            "small_batch": small_batch["wafer_ids"],
            "anchor_batch": anchor_batch["wafer_ids"],
        },
        excess_batches=best_excess,
    )


def _operator9_predecessor_close_cluster(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 12：前序完工时间接近工件聚拢。"""

    best_pair: Optional[Tuple[str, str, int, float]] = None
    best_score = -1.0
    num_wafers = len(context.problem_data.wafers)
    batch_order = _section_order(solution.action_vector, num_wafers, "batch")
    position = {wafer_index: rank for rank, wafer_index in enumerate(batch_order)}

    for stage in context.problem_data.stages:
        if stage.machine_type != "batch" or stage.stage_id == 0:
            continue
        stage_wafers = [
            wafer.wafer_id
            for wafer in context.problem_data.wafers
            if _wafer_stage_entry(solution, wafer.wafer_id, stage.stage_id) is not None
        ]
        for i, left_wafer in enumerate(stage_wafers):
            for right_wafer in stage_wafers[i + 1:]:
                left_ready = _ready_time(solution, context, left_wafer, stage.stage_id)
                right_ready = _ready_time(solution, context, right_wafer, stage.stage_id)
                close = abs(left_ready - right_ready)
                left_index = context.wafer_index[left_wafer]
                right_index = context.wafer_index[right_wafer]
                distance = abs(position[left_index] - position[right_index])
                score = distance / (close + 1.0)
                if distance >= 2 and score > best_score:
                    best_score = score
                    best_pair = (left_wafer, right_wafer, stage.stage_id, close)

    if best_pair is None:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="没有满足到达接近且序列分散的工件对",
        )

    left_wafer, right_wafer, stage_index, close_value = best_pair
    left_index = context.wafer_index[left_wafer]
    right_index = context.wafer_index[right_wafer]
    if position[left_index] < position[right_index]:
        candidate_vector = _move_block_next_to_block(
            solution.action_vector,
            num_wafers,
            [right_index],
            [left_index],
            "batch",
            place_before=False,
        )
    else:
        candidate_vector = _move_block_next_to_block(
            solution.action_vector,
            num_wafers,
            [left_index],
            [right_index],
            "batch",
            place_before=False,
        )
    candidate_solution = _decode_action_vector(candidate_vector, context)
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={
            "stage_index": stage_index,
            "left_wafer": left_wafer,
            "right_wafer": right_wafer,
        },
        close=close_value,
        score=best_score,
    )


def _operator10_drag_reduction(
    solution: Solution,
    spec: OperatorSpec,
    context: OperatorContext,
) -> OperatorResult:
    """算子 13：批内最长工件拖累削减。"""

    best_stage = None
    best_batches: Optional[Tuple[Dict[str, Any], Dict[str, Any]]] = None
    best_drag = -1.0
    for stage in context.problem_data.stages:
        if stage.machine_type != "batch":
            continue
        batches = solution.batches_by_stage.get(stage.stage_id, [])
        if len(batches) < 2:
            continue
        scored_batches = []
        for batch in batches:
            durations = [
                _wafer_data(context, wafer_id).processing_times.get(stage.stage_id, stage.processing_time)
                for wafer_id in batch["wafer_ids"]
            ]
            if len(durations) <= 1:
                continue
            longest = max(durations)
            average_of_others = (sum(durations) - longest) / (len(durations) - 1)
            drag = longest - average_of_others
            scored_batches.append((drag, batch))
        if len(scored_batches) < 2:
            continue
        scored_batches.sort(key=lambda item: item[0], reverse=True)
        if scored_batches[0][0] > best_drag:
            best_drag = scored_batches[0][0]
            best_stage = stage.stage_id
            best_batches = (scored_batches[0][1], scored_batches[1][1])

    if best_stage is None or best_batches is None:
        return _build_result(
            solution,
            solution,
            spec,
            False,
            reason="没有存在明显拖累结构的批处理阶段",
        )

    left_batch, right_batch = best_batches
    stage = context.problem_data.stages[best_stage]
    longest_wafer = max(
        left_batch["wafer_ids"],
        key=lambda wafer_id: _wafer_data(context, wafer_id).processing_times.get(best_stage, stage.processing_time),
    )
    shortest_wafer = min(
        right_batch["wafer_ids"],
        key=lambda wafer_id: _wafer_data(context, wafer_id).processing_times.get(best_stage, stage.processing_time),
    )
    num_wafers = len(context.problem_data.wafers)
    candidate_vector = _swap_wafer_priority(
        action_vector=solution.action_vector,
        num_wafers=num_wafers,
        left_wafer_index=context.wafer_index[longest_wafer],
        right_wafer_index=context.wafer_index[shortest_wafer],
        stage_type="batch",
    )
    candidate_solution = _decode_action_vector(candidate_vector, context)
    return _build_result(
        solution,
        candidate_solution,
        spec,
        True,
        target_object={
            "stage_index": best_stage,
            "longest_wafer": longest_wafer,
            "shortest_wafer": shortest_wafer,
        },
        drag=best_drag,
    )


_HANDLERS: Dict[int, Callable[[Solution, OperatorSpec, OperatorContext], OperatorResult]] = {
    1: _operator1_critical_forward,
    2: _operator2_adjacent_swap,
    3: _operator3_bottleneck_machine_migration,
    4: _operator4_high_energy_right_shift,
    5: _operator5_low_price_fill,
    6: _operator6_peak_exposure_minimize,
    7: _operator7_late_release_push,
    8: _operator8_min_batch_count_hold,
    9: _operator9_predecessor_close_cluster,
    10: _operator10_drag_reduction,
}
