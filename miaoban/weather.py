"""查天氣：中央氣象署開放資料「一般天氣預報－今明 36 小時」（資料編號 F-C0032-001）。

需要在 .env 設定 CWA_API_KEY（免費申請）。沒有設定或查詢失敗時回傳說明文字，不會當掉。
"""
import os

import requests

API_URL = "https://opendata.cwa.gov.tw/api/v1/rest/datastore/F-C0032-001"

# 允許查詢的縣市（白名單）。AI 給的縣市不在這裡就拒絕。
CITIES = [
    "臺北市", "新北市", "桃園市", "臺中市", "臺南市", "高雄市", "基隆市", "新竹市",
    "嘉義市", "新竹縣", "苗栗縣", "彰化縣", "南投縣", "雲林縣", "嘉義縣", "屏東縣",
    "宜蘭縣", "花蓮縣", "臺東縣", "澎湖縣", "金門縣", "連江縣",
]


def normalize_city(city) -> str:
    """把「台北市」改成氣象署用的「臺北市」；只說「台北」「花蓮」也補成完整名稱。"""
    if not isinstance(city, str):
        return ""
    city = city.strip().replace("台", "臺")
    if city in CITIES:
        return city
    # 少了「市」或「縣」：只有剛好對到一個縣市時才補上（新竹、嘉義有市也有縣，不猜）
    matches = [full for full in CITIES if full[:-1] == city]
    return matches[0] if len(matches) == 1 else city


def parse_forecast(payload: dict, city: str) -> str:
    """從氣象署回傳的資料中取出最近一個時段的預報，組成一句話。"""
    location = payload["records"]["location"][0]
    values = {}
    for element in location["weatherElement"]:
        values[element["elementName"]] = element["time"][0]["parameter"]["parameterName"]
    return (f"{city}：{values['Wx']}，降雨機率 {values['PoP']}%，"
            f"氣溫 {values['MinT']}–{values['MaxT']} 度")


def get_weather(city: str) -> str:
    city = normalize_city(city)
    if city not in CITIES:
        return "不支援這個縣市"
    key = os.getenv("CWA_API_KEY", "").strip()
    if not key:
        return "還沒有設定氣象署授權碼（CWA_API_KEY），無法查天氣"
    try:
        response = requests.get(
            API_URL, params={"Authorization": key, "locationName": city}, timeout=8)
        response.raise_for_status()
        return parse_forecast(response.json(), city)
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
        return "天氣查詢失敗，請稍後再試"
