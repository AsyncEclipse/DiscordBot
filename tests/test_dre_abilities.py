"""Dread Armada: Bloodlust, Armada Orders (build, upgrade, move) and Call to Glory."""

import discord
import pytest
from discord.ui import View

from Buttons.Build import BuildButtons
from Buttons.Move import MoveButtons
from Buttons.Upgrade import UpgradeButtons
from helpers.CombatHelper import Combat
from helpers.PlayerHelper import PlayerHelper
from tests.fakes import FakeChannel, FakeInteraction, buttons, player_helper, player_stats, reload


def _fight(make_game, blue="dre", red="hyd", red_parts=None, ships=("blue-cru", "red-cru")):
    return make_game({
        "advanced_ai": 0, "wa_ai": 0, "player_count": 2,
        "players": {"1": player_stats(blue, color="blue"),
                    "2": player_stats(red, color="red", name="Hydran Progress",
                                      cruiser_parts=red_parts or ["ioc", "nus", "nud", "hul", "hul"])},
        "board": {"101": {"owner": 0, "sector": 101, "disctile": 0, "player_ships": list(ships),
                          "attacker": "red", "defender": "blue"}},
    }, game_id="aeb1")


def _hits(game, roller, die, comp, ships=("blue-cru", "red-cru")):
    return Combat.getOpponentUnitsThatCanBeHit(game, roller, list(ships), die, comp, "101", 1)


# ---- Bloodlust ----

def test_bloodlust_dread_roller_hits_on_five_through_a_shield(make_game):
    game = _fight(make_game, red_parts=["ioc", "gas", "nud", "hul", "hul"])  # 1 shield
    assert _hits(game, "blue", 5, 0) == ["red-cru"]      # floor of 5
    assert _hits(game, "blue", 4, 1) == []               # 4+1-1+1 = 5
    assert _hits(game, "blue", 4, 2) == ["red-cru"]      # 4+2-1+1 = 6


def test_bloodlust_target_is_hit_one_easier_and_always_on_five(make_game):
    game = _fight(make_game, blue="hyd", red="dre")
    assert _hits(game, "blue", 5, 0) == ["red-cru"]
    assert _hits(game, "blue", 4, 0) == []
    assert _hits(game, "blue", 4, 1) == ["red-cru"]      # a normal ship would need a 5 total
    game = _fight(make_game, blue="hyd", red="dre")
    game.gamestate["players"]["2"]["cruiser_parts"] = ["ioc", "ins", "nud", "hul", "hul"]  # 2 shields
    assert _hits(game, "blue", 5, 0) == ["red-cru"]


def test_bloodlust_never_hits_on_a_one_and_changes_nothing_for_others(make_game):
    game = _fight(make_game)
    assert _hits(game, "blue", 1, 5) == []
    plain = _fight(make_game, blue="hyd", red="hyd")
    assert _hits(plain, "blue", 5, 0) == []
    assert _hits(plain, "blue", 4, 2) == ["red-cru"]
    assert _hits(plain, "blue", 4, 1) == []


def test_bloodlust_is_in_the_public_roll_text(make_game):
    game = _fight(make_game)
    assert "Bloodlust" in Combat.computer_message(game, "101", "blue", 1, 0)
    assert "Bloodlust" in Combat.computer_message(game, "101", "red", 1, 0)
    plain = _fight(make_game, blue="hyd", red="hyd")
    assert "Bloodlust" not in Combat.computer_message(plain, "101", "blue", 1, 0)


def test_bloodlust_applies_to_a_manual_roll(make_game, no_random, run):
    game = _fight(make_game)
    game.gamestate["players"]["1"]["cruiser_parts"] = ["ioc", "nus", "nud", "hul", "hul"]
    no_random([5])
    run(Combat.rollDice(game, "rollDice_101_blue_1_deleteMsg", FakeInteraction()))
    assert game.gamestate["board"]["101"]["damage_tracker"]["red-cru"] == 1


def test_ai_salvo_allocation_hits_a_dread_ship_on_a_five(make_game):
    game = make_game({
        "advanced_ai": False, "wa_ai": False, "player_count": 1,
        "players": {"1": player_stats("dre", color="blue")},
        "board": {"101": {"owner": 0, "sector": 101, "disctile": 0,
                          "player_ships": ["ai-anc", "blue-cru"], "attacker": "ai", "defender": "blue"}},
    })
    assert Combat.getAIHitAllocation(game, "ai", "101", 2, [[5, 1, "yellow"]], computer=0) == ["blue-cru"]
    assert Combat.getAIHitAllocation(game, "ai", "101", 2, [[4, 1, "yellow"]], computer=0) == [None]
    # and a Dread roller against an AI ship
    assert Combat.getOpponentUnitsThatCanBeHit(game, "blue", ["ai-anc", "blue-cru"], 5, 0, "101", 1) == ["ai-anc"]


# ---- Call to Glory (reused from the Horde) ----

def test_call_to_glory_pays_materials_for_a_ship_lost_in_a_sector_not_controlled(make_game):
    for ship, gain in (("int", 1), ("cru", 2), ("drd", 3)):
        game = make_game({"players": {"1": player_stats("dre", color="blue")},
                          "board": {"101": {"owner": "red", "sector": 101, "disctile": 0,
                                            "player_ships": [f"blue-{ship}"]}}})
        before = game.get_player(1)["materials"]
        assert game.destroy_ship(f"blue-{ship}", "101", "red") == gain
        assert game.get_player(1)["materials"] == before + gain


# ---- Armada Orders: build ----

def _build_ids(game, player, build="none"):
    view = BuildButtons.buildBuildButtonsView(FakeInteraction(), build, 0, "101", View(), player, game)
    return [c.label.split(" ")[0] for c in view.children if (c.custom_id or "").split("_")[1:2] == ["buildShip"]]


def _build_game(make_game):
    player = player_stats("dre", color="blue", military_tech=["plc"], ship_stock=[8, 4, 2, 4], materials=30)
    return make_game({"players": {"1": player},
                      "board": {"101": {"owner": "blue", "sector": 101, "disctile": 0, "player_ships": []}}})


def test_build_hides_a_class_already_chosen_or_built_this_action(make_game):
    game = _build_game(make_game)
    player = game.get_player(1)
    assert _build_ids(game, player) == ["Interceptor", "Cruiser", "Dreadnought"]
    assert _build_ids(game, player, "blue-int") == ["Cruiser", "Dreadnought"]
    player["armadaBuiltClasses"] = ["cru"]  # built at another tile, then "Build Somewhere Else"
    assert _build_ids(game, player, "blue-int") == ["Dreadnought"]


def test_build_orbital_is_not_restricted(make_game):
    game = _build_game(make_game)
    player = game.get_player(1)
    player["nano_tech"] = ["orb"]
    assert "Orbital" in _build_ids(game, player, "blue-int;blue-cru")


def test_stale_build_button_for_an_already_built_class_is_refused(make_game, run):
    game = _build_game(make_game)
    player = game.get_player(1)
    player["armadaBuiltClasses"] = ["int"]
    game.update()
    interaction = FakeInteraction()
    run(BuildButtons.buildShip(game, player, interaction, "buildShip_none_0_101_Interceptor"))
    assert "different ship class" in interaction.message.edited["content"]


def test_spend_button_pressed_twice_does_not_build_a_second_copy(make_game, run):
    game = _build_game(make_game)
    player = game.get_player(1)
    player["armadaBuiltClasses"] = ["int"]
    game.update()
    interaction = FakeInteraction()
    run(BuildButtons.finishSpendForBuild(game, player, interaction, "finishSpendForBuild_blue-int_101_5_2_2",
                                         player_helper(game, "blue")))
    assert reload(game).gamestate["board"]["101"]["player_ships"] == []
    assert any("Nothing was built" in str(content) for content, _ in interaction.channel.sent)


def test_build_records_classes_for_build_somewhere_else(make_game, run):
    game = _build_game(make_game)
    player = game.get_player(1)
    run(BuildButtons.finishSpendForBuild(game, player, FakeInteraction(), "finishSpendForBuild_blue-int_101_5_2_2",
                                         player_helper(game, "blue")))
    assert reload(game).get_player(1)["armadaBuiltClasses"] == ["int"]


@pytest.mark.parametrize("separate_system", [False, True])
@pytest.mark.parametrize("first_builds", [("int", "cru", "drd"), ("orb", "int", "cru")])
def test_nano_robots_fourth_build_can_repeat_a_class(make_game, run, separate_system, first_builds):
    game = _build_game(make_game)
    player = game.get_player(1)
    game.gamestate["available_techs"] = ["nar"]
    game.playerResearchTech("1", "nar", "nano")
    assert player["build_apt"] == 4
    if "orb" in first_builds:
        player["nano_tech"].append("orb")
    if separate_system:
        player["buildsThisAction"] = 3
        player["armadaBuiltClasses"] = [ship for ship in first_builds if ship != "orb"]
        build, cost = "none", 0
    else:
        build = ";".join(f"blue-{ship}" for ship in first_builds)
        cost = sum(PlayerHelper.get_ship_cost(player, ship) for ship in first_builds)
    interaction = FakeInteraction()
    view = BuildButtons.buildBuildButtonsView(interaction, build, cost, "101", View(), player, game)
    button = next(button for button in view.children if button.label.startswith("Interceptor"))
    run(BuildButtons.buildShip(game, player, interaction, button.custom_id.removeprefix("FCIDblue_")))
    assert "Total cost so far" in interaction.message.edited["content"]
    build = "blue-int" if separate_system else f"{build};blue-int"
    cost += PlayerHelper.get_ship_cost(player, "int")
    run(BuildButtons.finishSpendForBuild(game, player, FakeInteraction(),
                                         f"finishSpendForBuild_{build}_101_{30 - cost}_3_2",
                                         player_helper(game, "blue")))
    state = reload(game)
    assert state.get_player(1)["buildsThisAction"] == 4
    assert state.gamestate["board"]["101"]["player_ships"].count("blue-int") == (1 if separate_system else 2)


# ---- Armada Orders: upgrade (shares the Horde Battle Focus checks) ----

def test_upgrade_rejects_a_stale_same_class_upgrade(start_game, run):
    game, channel = start_game(factions=["dre", "eri"])
    player = game.get_player(1)
    player["battleFocusUsed"] = ["interceptor"]
    game.update()
    interaction = FakeInteraction(channel)
    run(UpgradeButtons.chooseUpgrade(game, player, interaction,
                                     "chooseUpgrade_1_interceptor_ioc_hul_0_dummy",
                                     player_helper(game, "blue")))
    assert any("already used" in str(content) for content, _ in interaction.followup.sent)


@pytest.mark.parametrize("faction,can_repeat", [("dre", True), ("hor", False), ("hyd", True)])
def test_extra_upgrades_keep_each_factions_class_restriction(start_game, run, faction, can_repeat):
    game, channel = start_game(factions=[faction, "eri"])
    player = game.get_player(1)
    game.gamestate["available_techs"] = ["pim"]
    game.playerResearchTech("1", "pim", "nano")
    player["battleFocusUsed"] = ["interceptor", "cruiser", "dread"]
    game.update()
    run(UpgradeButtons.startUpgrade(game, player, FakeInteraction(channel), False, "dummy", "2"))
    assert ("FCIDblue_upgradeShip_2_interceptor_dummy" in buttons(channel)) == can_repeat
    interaction = FakeInteraction(channel)
    run(UpgradeButtons.upgradeShip(game, player, interaction, "upgradeShip_2_interceptor_dummy",
                                   player_helper(game, "blue")))
    if can_repeat:
        run(UpgradeButtons.chooseUpgrade(game, player, interaction,
                                         "chooseUpgrade_2_interceptor_ioc_elc_0_dummy",
                                         player_helper(game, "blue")))
        assert reload(game).get_player(1)["interceptor_parts"][0] == "elc"
    else:
        assert "already upgraded" in interaction.followup.sent[-1][0]


def test_a_new_armada_upgrade_action_resets_the_class_limit(start_game, run):
    game, channel = start_game(factions=["dre", "eri"])
    player = game.get_player(1)
    player["battleFocusUsed"] = ["interceptor", "cruiser", "dread"]
    run(UpgradeButtons.startUpgrade(game, player, FakeInteraction(channel), True, "dummy", "dum"))
    assert player["battleFocusUsed"] == []


# ---- Armada Orders: move ----

def _move_game(make_game, ships, moves=()):
    player = player_stats("dre", color="blue", military_tech=["plc"])
    player["armadaMoves"] = [list(m) for m in moves]
    board = {pos: {"owner": 0, "sector": int(pos), "disctile": 0, "player_ships": list(s), "adjacent": []}
             for pos, s in {"101": ships, "102": []}.items()}
    return make_game({"players": {"1": player}, "board": board})


def _movable(game, ship, count, origin="101"):
    return MoveButtons.getMovableShipsOfType(game, game.get_player(1), origin, ship, count)


def test_move_a_ship_that_already_moved_cannot_move_again(make_game):
    game = _move_game(make_game, ["blue-int", "blue-int"], moves=[("101", "int")])
    assert _movable(game, "interceptor", 2) == 1
    assert _movable(game, "interceptor", None) == 2  # callers without an activation are unrestricted
    assert _movable(game, "interceptor", 8) == 2     # free move


def test_third_move_must_leave_the_largest_class_once(make_game):
    ships = ["blue-int", "blue-cru", "blue-drd"] * 2
    game = _move_game(make_game, ships, moves=[("102", "int"), ("102", "cru")])
    assert _movable(game, "interceptor", 3) == 2   # int, cru, int: cru is the largest, once
    assert _movable(game, "cruiser", 3) == 0       # cru twice is the largest
    assert _movable(game, "dreadnought", 3) == 2   # int, cru, drd
    game = _move_game(make_game, ships, moves=[("102", "int"), ("102", "int")])
    assert _movable(game, "cruiser", 3) == 2       # int, int, cru
    assert _movable(game, "interceptor", 3) == 0   # three equal classes
    game = _move_game(make_game, ships, moves=[("102", "int")])
    assert _movable(game, "interceptor", 2) == 2   # no class rule before the 3rd activation


def test_move_origins_hide_and_explain_ships_that_already_moved(make_game, run):
    game = _move_game(make_game, ["blue-int"], moves=[("101", "int")])
    channel = FakeChannel()
    run(MoveButtons.startMove(game, game.get_player(1), FakeInteraction(channel), "startMove_2", False))
    assert not any(cid.startswith("FCIDblue_moveFrom_101_") for cid in buttons(channel))
    assert any("Armada Orders" in str(content) for content, _ in channel.sent)


def test_stale_move_from_explains_armada_orders(make_game, run):
    game = _move_game(make_game, ["blue-cru"], moves=[("101", "cru")])
    channel = FakeChannel()
    run(MoveButtons.moveFrom(game, game.get_player(1), FakeInteraction(channel), "moveFrom_101_2"))
    assert any("each Move activation must use a different ship" in str(content) for content, _ in channel.sent)


def test_move_never_offers_a_batch_queue(make_game, run):
    game = _move_game(make_game, ["blue-int", "blue-int", "blue-int"])
    interaction = FakeInteraction()
    run(MoveButtons.moveThisShip(game, game.get_player(1), interaction, "moveThisShip_101_interceptor_1_all"))
    assert not hasattr(interaction.message, "edited")


def test_move_to_refuses_a_stale_repeat_and_records_the_move(make_game, run):
    game = _move_game(make_game, ["blue-int"], moves=[("101", "int")])
    interaction = FakeInteraction()
    run(MoveButtons.moveTo(game, game.get_player(1), interaction, "moveTo_101_interceptor_102_2_q0_all",
                           player_helper(game, "blue")))
    assert reload(game).gamestate["board"]["102"]["player_ships"] == []
    game = _move_game(make_game, ["blue-int"])
    player = game.get_player(1)
    game.gamestate["board"]["102"]["owner"] = 0
    run(MoveButtons.moveTo(game, player, FakeInteraction(), "moveTo_101_interceptor_102_1_q0_all",
                           player_helper(game, "blue")))
    assert reload(game).get_player(1)["armadaMoves"] == [["102", "int"]]
