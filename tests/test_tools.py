import pytest
from core.tools import LOCAL_TOOLS_REGISTRY, get_location


def test_local_tools_registry():
	assert "get_location" in LOCAL_TOOLS_REGISTRY
	assert LOCAL_TOOLS_REGISTRY["get_location"] is get_location


def test_get_location_valid():
	res = get_location.invoke({"longitude": 103.9237, "latitude": 30.5744})
	assert res == "103.9237,30.5744"


@pytest.mark.parametrize(
	("lon", "lat"),
	[
		(181.0, 30.5),  # 经度超上限
		(-181.0, 30.5),  # 经度超下限
		(103.9, 91.0),  # 纬度超上限
		(103.9, -91.0),  # 纬度超下限
	],
)
def test_get_location_out_of_range(lon: float, lat: float):
	with pytest.raises(ValueError, match="超出合法范围"):
		get_location.invoke({"longitude": lon, "latitude": lat})
