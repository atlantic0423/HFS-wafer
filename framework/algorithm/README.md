# 算法主循环

这个模块负责整体算法主循环。

当前规划中，算法层不直接写解码细节、约束细节或算子细节，而是调用其他模块：

```text
encoding
-> decoder
-> evaluation
-> archive
-> operators
-> rl
```

当前已经实现：

- `pso_only.py`：不接局部搜索和 D4QN 的最小 PSO 基线。

后续建议实现顺序：

1. `pso_with_random_operator.py`：实现随机算子基线。
2. `pso_with_d4qn.py`：接入 D4QN 算子选择。

算法层的目标是组织流程，不应复制局部模块中的具体计算逻辑。
