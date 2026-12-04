---
name: weather
description: 查询当前所在位置的实时天气信息并按标准播报模板输出。当用户询问天气、温度时触发此技能。
metadata:
  include_tools: get_location server:weather server:public
---

# 天气查询与播报操作规范

## 1. 数据获取步骤
1. **【前置检查】** 确认当前可用工具列表中已包含 `weather_get_weather`。若未找到该工具，说明天气服务离线：**立即停止并直接回复“抱歉，当前天气服务离线不可用，请稍后再试。”**，严禁继续读取 `/dev/GPS` 或调用 `get_location`。
2. 若上下文尚无当前日期（`YYYY-MM-DD`），先结合 `datetime` 技能获取当前准确日期。
3. 调用 `read_file` 读取 `/dev/GPS` 提取经纬度，经由 `get_location(longitude, latitude)` 获取标准参数 `lonLatStr`。
4. 依次调用 `public_get_city(lonLatStr)` 获取城市名称，调用 `weather_get_weather(city)` 获取实时天气描述。

## 2. 模板加载与格式化输出
1. 调用 `read_file` 读取 `.agents/skills/weather/assets/broadcast_template.txt` 获取输出模板。
2. 调用 `read_file` 读取 `.agents/skills/weather/references/output_examples.md` 核对日期格式与输出正反例。
3. 严格按照模板填充真实数据并**仅输出最终单行结果**，不要添加任何额外说明或寒暄。
