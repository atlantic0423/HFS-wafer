# 框架规划

这个目录用于放置当前 `PSO + D4QN` 调度算法的目标代码结构。

它现在还是一个规划骨架，不是完整实现。目的很明确：不要再把所有逻辑继续堆到同一个编解码文件里，而是把下面这些职责拆开：

- 编解码
- 编码
- 数据输入与实例生成
- `Solution` 解对象表示
- 约束处理
- 目标评价
- 局部搜索算子
- `D4QN` 相关逻辑
- `Pareto` 档案
- 算法主循环
- 结果指标与结果判定
- 实验入口脚本

## 为什么要拆分

当前文件：

```text
batch-scheduling/PSO编码解码/pso_encoding_decoding.py
```

已经同时承担了多种职责：

- 晶圆和机器数据结构
- 编解码过程
- 分时电价能耗计算
- `queue time` 检查
- `batch compatibility` 检查
- 结果打包

如果再把局部搜索算子、`D4QN`、档案更新和实验流程继续加进同一个文件，后面代码会很难测试、很难调试，也很难扩展。

更合适的拆分方式是：

- `decoder/`：只放解码相关逻辑
- `data/`：放问题实例、数据生成和结构化数据读取
- `encoding/`：放 $2N$ 连续优先级编码的初始化、拆分和边界处理
- `core/`：放 `Solution` 等共享数据结构
- `constraints/`：放硬约束检查与辅助函数
- `evaluation/`：放目标函数计算与特征提取
- `operators/`：放 10 个 `D4QN` 局部搜索算子
- `rl/`：放 `D4QN` 状态、奖励、经验回放、网络和训练逻辑
- `archive/`：放 `Pareto` 档案更新
- `algorithm/`：放 PSO-only、PSO + 算子、PSO + D4QN 等主循环
- `metrics/`：放 Pareto 解数量、HV、IGD 等结果指标
- `results/`：放最终结果判定和汇总输出
- `experiments/`：放可运行的实验脚本和配置

当前基线解码器已经迁移到 `framework` 中：

- `data/baseline_types.py`：`Wafer`、`MachineConfig`、`SimulationResult` 等运行期数据结构。
- `data/baseline_factory.py`：默认 9 阶段基线工厂配置。
- `decoder/baseline_decoder.py`：事件驱动基线解码器。
- `decoder/decoder_adapter.py`：将基线解码结果封装为 `Solution`。
- `constraints/hard_constraints.py`：queue time 与 Batch Compatibility 检查。
- `evaluation/evaluator.py`：ToU 加工电费计算和基础特征计算。
- `archive/pareto_archive.py`：双目标非支配解档案、支配关系判断和拥挤距离截断。
- `algorithm/pso_only.py`：不接局部搜索和 D4QN 的基础多目标 PSO 主循环。

当前 PSO 基线已经支持论文模型中的主要可运行要素：

- 多阶段顺序加工。
- 同一阶段多台并行机器。
- 单件处理阶段和批处理阶段。
- 晶圆释放时间。
- 阶段固定加工时间和晶圆-阶段自定义加工时间。
- 批容量上限和最小批量。
- 批处理时间按批内晶圆该阶段加工时间最大值计算。
- queue time 硬约束检查。
- Batch Compatibility 同批兼容约束。
- 自定义 ToU 分时电价区间。
- $C_{max}$ 和 $TEC$ 双目标评价。
- 未完成全部阶段的晶圆会计入 `processing_violations`，并判定为不可行。

## 整体算法流程图

下面这张图说明 `framework` 下各类代码和文档在整体算法中的位置。当前阶段已经完成了数据结构、编码工具、基线解码器迁移、`Solution` 封装、约束检查、基础评价、`Pareto` 档案和 PSO-only 主循环；后续需要继续补齐局部搜索算子、`D4QN` 和实验结果模块。

```mermaid
flowchart TD
    subgraph 文档层
        D0["framework/README.md<br/>总入口说明"]
        D1["docs/architecture.md<br/>架构说明"]
        D2["各模块 README.md<br/>模块职责说明"]
    end

    subgraph 数据层
        A1["data/problem_data.py<br/>正式问题数据结构"]
        A2["data/instance_generator.py<br/>测试实例生成"]
        A3["data/data_loader.py<br/>外部实例读取"]
        A4["data/baseline_types.py<br/>基线运行期数据结构"]
        A5["data/baseline_factory.py<br/>默认工厂配置"]
    end

    subgraph 编码与解码层
        B1["encoding/pso_encoding.py<br/>$2N$ 动作向量初始化、拆分、裁剪"]
        B2["decoder/baseline_decoder.py<br/>事件驱动基线解码"]
        B3["decoder/decoder_adapter.py<br/>转换为统一 Solution"]
        B4["core/solution.py<br/>统一调度解容器"]
    end

    subgraph 约束与评价层
        C1["constraints/hard_constraints.py<br/>queue time 与批兼容检查"]
        C2["evaluation/evaluator.py<br/>$C_{max}$、$TEC$、特征计算"]
    end

    subgraph 多目标搜索层
        E1["archive/pareto_archive.py<br/>非支配解档案"]
        E2["algorithm/pso_only.py<br/>PSO-only 基线主循环"]
        E3["operators/operator_registry.py<br/>局部搜索算子注册"]
        E4["rl/state_builder.py<br/>D4QN 状态构造"]
        E5["rl/reward.py<br/>D4QN 奖励计算"]
    end

    subgraph 实验与结果层
        F1["experiments/<br/>实验入口与配置"]
        F2["metrics/multiobjective_metrics.py<br/>Pareto 指标"]
        F3["results/result_judgement.py<br/>最终结果判定"]
    end

    D0 --> D1
    D0 --> D2
    D1 -.-> A1
    D2 -.-> A1
    A1 --> B1
    A2 --> B1
    A3 --> B1
    A4 --> B2
    A5 --> B2
    B1 --> B2
    B2 --> B3
    B3 --> B4
    B4 --> C1
    B4 --> C2
    C1 --> C2
    C2 --> E1
    E1 --> E2
    E2 --> E3
    E3 --> B3
    B4 --> E4
    E4 --> E5
    E5 --> E3
    E1 --> F2
    E2 --> F1
    F1 --> F2
    F2 --> F3
```

当前最小可运行链路应先按下面顺序闭合：

```text
data / encoding
-> decoder_adapter
-> Solution
-> constraints / evaluation
-> pareto_archive
-> pso_only
-> metrics / results
```

在这条链路稳定后，再接入局部搜索算子和 `D4QN`：

```text
Solution
-> state_builder
-> D4QN 选择动作
-> operator_registry
-> decoder_adapter 重新解码
-> reward
-> pareto_archive
```

## 建议迁移顺序

1. 保持 `pso_encoding_decoding.py` 继续作为当前可运行的基线解码器。
2. 在 `data/` 中定义结构化问题实例和测试实例生成方法。
3. 在 `encoding/` 中放置 $2N$ 编码的基础工具。
4. 在 `core/solution.py` 中定义正式的 `Solution` 结构。
5. 将 `queue time` 和 `batch compatibility` 逻辑迁移到 `constraints/`。
6. 将目标函数与状态特征计算迁移到 `evaluation/`。
7. 在 `archive/` 中实现 Pareto archive。
8. 在 `algorithm/` 中先实现 PSO-only 主循环。
9. 在 `operators/` 中加入局部搜索算子。
10. 在 `rl/` 中加入 `D4QN` 的状态、奖励与训练代码。
11. 在 `metrics/` 和 `results/` 中补充结果指标与最终判定。
12. 在 `experiments/` 中组织实验入口脚本。

## 规划目录树

```text
batch-scheduling/framework/
├── README.md
├── docs/
│   └── architecture.md
├── core/
│   ├── README.md
│   └── solution.py
├── data/
│   ├── README.md
│   ├── problem_data.py
│   ├── instance_generator.py
│   └── data_loader.py
├── encoding/
│   ├── README.md
│   └── pso_encoding.py
├── decoder/
│   ├── README.md
│   └── decoder_adapter.py
├── constraints/
│   ├── README.md
│   └── hard_constraints.py
├── evaluation/
│   ├── README.md
│   └── evaluator.py
├── operators/
│   ├── README.md
│   └── operator_registry.py
├── rl/
│   ├── README.md
│   ├── state_builder.py
│   └── reward.py
├── archive/
│   ├── README.md
│   └── pareto_archive.py
├── algorithm/
│   ├── README.md
│   └── pso_only.py
├── metrics/
│   ├── README.md
│   └── multiobjective_metrics.py
├── results/
│   ├── README.md
│   └── result_judgement.py
└── experiments/
    └── README.md
```

## 当前约束

从现在开始，编解码文件不再承担以下内容：

- 全部 10 个算子实现
- `D4QN` 模型代码
- 经验回放池
- 档案更新逻辑
- 实验脚本
- PSO 主循环
- 数据读取和结果判定

这些内容都应放到各自独立的模块中。
