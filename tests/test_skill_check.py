import pytest

from core.paths import SKILLS_DIR
from core.skill_check import SkillConfigError, check_skills, collect_skill_problems
from core.tools import LOCAL_TOOLS_REGISTRY

KNOWN = {"get_location", "server:public", "server:weather"}


def _skill(tmp_path, name: str, body: str):
	d = tmp_path / name
	d.mkdir()
	(d / "SKILL.md").write_text(body, encoding="utf-8")


def _fm(meta_lines: str = "") -> str:
	return f"---\nname: x\ndescription: d\n{meta_lines}---\n\n# body\n"


def test_valid_skill_passes(tmp_path):
	_skill(tmp_path, "ok", _fm("metadata:\n  include_tools: get_location server:public\n"))
	assert collect_skill_problems(tmp_path, lambda n: n in KNOWN) == []


def test_skill_without_include_tools_passes(tmp_path):
	_skill(tmp_path, "plain", _fm())
	assert collect_skill_problems(tmp_path, lambda n: n in KNOWN) == []


def test_typo_in_tool_name_is_reported(tmp_path):
	_skill(tmp_path, "bad", _fm("metadata:\n  include_tools: get_locaton server:wether\n"))
	problems = collect_skill_problems(tmp_path, lambda n: n in KNOWN)
	assert len(problems) == 2 and "get_locaton" in problems[0] and "server:wether" in problems[1]


@pytest.mark.parametrize("value", ["a, b", "[a, b]"])
def test_comma_or_list_form_is_reported(tmp_path, value):
	_skill(tmp_path, "bad", _fm(f"metadata:\n  include_tools: {value}\n"))
	problems = collect_skill_problems(tmp_path, lambda n: True)
	assert len(problems) == 1 and "空格分隔" in problems[0]


def test_missing_frontmatter_is_reported(tmp_path):
	_skill(tmp_path, "nofm", "# just markdown\n")
	assert "frontmatter" in collect_skill_problems(tmp_path, lambda n: True)[0]


def test_check_skills_raises_with_all_problems(tmp_path):
	_skill(tmp_path, "bad", _fm("metadata:\n  include_tools: nope\n"))
	with pytest.raises(SkillConfigError, match="nope"):
		check_skills(tmp_path, lambda n: False)


def test_missing_skills_dir_is_not_an_error(tmp_path):
	assert collect_skill_problems(tmp_path / "absent", lambda n: False) == []


def test_repo_skills_include_tools_are_resolvable():
	"""仓库里真实的 .agents/skills：本地工具必须已注册，server:xxx 必须是已知的 MCP 服务名。"""
	known = set(LOCAL_TOOLS_REGISTRY) | {"server:weather", "server:public"}
	assert collect_skill_problems(SKILLS_DIR, lambda n: n in known) == []
