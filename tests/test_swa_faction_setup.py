from tests.fakes import reload


def test_swarm_setup_loads_its_data(start_game):
    game, _channel = start_game(factions=["swa", "eri"])
    state = reload(game)
    player = state.get_player(1)
    assert player["name"].startswith("The Swarm")
    assert player["home_planet"] == "258"
    assert player["nano_tech"] == ["orb"]
    assert player["interceptor_parts"] == ["ioc", "nud"]
    tile = state.gamestate["board"]["201"]
    assert tile["sector"] == "258"
    assert tile["material_pop"] == [1] and tile["money_pop"] == []
    assert tile["player_ships"] == ["blue-orb", "blue-int"]
    assert (player["money_pop_cubes"], player["material_pop_cubes"], player["science_pop_cubes"]) == (12, 11, 12)
    assert player["colony_ships"] == 5
