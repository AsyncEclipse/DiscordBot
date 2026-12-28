"""Cubes on later planets, losing the last ship, and a Supernova under an empty Orbital."""
from helpers.PlayerHelper import PlayerHelper
from Buttons.Influence import InfluenceButtons
from tests.fakes import FakeInteraction, offered_ids, reload


def test_a_cube_on_a_later_planet_still_counts(start_game):
    game, _ = start_game()
    game.add_tile("101", 0, "101")
    tile = game.gamestate["board"]["101"]
    tile["money_pop"] = [0, 1]
    assert not game.is_population_gone("101")
    tile["money_pop"] = [0, 0]
    assert game.is_population_gone("101")


def test_elimination_clears_every_cube(start_game, run):
    game, channel = start_game()
    game.add_tile("101", 0, "101")
    game.add_control("red", "101")
    game.gamestate["board"]["101"]["money_pop"] = [1, 1]
    game.update()
    run(InfluenceButtons.eliminatePlayer(game, game.get_player(2), FakeInteraction(channel),
                                         PlayerHelper("2", game.get_player(2)), False))
    assert reload(game).gamestate["board"]["101"]["money_pop"] == [0, 0]


def ready(start_game, press, **stats):
    """Red controls nothing and has no ship on the board, then marks ready for upkeep."""
    game, channel = start_game()
    red = game.getPlayerObjectFromColor("red")
    for pos in red["owned_tiles"][:]:
        game.remove_control("red", pos)
    for tile in game.gamestate["board"].values():
        tile["player_ships"] = [s for s in tile.get("player_ships", []) if not s.startswith("red")]
    game.gamestate["peopleToCheckWith"] = ["blue", "red"]
    game.getPlayerObjectFromColor("red").update(stats)
    game.update()
    press(channel, 2, "readyForUpkeep")
    return offered_ids(FakeInteraction(channel))


def test_losing_the_last_ship_offers_elimination(start_game, press):
    assert "FCIDred_eliminatePlayer" in ready(start_game, press)


def test_a_ship_due_back_from_a_black_hole_prevents_elimination(start_game, press):
    assert "FCIDred_eliminatePlayer" not in ready(start_game, press, blackHoleReturn=["bh_red-int_2"])


def test_a_supernova_can_explode_under_an_orbital_without_a_cube(start_game):
    game, _ = start_game()
    game.add_tile("102", 0, "102")
    tile = game.gamestate["board"]["102"]
    tile["player_ships"] = ["blue-orb"]
    tile.pop("orbital_pop", None)
    game.update()
    reload(game).destroy_ship("blue-orb", "102", "supernova")
