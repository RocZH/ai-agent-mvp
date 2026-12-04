import json
from typing import Any
from lark_oapi.event.callback.model.p2_card_action_trigger import P2CardActionTriggerResponse


def build_approval_card(thread_id: str, action_requests: list[dict[str, Any]]) -> dict[str, Any]:
	"""构建带【允许 / 拒绝】按钮的飞书交互式审批卡片"""
	details = "\n".join(
		f"- **{act['name']}**: `{json.dumps(act['args'], ensure_ascii=False)}`"
		for act in action_requests
	)
	count = len(action_requests)

	return {
		"config": {"wide_screen_mode": True},
		"header": {
			"title": {"tag": "plain_text", "content": "📍 位置信息获取授权申请"},
			"template": "orange",
		},
		"elements": [
			{
				"tag": "markdown",
				"content": f"助手正在执行任务，请求执行以下敏感操作（共 {count} 项）：\n{details}",
			},
			{
				"tag": "action",
				"actions": [
					{
						"tag": "button",
						"text": {"tag": "plain_text", "content": "✅ 允许获取"},
						"type": "primary",
						"value": {
							"thread_id": thread_id,
							"decision": "approve",
							"actions": action_requests,
						},
					},
					{
						"tag": "button",
						"text": {"tag": "plain_text", "content": "❌ 拒绝"},
						"type": "danger",
						"value": {
							"thread_id": thread_id,
							"decision": "reject",
							"actions": action_requests,
						},
					},
				],
			},
		],
	}


def build_card_callback_response(choice: str) -> P2CardActionTriggerResponse:
	"""点击卡片按钮后立即更新卡片样式并移除按钮防止重复提交"""
	is_approve = choice == "approve"
	toast_msg = "已授权，正在为您查询..." if is_approve else "已拒绝授权"
	status_text = (
		"✅ **已允许获取位置信息**，助手正在继续处理..."
		if is_approve
		else "❌ **已拒绝位置授权**"
	)

	return P2CardActionTriggerResponse(
		{
			"toast": {"type": "info", "content": toast_msg},
			"card": {
				"type": "raw",
				"data": {
					"header": {
						"title": {"tag": "plain_text", "content": "📍 位置信息获取授权申请"},
						"template": "green" if is_approve else "red",
					},
					"elements": [{"tag": "markdown", "content": status_text}],
				},
			},
		}
	)
