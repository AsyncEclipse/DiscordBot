from tests.fakes import reload


def test_spiral_setup_loads_its_data(start_game):
    game, _channel = start_game(factions=["spi", "eri"])
    state = reload(game)
    player = state.get_player(1)
    assert player["name"].startswith("The Spiral")
    assert player["home_planet"] == "257"
    assert player["interceptor_parts"] == ["shp", "nus", "nud", "empty"]
    tile = state.gamestate["board"]["201"]
    assert tile["sector"] == "257"
    assert tile["money_pop"] == [1] and tile["material_pop"] == [1] and tile["science_pop"] == [1]
    assert tile["scienceadv_pop"] == [0]
    assert tile["player_ships"] == ["blue-int"]
    assert (player["money_pop_cubes"], player["material_pop_cubes"], player["science_pop_cubes"]) == (11, 11, 11)
