from langchain_core.tools import tool

from core.resolver import SkillToolResolver


@tool
def get_location(longitude: float, latitude: float) -> str:
	"""local tool"""
	return f"{longitude},{latitude}"


def _mcp_tool(name: str):
	@tool(name)
	def _t(x: str = "") -> str:
		"""mcp tool"""
		return x

	return _t


def _resolver() -> SkillToolResolver:
	return SkillToolResolver(
		{"get_location": get_location},
		{
			"public": [_mcp_tool("public_get_datetime"), _mcp_tool("public_get_city")],
			"weather": [_mcp_tool("weather_get_weather")],
		},
	)


def test_resolves_local_tool():
	assert _resolver()("get_location", None) == [get_location]


def test_resolves_mcp_group_sorted_by_name():
	names = [t.name for t in _resolver()("server:public", None)]
	assert names == ["public_get_city", "public_get_datetime"]


def test_unknown_names_return_empty():
	r = _resolver()
	assert list(r("nope", None)) == []
	assert list(r("server:missing", None)) == []


def test_can_resolve():
	r = _resolver()
	assert r.can_resolve("get_location")
	assert r.can_resolve("server:public")
	assert not r.can_resolve("nope")
	assert not r.can_resolve("server:missing")


def test_can_resolve_server_that_is_configured_but_currently_empty():
	r = SkillToolResolver({}, {"weather": []})
	assert r.can_resolve("server:weather")  # 已配置，只是暂时不可用
	assert not r.can_resolve("server:wether")  # 拼写错误：根本没配置


def test_empty_server_warns_only_once():
	from core.logger import logger

	msgs: list[str] = []
	sink = logger.add(lambda m: msgs.append(m.record["message"]), level="WARNING")
	try:
		r = SkillToolResolver({}, {"weather": []})
		r("server:weather", None)
		r("server:weather", None)
	finally:
		logger.remove(sink)
	assert len(msgs) == 1 and "weather" in msgs[0]
