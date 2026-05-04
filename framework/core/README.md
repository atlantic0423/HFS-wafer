# 核心结构

这个模块用于放置框架中其他部分都会使用到的共享数据结构。

这里最先需要完善的文件是 `solution.py`。

`Solution` 应表示一个编码经过解码后得到的完整调度解，并在以下模块之间传递：

- `decoder`
- `evaluator`
- `operators`
- `archive`
- `D4QN` 状态构造器
