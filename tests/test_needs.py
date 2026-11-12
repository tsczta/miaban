"""需求數值的測試。期望結果來自計畫書寫下的規則。"""
from miaoban import config
from miaoban.needs import Needs


def test_values_drop_over_time():
    needs = Needs(fullness=80, mood=70, energy=80)
    needs.tick(3600)  # 過一小時
    assert needs.fullness == 80 - config.FULLNESS_DECAY_PER_HOUR
    assert needs.mood == 70 - config.MOOD_DECAY_PER_HOUR
    assert needs.energy == 80 - config.ENERGY_DECAY_PER_HOUR


def test_sleeping_recovers_energy():
    needs = Needs(energy=10)
    needs.tick(3600, sleeping=True)
    assert needs.energy == 10 + config.ENERGY_RECOVER_PER_HOUR


def test_values_never_below_zero_or_above_100():
    needs = Needs(fullness=5, mood=5, energy=95)
    needs.tick(3600 * 100, sleeping=True)
    assert needs.fullness == 0
    assert needs.mood == 0
    assert needs.energy == 100


def test_closed_8_hours_fullness_not_negative():
    # 計畫書：「關閉 8 小時後重開，飽足度不會低於 0」
    needs = Needs(fullness=20)
    needs.apply_offline(8 * 3600)
    assert needs.fullness == 0


def test_offline_time_is_capped():
    a, b = Needs(), Needs()
    a.apply_offline(config.MAX_OFFLINE_HOURS * 3600)
    b.apply_offline(30 * 24 * 3600)  # 關了一個月
    assert a == b


def test_negative_elapsed_time_changes_nothing():
    # 系統時間被往回調時，經過時間會是負的
    needs = Needs()
    needs.apply_offline(-500)
    needs.tick(-10)
    assert needs == Needs()


def test_feed_and_pet():
    needs = Needs(fullness=50, mood=50)
    needs.feed()
    assert needs.fullness == 50 + config.FEED_FULLNESS
    assert needs.mood == 50 + config.FEED_MOOD
    needs.pet()
    assert needs.mood == 50 + config.FEED_MOOD + config.PET_MOOD


def test_feed_cannot_exceed_100():
    needs = Needs(fullness=95)
    needs.feed()
    assert needs.fullness == 100


def test_from_dict_handles_bad_save_data():
    needs = Needs.from_dict({"fullness": "abc", "mood": 999, "energy": None})
    assert needs.fullness == Needs().fullness   # 讀不懂 → 預設值
    assert needs.mood == 100                    # 超過上限 → 100
    assert needs.energy == Needs().energy
