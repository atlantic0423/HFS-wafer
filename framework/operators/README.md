# 局部搜索算子

这个目录放置当前第一版 `D4QN` 动作池中的 10 个正式局部搜索算子。

当前动作池对应原始文档编号：

$$
\{1,3,5,7,8,9,10,11,12,13\}
$$

在代码中统一重新编号为紧凑动作编号：

$$
\{1,2,3,4,5,6,7,8,9,10\}
$$

二者的映射关系由 [operator_registry.py](E:/desktop/多批次HFS课题/batch-scheduling/framework/operators/operator_registry.py) 维护。

## 当前实现方式

由于当前正式工程仍使用 $2N$ 连续优先级编码，因此算子执行方式不是直接改写完整调度表，而是：

$$
Sol
\rightarrow
\text{调整动作向量}
\rightarrow
\text{重新解码}
\rightarrow
Sol'
$$

这意味着：

- 单件类调整通过修改单件优先级段实现；
- 批处理类调整通过修改批处理优先级段实现；
- 所有可行性仍由正式解码器、`queue time` 检查和 `Batch Compatibility` 检查统一负责。

## 统一接口

当前推荐入口为：

```python
apply_operator(solution, action_id, problem_data)
```

其中：

- `solution` 为当前调度解；
- `action_id` 为紧凑动作编号 $1\sim 10$；
- `problem_data` 为结构化实例；
- 返回值为 `OperatorResult`，包含新解、是否成功、目标变化量和目标对象等信息。

如果需要按原始文档编号调用，则使用：

```python
apply_source_operator(solution, source_operator_id, problem_data)
```

## 已实现的 10 个动作

1. 关键工序前插一格
2. 邻域相邻交换
3. 瓶颈机器工序迁移
4. 高能耗对象右移
5. 低价窗口优先填充
6. 高价暴露最小化
7. 最晚释放工件优先推进
8. 最少批次数保持
9. 前序完工时间接近工件聚拢
10. 批内最长工件拖累削减
