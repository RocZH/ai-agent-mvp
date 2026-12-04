import json
from typing import Any

import lark_oapi as lark
from lark_oapi.api.im.v1 import CreateMessageRequest, CreateMessageRequestBody
from core.logger import logger


class FeishuMessenger:
	"""封装飞书消息与卡片异步发送接口"""

	def __init__(self, app_id: str, app_secret: str) -> None:
		self._client = (
			lark.Client.builder()
			.app_id(app_id)
			.app_secret(app_secret)
			.build()
		)

	async def send_text(self, chat_id: str, text: str) -> None:
		await self._send(chat_id, "text", {"text": text})

	async def send_card(self, chat_id: str, card: dict[str, Any]) -> None:
		await self._send(chat_id, "interactive", card)

	async def _send(self, chat_id: str, msg_type: str, content_obj: dict[str, Any]) -> None:
		req = (
			CreateMessageRequest.builder()
			.receive_id_type("chat_id")
			.request_body(
				CreateMessageRequestBody.builder()
				.receive_id(chat_id)
				.msg_type(msg_type)
				.content(json.dumps(content_obj, ensure_ascii=False))
				.build()
			)
			.build()
		)
		resp = await self._client.im.v1.message.acreate(req)
		if not resp.success():
			logger.error("飞书消息发送失败 | type={} | code={} | msg={}", msg_type, resp.code, resp.msg)
