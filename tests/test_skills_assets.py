import re
import subprocess
import sys
from pathlib import Path
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT_DIR / ".agents" / "skills"


def _parse_frontmatter(skill_md_path: Path) -> dict[str, str]:
	"""解析 SKILL.md 顶部的 YAML Frontmatter 元数据键值对"""
	content = skill_md_path.read_text(encoding="utf-8")
	match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
	assert match, f"{skill_md_path} 缺少合法的 YAML Frontmatter (--- ... ---)"

	meta: dict[str, str] = {}
	for line in match.group(1).splitlines():
		if ":" in line:
			k, v = line.split(":", 1)
			meta[k.strip()] = v.strip()
	return meta


@pytest.mark.parametrize(
	("skill_name", "expected_tools"),
	[
		("weather", {"get_location", "server:weather", "server:public"}),
		("datetime", {"get_location", "server:public"}),
	],
)
def test_skill_frontmatter_and_tools(skill_name: str, expected_tools: set[str]):
	# 校验 name、description 长度以及 include_tools 配置是否符合预期
	skill_md = SKILLS_DIR / skill_name / "SKILL.md"
	assert skill_md.is_file(), f"缺少技能入口文件: {skill_md}"

	meta = _parse_frontmatter(skill_md)
	assert meta.get("name") == skill_name
	assert len(meta.get("description", "")) > 10, f"{skill_name} 的 description 过短"

	declared_tools = set(meta.get("include_tools", "").split())
	assert declared_tools == expected_tools, (
		f"{skill_name} 的 include_tools 不匹配: 预期 {expected_tools}, 实际 {declared_tools}"
	)


def test_weather_assets_and_references():
	# 检查 weather 技能的模板与参考文件是否存在，并断言其内部包含了特定的占位符
	tpl = SKILLS_DIR / "weather" / "assets" / "broadcast_template.txt"
	ref = SKILLS_DIR / "weather" / "references" / "output_examples.md"

	assert tpl.is_file()
	assert ref.is_file()

	tpl_text = tpl.read_text(encoding="utf-8")
	for placeholder in ("${YYYY-MM-DD}", "${城市}", "${天气情况}"):
		assert placeholder in tpl_text

	assert len(ref.read_text(encoding="utf-8").strip()) > 0


def test_datetime_assets_references_and_script():
	# 检查 datetime 技能的模板与参考文件是否存在，并断言其内部包含了特定的占位符
	tpl = SKILLS_DIR / "datetime" / "assets" / "time_broadcast_template.txt"
	ref = SKILLS_DIR / "datetime" / "references" / "sync_rules.md"
	script = SKILLS_DIR / "datetime" / "scripts" / "get_local_time.py"

	assert tpl.is_file()
	assert ref.is_file()
	assert script.is_file()

	tpl_text = tpl.read_text(encoding="utf-8")
	for placeholder in ("${local_geo_time}", "${system_time}", "${sync_conclusion}"):
		assert placeholder in tpl_text

	# 使用 subprocess 实际调用 datetime 技能下的脚本（get_local_time.py），验证其退出状态码及输出的时间戳正则格式。
	proc = subprocess.run(
		[sys.executable, str(script)],
		cwd=str(ROOT_DIR),
		capture_output=True,
		text=True,
		check=False,
	)
	assert proc.returncode == 0, f"脚本运行失败: {proc.stderr}"
	output = proc.stdout.strip()
	assert re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} ", output), (
		f"脚本输出时间格式不符合预期: {output!r}"
	)


def test_dev_gps_file():
	# 检查根目录下 dev/GPS 文件的存在性并正则提取合法的经纬度浮点数
	gps_file = ROOT_DIR / "dev" / "GPS"
	assert gps_file.is_file(), "缺少模拟设备定位文件 dev/GPS"

	content = gps_file.read_text(encoding="utf-8")
	nums = re.findall(r"-?\d+\.\d+", content)
	# 确保至少存在两个浮点数
	assert len(nums) >= 2, f"dev/GPS 中未提取到完整的经纬度浮点数: {content!r}"
