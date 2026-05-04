# 架构说明

## 当前主流程

```text
问题数据
-> 数据读取 / 数据生成
-> 编码初始化 / PSO 更新
-> 解码
-> 生成 Solution
-> 评价
-> 更新 Pareto 档案
-> 选择 D4QN 动作
-> 执行算子
-> 重新评价并更新档案
-> 指标计算
-> 结果判定
```

## 模块职责

### `core/`

负责共享数据结构：

- `Solution`
- 可选的 `BatchRecord`
- 可选的 `MachineSequence`

### `data/`

负责：

- 结构化问题实例
- 测试实例生成
- 从 json / csv 等结构化文件读取实例
- 将文档中的模型参数整理为算法可运行数据

### `encoding/`

负责：

- $2N$ 连续优先级编码定义
- 动作向量初始化
- 动作向量拆分
- PSO 边界裁剪

### `decoder/`

负责：

- 对当前基线解码器做适配
- 将原始解码结果转换为 `Solution`

### `constraints/`

负责：

- `queue time` 硬约束检查
- `batch compatibility` 硬约束检查
- 后续可能加入的设备资格约束检查

### `evaluation/`

负责：

- `Cmax`
- `TEC`
- 可行性判断
- `D4QN` 状态特征提取

### `operators/`

负责：

- 10 个选定局部搜索算子
- 按动作编号调度算子

### `rl/`

负责：

- `D4QN` 状态构造
- 奖励函数
- 后续经验回放与学习器

### `archive/`

负责：

- 非支配档案更新
- 后续档案规模控制

### `algorithm/`

负责：

- PSO-only 主循环
- PSO + 随机算子基线
- PSO + D4QN 主循环
- 调用各模块组织完整算法流程

### `experiments/`

负责：

- 运行脚本
- 基线对比脚本
- 后续消融实验脚本

### `metrics/`

负责：

- Pareto 解数量
- 可行解比例
- 超体积 Hypervolume
- IGD
- 分布性 Spread

### `results/`

负责：

- 汇总档案结果
- 判断是否得到可行解
- 输出最优 $C_{\max}$ 和 $TEC$
- 生成后续汇报用结果表
