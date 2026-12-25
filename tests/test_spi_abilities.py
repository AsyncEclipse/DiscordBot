"""The Spiral: Mind (one tech line, cheapest tech), shift ports and the 2:1 science trade."""
import asyncio
import json
import random

from discord.ui import View

from Buttons.Build import BuildButtons
from Buttons.DiscoveryTile import DiscoveryTileButtons
from Buttons.Draft import DraftButtons
from Buttons.Research import ResearchButtons
from Buttons.Turn import TurnButtons
from Buttons.Upgrade import UpgradeButtons
from helpers import FactionData
from helpers.CombatHelper import Combat
from helpers.DrawHelper import DrawHelper
from helpers.GamestateHelper import GamestateHelper
from helpers.ShipHelper import PlayerShip
from setup.GameInit import GameInit
from tests.fakes import (FakeChannel, FakeInteraction, FakeMessage, board_tile, buttons, offered_ids,
                         player_helper, player_stats, reload)

with open("data/techs.json") as f:
    TECHS = json.load(f)


def techs(*tracks, count=None):
    """Tech ids of the given track, enough of them."""
    return [t for t, d in TECHS.items() if d["track"] in tracks][:count]


def spiral(**overrides):
    return player_stats("spi", color="blue", **overrides)


# --- one tech line -----------------------------------------------------------

def test_discount_follows_total_techs_not_the_tray():
    player = spiral(military_tech=techs("military", count=2), grid_tech=techs("grid", count=1))
    nano = next(d for d in TECHS.values() if d["track"] == "nano" and d["base_cost"] >= 8)
    # three techs owned: the printed -3, whichever tray the new tile is filed in
    assert ResearchButtons.calculate_cost(nano, "nano", player) == nano["base_cost"] - 3
    assert ResearchButtons.calculate_cost(nano, "military", player) == nano["base_cost"] - 3


def test_other_factions_keep_per_tray_counts():
    player = player_stats("hyd", color="blue", military_tech=techs("military", count=2))
    assert FactionData.tech_count(player, "grid") == 0
    assert FactionData.tech_count(spiral(military_tech=techs("military", count=2)), "grid") == 2


def test_the_shared_line_keeps_the_order_the_tiles_were_bought(make_game):
    game = make_game({"players": {"1": spiral()}, "board": {}, "available_techs": ["nar", "abs"]})
    game.playerResearchTech("1", "nar", "nano")
    game.playerResearchTech("1", "abs", "military")
    # the wild tile is filed in the military tray but the line still shows it last
    assert FactionData.tech_line(game.getPlayerObjectFromColor("blue")) == ["nar", "abs"]


def test_line_is_full_at_seven_total_for_every_tray():
    six = spiral(military_tech=techs("military", count=3), grid_tech=techs("grid", count=3))
    full = spiral(military_tech=techs("military", count=4), grid_tech=techs("grid", count=3))
    assert DiscoveryTileButtons.can_gain_tech(six, TECHS["gas"])
    # an empty nano tray is no help once seven tiles are on the line
    assert not DiscoveryTileButtons.can_gain_tech(full, TECHS["fud"])


def test_victory_points_count_the_line_once(make_game):
    four = spiral(military_tech=techs("military", count=2), grid_tech=techs("grid", count=1),
                  nano_tech=techs("nano", count=1))
    game = make_game({"players": {"1": four}, "board": {}})
    assert DrawHelper(game.gamestate).get_public_points(four, False) == FactionData.tech_track_vp(four)[4]
    seven = spiral(military_tech=techs("military", count=3), grid_tech=techs("grid", count=2),
                   nano_tech=techs("nano", count=2))
    game = make_game({"players": {"1": seven}, "board": {}}, game_id="s")
    assert DrawHelper(game.gamestate).get_public_points(seven, False) == FactionData.tech_track_vp(seven)[7]


# --- cheapest tech ------------------------------------------------------------

def start_spiral_game(games_dir, run):
    random.seed(0)
    GameInit("Spiral", [[1, "<@1>"], [2, "<@2>"]], "def", True, True, False, False,
             community_factions=True).create_game()
    game = GamestateHelper(None, "aeb1")
    game.setup_techs_and_outer_rim(2, False, False)
    game.gamestate["tile_deck_100"] = ["102", "103", "106", "108"]
    game.update()
    channel = FakeChannel("aeb1-actions")
    run(DraftButtons.generalSetup(FakeInteraction(channel, role_names=["aeb1"]), game, [1, 2], ["spi", "heg"]))
    return game, channel


def test_selected_spiral_takes_a_cheapest_tech_for_free(games_dir, run, press):
    game, channel = start_spiral_game(games_dir, run)
    state = reload(game).gamestate
    assert ["1", "cheapest_tech"] in state["pre_game"]["tasks"]
    color = state["players"]["1"]["color"]
    science = state["players"]["1"]["science"]
    offered = [cid for cid in buttons(channel) if "cheapestTech" in cid]
    lowest = min(TECHS[t]["base_cost"] for t in state["available_techs"])
    assert offered and all(TECHS[cid.split("_")[-1]]["base_cost"] == lowest for cid in offered)

    press(channel, 1, offered[0])

    state = reload(game).gamestate
    player = state["players"]["1"]
    assert sum(len(player[f"{t}_tech"]) for t in ("military", "grid", "nano")) == 1
    assert player["science"] == science and ["1", "cheapest_tech"] not in state["pre_game"]["tasks"]
    # a late second press (or a dearer tile) resolves nothing
    press(channel, 1, f"FCID{color}_cheapestTech_{offered[-1].split('_')[-1]}")
    player = reload(game).gamestate["players"]["1"]
    assert sum(len(player[f"{t}_tech"]) for t in ("military", "grid", "nano")) == 1


def test_the_offer_keeps_one_button_when_the_deal_repeats_a_tile(make_game, run):
    # the deck holds several copies of each tile, so two of the cheapest can be on offer
    game = make_game({"players": {"1": spiral()}, "board": {},
                      "available_techs": ["neb", "neb", "gas"]})
    inter = FakeInteraction()
    assert run(ResearchButtons.offerCheapestTech(game, game.getPlayerObjectFromColor("blue"), inter))
    assert offered_ids(inter) == ["FCIDblue_cheapestTech_neb", "FCIDblue_cheapestTech_gas"]


def test_cheapest_tech_refuses_a_dearer_tile(make_game, run):
    game = make_game({"players": {"1": spiral()}, "board": {},
                      "available_techs": ["phm", "neb", "gas"]})
    assert ResearchButtons.cheapest_techs(game) == ["phm"]
    inter = FakeInteraction()
    assert run(ResearchButtons.cheapestTech(game, game.getPlayerObjectFromColor("blue"),
                                            player_helper(game, "blue"), inter, "cheapestTech_gas")) is False
    assert "cheapest" in inter.followup.sent[0][0]


# --- trade --------------------------------------------------------------------

def test_science_trades_two_to_one_and_the_rest_three():
    player = spiral()
    assert FactionData.trade_value(player, "science") == 2
    assert FactionData.trade_value(player, "money") == 3
    assert FactionData.trade_value(player_stats("hyd"), "science") == 3


def test_manual_trade_spends_two_science(make_game, run):
    game = make_game({"players": {"1": spiral(science=5, money=0)}, "board": {}})
    run(TurnButtons.tradeAtRatio(game, game.getPlayerObjectFromColor("blue"), player_helper(game, "blue"),
                                 FakeInteraction(), "tradeAtRatio_science_money"))
    player = reload(game).gamestate["players"]["1"]
    assert (player["science"], player["money"]) == (3, 1)


def test_build_conversion_uses_the_science_ratio(make_game, run):
    game = make_game({"players": {"1": spiral()}, "board": {}})
    inter = FakeInteraction()
    player = game.getPlayerObjectFromColor("blue")
    run(BuildButtons.convertResource(game, player, inter, "convertResource_int_3_201_0_5_0_0_Science"))
    assert "Science-3" in inter.message.edited["content"]


# --- shift ports --------------------------------------------------------------

def shift_game(make_game, red_ships=("red-cru",), blue_ships=("blue-cru",), techs_owned=0, **overrides):
    blue = spiral(military_tech=techs("military", "grid", "nano", count=techs_owned), **overrides)
    red = player_stats("hyd", color="red")
    game = make_game({"player_count": 2, "players": {"1": blue, "2": red},
                      "board": board_tile(list(blue_ships) + list(red_ships), owner="red", sector=101),
                      "advanced_ai": False, "wa_ai": False, "reputation_tiles": [1, 2, 3]})
    game.setAttackerAndDefender(["blue"], ["red"], "101")
    return game


def offer(game, channel):
    return asyncio.run(Combat.offerPhaseModule(game, channel, "101"))


def pick(game, channel, ship, part):
    inter = FakeInteraction(channel)
    asyncio.run(Combat.shiftPortOption(game, f"shiftPortOption_101_blue_{ship}_{part}", inter))
    return inter


def test_undeclared_shift_port_is_an_empty_slot(make_game):
    game = shift_game(make_game)
    blue = game.getPlayerObjectFromColor("blue")
    # cruiser: ion cannon in slot 1 only, so one die and no computer
    assert PlayerShip(blue, "cruiser", "101").dice == ["yellow"] and PlayerShip(blue, "cruiser", "101").computer == 0


def test_shift_port_choice_feeds_the_blueprint(make_game):
    game = shift_game(make_game)
    channel = FakeChannel()
    assert offer(game, channel)
    pick(game, channel, "cruiser", "elc")
    blue = game.getPlayerObjectFromColor("blue")
    assert PlayerShip(blue, "cruiser", "101").computer == 1
    pick(game, channel, "cruiser", "ioc")  # switching replaces the earlier choice
    assert PlayerShip(blue, "cruiser", "101").computer == 0 and len(PlayerShip(blue, "cruiser", "101").dice) == 2
    assert any("shifts the port" in str(c) for c, _ in channel.sent)  # announced publicly


def test_options_become_the_advanced_parts_after_five_techs(make_game):
    game = shift_game(make_game, techs_owned=4)
    assert Combat.shift_port_options(game.getPlayerObjectFromColor("blue")) == ("ioc", "hul", "elc")
    game = shift_game(make_game, techs_owned=5)
    assert Combat.shift_port_options(game.getPlayerObjectFromColor("blue")) == ("plc", "imh", "poc")


def test_only_options_the_blueprint_can_power(make_game):
    game = shift_game(make_game, techs_owned=5)
    channel = FakeChannel()
    offer(game, channel)
    # cruiser has 1 spare power: Positron (1) fits, Plasma Cannon (2) does not
    inter = pick(game, channel, "cruiser", "plc")
    assert "cannot power" in inter.followup.sent[0][0]
    pick(game, channel, "cruiser", "poc")
    assert PlayerShip(game.getPlayerObjectFromColor("blue"), "cruiser", "101").computer == 2


def test_choice_is_cleared_when_the_pairing_ends(make_game):
    game = shift_game(make_game)
    channel = FakeChannel()
    offer(game, channel)
    pick(game, channel, "cruiser", "hul")
    Combat.clear_phase_module(game, "101")
    assert "shiftPorts" not in game.getPlayerObjectFromColor("blue")
    assert "shiftPortColors" not in game.gamestate["board"]["101"]



def test_battle_end_keeps_ports_for_the_population_roll(make_game):
    game = shift_game(make_game)
    channel = FakeChannel()
    offer(game, channel)
    pick(game, channel, "cruiser", "hul")
    Combat.clear_phase_module(game, "101", keep_shift_ports=True)
    assert PlayerShip(game.getPlayerObjectFromColor("blue"), "cruiser", "101").hull == 2
    assert "no longer current" in pick(game, channel, "cruiser", "ioc").followup.sent[0][0]


def test_population_only_sector_declares_ports_before_rolling(make_game):
    game = shift_game(make_game, red_ships=())
    channel = FakeChannel()
    asyncio.run(Combat.offerBombingShiftPorts(game, channel, "101", "blue"))
    inter = FakeInteraction(channel)
    asyncio.run(Combat.rollDice(game, "rollDice_101_blue_1000_deleteMsg", inter))
    assert "Declare Phase Module" in channel.sent[-1][0]
    pick(game, channel, "cruiser", "ioc")
    asyncio.run(Combat.shiftPortDone(game, "shiftPortDone_101_blue", FakeInteraction(channel)))
    assert "may now roll" in channel.sent[-1][0]
    assert len(PlayerShip(game.getPlayerObjectFromColor("blue"), "cruiser", "101").dice) == 2

def test_combat_waits_for_shift_ports_then_starts_once(make_game, monkeypatch):
    game = shift_game(make_game)
    channel = FakeChannel()
    offer(game, channel)
    assert Combat.hasPendingCombatChoices(game, "101")
    prompted = []

    async def prompt(_game, pos, _channel, _update, *rest):
        prompted.append(pos)

    monkeypatch.setattr(Combat, "promptNextSpeed", prompt)
    done = "shiftPortDone_101_blue"
    asyncio.run(Combat.shiftPortDone(game, done, FakeInteraction(channel)))
    inter = FakeInteraction(channel)
    asyncio.run(Combat.shiftPortDone(game, done, inter))
    assert prompted == ["101"] and not Combat.hasPendingCombatChoices(game, "101")
    assert "already finished" in inter.followup.sent[0][0]
    # a late option press after Done changes nothing
    late = pick(game, channel, "cruiser", "hul")
    assert "no longer current" in late.followup.sent[0][0]


def test_shift_port_slot_cannot_be_upgraded(make_game, run):
    game = shift_game(make_game)
    inter = FakeInteraction()
    player = game.getPlayerObjectFromColor("blue")
    run(UpgradeButtons.selectOldPart(game, player, inter, "selectOldPart_1_cruiser_shp_dummy_0",
                                     player_helper(game, "blue")))
    assert "cannot be replaced" in inter.followup.sent[0][0]


def test_spiral_ships_stay_valid_without_a_declared_port(make_game):
    game = shift_game(make_game)
    blue = game.getPlayerObjectFromColor("blue")
    assert PlayerShip(blue, "interceptor").check_valid_ship()


def test_ai_pairing_and_non_spiral_get_no_shift_prompt(make_game):
    game = shift_game(make_game)
    assert Combat.shift_port_ships(game, "red", "101") == []
    assert Combat.shift_port_ships(game, "ai", "101") == []


def test_shift_port_option_pressed_twice_toggles_off(make_game):
    game = shift_game(make_game)
    channel = FakeChannel()
    offer(game, channel)
    pick(game, channel, "cruiser", "elc")
    pick(game, channel, "cruiser", "elc")  # second press toggles it off, never stacks
    blue = game.getPlayerObjectFromColor("blue")
    assert PlayerShip(blue, "cruiser", "101").computer == 0


def test_full_line_blocks_a_discovery_tile_tech_in_any_tray(make_game, run):
    full = spiral(grid_tech=techs("grid", count=7))
    game = make_game({"players": {"1": full}, "board": {}, "available_techs": ["neb"]})
    inter = FakeInteraction()
    run(DiscoveryTileButtons.getFreeTech(game, inter, "getFreeTech_neb_military_spoof",
                                         game.getPlayerObjectFromColor("blue")))
    assert not game.getPlayerObjectFromColor("blue")["military_tech"]
    assert "full" in str(inter.channel.sent)


def test_shift_ports_are_kept_per_sector(make_game):
    game = shift_game(make_game)
    blue = game.getPlayerObjectFromColor("blue")
    blue["shiftPorts"] = {"101": {"cruiser": "elc"}, "102": {"cruiser": "ioc"}}
    assert PlayerShip(blue, "cruiser", "101").computer == 1
    assert len(PlayerShip(blue, "cruiser", "102").dice) == 2
    assert PlayerShip(blue, "cruiser", "103").computer == 0  # nothing declared there
    game.gamestate["board"]["101"]["shiftPortColors"] = ["blue"]
    Combat.clear_phase_module(game, "101")
    assert blue["shiftPorts"] == {"102": {"cruiser": "ioc"}}
    blue["shiftPorts"] = {"cruiser": "elc"}  # old flat save
    assert PlayerShip(blue, "cruiser", "101").computer == 1


def test_spiral_science_trade_button_uses_the_two_to_one_rate(make_game):
    from discord.ui import View
    game = shift_game(make_game)
    blue = game.getPlayerObjectFromColor("blue")
    view = BuildButtons.buildBuildSpendButtonsView(game, FakeInteraction(), blue, "int", "2", "101",
                                                   View(), "0", "2", "0", "0")
    assert any(i.label == "Science (2:1)" for i in view.children)


def test_trade_ratio_text_names_the_science_ratio():
    from helpers import FactionData
    spiral = {"name": FactionData.FACTIONS["spi"]["name"], "trade_value": 3}
    hydran = {"name": FactionData.FACTIONS["hyd"]["name"], "trade_value": 3}
    assert FactionData.trade_ratio_text(spiral) == "3:1, science 2:1"
    assert FactionData.trade_ratio_text(hydran) == "3:1"


def test_build_menu_includes_ships_affordable_with_spiral_science_trades(make_game):
    game = make_game({"players": {"1": spiral(materials=0, science=6, money=0)},
                      "board": {"101": {"owner": "blue", "sector": 101, "player_ships": []}}})
    view = BuildButtons.buildBuildButtonsView(None, "none", 0, "101", View(), game.get_player(1), game)
    assert any(button.label.startswith("Interceptor") for button in view.children)
    game.get_player(1)["science"] = 5
    view = BuildButtons.buildBuildButtonsView(None, "none", 0, "101", View(), game.get_player(1), game)
    assert not any(button.label.startswith("Interceptor") for button in view.children)
