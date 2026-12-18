"""Pet（整合）、存檔、讀書紀錄的測試。"""
import random
from datetime import date, datetime

from miaoban import state_machine as sm
from miaoban import storage
from miaoban.pet import Pet
from miaoban.stats import StudyLog, save_week_chart
from tests.test_pomodoro import FakeClock


def make_pet(clock=None):
    return Pet(now_fn=clock or FakeClock(), rng=random.Random(1))


def test_finished_pomodoro_is_recorded():
    clock = FakeClock()
    pet = make_pet(clock)
    pet.pomodoro.start(25)
    clock.advance(25 * 60)
    assert pet.tick(1) == "focus_done"
    assert len(pet.log.records) == 1
    assert pet.log.records[0]["minutes"] == 25


def test_stopped_pomodoro_is_not_recorded():
    clock = FakeClock()
    pet = make_pet(clock)
    pet.pomodoro.start(25)
    clock.advance(10 * 60)
    pet.pomodoro.stop()
    clock.advance(60 * 60)
    pet.tick(1)
    assert pet.log.records == []


def test_tired_cat_falls_asleep_on_tick():
    pet = make_pet()
    pet.needs.energy = 5
    pet.tick(5)
    assert pet.state == sm.SLEEP


def test_save_and_reload_applies_offline_time(tmp_path):
    clock = FakeClock()
    pet = make_pet(clock)
    pet.needs.fullness = 50
    pet.user_name = "小明"
    pet.log.add(25, datetime(2026, 11, 12, 10, 0))
    path = tmp_path / "save.json"
    storage.save_json(path, pet.to_dict())

    clock.advance(2 * 3600)  # 關閉兩小時
    reloaded = make_pet(clock)
    reloaded.load_dict(storage.load_json(path))
    assert reloaded.user_name == "小明"
    assert reloaded.sound_on is True
    assert reloaded.needs.fullness == 50 - 2 * 8
    assert reloaded.log.records == pet.log.records


def test_missing_or_broken_save_file_gives_defaults(tmp_path):
    assert storage.load_json(tmp_path / "nothing.json") == {}
    broken = tmp_path / "broken.json"
    broken.write_text("{這不是 JSON", encoding="utf-8")
    assert storage.load_json(broken) == {}
    listfile = tmp_path / "list.json"
    listfile.write_text("[1, 2, 3]", encoding="utf-8")
    assert storage.load_json(listfile) == {}


def test_load_dict_survives_garbage():
    pet = make_pet()
    pet.load_dict({"needs": "壞掉", "user_name": 123, "records": [{"x": 1}, "abc"],
                   "closed_at": "昨天", "sound_on": "關"})
    assert pet.user_name == ""
    assert pet.sound_on is True                    # 看不懂的設定就用預設（開）
    assert pet.log.records == []
    assert 0 <= pet.needs.fullness <= 100


def test_minutes_by_day_fills_empty_days():
    log = StudyLog()
    log.add(25, datetime(2026, 11, 10, 9, 0))
    log.add(25, datetime(2026, 11, 12, 9, 0))
    log.add(40, datetime(2026, 11, 12, 15, 0))
    result = log.minutes_by_day(3, today=date(2026, 11, 12))
    assert result == {"2026-11-10": 25, "2026-11-11": 0, "2026-11-12": 65}
    assert log.count_on(date(2026, 11, 12)) == 2


def test_week_chart_is_saved(tmp_path):
    log = StudyLog()
    log.add(25, datetime(2026, 11, 12, 9, 0))
    path = save_week_chart(log, tmp_path / "week.png", today=date(2026, 11, 12))
    assert path.exists() and path.stat().st_size > 0


def test_sound_setting_is_saved(tmp_path):
    pet = make_pet()
    pet.sound_on = False
    reloaded = make_pet()
    reloaded.load_dict(pet.to_dict())
    assert reloaded.sound_on is False
