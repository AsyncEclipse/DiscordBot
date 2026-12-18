import json
import os

from PIL import Image

from helpers import FactionData
from helpers.ShipHelper import PlayerShip
from tests.fakes import player_stats

RES = "images/resources/"
ART = RES + "components/"


def row():
    with open("data/factions.json") as f:
        return json.load(f)["hiv"]


def test_hive_data_row():
    r = row()
    assert (r["name"], r["artwork"], r["setup_color"], r["community"]) == ("The Hive", "hive", "pink", True)
    assert set(r["abilities"]) == {"queen", "hive_mind", "symbiotes", "harvest"}
    assert r["starting_ships"] == ["sb"] and r["military_tech"] == ["neb"]
    assert (r["colony_ships"], r["harvest_colony_ships"], r["home_planet"]) == (2, 2, "239")
    assert r["reputation_track"] == ["mixed", "rep", "rep", "rep"]
    assert (r["cost_interceptor"], r["cost_cruiser"], r["cost_dread"], r["cost_starbase"]) == (3, 6, 9, 10)
    assert r["ship_stock"] == [8, 4, 2, 0]
    assert r["starbase_parts"].count("lck") == 5 and len(r["starbase_parts"]) == 9
    assert len(r["blueprint_slots"]["starbase"]) == 9


def test_queen_stats_and_validity():
    player = player_stats("hiv", color="pink")
    queen = PlayerShip(player, "starbase")
    assert (queen.hull, queen.speed, queen.cost) == (0, 1, 10)  # her printed drive gives range 1
    assert queen.check_valid_ship()
    assert FactionData.mobile_starbase(player)
    assert not FactionData.mobile_starbase(player_stats("hyd", color="blue"))


def test_home_sector():
    with open("data/sectors.json") as f:
        s = json.load(f)["239"]
    assert (s["type"], s["vp"], s["artifact"], s["wormholes"]) == ("home", 3, 1, [0, 1, 3, 4])
    for p in (RES + "hexes/239.png", RES + "hexes/numberless/239.png"):
        with Image.open(p) as tile:
            assert tile.size == (1024, 890) and tile.getpixel((0, 0))[3] == 0


def test_artwork_files_exist_and_sizes():
    names = ["factions/hive_board.png", "factions/hive_info.png", "factions/hive_ambassador.png",
             "layouts/factionImages/hive_image.png", "layouts/faction_titles/name_trade_hive.png",
             "all_boards/hive_trophy.png", "upgrades/locked.png"]
    names += [f"layouts/blueprints/classes/hive_{c}_class.png"
              for c in ("interceptor", "cruiser", "dreadnought", "starbase")]
    for n in names:
        assert os.path.exists(ART + n), n
    with Image.open(ART + "factions/hive_info.png") as im:
        assert im.size[0] == 1855
    with Image.open(ART + "factions/hive_ambassador.png") as im:
        assert im.size == (512, 512)


def test_in_setup_choices():
    with open("commands/setup_commands.py") as f:
        assert 'Choice(name="The Hive", value="hiv")' in f.read()
