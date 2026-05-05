"""统一实验入口。

当前支持三种模式：

- `decode-only`
- `pso`
- `pso-random-operator`

这样一个脚本就可以覆盖：

$$
\text{仅编码解码}
\rightarrow
\text{PSO-only}
\rightarrow
\text{PSO + 随机算子}
$$
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_CODE_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_CODE_ROOT))

from framework.algorithm import (
    PsoOptions,
    RandomOperatorOptions,
    run_decode_only_from_problem,
    run_pso_only_from_problem,
    run_pso_with_random_operator_from_problem,
)
from framework.data import build_random_problem_suite, load_problem_data
from framework.results import (
    save_gantt_chart,
    select_representative_solution,
    summarize_pso_result,
)


MODE_CHOICES = ("decode-only", "pso", "pso-random-operator")


def parse_args() -> argparse.Namespace:
    """解析命令行参数。"""

    parser = argparse.ArgumentParser(description="运行框架实验。")
    parser.add_argument(
        "--mode",
        type=str,
        default="pso",
        choices=MODE_CHOICES,
        help="运行模式：仅解码、PSO-only、PSO+随机算子。",
    )
    parser.add_argument("--population-size", type=int, default=20, help="粒子数量。")
    parser.add_argument("--generations", type=int, default=30, help="迭代代数。")
    parser.add_argument("--seed", type=int, default=42, help="随机种子。")
    parser.add_argument(
        "--instance",
        type=str,
        default=None,
        help="结构化 JSON 实例路径；不提供时按参数列表随机生成实例。",
    )
    parser.add_argument(
        "--stage-counts",
        type=str,
        default="4,6,8",
        help="阶段数列表，逗号分隔，例如 2,4,6,8。",
    )
    parser.add_argument(
        "--wafer-counts",
        type=str,
        default="8,12",
        help="晶圆数列表，逗号分隔，例如 4,8,12。",
    )
    parser.add_argument(
        "--samples-per-setting",
        type=int,
        default=1,
        help="每组阶段数和晶圆数组合生成多少个随机样例。",
    )
    parser.add_argument(
        "--family-count",
        type=int,
        default=3,
        help="随机实例中的产品族数量。",
    )
    parser.add_argument(
        "--max-machine-count",
        type=int,
        default=3,
        help="随机实例中单阶段最大并行机数量。",
    )
    parser.add_argument(
        "--archive-max-size",
        type=int,
        default=100,
        help="Pareto 档案最大容量。",
    )
    parser.add_argument(
        "--save-gantt",
        action="store_true",
        help="是否保存代表性解的甘特图。",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="batch-scheduling/framework/experiments/output",
        help="结果输出目录。",
    )
    parser.add_argument(
        "--operator-source-ids",
        type=str,
        default="1,3,5,7,8,9,10,11,12,13",
        help="随机算子模式下参与抽样的原始算子编号列表。",
    )
    parser.add_argument(
        "--operator-attempts",
        type=int,
        default=1,
        help="随机算子模式下，每个粒子每代尝试应用多少次算子。",
    )
    return parser.parse_args()


def main() -> None:
    """根据模式运行实验并打印结果。"""

    args = parse_args()
    mode_runner = _build_mode_runner(args)
    if args.instance:
        problem_data = load_problem_data(args.instance)
        source_text = f"instance={args.instance}"
        _run_and_print_case(
            problem_data=problem_data,
            args=args,
            mode_runner=mode_runner,
            source_text=source_text,
            case_name="instance",
        )
        return

    stage_counts = _parse_int_list(args.stage_counts)
    wafer_counts = _parse_int_list(args.wafer_counts)
    problem_suite = build_random_problem_suite(
        stage_counts=stage_counts,
        wafer_counts=wafer_counts,
        samples_per_setting=args.samples_per_setting,
        base_seed=args.seed,
        family_count=args.family_count,
        max_machine_count=args.max_machine_count,
    )
    for case_index, problem_data in enumerate(problem_suite, start=1):
        source_text = (
            f"case={case_index}, stages={len(problem_data.stages)}, "
            f"wafers={len(problem_data.wafers)}"
        )
        _run_and_print_case(
            problem_data=problem_data,
            args=args,
            mode_runner=mode_runner,
            source_text=source_text,
            case_name=f"case_{case_index}",
        )


def _run_and_print_case(
    problem_data,
    args: argparse.Namespace,
    mode_runner,
    source_text: str,
    case_name: str,
) -> None:
    """运行单个实例并输出结果。"""

    result = mode_runner(problem_data)
    if args.mode == "decode-only":
        _print_decode_only_result(
            result=result,
            source_text=source_text,
            save_gantt=args.save_gantt,
            output_dir=args.output_dir,
            case_name=case_name,
        )
        return

    _print_pso_result(
        result=result,
        source_text=source_text,
        mode_name=_mode_display_name(args.mode),
        save_gantt=args.save_gantt,
        output_dir=args.output_dir,
        case_name=case_name,
    )


def _build_mode_runner(args: argparse.Namespace):
    """构造当前模式的执行函数。

    这里故意做成注册式工厂，而不是把所有模式写死在主流程里，
    便于后续继续添加：

    - `pso-fixed-operator`
    - `pso-d4qn`
    - 其他实验模式
    """

    pso_options = PsoOptions(
        population_size=args.population_size,
        generations=args.generations,
        archive_max_size=args.archive_max_size,
        seed=args.seed,
    )
    random_operator_options = RandomOperatorOptions(
        operator_action_ids=tuple(_parse_int_list(args.operator_source_ids)),
        use_source_ids=True,
        attempts_per_particle=args.operator_attempts,
    )
    mode_runners = {
        "decode-only": lambda problem_data: run_decode_only_from_problem(
            problem_data=problem_data,
            seed=args.seed,
        ),
        "pso": lambda problem_data: run_pso_only_from_problem(
            problem_data,
            options=pso_options,
        ),
        "pso-random-operator": lambda problem_data: run_pso_with_random_operator_from_problem(
            problem_data,
            options=pso_options,
            random_operator_options=random_operator_options,
        ),
    }
    return mode_runners[args.mode]


def _mode_display_name(mode: str) -> str:
    """把内部模式名转换为命令行展示名称。"""

    display_names = {
        "decode-only": "仅编码解码",
        "pso": "PSO-only",
        "pso-random-operator": "PSO + 随机算子",
    }
    return display_names[mode]


def _print_decode_only_result(
    result,
    source_text: str,
    save_gantt: bool,
    output_dir: str,
    case_name: str,
) -> None:
    """打印仅解码模式结果。"""

    solution = result.solution
    print("仅编码解码计算完成")
    print(f"参数: {source_text}, seed={result.metadata.get('seed')}")
    print()
    print("结果摘要:")
    print(f"feasible = {solution.feasible}")
    print(f"Cmax = {_format_float(solution.makespan)}")
    print(f"TEC = {_format_float(solution.total_energy_cost)}")
    print(f"processing_violations = {solution.processing_violations}")
    print(f"queue_time_violations = {solution.queue_time_violations}")
    print(f"compatibility_violations = {solution.compatibility_violations}")
    if save_gantt:
        output_path = Path(output_dir) / f"{case_name}_decode_only_gantt.png"
        saved_path = save_gantt_chart(
            solution,
            output_path,
            title=f"Gantt Chart - {case_name} - decode-only",
        )
        print()
        print(f"gantt_path = {saved_path}")
    print()


def _print_pso_result(
    result,
    source_text: str,
    mode_name: str,
    save_gantt: bool,
    output_dir: str,
    case_name: str,
) -> None:
    """打印 PSO 类结果。"""

    summary = summarize_pso_result(result)
    print(f"{mode_name} 实验完成")
    print(
        f"参数: {source_text}, population={result.metadata.get('population_size', 'N/A')}, "
        f"generations={result.metadata.get('generations', len(result.history) - 1)}, "
        f"seed={result.metadata.get('seed', 'N/A')}"
    )
    print()
    print("每代结果:")
    print("generation, archive_size, feasible_count, best_Cmax, best_TEC")
    for record in result.history:
        print(
            f"{record.generation}, {record.archive_size}, {record.feasible_count}, "
            f"{_format_float(record.best_makespan)}, "
            f"{_format_float(record.best_energy_cost)}"
        )

    print()
    print("最终摘要:")
    print(f"archive_size = {summary.archive_size}")
    print(f"feasible_count = {summary.feasible_count}")
    print(f"best_Cmax = {_format_float(summary.best_makespan)}")
    print(f"best_TEC = {_format_float(summary.best_energy_cost)}")
    if result.metadata.get("operator_usage"):
        print("operator_usage =")
        for operator_id, count in sorted(result.metadata["operator_usage"].items()):
            print(f"  {operator_id}: {count}")

    print()
    print("Pareto 档案目标值:")
    print("index, Cmax, TEC")
    for index, solution in enumerate(result.archive.solutions, start=1):
        print(
            f"{index}, {_format_float(solution.makespan)}, "
            f"{_format_float(solution.total_energy_cost)}"
        )
    if save_gantt:
        representative = select_representative_solution(result.archive.solutions)
        if representative is not None:
            suffix = "pso_random_operator" if mode_name != "PSO-only" else "pso"
            output_path = Path(output_dir) / f"{case_name}_{suffix}_gantt.png"
            saved_path = save_gantt_chart(
                representative,
                output_path,
                title=f"Gantt Chart - {case_name} - {mode_name}",
            )
            print()
            print(f"gantt_path = {saved_path}")
    print()


def _parse_int_list(raw_text: str) -> list[int]:
    """把逗号分隔的整数列表解析为整数数组。"""

    values = [item.strip() for item in raw_text.split(",") if item.strip()]
    if not values:
        raise ValueError("列表参数不能为空。")
    return [int(item) for item in values]


def _format_float(value: float | None) -> str:
    """格式化浮点数输出。"""

    if value is None:
        return "None"
    return f"{value:.4f}"


if __name__ == "__main__":
    main()
