# 解码器

这个模块只负责解码相关逻辑。

它不应继续承担以下内容：

- 全部局部搜索算子
- `D4QN` 训练逻辑
- 档案更新
- 实验流程编排

当前阶段，它主要用于包装现有基线解码器：

```text
batch-scheduling/PSO编码解码/pso_encoding_decoding.py
```

当前已经迁移出两个正式工程文件：

- `baseline_decoder.py`：正式框架版本的事件驱动基线解码器。
- `decoder_adapter.py`：把基线解码结果转换成统一 `Solution`。

旧文件仍然保留为参考，不继续作为正式工程入口。
