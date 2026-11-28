from tests.fakes import reload


def test_dread_armada_setup_loads_its_data(start_game):
    game, _channel = start_game(factions=["dre", "eri"])
    state = reload(game)
    player = state.get_player(1)
    assert player["name"].startswith("Dread Armada")
    assert player["home_planet"] == "237"
    assert player["military_tech"] == ["plc"]
    assert player["cruiser_parts"] == ["elc", "ioc", "empty", "nus", "hul", "nud"]
    tile = state.gamestate["board"]["201"]
    assert tile["sector"] == "237"
    assert tile["money_pop"] == [1] and tile["moneyadv_pop"] == [0]
    assert tile["material_pop"] == [1] and tile["materialadv_pop"] == [0]
    assert tile["player_ships"] == ["blue-cru"]
    assert (player["money_pop_cubes"], player["material_pop_cubes"], player["science_pop_cubes"]) == (11, 11, 12)
