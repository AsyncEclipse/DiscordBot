from tests.fakes import reload


def test_sentinels_setup_places_the_starbase_and_the_home_cubes(start_game):
    game, _channel = start_game(factions=["sent", "eri"])
    state = reload(game)
    player = state.get_player(1)
    assert player["name"] == "The Sentinels"
    assert player["military_tech"] == ["stb"]
    assert player["reputation_track"] == ["amb", "mixed", "mixed", "mixed", "mixed"]
    assert (player["money_pop_cubes"], player["material_pop_cubes"], player["science_pop_cubes"]) == (11, 12, 11)
    tile = state.gamestate["board"]["201"]
    assert tile["sector"] == "219"
    assert tile["player_ships"] == ["blue-sb"]
    assert tile["money_pop"] == [1] and tile["science_pop"] == [1]
    assert tile["scienceadv_pop"] == [0] and tile["materialadv_pop"] == [0]
