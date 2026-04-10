# PSO 编码解码模拟器

这是一个用于半导体晶圆制造的 PSO (Particle Swarm Optimization) 编码解码规则实现。

## 功能特性

### 编码 (Encoding)
- 输入：2N 维连续向量 (0-1 之间)，N 为晶圆数量
- 前 N 个基因：批处理优先级 (batch priorities)
- 后 N 个基因：抢占优先级 (preemptive priorities)

### 解码 (Decoding)
- 事件驱动模拟器：模拟晶圆在 9 道工序中的流动
- 标准机：根据抢占优先级选择最高优先级晶圆
- 批处理机：根据批处理优先级排序后 First-Fit 装批
- 自动修复约束违反

### 分时电价成本计算 (TOU Energy Cost)
- 基于机器功率和分时电价表计算总能源成本
- 电价表：
  - 谷时 (0-6): 0.4 元/kWh
  - 平时 (6-8, 12-18, 22-24): 0.8 元/kWh
  - 峰时 (8-12, 18-22): 1.2 元/kWh
- **修复**: 批处理机能耗不再重复计费（基于机器历史而非工件历史）
- **修复**: 时间边界计算使用 math.floor 确保准确跨小时积分

## 使用方法

```python
from pso_encoding_decoding import PSOSimulator, build_default_factory_config, Wafer

# 创建模拟器
simulator = PSOSimulator(build_default_factory_config(batch_capacity=4))

# 定义晶圆
wafers = [Wafer(wafer_id=f"W{i+1}") for i in range(5)]

# PSO 动作向量 (10 维)
action_vector = [0.5] * 10  # 示例

# 解码并获取结果
result = simulator.decode(action_vector, wafers)

print(f"Makespan: {result.makespan}")
print(f"Total Energy Cost: {result.total_energy_cost} CNY")
```

## 输出示例

```
makespan = 269.0
total energy cost = 5308.00 CNY
W1 -> Op1 on M1 [0.0, 12.0]
...
```

## 机器配置

默认工厂配置包含 9 台机器：
- M1, M3, M5, M7, M9: 标准机 (5 kW)
- M2, M4, M6, M8: 批处理机 (10 kW)

## 扩展

可以自定义：
- 机器配置 (功率、处理时间、批容量)
- 电价表
- 晶圆释放时间