from helpers.PlayerHelper import PlayerHelper
from tests.fakes import buttons, reload


def test_a_cube_whose_track_is_full_goes_to_a_track_of_the_owners_choice(start_game, press):
    game, channel = start_game()
    game.add_tile("205", 0, "001")
    game.gamestate["board"]["205"]["owner"] = "blue"
    game.gamestate["board"]["205"]["science_pop"] = [1]
    game.gamestate["board"]["205"]["money_pop"] = [1, 0]
    game.get_player(1)["owned_tiles"].append("205")
    game.get_player(1)["science_pop_cubes"] = 13
    money, material = game.get_player(1)["money_pop_cubes"], game.get_player(1)["material_pop_cubes"]
    game.update()

    press(channel, 1, "FCIDblue_removeInfluenceStart")
    press(channel, 1, "FCIDblue_removeInfluenceFinish_205_normal")

    assert reload(game).get_player(1)["money_pop_cubes"] == money + 1
    menu = buttons(channel)
    assert "FCIDblue_addCubeToTrack_science" not in menu
    assert "FCIDblue_addCubeToTrack_money" in menu
    press(channel, 1, "FCIDblue_addCubeToTrack_material")
    state = reload(game)
    assert state.get_player(1)["material_pop_cubes"] == material + 1
    assert state.get_player(1)["science_pop_cubes"] == 13


def test_a_graveyard_cube_whose_track_is_full_goes_to_a_track_of_the_owners_choice(start_game):
    game, _ = start_game()
    stats = game.get_player(1)
    stats["science_pop_cubes"] = 13
    stats["graveYard"] = ["science_pop", "money_pop"]
    money = stats["money_pop_cubes"]

    neutrals, orbitals = PlayerHelper(game.get_player_from_color("blue"), stats).upkeep()

    assert (neutrals, orbitals) == (1, 0)
    assert stats["science_pop_cubes"] == 13
    assert stats["money_pop_cubes"] == money + 1


def test_an_orbital_cube_goes_to_any_track_when_money_and_science_are_full(start_game):
    game, _ = start_game()
    stats = game.get_player(1)
    stats["money_pop_cubes"] = stats["science_pop_cubes"] = 13
    stats["graveYard"] = ["orbital_pop"]

    assert PlayerHelper(game.get_player_from_color("blue"), stats).upkeep() == (1, 0)
