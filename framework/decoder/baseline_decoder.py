"""迁移后的事件驱动解码器。

该解码器对应当前 PSO 编码口径，将 $2N$ 连续优先级编码解码为调度方案。
它支持论文模型中的多阶段、同阶段多台机器、单件阶段、批处理阶段、
释放时间、批容量上下限、批兼容、queue time 检查和 ToU 加工电费计算。
"""

from __future__ import annotations

import heapq
import math
from typing import Any, Dict, List, Optional, Tuple

from framework.constraints.hard_constraints import (
    are_compatible,
    count_compatibility_violations,
    count_queue_time_violations,
)
from framework.data.baseline_types import MachineConfig, SimulationResult, TouPeriodConfig, Wafer
from framework.evaluation.evaluator import calculate_energy_cost


class BaselineDecoder:
    """事件驱动解码器，把一个 PSO 动作向量转换为完整调度方案。

    这里不是 MIP 求解器，而是论文模型在启发式算法中的可运行解码版本。
    函数内部通过事件队列维护晶圆到达、机器空闲、机器完工等事件，
    从而隐式满足阶段顺序、释放时间、机器互斥、批开始/完工时间等约束。
    """

    def __init__(
        self,
        config: List[MachineConfig],
        compatibility_matrix: Optional[Dict[Tuple[str, str], bool]] = None,
        tou_periods: Optional[List[TouPeriodConfig]] = None,
    ):
        """初始化解码器状态。

        `config` 中每一项代表一台具体机器，同一阶段多台机器会有相同的
        `operation_index`。`compatibility_matrix` 对应论文新增的
        Batch Compatibility 约束，`tou_periods` 对应分时电价集合 $T$。
        """

        if not config:
            raise ValueError("机器配置不能为空。")
        self.config = config
        self.num_operations = max(machine.operation_index for machine in config) + 1
        self.stage_to_machines = self._build_stage_to_machines(config)
        self.waiting_queues: List[List[Wafer]] = [[] for _ in range(self.num_operations)]
        self.machine_busy_until: List[float] = [0.0] * len(config)
        self.machine_jobs: List[List[Wafer]] = [[] for _ in config]
        self.event_queue: List[Tuple[float, int, str, int, Any]] = []
        self.event_counter: int = 0
        self.machine_histories: List[List[Dict[str, Any]]] = [[] for _ in config]
        self.wafers: List[Wafer] = []
        self.batch_priorities: Dict[str, float] = {}
        self.preempt_priorities: Dict[str, float] = {}
        self.compatibility_matrix = compatibility_matrix or {}
        self.tou_periods = tou_periods or []

    @staticmethod
    def split_action_vector(action_vector: List[float]) -> Tuple[List[float], List[float]]:
        """拆分 $2N$ 动作向量。

        前 $N$ 个值作为批处理阶段的成批优先级，后 $N$ 个值作为单件阶段
        的加工优先级。这对应当前项目确定的 PSO 编码结构。
        """

        n = len(action_vector) // 2
        if len(action_vector) != 2 * n:
            raise ValueError("动作向量长度必须为 2N。")
        return action_vector[:n], action_vector[n:]

    @staticmethod
    def _build_stage_to_machines(config: List[MachineConfig]) -> List[List[int]]:
        """建立阶段到机器索引的映射。

        这一函数实现论文模型中的阶段内机器集合 $M_s$。如果某个阶段没有
        机器，模型不可运行，因此直接报错。
        """

        num_operations = max(machine.operation_index for machine in config) + 1
        stage_to_machines: List[List[int]] = [[] for _ in range(num_operations)]
        for machine_index, machine in enumerate(config):
            stage_to_machines[machine.operation_index].append(machine_index)
        for stage_index, machine_indexes in enumerate(stage_to_machines):
            if not machine_indexes:
                raise ValueError(f"阶段 {stage_index} 没有可用机器。")
        return stage_to_machines

    def build_priority_maps(self, action_vector: List[float], wafers: List[Wafer]) -> None:
        """把动作向量转换成可查询的晶圆优先级表。

        解码时不直接使用原始向量位置，而是通过 `wafer_id` 查询优先级，
        这样后续队列排序、组批和单件选择都能稳定使用同一套编码。
        """

        batch_scores, preempt_scores = self.split_action_vector(action_vector)
        if len(wafers) != len(batch_scores):
            raise ValueError("晶圆数量必须等于动作向量中的 N。")
        self.wafers = wafers
        self.batch_priorities = {
            wafer.wafer_id: batch_scores[idx] for idx, wafer in enumerate(wafers)
        }
        self.preempt_priorities = {
            wafer.wafer_id: preempt_scores[idx] for idx, wafer in enumerate(wafers)
        }

    def _push_event(
        self,
        event_time: float,
        event_type: str,
        index: int,
        payload: Any,
    ) -> None:
        """向事件队列中加入一个事件。

        事件队列按时间先后触发，是该解码器保证工艺顺序和机器时序的基础。
        `event_counter` 用来处理同一时刻多个事件的稳定排序。
        """

        heapq.heappush(
            self.event_queue,
            (event_time, self.event_counter, event_type, index, payload),
        )
        self.event_counter += 1

    def _enqueue_wafer(self, wafer: Wafer, operation_index: int, event_time: float) -> None:
        """把晶圆放入某阶段等待队列。

        该步骤实现论文中的阶段衔接逻辑：晶圆只有在释放或上一阶段完成后，
        才能进入当前阶段等待加工。
        """

        wafer.ready_time = event_time
        self.waiting_queues[operation_index].append(wafer)
        self._push_event(event_time, "stage_check", operation_index, None)

    def _get_queue_deadline(self, wafer: Wafer, operation_index: int) -> Optional[float]:
        """计算晶圆进入当前阶段前的 queue time 截止时间。

        对应新增约束 1：若阶段 $(s,s')$ 存在 time-link，则需要满足
        $S_{w,s'} - C_{w,s} \\le Q^{max}_{w,s,s'}$。这里返回最早的截止时间，
        用于排序时优先处理有 queue time 风险的晶圆。
        """

        deadlines: List[float] = []
        for (from_stage, to_stage), limit in wafer.queue_time_limits.items():
            if to_stage != operation_index:
                continue
            completion_time = wafer.stage_completion_times.get(from_stage)
            if completion_time is None:
                continue
            deadlines.append(completion_time + limit)
        return min(deadlines) if deadlines else None

    def _standard_sort_key(self, wafer: Wafer, operation_index: int) -> Tuple[int, float, float]:
        """生成单件阶段晶圆排序键。

        排序逻辑先看 queue time 截止时间，再看单件处理优先级。这样在
        PSO 优先级之外，也会尽量减少 queue time 约束违反。
        """

        deadline = self._get_queue_deadline(wafer, operation_index)
        return (
            0 if deadline is not None else 1,
            deadline if deadline is not None else math.inf,
            self.preempt_priorities[wafer.wafer_id],
        )

    def _batch_sort_key(self, wafer: Wafer, operation_index: int) -> Tuple[int, float, float]:
        """生成批处理阶段晶圆排序键。

        批处理阶段先优先处理有 queue time 截止时间的晶圆，再按批处理
        优先级排序，用于决定谁作为批次种子和填充对象。
        """

        deadline = self._get_queue_deadline(wafer, operation_index)
        return (
            0 if deadline is not None else 1,
            deadline if deadline is not None else math.inf,
            self.batch_priorities[wafer.wafer_id],
        )

    def _select_standard_job(self, queue: List[Wafer]) -> Wafer:
        """从单件阶段等待队列中选择一个晶圆加工。

        对应论文单件处理阶段的晶圆排序决策。返回的晶圆随后会被分配到
        当前空闲机器上。
        """

        operation_index = queue[0].next_op_index
        return min(queue, key=lambda wafer: self._standard_sort_key(wafer, operation_index))

    def _select_batch_jobs(self, queue: List[Wafer], machine: MachineConfig) -> List[Wafer]:
        """从批处理阶段等待队列中选择一个可行批次。

        这里同时实现批容量约束和 Batch Compatibility 约束：
        批内晶圆数不能超过 `batch_capacity`，也不能少于 `min_batch_size`；
        任意两个晶圆必须满足兼容矩阵或同族兼容规则。
        """

        if not queue:
            return []
        operation_index = queue[0].next_op_index
        sorted_queue = sorted(
            queue,
            key=lambda wafer: self._batch_sort_key(wafer, operation_index),
        )
        selected: List[Wafer] = [sorted_queue[0]]
        for wafer in sorted_queue[1:]:
            if len(selected) >= machine.batch_capacity:
                break
            if all(are_compatible(wafer, chosen, self.compatibility_matrix) for chosen in selected):
                selected.append(wafer)
        if len(selected) < machine.min_batch_size:
            return []
        return selected

    def _stage_processing_time(self, wafer: Wafer, machine: MachineConfig) -> float:
        """返回某晶圆在当前阶段的加工时间。

        若实例中提供了晶圆-阶段加工时间 $P_{s,w}$，优先使用该值；
        否则使用阶段默认加工时间。
        """

        return wafer.processing_times.get(machine.operation_index, machine.processing_time)

    def _batch_processing_time(self, wafers: List[Wafer], machine: MachineConfig) -> float:
        """计算单件任务或批次任务的加工时间。

        单件阶段使用该晶圆的阶段加工时间；批处理阶段使用批内晶圆加工时间
        的最大值，对应论文中批处理时间不小于批内任一晶圆加工时间的约束。
        """

        if machine.machine_type == "standard":
            return self._stage_processing_time(wafers[0], machine)
        return max(self._stage_processing_time(wafer, machine) for wafer in wafers)

    def _schedule_stage(self, stage_index: int, current_time: float) -> None:
        """尝试调度某一阶段中所有空闲机器。

        这一层实现同阶段多台并行机器：同一个阶段可能有多个机器索引，
        每台机器各自检查是否空闲并尝试从该阶段等待队列取任务。
        """

        for machine_index in self.stage_to_machines[stage_index]:
            self._schedule_machine(machine_index, current_time)

    def _schedule_machine(self, machine_index: int, current_time: float) -> None:
        """尝试在某台机器上开工一个单件任务或批次任务。

        这里集中实现多条论文约束：机器忙时不能开工，等待队列为空不能开工，
        批处理阶段必须形成容量和兼容都可行的批次；开始时间取当前时刻和
        任务 ready time 的最大值，完成时间等于开始时间加加工时间。
        """

        machine = self.config[machine_index]
        if current_time < self.machine_busy_until[machine_index]:
            return
        queue = self.waiting_queues[machine.operation_index]
        if not queue:
            return

        if machine.machine_type == "standard":
            selected = [self._select_standard_job(queue)]
        else:
            selected = self._select_batch_jobs(queue, machine)
        if not selected:
            return

        # 约束 (7)(8)(9)：批次或晶圆不能早于批内所有晶圆可用时间开工。
        start_time = max(current_time, max(wafer.ready_time for wafer in selected))
        processing_time = self._batch_processing_time(selected, machine)
        # 约束 (10)(20)：完成时间等于开始时间加加工时间。
        end_time = start_time + processing_time
        # 约束 (16)(22)(23)：用 machine_busy_until 保证同一机器任务不重叠。
        self.machine_busy_until[machine_index] = end_time
        self.machine_jobs[machine_index] = selected

        for wafer in selected:
            queue.remove(wafer)
            # 约束 (11)-(14)：批内所有晶圆记录同一个批次开始和完成时间。
            wafer.record_operation(
                machine.operation_index,
                machine.operation_name,
                machine.machine_id,
                start_time,
                end_time,
            )

        self.machine_histories[machine_index].append(
            {
                "machine": machine.machine_id,
                "operation": machine.operation_name,
                "operation_index": machine.operation_index,
                "machine_type": machine.machine_type,
                "start": start_time,
                "end": end_time,
                "processing_time": processing_time,
                "wafer_ids": [wafer.wafer_id for wafer in selected],
            }
        )
        self._push_event(end_time, "machine_complete", machine_index, None)

    def _process_machine_complete(self, machine_index: int, event_time: float) -> None:
        """处理机器完工事件，并把晶圆送入下一阶段。

        对应论文的阶段顺序约束：晶圆只有完成当前阶段后，`next_op_index`
        才会增加并进入下一阶段等待队列。
        """

        completed = self.machine_jobs[machine_index]
        self.machine_jobs[machine_index] = []
        self.machine_busy_until[machine_index] = event_time
        machine = self.config[machine_index]

        for wafer in completed:
            wafer.next_op_index += 1
            if wafer.is_complete(self.num_operations):
                continue
            self._enqueue_wafer(wafer, wafer.next_op_index, event_time)

        self._push_event(event_time, "stage_check", machine.operation_index, None)

    def decode(
        self,
        action_vector: List[float],
        wafers: List[Wafer],
        initial_time: float = 0.0,
    ) -> SimulationResult:
        """执行完整解码并返回调度结果。

        主流程为：初始化晶圆释放事件，循环处理事件队列，生成机器加工历史，
        最后计算 $C_{max}$、$TEC$、未完成加工违反、queue time 违反和批兼容
        违反。`feasible` 只有在所有硬约束违反数均为 0 时才为 `True`。
        """

        self.build_priority_maps(action_vector, wafers)
        self.waiting_queues = [[] for _ in range(self.num_operations)]
        self.machine_busy_until = [0.0] * len(self.config)
        self.machine_jobs = [[] for _ in self.config]
        self.machine_histories = [[] for _ in self.config]
        self.event_queue = []
        self.event_counter = 0
        self.wafers = wafers

        for wafer in wafers:
            # 约束 (4)：第一阶段不能早于晶圆释放时间，释放事件从 release_time 开始。
            wafer.next_op_index = 0
            wafer.ready_time = wafer.release_time
            wafer.history.clear()
            wafer.stage_start_times.clear()
            wafer.stage_completion_times.clear()
            self._push_event(wafer.release_time, "wafer_ready", 0, wafer)

        self._push_event(initial_time, "stage_check", -1, None)
        while self.event_queue:
            event_time, _, event_type, index, payload = heapq.heappop(self.event_queue)
            if event_type == "wafer_ready":
                wafer = payload
                self._enqueue_wafer(wafer, index, event_time)
            elif event_type == "stage_check":
                if index == -1:
                    for stage_index in range(self.num_operations):
                        self._schedule_stage(stage_index, event_time)
                else:
                    self._schedule_stage(index, event_time)
            elif event_type == "machine_complete":
                self._process_machine_complete(index, event_time)

        all_history = {wafer.wafer_id: wafer.history for wafer in wafers}
        # 约束 (27)：$C_{max}$ 为所有晶圆所有阶段完成时间的最大值。
        makespan = max(
            (entry["end"] for history in all_history.values() for entry in history),
            default=initial_time,
        )
        schedule_list = [entry for history in all_history.values() for entry in history]
        # 约束 (28)：$TEC$ 为所有机器加工区间在 ToU 电价下的电费总和。
        total_energy_cost = calculate_energy_cost(
            self.machine_histories,
            self.config,
            self.tou_periods,
        )
        # 约束 (1)(2)：每个晶圆必须完成全部阶段，未完成则计入硬约束违反。
        processing_violations = sum(
            1 for wafer in wafers if not wafer.is_complete(self.num_operations)
        )
        queue_time_violations = count_queue_time_violations(wafers)
        compatibility_violations = count_compatibility_violations(
            self.machine_histories,
            self.config,
            wafers,
            self.compatibility_matrix,
        )
        feasible = (
            processing_violations == 0
            and queue_time_violations == 0
            and compatibility_violations == 0
        )
        return SimulationResult(
            makespan=makespan,
            schedule=schedule_list,
            wafer_histories=all_history,
            machine_histories=self.machine_histories,
            total_energy_cost=total_energy_cost,
            processing_violations=processing_violations,
            queue_time_violations=queue_time_violations,
            compatibility_violations=compatibility_violations,
            feasible=feasible,
        )
