import json

from PIL import Image

from helpers.PlayerHelper import PlayerHelper
from tests.fakes import FACTIONS, player_stats, reload


def test_goblin_faction_stats_match_printed_card():
    gob = FACTIONS["gob"]
    assert gob["name"] == "Goblin Confederacy"
    assert gob["artwork"] == "goblin"
    assert gob["community"] is True
    assert gob["abilities"] == ["buy_one_get_one", "halve_discovery_science", "goblin_weapons", "fragile", "pest"]
    assert (gob["materials"], gob["science"], gob["money"]) == (3, 2, 3)
    assert (gob["colony_ships"], gob["base_colony_ships"]) == (3, 3)
    assert gob["home_planet"] == "249"
    assert (gob["military_tech"], gob["grid_tech"], gob["nano_tech"]) == ([], ["gas"], ["nar"])
    assert [gob[key] for key in ("explore_apt", "research_apt", "upgrade_apt",
                                 "build_apt", "move_apt", "influence_apt")] == [1, 1, 2, 2, 3, 2]
    assert (gob["trade_value"], gob["science_buy_value"]) == (3, 6)
    assert gob["reputation_track"] == ["mixed", "mixed", "mixed", "rep"]
    assert gob["reputation_only_slots"] == [3]
    assert (gob["money_pop_cubes"], gob["material_pop_cubes"], gob["science_pop_cubes"]) == (11, 11, 11)
    # printed cells +1, 0, -1, -2, -3, -5, -7: the standard track with every discount 1 less
    assert gob["tech_track"] == [-7, -5, -3, -2, -1, 0, 1, 0]
    assert [gob[key] for key in ("cost_orbital", "cost_monolith", "cost_interceptor",
                                 "cost_cruiser", "cost_dread", "cost_starbase")] == [4, 10, 2, 4, 7, 2]
    # Interceptors and Starbases have 1 less Initiative (standard 2/1/0/4)
    assert [gob[f"base_{ship}_speed"] for ship in ("interceptor", "cruiser", "dread", "starbase")] == [1, 1, 0, 3]
    assert gob["interceptor_parts"] == ["ioc", "nus", "nud", "empty"]
    assert gob["starbase_parts"] == ["elc", "ioc", "hul", "empty", "hul"]


def test_goblin_home_sector_and_art():
    with open("data/sectors.json") as f:
        sector = json.load(f)["249"]
    assert (sector["name"], sector["type"], sector["vp"], sector["artifact"]) == ("Maglubiyet", "home", 3, 1)
    assert sector["wormholes"] == [0, 1, 3, 4]
    assert (sector["money_pop"], sector["science_pop"], sector["material_pop"]) == ([1], [1], [1])
    assert sector["neutraladv_pop"] == [0] and sector["scienceadv_pop"] == []
    for path, size in (("hexes/249.png", (1024, 890)), ("hexes/numberless/249.png", (1024, 890)),
                       ("components/layouts/factionImages/goblin_image.png", (512, 512)),
                       ("components/layouts/faction_titles/name_trade_goblin.png", (1186, 203)),
                       ("components/layouts/blueprints/classes/goblin_dreadnought_class.png", (315, 148))):
        with Image.open(f"images/resources/{path}") as image:
            assert image.size == size, path
    for ship in ("interceptor", "cruiser", "starbase"):
        with Image.open(f"images/resources/components/layouts/blueprints/classes/goblin_{ship}_class.png") as image:
            assert image.size == (300, 115)
    for name in ("board", "info"):
        assert Image.open(f"images/resources/components/factions/goblin_{name}.png").width > 1000


def test_goblin_setup_loads_its_data(start_game):
    game, _channel = start_game(factions=["gob", "eri"])
    player = reload(game).get_player(1)
    assert player["name"].startswith("Goblin Confederacy")
    assert (player["grid_tech"], player["nano_tech"]) == (["gas"], ["nar"])
    assert player["build_apt"] == 3  # printed 2 plus the starting Nanorobots activation
    tile = reload(game).gamestate["board"]["201"]
    assert tile["sector"] == "249" and tile["player_ships"] == ["blue-int"]
    assert (tile["money_pop"], tile["science_pop"], tile["material_pop"]) == ([1], [1], [1])
    assert tile["neutraladv_pop"] == [0]


def test_goblin_reputation_slot_four_cannot_hold_a_relation():
    player = player_stats("gob")
    assert PlayerHelper.is_reputation_only_slot(player, 3)
    assert PlayerHelper.has_reputation_slot_for_relation(player) is True
    player["reputation_track"] = ["mixed-eri-red", "mixed-hyd-blue", "mixed-dra-green", "rep"]
    assert PlayerHelper.has_reputation_slot_for_relation(player) is False
    # a save from before the track fix still respects the data's reputation-only slot
    player["reputation_track"] = ["mixed-eri-red", "mixed-hyd-blue", "mixed-dra-green", "mixed"]
    assert PlayerHelper.has_reputation_slot_for_relation(player) is False
