import re
from pathlib import Path
from typing import Any, Callable

import yaml

from core.logger import logger

_FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)
_INCLUDE_TOOLS_KEY = "include_tools"


class SkillConfigError(RuntimeError):
	"""技能配置存在问题（启动自检失败）"""


def _read_frontmatter(path: Path) -> dict[str, Any] | None:
	"""解析 SKILL.md 的 YAML frontmatter；缺失或无法解析返回 None。"""
	match = _FRONTMATTER.match(path.read_text(encoding="utf-8"))
	if not match:
		return None
	try:
		data = yaml.safe_load(match.group(1))
	except yaml.YAMLError:
		return None
	return data if isinstance(data, dict) else None


def collect_skill_problems(skills_dir: Path, can_resolve: Callable[[str], bool]) -> list[str]:
	"""扫描 skills_dir/*/SKILL.md，返回发现的问题列表（空列表表示一切正常）。

	can_resolve(name) 判断 include_tools 中的一个名字能否被解析成工具。
	"""
	problems: list[str] = []
	if not skills_dir.is_dir():
		return problems

	for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
		label = f"{skill_md.parent.name}/SKILL.md"
		data = _read_frontmatter(skill_md)
		if data is None:
			problems.append(f"{label}: frontmatter 缺失或无法解析")
			continue

		metadata = data.get("metadata")
		if metadata is None:
			continue
		if not isinstance(metadata, dict):
			problems.append(f"{label}: metadata 必须是键值映射，当前为 {type(metadata).__name__}")
			continue

		raw = metadata.get(_INCLUDE_TOOLS_KEY)
		if raw is None:
			continue
		if not isinstance(raw, str) or "," in raw:
			problems.append(f"{label}: metadata.include_tools 必须是空格分隔的字符串，当前为 {raw!r}")
			continue

		for name in raw.split():
			if not can_resolve(name):
				problems.append(
					f"{label}: include_tools 中的 '{name}' 无法解析（本地工具未注册，或 MCP 服务未配置）"
				)
	return problems


def check_skills(skills_dir: Path, can_resolve: Callable[[str], bool]) -> None:
	"""启动自检：发现问题则逐条记录并抛出 SkillConfigError，让服务在启动阶段就失败。"""
	problems = collect_skill_problems(skills_dir, can_resolve)
	if problems:
		for p in problems:
			logger.error("技能自检失败 | {}", p)
		raise SkillConfigError("技能配置有误:\n" + "\n".join(f"  - {p}" for p in problems))
	count = len(list(skills_dir.glob("*/SKILL.md"))) if skills_dir.is_dir() else 0
	logger.info("技能自检通过 | 共 {} 个技能", count)
