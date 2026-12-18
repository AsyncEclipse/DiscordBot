import copy
import json

import pytest

from helpers.GamestateHelper import GamestateHelper
from helpers.PlayerHelper import PlayerHelper


def _stats(faction: str, **overrides):
    with open("data/factions.json", "r") as f:
        stats = dict(json.load(f)[faction])
    stats.update({"player_name": "Tester", "color": "blue", "military_tech": [],
                  "grid_tech": [], "nano_tech": [], "ancient_parts": []})
    stats.update(overrides)
    return stats


def test_ships_with_parts_follows_the_faction():
    assert GamestateHelper.getShipsWithParts(_stats("hyd")) == \
        ["interceptor", "cruiser", "dread", "starbase"]
    assert "dread" not in GamestateHelper.getShipsWithParts(_stats("rho"))
    assert GamestateHelper.getShipsWithParts(_stats("exl"))[-1] == "orb"


def test_available_parts_unlock_from_techs_and_ancient_tiles():
    baseline = PlayerHelper("1", _stats("hyd")).getAvailableShipParts()
    assert {"ioc", "elc", "nud", "hul", "nus", "empty"} <= baseline
    assert "tad" not in baseline

    owned = PlayerHelper("1", _stats("hyd", grid_tech=["tad"], ancient_parts=["hyg"])).getAvailableShipParts()
    assert {"tad", "hyg"} <= owned
    assert baseline <= owned, "a tech must never cost you the parts you already had"



def test_old_exile_part_is_renamed_so_custom_ids_parse():
    stats = _stats("exl")
    stats["orb_parts"] = ["iot_exile", "empty"]
    PlayerHelper("1", stats).renameOldExileParts("orb")
    assert stats["orb_parts"] == ["iotexile", "empty"]


@pytest.mark.parametrize("faction,ship", [("hyd", "interceptor"), ("hiv", "starbase"), ("swa", "cruiser")])
def test_loading_muon_sources_keeps_real_slots_and_part_positions(make_game, faction, ship):
    stats = _stats(faction)
    parts = list(stats[f"{ship}_parts"])
    parts[1] = "empty"
    stats[f"{ship}_parts"] = parts + ["mus", "mus"]
    stats[f"old_{ship}_parts"] = parts + ["mus"]
    expected = copy.deepcopy(stats)
    game = make_game({"players": {"1": stats}, "board": {}})
    assert game.get_player(1) == expected
    game.update()
    assert GamestateHelper(None, game.game_id).get_player(1) == expected


def test_blueprint_growth_adds_slots_before_external_muon_sources():
    stats = _stats("hyd", interceptor_parts=["ioc", "mus"])
    slots = len(_stats("hyd")["interceptor_parts"])
    PlayerHelper.sync_blueprint_slots(stats)
    assert stats["interceptor_parts"] == ["ioc"] + ["empty"] * (slots - 1) + ["mus"]


def test_old_swarm_extra_slot_is_removed_without_counting_muon_sources():
    stats = _stats("swa", interceptor_parts=["empty", "ioc", "nud", "mus"])
    PlayerHelper.sync_blueprint_slots(stats)
    assert stats["interceptor_parts"] == ["ioc", "nud", "mus"]
