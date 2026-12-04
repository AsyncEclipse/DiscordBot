import asyncio
from urllib.parse import parse_qs, urlparse

from commands.luminary_commands import LuminaryCommands, find_player
from helpers.Luminary import (BASE_URL, antimatter_splitter, battle_url,
                              blueprint_fleet, npc_fleet, npc_name, ship_stats)
from tests.fakes import FakeInteraction, player_stats

DRE_INTERCEPTOR = {"hull": 0, "comp": 0, "shield": 0, "init": 2, "heal": 0,
                   "rift": 0, "ion": 1, "plasma": 0, "soliton": 0, "antimatter": 0,
                   "ion-m": 0, "plasma-m": 0, "soliton-m": 0, "antimatter-m": 0}


def test_blueprint_fleet_keeps_every_blueprint_visible():
    player = player_stats("dre", color="brown")
    player["cruiser_parts"][2] = "iod"
    fleet = dict((preset, (count, stats))
                 for preset, count, stats in blueprint_fleet(player))
    assert all(count == 1 for count, _ in fleet.values())
    assert fleet["cruiser"][1]["init"] == 4  # base 0 + nuclear drive 1 + ion disruptor 3
    assert fleet["cruiser"][1]["ion"] == 2
    assert fleet["dreadnought"][1]["hull"] == 2
    assert "orbital" not in fleet


def test_ship_stats_follow_the_players_blueprint():
    player = player_stats("dre")
    assert ship_stats(player, "interceptor") == DRE_INTERCEPTOR
    cruiser = ship_stats(player, "cruiser")
    assert (cruiser["hull"], cruiser["comp"], cruiser["init"], cruiser["ion"]) == (1, 1, 1, 1)


def test_npc_variants_come_from_the_game_settings():
    assert npc_fleet({"anc_type": "wa"}, "anc") == [("ancient-wa", 2, None)]
    assert npc_name({"anc_type": "wa"}, "anc") == "Ancient (WA)"
    assert npc_fleet({"advanced_ai": True}, "grd") == [("guardian-adv", 1, None)]
    assert npc_name({"gcds_type": "normal"}, "gcds") == "GCDS"


def test_antimatter_splitter_reads_every_tech_tray():
    assert not antimatter_splitter(player_stats("hyd"))
    assert antimatter_splitter(player_stats("hyd", nano_tech=["ans"]))
    assert not antimatter_splitter(player_stats("hyd", military_tech=["plc"]))


def test_battle_url_encodes_both_fleets_and_drops_stock_stats():
    url = battle_url([("ancient-wa", 2, None)],
                     [("cruiser", 2, {"hull": 1, "comp": 1, "shield": 0, "init": 3,
                                      "heal": 0, "rift": 0, "ion": 1, "plasma": 0,
                                      "soliton": 0, "antimatter": 0, "ion-m": 0,
                                      "plasma-m": 0, "soliton-m": 0,
                                      "antimatter-m": 0})],
                     attacker_splitter=True)
    assert url.startswith(BASE_URL + "?")
    query = parse_qs(urlparse(url).query)
    assert query["v"] == ["2"]
    assert query["d.ancient-wa"] == ["2"]
    assert query["a.cruiser"] == ["2"]
    assert query["a.cruiser.init"] == ["3"]
    assert "a.cruiser.hull" not in query
    assert "a.cruiser.ion" not in query
    assert query["a.ams"] == ["1"]


def test_find_player_accepts_mentions_and_usernames():
    game = type("Game", (), {"gamestate": {"players": {
        "123456789": {"username": "Mihai", "name": "The Wulfen", "color": "brown"},
    }}})()
    for value in ("<@123456789>", "123456789", "Mihai"):
        assert find_player(game, value)["username"] == "Mihai"
    assert find_player(game, "nobody") is None


def test_compute_sends_the_link_in_private(make_game, monkeypatch):
    game = make_game({
        "anc_type": "wa",
        "players": {"1": player_stats("dre", color="brown", username="Mihai"),
                    "2": player_stats("hyd", color="blue", username="Opponent")},
        "board": {"237": {"player_ships": ["brown-int", "brown-cru"],
                          "owner": "brown"}},
    })
    monkeypatch.setattr("commands.luminary_commands.GamestateHelper", lambda channel: game)
    interaction = FakeInteraction(user_id=1)
    cog = LuminaryCommands(None)
    asyncio.run(cog.compute.callback(cog, interaction, "ancient"))

    content, kwargs = interaction.response.sent[0]
    assert kwargs["ephemeral"] is True
    assert "Mihai vs Ancient (WA)" in content
    query = parse_qs(urlparse(content.split()[-1]).query)
    assert query["d.ancient-wa"] == ["2"]
    assert query["a.interceptor"] == ["1"]
    assert query["a.cruiser"] == ["1"]
