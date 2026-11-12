"""狀態機的測試。"""
import random

import pytest

from miaoban import state_machine as sm
from miaoban.needs import Needs


@pytest.mark.parametrize("current", sm.ALL_STATES)
@pytest.mark.parametrize("focusing", [True, False])
def test_low_energy_always_sleeps(current, focusing):
    # 計畫書：「精力低於 20 一定進入睡覺」，不論原本狀態、是否專注、肚子餓不餓
    needs = Needs(fullness=0, mood=0, energy=19)
    for seed in range(20):
        assert sm.next_state(current, needs, focusing, random.Random(seed)) == sm.SLEEP


def test_keeps_sleeping_until_rested():
    needs = Needs(energy=40)
    assert sm.next_state(sm.SLEEP, needs, False, random.Random(0)) == sm.SLEEP


def test_wakes_up_when_rested():
    needs = Needs(energy=60)
    assert sm.next_state(sm.SLEEP, needs, False, random.Random(0)) != sm.SLEEP


def test_stays_quiet_while_user_is_focusing():
    # 專注中即使餓了、心情差，也不吵使用者、不走動
    needs = Needs(fullness=10, mood=10, energy=80)
    for seed in range(20):
        assert sm.next_state(sm.WALK, needs, True, random.Random(seed)) == sm.IDLE


def test_hungry_before_beg():
    needs = Needs(fullness=10, mood=10, energy=80)
    assert sm.next_state(sm.IDLE, needs, False, random.Random(0)) == sm.HUNGRY


def test_beg_when_mood_low():
    needs = Needs(fullness=80, mood=10, energy=80)
    assert sm.next_state(sm.IDLE, needs, False, random.Random(0)) == sm.BEG


def test_healthy_cat_only_idles_or_walks():
    needs = Needs(fullness=80, mood=80, energy=80)
    seen = {sm.next_state(sm.IDLE, needs, False, random.Random(seed)) for seed in range(200)}
    assert seen == {sm.IDLE, sm.WALK}
