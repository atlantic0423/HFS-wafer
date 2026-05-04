"""PSO-only 基线实验入口。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_CODE_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_CODE_ROOT))

from framework.algorithm import PsoOptions, run_demo_pso_only, run_pso_only_from_problem
from framework.data import load_problem_data
from framework.results import summarize_pso_result


def parse_args() -> argparse.Namespace:
    """解析命令行参数。"""

    parser = argparse.ArgumentParser(description="运行 PSO-only 基线实验。")
    parser.add_argument("--num-wafers", type=int, default=8, help="晶圆数量。")
    parser.add_argument("--batch-capacity", type=int, default=4, help="批容量。")
    parser.add_argument("--population-size", type=int, default=20, help="粒子数量。")
    parser.add_argument("--generations", type=int, default=30, help="迭代代数。")
    parser.add_argument("--seed", type=int, default=42, help="随机种子。")
    parser.add_argument(
        "--instance",
        type=str,
        default=None,
        help="结构化 JSON 实例路径；不提供时使用内置 demo。",
    )
    parser.add_argument(
        "--archive-max-size",
        type=int,
        default=100,
        help="Pareto 档案最大容量。",
    )
    return parser.parse_args()


def main() -> None:
    """运行 PSO-only 实验并打印 $C_{max}$ 与 $TEC$ 结果。

    不传 `--instance` 时使用内置 demo；传入 JSON 实例时走结构化论文模型
    数据入口。
    """

    args = parse_args()
    options = PsoOptions(
        population_size=args.population_size,
        generations=args.generations,
        archive_max_size=args.archive_max_size,
        seed=args.seed,
    )
    if args.instance:
        problem_data = load_problem_data(args.instance)
        result = run_pso_only_from_problem(problem_data, options=options)
        source_text = f"instance={args.instance}"
    else:
        result = run_demo_pso_only(
            num_wafers=args.num_wafers,
            batch_capacity=args.batch_capacity,
            options=options,
        )
        source_text = (
            f"wafers={args.num_wafers}, batch_capacity={args.batch_capacity}"
        )
    summary = summarize_pso_result(result)

    print("PSO-only 基线实验完成")
    print(
        f"参数: {source_text}, population={args.population_size}, "
        f"generations={args.generations}, seed={args.seed}"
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

    print()
    print("Pareto 档案目标值:")
    print("index, Cmax, TEC")
    for index, solution in enumerate(result.archive.solutions, start=1):
        print(
            f"{index}, {_format_float(solution.makespan)}, "
            f"{_format_float(solution.total_energy_cost)}"
        )


def _format_float(value: float | None) -> str:
    """把可选浮点数格式化为命令行输出文本。"""

    if value is None:
        return "None"
    return f"{value:.4f}"


if __name__ == "__main__":
    main()
