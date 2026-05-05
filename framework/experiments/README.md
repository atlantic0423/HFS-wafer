# 实验

这个模块用于放置可直接运行的实验入口脚本和示例实例文件。

当前正式入口是：

- `run_pso_only.py`

虽然文件名暂时还叫 `run_pso_only.py`，但它现在已经支持三种模式：

## 1. 仅编码解码

```text
decode-only
```

含义是：不运行 `PSO`，只生成一个 $2N$ 动作向量，然后直接解码并计算结果。

运行示例：

```powershell
D:\Anaconda3\envs\study\python.exe batch-scheduling\framework\experiments\run_pso_only.py --instance batch-scheduling\framework\experiments\operator_coverage_problem.json --mode decode-only --seed 11
```

## 2. 纯 PSO 基线

```text
pso
```

含义是：只运行当前的多目标 `PSO`，不接局部搜索算子。

运行示例：

```powershell
D:\Anaconda3\envs\study\python.exe batch-scheduling\framework\experiments\run_pso_only.py --instance batch-scheduling\framework\experiments\operator_coverage_problem.json --mode pso --population-size 4 --generations 2 --seed 11
```

## 3. PSO + 随机算子基线

```text
pso-random-operator
```

含义是：每一代 `PSO` 更新后，对每个粒子随机抽取一个或多个算子进行局部调整，再重新解码评价。

运行示例：

```powershell
D:\Anaconda3\envs\study\python.exe batch-scheduling\framework\experiments\run_pso_only.py --instance batch-scheduling\framework\experiments\operator_coverage_problem.json --mode pso-random-operator --population-size 4 --generations 2 --seed 11 --operator-source-ids 1,3,5,7,8,9,10,11,12,13 --operator-attempts 1
```

## 4. 支持的输入方式

### 结构化实例文件

可以通过：

- `example_problem.json`
- `operator_coverage_problem.json`

这类 `JSON` 文件直接读取结构化实例。

示例：

```powershell
D:\Anaconda3\envs\study\python.exe batch-scheduling\framework\experiments\run_pso_only.py --instance batch-scheduling\framework\experiments\example_problem.json --mode pso --population-size 8 --generations 5
```

### 随机实例批量生成

如果不提供 `--instance`，则按阶段数列表、晶圆数列表和样本数随机生成实例：

```powershell
D:\Anaconda3\envs\study\python.exe batch-scheduling\framework\experiments\run_pso_only.py --mode pso --stage-counts 4,6,8 --wafer-counts 8,12 --samples-per-setting 1 --population-size 20 --generations 30 --seed 42
```

## 5. 甘特图输出

加上 `--save-gantt` 后，会为当前结果保存代表性解的甘特图。

示例：

```powershell
D:\Anaconda3\envs\study\python.exe batch-scheduling\framework\experiments\run_pso_only.py --instance batch-scheduling\framework\experiments\example_problem.json --mode pso --population-size 8 --generations 5 --save-gantt
```

## 6. 为什么保留模式开关

当前实验入口已经按“模式调度器”方式组织，而不是把所有逻辑写死在主函数里。这样后续继续加：

- `pso-fixed-operator`
- `pso-d4qn`
- 其他对比实验模式

时，只需要增加一个新的模式执行器，不需要推翻当前脚本结构。

## 7. 当前实验入口调用链

```text
data
-> encoding
-> algorithm
-> decoder
-> evaluation
-> archive
-> metrics
-> results
```
