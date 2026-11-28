import pytest

from helpers.ShipHelper import PlayerShip
from tests.fakes import FACTIONS, player_stats


def test_dread_armada_faction_stats_match_printed_card():
    dre = FACTIONS["dre"]
    assert dre["name"] == "Dread Armada"
    assert dre["artwork"] == "dread"
    assert dre["setup_color"] == "red"
    assert dre["community"] is True
    assert dre["abilities"] == ["call_to_arms", "bloodlust", "armada_orders"]
    assert dre["call_to_arms_materials"] == {"int": 1, "cru": 2, "drd": 3}
    assert (dre["materials"], dre["science"], dre["money"]) == (3, 3, 2)
    assert (dre["colony_ships"], dre["base_colony_ships"]) == (3, 3)
    assert dre["home_planet"] == "237"
    assert dre["starting_ships"] == ["cru"]
    assert (dre["military_tech"], dre["grid_tech"], dre["nano_tech"]) == (["plc"], [], [])
    assert [dre[key] for key in ("explore_apt", "research_apt", "upgrade_apt",
                                 "build_apt", "move_apt", "influence_apt")] == [1, 1, 3, 3, 3, 2]
    assert dre["trade_value"] == 3
    assert dre["influence_discs"] == 12
    assert "influence_colony_ships" not in dre  # default of 2
    assert dre["reputation_track"] == ["mixed", "mixed", "rep", "rep", "rep"]
    assert dre["reputation_only_slots"] == [2, 3, 4]
    assert (dre["money_pop_cubes"], dre["material_pop_cubes"], dre["science_pop_cubes"]) == (11, 11, 12)
    assert [dre[key] for key in ("cost_orbital", "cost_monolith", "cost_interceptor",
                                 "cost_cruiser", "cost_dread", "cost_starbase")] == [4, 10, 2, 4, 8, 2]
    # Eight interceptors are still in the box: the Cruiser starts in place of the default Interceptor.
    assert dre["ship_stock"] == [8, 3, 2, 4]


def test_dread_armada_blueprints_and_ship_speeds():
    dre = FACTIONS["dre"]
    assert dre["interceptor_parts"] == ["ioc", "nus", "nud", "empty"]
    assert dre["cruiser_parts"] == ["elc", "ioc", "empty", "nus", "hul", "nud"]
    assert dre["dread_parts"] == ["elc", "ioc", "ioc", "empty", "nus", "hul", "hul", "nud"]
    assert dre["starbase_parts"] == ["elc", "ioc", "hul", "empty", "hul"]
    assert [dre[key] for key in ("base_interceptor_speed", "base_cruiser_speed",
                                 "base_dread_speed", "base_starbase_speed")] == [1, 0, 0, 3]
    assert [dre[key] for key in ("base_interceptor_nrg", "base_cruiser_nrg",
                                 "base_dread_nrg", "base_starbase_nrg")] == [-1, -1, 0, 2]


@pytest.mark.parametrize("ship,expected", [
    ("interceptor", (0, 0, 1, 0, 2, 2)),
    ("cruiser", (1, 0, 1, 1, 1, 4)),
    ("dread", (2, 0, 1, 1, 1, 8)),
    ("starbase", (2, 1, 0, 1, 3, 2)),
])
def test_dread_armada_ship_stats(ship, expected):
    model = PlayerShip(player_stats("dre"), ship)
    assert (model.hull, model.energy, model.range, model.computer, model.speed, model.cost) == expected
