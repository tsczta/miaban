"""天氣模組的測試（不連網）。"""
from miaoban import weather

SAMPLE = {"records": {"location": [{"locationName": "臺北市", "weatherElement": [
    {"elementName": "Wx", "time": [{"parameter": {"parameterName": "陰短暫雨"}}]},
    {"elementName": "PoP", "time": [{"parameter": {"parameterName": "70"}}]},
    {"elementName": "MinT", "time": [{"parameter": {"parameterName": "18"}}]},
    {"elementName": "CI", "time": [{"parameter": {"parameterName": "稍有寒意"}}]},
    {"elementName": "MaxT", "time": [{"parameter": {"parameterName": "21"}}]},
]}]}}


def test_parse_forecast():
    text = weather.parse_forecast(SAMPLE, "臺北市")
    assert text == "臺北市：陰短暫雨，降雨機率 70%，氣溫 18–21 度"


def test_normalize_city():
    assert weather.normalize_city(" 台中市 ") == "臺中市"
    assert weather.normalize_city(None) == ""


def test_normalize_city_adds_missing_suffix():
    assert weather.normalize_city("台北") == "臺北市"
    assert weather.normalize_city("花蓮") == "花蓮縣"
    # 新竹、嘉義有市也有縣，不能替使用者猜
    assert weather.normalize_city("新竹") == "新竹"
    assert weather.get_weather("嘉義") == "不支援這個縣市"


def test_unknown_city_is_refused():
    assert weather.get_weather("東京") == "不支援這個縣市"


def test_no_key_gives_message(monkeypatch):
    monkeypatch.setenv("CWA_API_KEY", "")
    assert "授權碼" in weather.get_weather("臺北市")
