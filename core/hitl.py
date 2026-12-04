from typing import Any

from langgraph.types import Command

from core.logger import logger

# 敏感工具 HITL 断点配置
HITL_RULES = {
	"get_location": {
		"allowed_decisions": ["approve", "edit", "reject"],
	}
}

# 拒绝授权时回传给模型的提示
REJECT_MESSAGE = "用户拒绝了位置授权，请直接告知用户因未获得位置授权无法查询。"


def extract_action_requests(result: dict[str, Any]) -> list[dict[str, Any]] | None:
	"""从 agent.ainvoke 的结果中提取待审批动作列表。

	未命中 HITL 断点返回 None；命中则返回 action_requests（可能为空列表）。
	"""
	if "__interrupt__" not in result:
		return None
	interrupt_val = result["__interrupt__"][0].value
	# 兼容可能存在多个 interrupt 对象的情况，通常取第一个的 value
	return interrupt_val.get("action_requests", [])


def approve_decision() -> dict[str, Any]:
	return {"type": "approve"}


def reject_decision(tool_name: str) -> dict[str, Any]:
	# tool_name 暂未参与文案选择，保留参数以便后续按工具定制拒绝提示
	return {"type": "reject", "message": REJECT_MESSAGE}


def log_action_request(idx: int, total: int, tool_name: str, tool_args: Any) -> None:
	logger.warning(
		"HITL 断点触发 ({}/{}) | 工具: {} | 参数: {}",
		idx, total, tool_name, tool_args
	)


def log_decision(idx: int, total: int, tool_name: str, decision: dict[str, Any]) -> None:
	logger.info("HITL 人工决策记录 ({}/{}): {} -> {}", idx, total, tool_name, decision["type"])


def build_resume_command(action_requests: list[dict[str, Any]], decisions: list[dict[str, Any]]) -> Command:
	"""构造恢复图执行的 Command；decisions 必须与 action_requests 数量严格对齐。"""
	if len(decisions) != len(action_requests):
		raise ValueError(
			f"decisions 数量 ({len(decisions)}) 与 action_requests 数量 ({len(action_requests)}) 不一致"
		)
	return Command(resume={"decisions": decisions})
