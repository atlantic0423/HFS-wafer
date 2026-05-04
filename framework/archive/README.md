# Pareto 档案

这个模块负责 `Pareto` 档案相关逻辑。当前已经实现基础版本：

主要职责包括：

- 支配关系判断
- 新解插入
- 被支配解删除
- 档案规模控制
- 拥挤距离截断

当前入口文件：

- `pareto_archive.py`：提供 `ParetoArchive`、`dominates()`、`dominates_objectives()`。
