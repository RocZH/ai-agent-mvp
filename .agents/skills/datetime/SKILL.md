---
name: datetime
description: 查询目标所在位置的当地时间、对比本机系统时间，并输出时间同步检测结论。当用户询问现在几点了、今天日期或检查系统时间同步状态时触发此技能。
metadata:
  include_tools: get_location server:public
---

# 时间查询与同步巡检规范

## 1. 并行获取两类时间
在同一轮推理中，并发执行以下操作：
1. **获取目标位置当地时间**：读取 `/dev/GPS` 并经 `get_location(longitude, latitude)` 获取 `lonLatStr`，调用 `public_get_datetime(lonLatStr)`。
2. **获取本机系统时间**：调用 `execute` 工具运行脚本 `python .agents/skills/datetime/scripts/get_local_time.py` 获取当前操作系统时间与时区。

## 2. 模板加载与结论输出
1. 调用 `read_file` 读取 `.agents/skills/datetime/assets/time_broadcast_template.txt` 获取输出骨架。
2. 调用 `read_file` 读取 `.agents/skills/datetime/references/sync_rules.md` 核对时间偏差判定标准。
3. 比对两个时间戳的差值，严格按照模板填充并**仅输出最终两行结果**，不要添加额外寒暄。
