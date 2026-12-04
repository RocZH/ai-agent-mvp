from types import SimpleNamespace

import pytest

from core.hitl import (
	HITL_RULES,
	REJECT_MESSAGE,
	approve_decision,
	build_resume_command,
	extract_action_requests,
	reject_decision,
)


def test_no_interrupt_returns_none():
	assert extract_action_requests({"messages": []}) is None


def test_extracts_action_requests_from_first_interrupt():
	actions = [{"name": "get_location", "args": {"longitude": 1, "latitude": 2}}]
	result = {"__interrupt__": [SimpleNamespace(value={"action_requests": actions})]}
	assert extract_action_requests(result) == actions


def test_interrupt_without_action_requests_returns_empty_list():
	result = {"__interrupt__": [SimpleNamespace(value={})]}
	assert extract_action_requests(result) == []


def test_decisions():
	assert approve_decision() == {"type": "approve"}
	assert reject_decision("get_location") == {"type": "reject", "message": REJECT_MESSAGE}


def test_resume_command_requires_aligned_decisions():
	actions = [{"name": "a"}, {"name": "b"}]
	cmd = build_resume_command(actions, [approve_decision(), reject_decision("b")])
	assert cmd.resume == {"decisions": [{"type": "approve"}, {"type": "reject", "message": REJECT_MESSAGE}]}
	with pytest.raises(ValueError):
		build_resume_command(actions, [approve_decision()])


def test_hitl_rules_guard_get_location():
	assert HITL_RULES == {"get_location": {"allowed_decisions": ["approve", "edit", "reject"]}}
