import re
from pathlib import Path

from a2a.types import (
	AgentCapabilities,
	AgentCard,
	AgentInterface,
	AgentSkill,
	HTTPAuthSecurityScheme,
	SecurityScheme,
	SecurityRequirement,
	StringList,
)

from core.config import settings


def build_agent_card(skills_dir: Path) -> AgentCard:
	skills: list[AgentSkill] = []
	for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
		text = skill_md.read_text(encoding="utf-8")
		name_m = re.search(r"^name:\s*(.+)$", text, re.MULTILINE)
		desc_m = re.search(r"^description:\s*(.+)$", text, re.MULTILINE)
		if name_m and desc_m:
			s_name = name_m.group(1).strip()
			skills.append(
				AgentSkill(
					id=s_name,
					name=s_name,
					description=desc_m.group(1).strip(),
					tags=[s_name],
				)
			)

	base_url = f"http://{settings.a2a_server_host}:{settings.a2a_server_port}"
	return AgentCard(
		name="AI Agent MVP",
		description="提供基于设备定位的实时天气播报与系统时间同步巡检服务",
		version="1.0.0",
		supported_interfaces=[
			AgentInterface(
				url=base_url,
				protocol_binding="JSONRPC",
				protocol_version="1.0",
			)
		],
		default_input_modes=["text/plain"],
		default_output_modes=["text/plain"],
		capabilities=AgentCapabilities(streaming=False),
		security_schemes={
			"bearerAuth": SecurityScheme(http_auth_security_scheme=HTTPAuthSecurityScheme(scheme="bearer"))
		},
		security_requirements=[SecurityRequirement(schemes={"bearerAuth": StringList(list=[])})],
		skills=skills,
	)
