# 实验

这个模块用于放置可运行的实验脚本。

建议后续加入的脚本包括：

- 仅 `PSO` 基线
- `PSO + 随机算子` 基线
- `PSO + 固定算子顺序` 基线
- `PSO + D4QN` 算子选择

这些脚本应调用框架模块，而不是在本地重复写一遍调度逻辑。

当前已经提供：

- `run_pso_only.py`：运行不接局部搜索和 D4QN 的 PSO-only 基线，输出每代最优 $C_{max}$ 与 $TEC$。
- `example_problem.json`：包含多台机器、批处理阶段、不同加工时间和 ToU 电价的小型结构化实例。

运行示例：

```powershell
D:\Anaconda3\envs\study\python.exe batch-scheduling\framework\experiments\run_pso_only.py --num-wafers 8 --population-size 20 --generations 30
```

使用结构化实例运行：

```powershell
D:\Anaconda3\envs\study\python.exe batch-scheduling\framework\experiments\run_pso_only.py --instance batch-scheduling\framework\experiments\example_problem.json --population-size 8 --generations 5
```

实验脚本的完整调用链应为：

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
