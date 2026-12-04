import json
from unittest.mock import AsyncMock, MagicMock

from adapters.feishu.client import FeishuMessenger


async def test_feishu_messenger_send_text_and_card():
	messenger = FeishuMessenger("cli_test_id", "test_secret")

	mock_resp_ok = MagicMock()
	mock_resp_ok.success.return_value = True
	mock_acreate = AsyncMock(return_value=mock_resp_ok)
	messenger._client.im.v1.message.acreate = mock_acreate

	# 1. 验证普通文本发送参数拼装
	await messenger.send_text("chat-123", "你好，成都市")
	req_text = mock_acreate.call_args_list[0].args[0]
	assert req_text.receive_id_type == "chat_id"
	assert req_text.request_body.receive_id == "chat-123"
	assert req_text.request_body.msg_type == "text"
	assert json.loads(req_text.request_body.content) == {"text": "你好，成都市"}

	# 2. 验证交互卡片发送参数拼装
	sample_card = {"header": {"title": {"tag": "plain_text", "content": "位置授权"}}}
	await messenger.send_card("chat-123", sample_card)
	req_card = mock_acreate.call_args_list[1].args[0]
	assert req_card.request_body.msg_type == "interactive"
	assert json.loads(req_card.request_body.content) == sample_card


async def test_feishu_messenger_handles_api_error():
	messenger = FeishuMessenger("cli_test_id", "test_secret")

	mock_resp_err = MagicMock()
	mock_resp_err.success.return_value = False
	mock_resp_err.code = 99991663
	mock_resp_err.msg = "chat_id invalid"
	messenger._client.im.v1.message.acreate = AsyncMock(return_value=mock_resp_err)

	# 验证接口返回业务错误码时不会抛异常崩溃，而是安全捕获并记录错误日志
	await messenger.send_text("invalid-chat", "测试失败分支")
	messenger._client.im.v1.message.acreate.assert_awaited_once()
