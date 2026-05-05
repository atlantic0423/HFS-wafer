"""调度结果甘特图绘制工具。"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, List

from framework.core.solution import Solution


def select_representative_solution(solutions: Iterable[Solution]) -> Solution | None:
    """从解集合中选择一个代表性解用于绘图。

    当前规则很直接：优先选择可行解中 $C_{max}$ 最小、再按 $TEC$ 最小排序的解。
    若没有可行解，则在所有解中按同样规则选择一个。
    """

    values = list(solutions)
    if not values:
        return None
    feasible_values = [solution for solution in values if solution.feasible]
    target_values = feasible_values if feasible_values else values
    return min(target_values, key=lambda item: (item.makespan, item.total_energy_cost))


def save_gantt_chart(
    solution: Solution,
    output_path: str | Path,
    title: str | None = None,
) -> Path:
    """把一个 `Solution` 保存为甘特图图片。

    图中按机器绘制加工条形块，单件阶段显示晶圆编号，批处理阶段显示批内
    晶圆编号列表，并在顶部标出最终 $C_{max}$。
    """

    try:
        import matplotlib.pyplot as plt
        from matplotlib import colormaps
    except ImportError as exc:
        raise RuntimeError("当前环境未安装 matplotlib，无法绘制甘特图。") from exc

    machine_histories = solution.machine_histories
    if not machine_histories:
        raise ValueError("当前解没有机器加工历史，无法绘制甘特图。")

    machine_names = _collect_machine_names(machine_histories)
    figure_height = max(4.5, 0.7 * len(machine_names) + 1.5)
    fig, ax = plt.subplots(figsize=(14, figure_height))
    cmap = colormaps.get_cmap("tab20")

    y_ticks: List[float] = []
    y_labels: List[str] = []

    for machine_index, history in enumerate(machine_histories):
        y_position = float(machine_index)
        y_ticks.append(y_position)
        y_labels.append(machine_names[machine_index])

        for entry_index, entry in enumerate(history):
            start = float(entry["start"])
            end = float(entry["end"])
            width = end - start
            if width <= 0:
                continue

            color = cmap((machine_index * 3 + entry_index) % cmap.N)
            ax.barh(
                y=y_position,
                width=width,
                left=start,
                height=0.6,
                color=color,
                edgecolor="black",
                linewidth=0.8,
            )

            label = _build_entry_label(entry)
            text_x = start + width / 2.0
            ax.text(
                text_x,
                y_position,
                label,
                ha="center",
                va="center",
                fontsize=8,
                color="black",
            )

    ax.axvline(solution.makespan, color="red", linestyle="--", linewidth=1.2)
    ax.text(
        solution.makespan,
        max(y_ticks) + 0.65,
        f"Cmax={solution.makespan:.2f}",
        color="red",
        ha="right",
        va="bottom",
        fontsize=9,
    )

    chart_title = title or "PSO 调度结果甘特图"
    ax.set_title(chart_title, fontsize=12)
    ax.set_xlabel("Time")
    ax.set_ylabel("Machine")
    ax.set_yticks(y_ticks)
    ax.set_yticklabels(y_labels)
    ax.grid(axis="x", linestyle=":", linewidth=0.6, alpha=0.7)
    ax.set_axisbelow(True)
    ax.set_xlim(left=0.0, right=max(solution.makespan * 1.05, 1.0))
    ax.invert_yaxis()
    fig.tight_layout()

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return output


def _collect_machine_names(machine_histories: List[List[dict]]) -> List[str]:
    """从机器历史中提取纵轴显示用的机器名称。"""

    names: List[str] = []
    for index, history in enumerate(machine_histories):
        if history:
            names.append(str(history[0]["machine"]))
        else:
            names.append(f"Machine_{index + 1}")
    return names


def _build_entry_label(entry: dict) -> str:
    """构造甘特图条形块内部标签。"""

    wafer_ids = entry.get("wafer_ids", [])
    if not wafer_ids:
        return str(entry.get("operation", "Task"))
    if len(wafer_ids) == 1:
        return str(wafer_ids[0])
    return ",".join(str(wafer_id) for wafer_id in wafer_ids)
