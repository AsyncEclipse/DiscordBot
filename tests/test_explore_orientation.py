"""Exploring a position with no legal rotation must be refused, not crash."""
import pytest
from discord.ui import View
from jproperties import Properties
from PIL import Image

from Buttons.Explore import ExploreButtons
from helpers.DrawHelper import DrawHelper
from helpers.PlayerHelper import PlayerHelper


def test_a_position_with_no_legal_orientation_still_draws():
    # No player tiles, so no rotation ever connects and count stays 1.
    view = View()

    _view, file = DrawHelper({"board": {}}).draw_possible_oritentations(
        "104", "303", [], view, {"color": "blue"})

    assert view.children == []
    assert file.filename == "tile_image.webp"



def test_exploring_a_position_you_are_not_connected_to_is_refused(start_game, press):
    game, channel = start_game()
    blue = game.getPlayerObjectFromColor("blue")
    reachable = ExploreButtons.getTilesToExplore(game, blue)
    position = next(p for p in ("318", "317", "316", "315", "101", "102", "103", "104", "106")
                    if p not in reachable)

    press(channel, 1, f"FCIDblue_exploreTile_{position}")

    sent = [content or "" for content, _kwargs in channel.sent]
    assert any("cannot explore" in content for content in sent)
    assert not any("Tile explored" in content for content in sent)


@pytest.mark.parametrize("own_edge, owns_tech, offered", [
    (True, False, {0}),        # both sides need a wormhole
    (False, False, set()),
    (True, True, set(range(6))),  # one side is enough
    (False, True, {0}),
])
def test_wormhole_generator_applies_to_explore(start_game, monkeypatch, own_edge, owns_tech, offered):
    game, _channel = start_game()
    blue = game.getPlayerObjectFromColor("blue")
    game.gamestate["board"] = {pos: tile for pos, tile in game.gamestate["board"].items()
                               if blue["color"] not in str(tile.get("player_ships"))}
    game.gamestate["board"]["201"] = {"sector": "221", "orientation": 0, "owner": "blue", "player_ships": [],
                                      "wormholes": [0] if own_edge else []}
    if owns_tech:
        blue["nano_tech"].append("wog")
    with open("data/tileAdjacencies.properties", "rb") as f:
        adjacencies = Properties()
        adjacencies.load(f)
    zone = adjacencies["201"].data.split(",")[0]
    assert (zone in ExploreButtons.getTilesToExplore(game, blue)) == (own_edge or owns_tech)

    towards_home = adjacencies[zone].data.split(",").index("201")
    sectors = {"104": {"wormholes": [towards_home], "sector": "104"}}
    monkeypatch.setattr("helpers.DrawHelper.json.load", lambda _file: sectors)
    monkeypatch.setattr(DrawHelper, "base_tile_image_with_rotation_in_context",
                        lambda *args: Image.new("RGBA", (1, 1)))
    view, _file = DrawHelper(game.gamestate).draw_possible_oritentations("104", zone, ["201"], View(), blue)
    assert {int(button.custom_id.rsplit("_", 1)[1]) // 60 for button in view.children} == offered


def test_lyras_first_row_of_shrines_is_a_wormhole_generator():
    assert PlayerHelper.has_wormhole_generator({"shrine_in_storage": [0, 0, 0, 1, 1, 1]})
    assert not PlayerHelper.has_wormhole_generator({"shrine_in_storage": [0, 1, 0, 0, 0, 0]})
