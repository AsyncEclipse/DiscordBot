from helpers import FactionData
from helpers.PlayerHelper import PlayerHelper


def _player(faction, **fields):
    player = {**FactionData.FACTIONS[faction], "player_name": "p",
              "science_pop_cubes": 7, "money_pop_cubes": 7, **fields}
    return PlayerHelper(1, player)


def test_goblin_science_income_uses_its_own_wheel():
    assert _player("gob").science_income() == 7
    assert _player("gob").money_income() == 10


def test_other_factions_keep_the_standard_wheel():
    assert _player("ra").science_income() == 10
