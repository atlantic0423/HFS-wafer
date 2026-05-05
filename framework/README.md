# 框架总览

这个目录用于放置当前课题的正式代码实现。

当前 `framework/` 已经不再只是规划骨架，而是已经具备一条可运行的基线链路：

```text
数据 / 编码
-> 解码
-> 约束检查
-> 目标评价
-> Pareto archive
-> PSO 主循环
-> 实验入口
```

同时，这个目录也保留了后续继续扩展 `PSO + 固定算子`、`PSO + D4QN` 等模式的结构空间。

## 为什么要拆分

参考文件：

```text
batch-scheduling/PSO编码解码/pso_encoding_decoding.py
```

同时承担了多种职责：

- 晶圆和机器数据结构
- 编解码过程
- 分时电价能耗计算
- `queue time` 检查
- `batch compatibility` 检查
- 结果打包

如果继续把局部搜索算子、`D4QN`、档案更新和实验流程堆到同一个文件里，后面会很难测试、很难调试，也很难扩展。

更合适的拆分方式是：

- `decoder/`：只放解码相关逻辑
- `data/`：放问题实例、数据生成和结构化数据读取
- `encoding/`：放 $2N$ 连续优先级编码的初始化、拆分和边界处理
- `core/`：放 `Solution` 等共享数据结构
- `constraints/`：放硬约束检查与辅助函数
- `evaluation/`：放目标函数计算与特征提取
- `operators/`：放 10 个局部搜索算子
- `rl/`：放 `D4QN` 状态、奖励、经验回放、网络和训练逻辑
- `archive/`：放 `Pareto` 档案更新
- `algorithm/`：放 `decode-only`、`PSO-only`、`PSO + 算子`、`PSO + D4QN` 等主循环
- `metrics/`：放 `Pareto` 解数量、`HV`、`IGD` 等结果指标
- `results/`：放最终结果判定、甘特图和汇总输出
- `experiments/`：放可运行的实验脚本和示例实例

## 当前已经实现的主要模块

当前已经迁移并落地到 `framework` 中的主要模块如下：

- `data/baseline_types.py`：`Wafer`、`MachineConfig`、`SimulationResult` 等运行期数据结构。
- `data/problem_data.py`：正式结构化问题实例定义。
- `data/baseline_factory.py`：默认工厂配置和结构化实例到运行期配置的转换。
- `data/instance_generator.py`：随机实例生成。
- `data/data_loader.py`：外部 `JSON` 实例读取。
- `encoding/pso_encoding.py`：$2N$ 连续优先级编码工具。
- `decoder/baseline_decoder.py`：事件驱动基线解码器。
- `decoder/decoder_adapter.py`：将解码结果封装为 `Solution`。
- `core/solution.py`：统一调度解容器。
- `constraints/hard_constraints.py`：`queue time` 与 `Batch Compatibility` 检查。
- `evaluation/evaluator.py`：`ToU` 加工电费计算和基础特征计算。
- `archive/pareto_archive.py`：双目标非支配解档案、支配关系判断和拥挤距离截断。
- `operators/operator_registry.py`：当前 10 个局部搜索算子的实现和调用入口。
- `algorithm/pso_only.py`：统一算法入口，当前支持 `decode-only`、`PSO-only` 和 `PSO + 随机算子` 三种模式。
- `experiments/run_pso_only.py`：统一实验入口，支持模式切换、结构化实例和随机实例批量实验。
- `results/gantt_plot.py`：甘特图绘制。

## 当前正式代码已经支持的主要模型要素

- 多阶段顺序加工。
- 同一阶段多台并行机器。
- 单件处理阶段和批处理阶段。
- 晶圆释放时间。
- 阶段固定加工时间和晶圆-阶段自定义加工时间。
- 批容量上限和最小批量。
- 批处理时间按批内晶圆该阶段加工时间最大值计算。
- `queue time` 约束检查。
- `Batch Compatibility` 同批兼容约束。
- 自定义 `ToU` 分时电价区间。
- $C_{max}$ 和 $TEC$ 双目标评价。
- 未完成全部阶段的晶圆会计入 `processing_violations`，并判定为不可行。

## 当前已经能直接运行的模式

1. `decode-only`

```text
动作向量 -> 解码 -> 评价
```

2. `pso`

```text
PSO -> 解码 -> 评价 -> Pareto archive
```

3. `pso-random-operator`

```text
PSO -> 解码 -> 随机算子 -> 重新解码 -> 评价 -> Pareto archive
```

后续如果要增加新模式，当前实验入口已经预留好了模式分发表，适合继续扩展：

- `pso-fixed-operator`
- `pso-d4qn`
- 其他对比实验模式

## 整体算法流程图

下面这张图说明 `framework` 下各类代码和文档在整体算法中的位置。当前已经完成数据结构、编码工具、基线解码器、`Solution`、约束检查、目标评价、`Pareto` 档案、10 个算子、`PSO-only` 和 `PSO + 随机算子` 基线；后续主要还差 `D4QN` 状态、奖励、训练与更完整实验。

```mermaid
flowchart TD
    subgraph 文档层
        D0["framework/README.md<br/>总入口说明"]
        D1["docs/architecture.md<br/>架构说明"]
        D2["各模块 README.md<br/>模块职责说明"]
    end

    subgraph 数据层
        A1["data/problem_data.py<br/>正式问题数据结构"]
        A2["data/instance_generator.py<br/>随机测试实例生成"]
        A3["data/data_loader.py<br/>外部实例读取"]
        A4["data/baseline_types.py<br/>运行期数据结构"]
        A5["data/baseline_factory.py<br/>工厂配置与实例转换"]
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
        E2["algorithm/pso_only.py<br/>decode-only / PSO / PSO+随机算子"]
        E3["operators/operator_registry.py<br/>10个局部搜索算子"]
        E4["rl/state_builder.py<br/>D4QN 状态构造"]
        E5["rl/reward.py<br/>D4QN 奖励计算"]
    end

    subgraph 实验与结果层
        F1["experiments/<br/>实验入口与示例实例"]
        F2["metrics/multiobjective_metrics.py<br/>Pareto 指标"]
        F3["results/result_judgement.py<br/>结果判定与汇总"]
        F4["results/gantt_plot.py<br/>甘特图输出"]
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
    E2 --> F1
    E1 --> F2
    F1 --> F2
    F2 --> F3
    F3 --> F4
```

## 当前已经闭合的最小可运行链路

```text
data / encoding
-> decoder_adapter
-> Solution
-> constraints / evaluation
-> pareto_archive
-> pso_only
-> metrics / results
```

## 当前已经接入的算子基线链路

```text
PSO
-> 解码
-> 随机算子
-> 重新解码
-> Pareto archive
```

## 后续需要接入的策略层链路

```text
Solution
-> state_builder
-> D4QN 选择动作
-> operator_registry
-> decoder_adapter 重新解码
-> reward
-> pareto_archive
```

## 当前实现状态与下一步

已经完成：

1. 从参考编解码文件中抽出正式数据结构、解码器、约束检查、目标评价和 `Solution`。
2. 实现 `Pareto archive`。
3. 实现 `decode-only`、`PSO-only` 和 `PSO + 随机算子`。
4. 实现当前 10 个局部搜索算子。
5. 实现实验入口、随机实例生成、结构化实例读取和甘特图输出。

接下来最主要的工作是：

1. 实现 `pso-fixed-operator` 等中间基线。
2. 实现 `rl/state_builder.py` 中的状态构造。
3. 实现 `rl/reward.py` 中的奖励函数。
4. 接入 `D4QN` 网络、经验回放和训练主循环。
5. 补充更正式的多目标实验指标与对比实验脚本。

## 待决问题

当前还有一个需要后续正式定稿的结构问题：

> 当局部搜索算子从“编码级动作”逐步升级为“解空间局部动作”后，动作执行得到的新解是否需要严格回写为新的粒子编码。

这个问题会影响：

- `PSO` 粒子位置与当前解的一致性；
- 局部搜索后改进解如何继续参与后续搜索；
- `D4QN` 环境中“接受新解”与“是否更新编码表示”的关系。

当前第一版框架中，奖励保存和经验回放并不依赖该问题先行定稿，因为强化学习经验仍可按

$$
(s_t, a_t, r_t, s_{t+1})
$$

保存；但后续若要让局部动作精确回写到粒子空间，需要继续明确这一设计。

## 目录树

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
│   ├── baseline_factory.py
│   ├── baseline_types.py
│   ├── data_loader.py
│   ├── instance_generator.py
│   └── problem_data.py
├── encoding/
│   ├── README.md
│   └── pso_encoding.py
├── decoder/
│   ├── README.md
│   ├── baseline_decoder.py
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
│   ├── reward.py
│   └── state_builder.py
├── archive/
│   ├── README.md
│   └── pareto_archive.py
├── algorithm/
│   ├── README.md
│   ├── __init__.py
│   └── pso_only.py
├── metrics/
│   ├── README.md
│   └── multiobjective_metrics.py
├── results/
│   ├── README.md
│   ├── gantt_plot.py
│   └── result_judgement.py
└── experiments/
    ├── README.md
    ├── example_problem.json
    ├── operator_coverage_problem.json
    └── run_pso_only.py
```

## 当前工程边界

从现在开始，参考编解码文件不再承担以下内容：

- 10 个算子正式实现
- `D4QN` 模型代码
- 经验回放池
- `Pareto` 档案更新逻辑
- 实验脚本
- `PSO` 主循环
- 正式数据读取和结果判定

这些内容都应放在 `framework/` 下的对应模块中。
