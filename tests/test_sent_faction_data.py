import json
from pathlib import Path

from PIL import Image

from helpers.ShipHelper import PlayerShip
from tests.fakes import FACTIONS, player_stats

ART = Path("images/resources/components")


def test_sentinels_faction_stats_match_printed_card_and_board():
    sent = FACTIONS["sent"]
    assert sent["name"] == "The Sentinels"
    assert sent["artwork"] == "sentinels"
    assert sent["community"] is True and sent["portrait_image"] is True
    assert sent["abilities"] == ["mobile_monasteries", "favour_of_the_fates"]
    assert (sent["materials"], sent["science"], sent["money"]) == (3, 3, 3)
    assert (sent["colony_ships"], sent["base_colony_ships"]) == (3, 3)
    assert sent["home_planet"] == "219"
    assert sent["starting_ships"] == ["sb"]
    assert (sent["military_tech"], sent["grid_tech"], sent["nano_tech"]) == (["stb"], [], [])
    assert [sent[key] for key in ("explore_apt", "research_apt", "upgrade_apt",
                                  "build_apt", "move_apt", "influence_apt")] == [1, 1, 2, 2, 2, 2]
    assert sent["trade_value"] == 3 and sent["influence_discs"] == 12
    assert sent.get("influence_colony_ships", 2) == 2
    # the board's top frame is the ambassador-only notch; the other four are mixed shields
    assert sent["reputation_track"] == ["amb", "mixed", "mixed", "mixed", "mixed"]
    assert sent.get("reputation_only_slots", []) == []
    # the home sector places a cube on its plain science and money squares only
    assert (sent["money_pop_cubes"], sent["material_pop_cubes"], sent["science_pop_cubes"]) == (11, 12, 11)
    assert [sent[key] for key in ("cost_orbital", "cost_monolith", "cost_interceptor",
                                  "cost_cruiser", "cost_dread", "cost_starbase")] == [4, 10, 3, 5, 8, 3]
    # the starting Starbase is placed by setup, so one fewer than the physical four
    assert sent["ship_stock"] == [8, 4, 2, 3]


def test_sentinels_ships_are_standard_and_the_starbase_has_a_move_of_one():
    sent = player_stats("sent")
    assert sent["interceptor_parts"] == ["ioc", "nus", "nud", "empty"]
    assert sent["cruiser_parts"] == ["elc", "ioc", "empty", "nus", "hul", "nud"]
    assert sent["dread_parts"] == ["elc", "ioc", "ioc", "empty", "nus", "hul", "hul", "nud"]
    assert sent["starbase_parts"] == ["elc", "ioc", "hul", "empty", "hul"]
    starbase = PlayerShip(sent, "starbase")
    assert starbase.getRange() == 1 and starbase.check_valid_ship()
    assert PlayerShip(sent, "cruiser").getRange() == 1
    # a drive part would take the Starbase past its printed Move of 1
    sent["starbase_parts"] = ["elc", "ioc", "hul", "nud", "hul"]
    assert not PlayerShip(sent, "starbase").check_valid_ship()
    # nobody else's Starbase gained a Move
    assert PlayerShip(player_stats("hyd"), "starbase").getRange() == 0


def test_sentinels_home_sector_data():
    sector = json.load(open("data/sectors.json"))["219"]
    assert sector["name"] == "Galedon" and sector["type"] == "home"
    assert (sector["ring"], sector["vp"], sector["artifact"]) == (2, 3, 1)
    assert sector["wormholes"] == [0, 1, 3, 4]
    assert sector["money_pop"] == [1] and sector["science_pop"] == [1]
    assert sector["scienceadv_pop"] == [0] and sector["materialadv_pop"] == [0]
    assert sector["material_pop"] == []
    for key, point in sector.items():
        if key.endswith("_snap") and point:
            assert 0 <= point[0] <= 1024 and 0 <= point[1] <= 890, key


def test_sentinels_artwork_exists_at_the_sizes_the_game_uses():
    for name in ("219", "numberless/219"):
        with Image.open(f"images/resources/hexes/{name}.png") as tile:
            assert tile.size == (1024, 890) and tile.mode == "RGBA"
            assert tile.getpixel((0, 0))[3] == 0 and tile.getpixel((512, 445))[3] == 255
    for name, size in (("factions/sentinels_ambassador.png", (512, 512)),
                       ("layouts/factionImages/sentinels_image.png", (512, 512)),
                       ("layouts/faction_titles/name_trade_sentinels.png", (1186, 177)),
                       ("layouts/blueprints/classes/sentinels_interceptor_class.png", (300, 115)),
                       ("layouts/blueprints/classes/sentinels_cruiser_class.png", (300, 115)),
                       ("layouts/blueprints/classes/sentinels_dreadnought_class.png", (315, 148)),
                       ("layouts/blueprints/classes/sentinels_starbase_class.png", (300, 115))):
        with Image.open(ART / name) as image:
            assert image.size == size, name
    assert (ART / "factions/sentinels_board.png").exists()
    assert (ART / "factions/sentinels_info.png").exists()
