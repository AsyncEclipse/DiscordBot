import json
from pathlib import Path

import pytest

from helpers.ShipHelper import PlayerShip
from tests.fakes import FACTIONS, player_stats


def test_swarm_faction_stats_match_printed_card():
    swa = FACTIONS["swa"]
    assert swa["name"] == "The Swarm"
    assert swa["artwork"] == "swarm"
    assert swa["setup_color"] == "green"
    assert swa["community"] is True
    assert swa["abilities"] == ["larval_hive", "swarm_moves", "kill_em_all", "gnats"]
    assert (swa["materials"], swa["science"], swa["money"]) == (2, 3, 3)
    # four on the card, plus the one the starting Orbital cube spends (as the Exiles do)
    assert (swa["colony_ships"], swa["base_colony_ships"]) == (5, 4)
    assert swa["home_planet"] == "258"
    assert swa["starting_ships"] == ["orb", "int"]
    assert (swa["military_tech"], swa["grid_tech"], swa["nano_tech"]) == ([], [], ["orb"])
    assert [swa[key] for key in ("explore_apt", "research_apt", "upgrade_apt",
                                 "build_apt", "move_apt", "influence_apt")] == [1, 1, 2, 2, 3, 2]
    assert swa["trade_value"] == 3
    assert swa["influence_discs"] == 12
    assert swa["reputation_track"] == ["mixed", "rep", "rep", "rep"]
    assert swa["reputation_only_slots"] == [1, 2, 3]
    # 12 per track, minus the material cube setup places; the Orbital's gold cube is placed pre-game
    assert (swa["money_pop_cubes"], swa["material_pop_cubes"], swa["science_pop_cubes"]) == (12, 11, 12)
    assert [swa[key] for key in ("cost_orbital", "cost_monolith", "cost_interceptor",
                                 "cost_cruiser", "cost_dread", "cost_starbase")] == [3, 10, 1, 3, 6, 3]
    # 12 / 6 / 3 / 6 on the card, minus the Interceptor setup places
    assert swa["ship_stock"] == [11, 6, 3, 6]
    assert swa["tech_track"] == [-8, -6, -4, -3, -2, -1, 0, 0]


def test_swarm_blueprints_and_base_stats():
    swa = FACTIONS["swa"]
    assert swa["interceptor_parts"] == ["ioc", "nud"]
    # one cell per printed part rectangle: 2 / 5 / 7 / 4, no extra empty slot
    assert swa["cruiser_parts"] == ["elc", "ioc", "nus", "hul", "nud"]
    assert swa["dread_parts"] == ["elc", "ioc", "ioc", "nus", "hul", "hul", "nud"]
    assert swa["starbase_parts"] == ["elc", "ioc", "hul", "hul"]
    for ship in ("interceptor", "cruiser", "dread", "starbase"):
        assert len(swa["blueprint_slots"][ship]) == len(swa[f"{ship}_parts"])
    assert [swa[key] for key in ("base_interceptor_speed", "base_cruiser_speed",
                                 "base_dread_speed", "base_starbase_speed")] == [0, 1, 0, 2]
    assert [swa[key] for key in ("base_interceptor_nrg", "base_cruiser_nrg",
                                 "base_dread_nrg", "base_starbase_nrg")] == [4, 0, 0, 3]


def test_swarm_starting_tech_is_the_orbital():
    with open("data/techs.json") as f:
        techs = json.load(f)
    assert techs["orb"]["track"] == "nano"


def test_swarm_part_icons_exist():
    for part in ("ion_cannon", "nuclear_drive", "electron_computer", "nuclear_source", "hull"):
        assert Path(f"images/resources/components/upgrades/{part}.png").is_file(), part


@pytest.mark.parametrize("ship,expected", [
    # hull, energy left, range, computer, initiative (base + Nuclear Drive), cost
    ("interceptor", (0, 2, 1, 0, 1, 1)),
    ("cruiser", (1, 1, 1, 1, 2, 3)),
    ("dread", (2, 0, 1, 1, 1, 6)),
    ("starbase", (2, 2, 0, 1, 2, 3)),
])
def test_swarm_ship_stats(ship, expected):
    model = PlayerShip(player_stats("swa"), ship)
    assert (model.hull, model.energy, model.range, model.computer, model.speed, model.cost) == expected
