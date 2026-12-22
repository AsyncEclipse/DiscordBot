"""The Swarm: Larval Hive, Swarm, Kill Em All and Gnats."""

import pytest

from discord.ui import View

from Buttons.Build import BuildButtons
from Buttons.Explore import ExploreButtons
from Buttons.Influence import InfluenceButtons
from Buttons.Move import MoveButtons
from Buttons.Population import PopulationButtons
from Buttons.PreGame import PreGameButtons
from Buttons.Turn import TurnButtons
from Buttons.Upgrade import UpgradeButtons
from helpers.CombatHelper import Combat
from helpers.DrawHelper import DrawHelper
from tests.fakes import FakeChannel, FakeInteraction, buttons, player_helper, player_stats, reload


def _swarm(**overrides):
    stats = player_stats("swa", color="blue", **overrides)
    for ship in ("interceptor", "cruiser", "dread", "starbase"):
        stats.setdefault(f"old_{ship}_parts", list(stats[f"{ship}_parts"]))
    return stats


# ---- Larval Hive: orbital cubes are gold, ships need an orbital ----

def test_pre_game_orbital_task_is_offered_and_takes_only_gold(make_game, run):
    game = make_game({"players": {"1": _swarm()},
                      "board": {"101": {"owner": "blue", "sector": "258", "disctile": 0,
                                        "player_ships": ["blue-orb", "blue-int"]}}})
    player = game.get_player(1)
    assert PreGameButtons.tasksForPlayer(player) == ["orbital_pop"]
    channel = FakeChannel()
    assert run(PreGameButtons.offerExilesOrbital(game, player, FakeInteraction(channel), "101"))
    assert list(buttons(channel)) == ["FCIDblue_preGameOrbital_money"]
    interaction = FakeInteraction(channel)
    assert not run(PreGameButtons.placeExilesOrbital(game, player, interaction, "preGameOrbital_science"))
    assert reload(game).gamestate["board"]["101"].get("orbital_pop") is None
    assert run(PreGameButtons.placeExilesOrbital(game, player, FakeInteraction(channel), "preGameOrbital_money"))
    state = reload(game)
    assert state.gamestate["board"]["101"]["orbital_pop"] == [1]
    assert state.get_player(1)["money_pop_cubes"] == 11 and state.get_player(1)["colony_ships"] == 4


def test_a_later_orbital_takes_no_science_cube(make_game, run):
    game = make_game({"players": {"1": _swarm(colony_ships=3)},
                      "board": {"101": {"owner": "blue", "sector": 101, "disctile": 0,
                                        "player_ships": ["blue-orb"], "orbital_pop": [0]}}})
    player = game.get_player(1)
    channel = FakeChannel()
    run(PopulationButtons.fillPopulation(game, player, FakeInteraction(channel), "fillPopulation_101_orbital_0"))
    assert reload(game).gamestate["board"]["101"]["orbital_pop"] == [1]  # one option: gold, placed at once
    game = make_game({"players": {"1": _swarm(colony_ships=3)},
                      "board": {"101": {"owner": "blue", "sector": 101, "disctile": 0,
                                        "player_ships": ["blue-orb"], "orbital_pop": [0]}}})
    interaction = FakeInteraction(FakeChannel())
    run(PopulationButtons.fillPopulation(game, game.get_player(1), interaction,
                                         "fillPopulation_101_orbital_0_science"))
    assert reload(game).gamestate["board"]["101"]["orbital_pop"] == [0]
    assert any("only accept gold" in str(content) for content, _ in interaction.channel.sent)


def _build_game(make_game, ships, **player):
    return make_game({"players": {"1": _swarm(**{"nano_tech": ["orb"], "materials": 30, **player})},
                      "board": {"101": {"owner": "blue", "sector": 101, "disctile": 0,
                                        "player_ships": list(ships)}}})


def _build_options(game, build="none"):
    view = BuildButtons.buildBuildButtonsView(FakeInteraction(), build, 0, "101", View(), game.get_player(1), game)
    return [c.label.split(" ")[0] for c in view.children if (c.custom_id or "").split("_")[1:2] == ["buildShip"]]


def test_ships_are_only_offered_where_an_orbital_already_stands(make_game):
    assert _build_options(_build_game(make_game, [])) == ["Orbital"]
    with_orbital = _build_game(make_game, ["blue-orb"])
    assert _build_options(with_orbital) == ["Interceptor", "Cruiser", "Dreadnought"]
    # an Orbital in the same Build action counts
    assert _build_options(_build_game(make_game, []), "blue-orb") == ["Interceptor", "Cruiser", "Dreadnought"]


def test_a_stale_ship_button_and_a_forged_spend_are_refused_without_an_orbital(make_game, run):
    game = _build_game(make_game, [])
    interaction = FakeInteraction()
    run(BuildButtons.buildShip(game, game.get_player(1), interaction, "buildShip_none_0_101_Interceptor"))
    assert "Orbital" in interaction.message.edited["content"]
    channel_interaction = FakeInteraction()
    run(BuildButtons.finishSpendForBuild(game, game.get_player(1), channel_interaction,
                                         "finishSpendForBuild_blue-int_101_5_2_2", player_helper(game, "blue")))
    assert reload(game).gamestate["board"]["101"]["player_ships"] == []
    assert any("Nothing was built" in str(content) for content, _ in channel_interaction.channel.sent)
    ok = _build_game(make_game, ["blue-orb"])
    run(BuildButtons.finishSpendForBuild(ok, ok.get_player(1), FakeInteraction(),
                                         "finishSpendForBuild_blue-int_101_5_2_2", player_helper(ok, "blue")))
    assert "blue-int" in reload(ok).gamestate["board"]["101"]["player_ships"]


def test_other_factions_build_without_an_orbital(make_game):
    game = make_game({"players": {"1": player_stats("hyd", color="blue")},
                      "board": {"101": {"owner": "blue", "sector": 101, "disctile": 0, "player_ships": []}}})
    assert "Interceptor" in _build_options(game)


# ---- Plague: reduced craft (data) and the Swarm drawing ----

def test_player_area_shows_the_extra_gnat_activation():
    assert DrawHelper.action_annotation(_swarm(), "build") == "+1 INT"
    assert DrawHelper.action_annotation(_swarm(), "move") == "+1 INT"
    assert DrawHelper.action_annotation(_swarm(), "upgrade") is None


# ---- Swarm: Move activations use different ships ----

def _move_game(make_game, ships, moves=()):
    player = _swarm()
    player["armadaMoves"] = [list(move) for move in moves]
    board = {pos: {"owner": 0, "sector": int(pos), "disctile": 0, "player_ships": list(s), "adjacent": []}
             for pos, s in {"101": ships, "102": []}.items()}
    return make_game({"players": {"1": player}, "board": board})


def _movable(game, ship, count):
    return MoveButtons.getMovableShipsOfType(game, game.get_player(1), "101", ship, count)


def test_a_ship_that_moved_cannot_move_again_but_other_classes_have_no_third_move_rule(make_game):
    game = _move_game(make_game, ["blue-int", "blue-int"], moves=[("101", "int")])
    assert _movable(game, "interceptor", 2) == 1
    assert _movable(game, "interceptor", 8) == 2  # a free move is exempt
    ships = ["blue-int", "blue-cru"] * 2
    game = _move_game(make_game, ships, moves=[("102", "int"), ("102", "int")])
    assert _movable(game, "interceptor", 3) == 2 and _movable(game, "cruiser", 3) == 2


def test_swarm_move_records_the_ship_and_allows_a_batch_queue(make_game, run):
    game = _move_game(make_game, ["blue-int", "blue-int", "blue-int"])
    interaction = FakeInteraction()
    run(MoveButtons.moveThisShip(game, game.get_player(1), interaction, "moveThisShip_101_interceptor_1_all"))
    assert "select how many" in interaction.message.edited["content"]  # the queue is still offered
    run(MoveButtons.moveTo(game, game.get_player(1), FakeInteraction(), "moveTo_101_interceptor_102_1_q0_all",
                           player_helper(game, "blue")))
    assert reload(game).get_player(1)["armadaMoves"] == [["102", "int"]]
    run(MoveButtons.moveTo(game, reload(game).get_player(1), FakeInteraction(),
                           "moveTo_102_interceptor_101_2_q0_all", player_helper(reload(game), "blue")))
    assert reload(game).gamestate["board"]["102"]["player_ships"] == ["blue-int"]  # the mover cannot move again


def test_origins_without_an_unmoved_ship_are_hidden_with_an_explanation(make_game, run):
    game = _move_game(make_game, ["blue-int"], moves=[("101", "int")])
    channel = FakeChannel()
    run(MoveButtons.startMove(game, game.get_player(1), FakeInteraction(channel), "startMove_2", False))
    assert not any(cid.startswith("FCIDblue_moveFrom_101_") for cid in buttons(channel))
    assert any("Swarm: each Move activation" in str(content) for content, _ in channel.sent)


# ---- Kill Em All ----

def _fight(make_game, ships, red="hyd", **swarm):
    return make_game({
        "advanced_ai": 0, "wa_ai": 0, "player_count": 2, "activePlayerColor": ["red"],
        "players": {"1": _swarm(**swarm), "2": player_stats(red, color="red", name="Hydran Progress")},
        "board": {"101": {"owner": 0, "sector": 101, "disctile": 0, "player_ships": list(ships),
                          "attacker": "red", "defender": "blue", "unresolvedHits": 1}},
    }, game_id="aeb1")


def _hit(game, run, target, damage, decided=True):
    if decided:
        game.gamestate["board"]["101"]["gnatsDecided"] = True
        game.update()
    interaction = FakeInteraction(FakeChannel("aeb1-actions"))
    run(Combat.assignHitTo(game, f"assignHitTo_101_red_{target}_6_{damage}", interaction, True))
    return interaction


def test_excess_damage_destroys_the_next_ship_of_the_same_class(make_game, run):
    game = _fight(make_game, ["blue-cru", "blue-cru", "blue-cru", "red-cru"])  # hull 1: a ship dies at 2 damage
    _hit(game, run, "blue-cru", 5)
    state = reload(game).gamestate["board"]["101"]
    # 5 damage: 2 kills the first, 2 more kill the second, 1 damages the third
    assert state["player_ships"].count("blue-cru") == 1
    assert state["damage_tracker"]["blue-cru"] == [None, None, 1]


def test_excess_damage_stops_when_no_other_ship_of_the_class_remains(make_game, run):
    game = _fight(make_game, ["blue-cru", "red-cru"])
    _hit(game, run, "blue-cru", 6)
    state = reload(game).gamestate["board"]["101"]
    assert "blue-cru" not in state["player_ships"]
    assert state["player_ships"] == ["red-cru"]


def test_excess_damage_stays_within_the_class(make_game, run):
    game = _fight(make_game, ["blue-cru", "blue-int", "red-cru"])
    _hit(game, run, "blue-cru", 6)
    assert reload(game).gamestate["board"]["101"]["player_ships"].count("blue-int") == 1


def test_other_factions_do_not_spill_excess_damage(make_game, run):
    game = make_game({
        "advanced_ai": 0, "wa_ai": 0, "player_count": 2, "activePlayerColor": ["red"],
        "players": {"1": player_stats("hyd", color="blue"), "2": player_stats("hyd", color="red")},
        "board": {"101": {"owner": 0, "sector": 101, "disctile": 0,
                          "player_ships": ["blue-cru", "blue-cru", "red-cru"],
                          "attacker": "red", "defender": "blue", "unresolvedHits": 1}}}, game_id="aeb1")
    _hit(game, run, "blue-cru", 5)
    assert reload(game).gamestate["board"]["101"]["player_ships"].count("blue-cru") == 1


# ---- Gnats ----

def test_gnats_interceptor_upgrade_menu_has_no_hull_part(make_game, run):
    game = make_game({"players": {"1": _swarm(nano_tech=["orb", "imh"])},
                      "board": {"101": {"owner": "blue", "sector": 101, "disctile": 0, "player_ships": []}}})
    player = game.get_player(1)

    def offered(ship, old, index):
        interaction = FakeInteraction()
        interaction.message = None  # a slash command: the menu is sent to the channel
        run(UpgradeButtons.selectOldPart(game, player, interaction, f"selectOldPart_1_{ship}_{old}_dummy_{index}",
                                         player_helper(game, "blue")))
        return [cid.split("_")[5] for cid in buttons(interaction.channel) if "_chooseUpgrade_" in cid]

    parts = offered("interceptor", "nud", 1)
    assert "nud" in parts and "hul" not in parts and "imh" not in parts
    parts = offered("cruiser", "nud", 4)
    assert "hul" in parts and "imh" in parts


def test_a_forged_hull_upgrade_for_an_interceptor_is_refused(make_game, run):
    game = make_game({"players": {"1": _swarm()}, "board": {}})
    interaction = FakeInteraction()
    run(UpgradeButtons.chooseUpgrade(game, game.get_player(1), interaction,
                                     "chooseUpgrade_1_interceptor_nud_hul_1_dummy", player_helper(game, "blue")))
    assert any("hull" in str(content) for content, _ in interaction.followup.sent)
    assert reload(game).get_player(1)["interceptor_parts"] == ["ioc", "nud"]


def _pin_game(make_game, swarm_ships, other_ships, swarm_is_player=True):
    game = make_game({"players": {"1": _swarm(), "2": player_stats("hyd", color="red")},
                      "board": {"101": {"owner": 0, "sector": 101, "disctile": 0,
                                        "player_ships": swarm_ships + other_ships}}})
    return game, game.get_player(1), game.get_player(2)


def test_two_swarm_interceptors_pin_as_one_ship(make_game):
    ships = ["blue-int", "blue-int", "red-cru"]
    game, swarm, red = _pin_game(make_game, ["blue-int", "blue-int"], ["red-cru"])
    # the Swarm's two interceptors count as one, so one cruiser pins them down
    assert not ExploreButtons.doesPlayerHaveUnpinnedShips(swarm, ships, game, "101")
    # and a lone interceptor beats... nothing: 1 vs 1 is pinned too
    assert not ExploreButtons.doesPlayerHaveUnpinnedShips(swarm, ["blue-int", "red-cru"], game, "101")
    # three interceptors count as two: they beat a lone cruiser
    assert ExploreButtons.doesPlayerHaveUnpinnedShips(swarm, ["blue-int"] * 3 + ["red-cru"], game, "101")


def test_opposing_swarm_interceptors_pin_others_at_half_strength(make_game):
    game, swarm, red = _pin_game(make_game, ["blue-int", "blue-int"], ["red-cru", "red-cru"])
    ships = game.gamestate["board"]["101"]["player_ships"]
    # two red cruisers against the Swarm's single counted ship are free to leave
    assert ExploreButtons.doesPlayerHaveUnpinnedShips(red, ships, game, "101")
    game, swarm, red = _pin_game(make_game, ["blue-int"] * 4, ["red-cru", "red-cru"])
    ships = game.gamestate["board"]["101"]["player_ships"]
    assert not ExploreButtons.doesPlayerHaveUnpinnedShips(red, ships, game, "101")  # 2 vs 2


def test_interceptors_of_other_factions_still_count_one_each(make_game):
    game = make_game({"players": {"1": player_stats("hyd", color="blue"), "2": player_stats("hyd", color="red")},
                      "board": {"101": {"owner": 0, "sector": 101, "disctile": 0, "player_ships": []}}})
    ships = ["blue-int", "blue-int", "red-cru", "red-cru"]
    assert not ExploreButtons.doesPlayerHaveUnpinnedShips(game.get_player(1), ships, game, "101")
    assert ExploreButtons.doesPlayerHaveUnpinnedShips(game.get_player(1), ships + ["blue-int"], game, "101")


def _planet_prompts(make_game, no_random, run, attacker, rolls=(6, 6), count=1):
    game = make_game({
        "advanced_ai": 0, "wa_ai": 0, "player_count": 2,
        "players": {"1": attacker, "2": player_stats("hyd", color="red")},
        "board": {"101": {"owner": "red", "sector": 101, "disctile": 0, "player_ships": ["blue-int"] * count,
                          "money_pop": [1], "science_pop": [1], "material_pop": [1]}}}, game_id="aeb1")
    no_random(rolls)
    channel = FakeChannel("aeb1-actions")
    run(Combat.rollDice(game, "rollDice_101_blue_1000_deleteMsg", FakeInteraction(channel)))
    return [content for content, _ in channel.sent if "choose what population to hit" in str(content)]


@pytest.mark.parametrize("faction,rolls,count,expected", [
    ("swa", [6, 6], 1, 1),
    ("swa", [1, 6], 1, 1),
    ("swa", [6, 1], 1, 1),
    ("swa", [1, 1], 1, 0),
    ("swa", [6, 6, 1, 1], 2, 1),
    ("swa", [1, 6, 1, 6], 2, 2),
    ("hyd", [6, 6], 1, 2),
    ("hyd", [1, 6], 1, 1),
])
def test_each_swarm_interceptor_destroys_one_planet_only_after_a_hit(
        make_game, no_random, run, faction, rolls, count, expected):
    attacker = player_stats(faction, color="blue", interceptor_parts=["iot", "nud"])
    assert len(_planet_prompts(make_game, no_random, run, attacker, rolls, count)) == expected


def test_an_interceptor_can_be_sacrificed_to_reduce_a_hit_by_one(make_game, run):
    game = _fight(make_game, ["blue-cru", "blue-int", "red-cru"])
    channel = FakeChannel("aeb1-actions")
    interaction = FakeInteraction(channel)
    run(Combat.assignHitTo(game, "assignHitTo_101_red_blue-cru_6_2", interaction, True))
    state = reload(game).gamestate["board"]["101"]
    assert "damage_tracker" not in state or "blue-cru" not in state["damage_tracker"]  # held, not applied
    assert state["unresolvedHits"] == 1
    answer = next(cid for cid in buttons(channel) if "_gnatsSacrifice_101_yes_" in cid)
    run(Combat.resolveGnatSacrifice(game, FakeInteraction(channel), answer.split("_", 1)[1]))
    state = reload(game).gamestate["board"]["101"]
    assert "blue-int" not in state["player_ships"]
    assert state["damage_tracker"]["blue-cru"] == 1  # 2 - 1
    assert state["unresolvedHits"] == 0
    # the answer is single-use
    again = FakeInteraction(channel)
    run(Combat.resolveGnatSacrifice(game, again, answer.split("_", 1)[1]))
    assert any("already resolved" in str(content) for content, _ in again.followup.sent)


def test_declining_the_sacrifice_applies_the_full_hit(make_game, run):
    game = _fight(make_game, ["blue-cru", "blue-int", "red-cru"])
    channel = FakeChannel("aeb1-actions")
    run(Combat.assignHitTo(game, "assignHitTo_101_red_blue-cru_6_1", FakeInteraction(channel), True))
    answer = next(cid for cid in buttons(channel) if "_gnatsSacrifice_101_no_" in cid)
    run(Combat.resolveGnatSacrifice(game, FakeInteraction(channel), answer.split("_", 1)[1]))
    state = reload(game).gamestate["board"]["101"]
    assert "blue-int" in state["player_ships"] and state["damage_tracker"]["blue-cru"] == 1


def test_a_lone_interceptor_cannot_sacrifice_itself(make_game, run):
    game = _fight(make_game, ["blue-int", "red-cru"])
    channel = FakeChannel("aeb1-actions")
    run(Combat.assignHitTo(game, "assignHitTo_101_red_blue-int_6_1", FakeInteraction(channel), True))
    assert not any("gnatsSacrifice" in cid for cid in buttons(channel))
    assert "blue-int" not in reload(game).gamestate["board"]["101"]["player_ships"]  # hull 0: destroyed


def test_a_sacrificed_hit_of_one_is_negated(make_game, run):
    game = _fight(make_game, ["blue-int", "blue-int", "red-cru"])
    channel = FakeChannel("aeb1-actions")
    run(Combat.assignHitTo(game, "assignHitTo_101_red_blue-int:0_6_1", FakeInteraction(channel), True))
    answer = next(cid for cid in buttons(channel) if "_gnatsSacrifice_101_yes_" in cid)
    run(Combat.resolveGnatSacrifice(game, FakeInteraction(channel), answer.split("_", 1)[1]))
    state = reload(game).gamestate["board"]["101"]
    assert state["player_ships"].count("blue-int") == 1  # one was sacrificed, the other took no damage
    assert state["unresolvedHits"] == 0


# ---- Gnats: the extra Build or Move activation ----

def test_finishing_a_regular_action_offers_the_extra_gnats_activation_once(make_game, run):
    game = make_game({"players": {"1": _swarm(materials=10, nano_tech=["orb"])}, "player_count": 2,
                      "board": {"101": {"owner": "blue", "sector": 101, "disctile": 0,
                                        "player_ships": ["blue-orb", "blue-int"]}}})
    player = game.get_player(1)
    channel = FakeChannel()
    run(TurnButtons.finishAction(player, game, FakeInteraction(channel), player_helper(game, "blue")))
    assert {"FCIDblue_gnatsAction_build", "FCIDblue_gnatsAction_move"} <= set(buttons(channel))
    other = make_game({"players": {"1": player_stats("hyd", color="blue")}, "board": {}, "player_count": 2},
                       game_id="t2")
    channel = FakeChannel()
    run(TurnButtons.finishAction(other.get_player(1), other, FakeInteraction(channel), player_helper(other, "blue")))
    assert not any("gnatsAction" in cid for cid in buttons(channel))


def test_the_extra_build_is_one_interceptor_and_cannot_be_taken_twice(make_game, run):
    game = _build_game(make_game, ["blue-orb"], materials=10)
    player = game.get_player(1)
    channel = FakeChannel()
    run(TurnButtons.gnatsAction(player, game, FakeInteraction(channel), "gnatsAction_build",
                                player_helper(game, "blue")))
    state = reload(game)
    assert state.get_player(1)["gnatsUsed"] and state.get_player(1)["pulsarBuild"]
    build_in = next(cid for cid in buttons(channel) if "_buildIn_101" in cid)
    interaction = FakeInteraction(channel)
    run(BuildButtons.buildIn(state, state.get_player(1), interaction, build_in.split("_", 1)[1]))
    assert _build_options(reload(game)) == ["Interceptor"]
    assert "1 units" in str(channel.sent[-1][0]) or "up to 1" in str(channel.sent[-1][0])
    again = FakeInteraction()
    run(TurnButtons.gnatsAction(reload(game).get_player(1), reload(game), again, "gnatsAction_move",
                                player_helper(reload(game), "blue")))
    assert any("not available" in str(content) for content, _ in again.followup.sent)


def test_the_extra_move_is_an_interceptor_only_free_move(make_game, run):
    game = _move_game(make_game, ["blue-int", "blue-cru"])
    player = game.get_player(1)
    channel = FakeChannel()
    run(TurnButtons.gnatsAction(player, game, FakeInteraction(channel), "gnatsAction_move",
                                player_helper(game, "blue")))
    assert any(cid.startswith("FCIDblue_moveFrom_101_8_int") for cid in buttons(channel))
    ship_channel = FakeChannel()
    run(MoveButtons.moveFrom(game, reload(game).get_player(1), FakeInteraction(ship_channel), "moveFrom_101_8_int"))
    assert [cid.split("_")[3] for cid in buttons(ship_channel) if "moveThisShip" in cid] == ["interceptor"]


def test_gnats_extra_build_hides_orbitals_and_refuses_non_interceptors(make_game, run):
    game = _build_game(make_game, ["blue-orb"], gnatsBuild=True)
    assert _build_options(game) == ["Interceptor"]
    interaction = FakeInteraction()
    run(BuildButtons.buildShip(game, game.get_player(1), interaction, "buildShip_none_0_101_Orbital"))
    assert "Interceptor" in interaction.message.edited["content"]


def test_no_unit_buttons_once_the_build_limit_is_reached(make_game):
    game = _build_game(make_game, ["blue-orb"])
    assert _build_options(game, "blue-int") == ["Interceptor", "Cruiser", "Dreadnought"]
    assert _build_options(game, "blue-int;blue-int") == []


def test_an_overkill_hit_reports_destruction_not_negative_hp(make_game, run):
    game = _fight(make_game, ["blue-cru", "red-cru"])
    interaction = _hit(game, run, "blue-cru", 6)
    text = " ".join(content for content, _kwargs in interaction.channel.sent if content)
    assert "destroyed the" in text and "hp left" not in text


def test_no_roll_button_is_posted_while_a_gnats_sacrifice_is_pending(make_game, run):
    game = _fight(make_game, ["blue-cru", "blue-int", "red-cru"])
    interaction = _hit(game, run, "blue-cru", 1, decided=False)
    assert reload(game).gamestate["board"]["101"]["gnatsPending"]
    interaction.channel.sent.clear()
    run(Combat.promptNextSpeed(game, "101", interaction.channel, False))
    assert interaction.channel.sent == []


def test_the_extra_gnats_buttons_are_offered_only_when_usable(make_game, run):
    game = make_game({"players": {"1": _swarm(materials=10)}, "player_count": 2,
                      "board": {"101": {"owner": "blue", "sector": 101, "disctile": 0, "player_ships": ["blue-cru"]}}})  # no orbital, no Interceptor to move
    channel = FakeChannel()
    run(TurnButtons.finishAction(game.get_player(1), game, FakeInteraction(channel), player_helper(game, "blue")))
    assert not any("gnatsAction" in cid for cid in buttons(channel))
    again = FakeInteraction()
    run(TurnButtons.gnatsAction(game.get_player(1), game, again, "gnatsAction_move", player_helper(game, "blue")))
    assert any("no Interceptor that can move" in str(content) for content, _ in again.followup.sent)
    assert not reload(game).get_player(1).get("gnatsUsed")


def test_a_sacrifice_names_the_player_and_the_ship_type_and_is_no_kill_for_the_enemy(make_game, run):
    game = _fight(make_game, ["blue-cru", "blue-int", "red-cru"])
    channel = FakeChannel("aeb1-actions")
    run(Combat.assignHitTo(game, "assignHitTo_101_red_blue-cru_6_2", FakeInteraction(channel), True))
    answer = next(cid for cid in buttons(channel) if "_gnatsSacrifice_101_yes_" in cid)
    run(Combat.resolveGnatSacrifice(game, FakeInteraction(channel), answer.split("_", 1)[1]))
    text = "\n".join(str(content) for content, _ in channel.sent)
    assert "your Cruiser by 1" in text and "blue-cru" not in text
    assert "blue: an Interceptor was sacrificed" in text
    assert "ships_destroyed_by_red" not in reload(game).gamestate["board"]["101"]


def test_kill_em_all_text_is_on_its_own_line_and_mentions_the_attacker(make_game, run):
    game = _fight(make_game, ["blue-cru", "blue-cru", "red-cru"])
    interaction = _hit(game, run, "blue-cru", 6)
    text = " ".join(content for content, _kwargs in interaction.channel.sent if content)
    assert "\nKill Em All:" in text and "class.\n<@tester> destroyed" in text.replace("\n\n", "\n")


def test_interceptors_bombing_destroy_one_cube_each_even_after_rerolls(make_game, run):
    game = make_game({
        "advanced_ai": 0, "wa_ai": 0, "player_count": 2, "roundNum": 1,
        "players": {"1": _swarm(), "2": player_stats("hyd", color="red")},
        "board": {"101": {"owner": "red", "sector": 101, "disctile": 0, "player_ships": ["blue-int"],
                          "money_pop": [1], "science_pop": [1], "material_pop": [1]}}}, game_id="aeb1")
    channel = FakeChannel("aeb1-actions")
    for _ in range(2):
        run(Combat.killPop(game, "killPop_101_money", FakeInteraction(channel), game.get_player(1)))
    state = reload(game).gamestate["board"]["101"]
    assert state["money_pop"] == [0] and state["science_pop"] == [1]  # the second click destroyed nothing
    assert any("only one planet" in str(content) for content, _ in channel.sent)
    # the automatic "destroy everything" button obeys the same cap
    game.gamestate["board"]["101"]["money_pop"] = [1]
    game.update()
    run(InfluenceButtons.removeInfluenceFinish(game, FakeInteraction(channel), "removeInfluenceFinish_101_graveYard",
                                               False, game.get_player(1)))
    state = reload(game).gamestate["board"]["101"]
    assert state["owner"] == "red" and len(PopulationButtons.findFullPopulation(reload(game), "101")) == 2


def test_the_extra_gnats_build_offers_only_sectors_with_an_orbital(make_game, run):
    game = make_game({"players": {"1": _swarm(materials=10, nano_tech=["orb"])}, "player_count": 2,
                      "board": {"101": {"owner": "blue", "sector": 101, "disctile": 0, "player_ships": ["blue-orb"]},
                                "102": {"owner": "blue", "sector": 102, "disctile": 0, "player_ships": ["blue-int"]}}})
    channel = FakeChannel()
    run(TurnButtons.gnatsAction(game.get_player(1), game, FakeInteraction(channel), "gnatsAction_build",
                                player_helper(game, "blue")))
    tiles = [cid for cid in buttons(channel) if "_buildIn_" in cid]
    assert tiles == ["FCIDblue_buildIn_101"]


@pytest.mark.parametrize("faction,discount", [("swa", 0), ("hyd", 1)])
@pytest.mark.parametrize("minor,cost_key,multiplier", [
    ("Cruiser Discount", "cost_cruiser", 1),
    ("Dreadnought Discount", "cost_dread", 2),
    ("Orbital Discount", "cost_orbital", 1),
    ("Monolith Discount", "cost_monolith", 2),
])
def test_minor_species_build_discounts_and_breaking_relations(
        make_game, faction, discount, minor, cost_key, multiplier):
    game = make_game({"players": {"1": player_stats(faction, color="blue")}, "board": {},
                      "minor_species": [minor]})
    player = game.get_player(1)
    before = player[cost_key]
    assert game.formMinorSpeciesRelations(player, minor)
    assert player[cost_key] == before - discount * multiplier
    assert any(minor in str(slot) for slot in player["reputation_track"])
    game.breakMinorSpecies(player)
    assert player[cost_key] == before
    assert game.gamestate["minor_species"] == [minor]


def test_loading_a_swarm_save_removes_old_minor_species_build_discounts(make_game):
    game = make_game({"players": {"1": _swarm(cost_cruiser=2,
                      reputation_track=["mixed-minor-Cruiser Discount", "rep", "rep", "rep"])},
                      "board": {}, "minor_species": []})
    assert game.get_player(1)["cost_cruiser"] == 3
    game.breakMinorSpecies(game.get_player(1))
    assert game.get_player(1)["cost_cruiser"] == 3


@pytest.mark.parametrize("graveyard", [False, True])
@pytest.mark.parametrize("faction", ["swa", "hyd"])
def test_orbital_cube_returns_use_the_factions_cube_types(make_game, graveyard, faction):
    game = make_game({"players": {"1": player_stats(faction, color="blue", money_pop_cubes=10)},
                      "board": {"101": {"owner": "blue", "player_ships": ["blue-orb"], "orbital_pop": [1]}}})
    player = game.get_player(1)
    assert game.remove_pop(["orbital_pop"], "101", "1", graveyard) == (0, int(faction != "swa" and not graveyard))
    if graveyard:
        assert player["graveYard"] == (["money_pop"] if faction == "swa" else ["orbital_pop"])
        assert player_helper(game, "blue").upkeep() == (0, int(faction != "swa"))
    assert player["money_pop_cubes"] == (11 if faction == "swa" else 10)


def test_old_swarm_orbital_graveyard_cubes_return_gold_without_a_choice(make_game):
    game = make_game({"players": {"1": _swarm(graveYard=["orbital_pop"], money_pop_cubes=12)}, "board": {}})
    assert player_helper(game, "blue").upkeep() == (0, 0)
    assert game.get_player(1)["money_pop_cubes"] == 13


@pytest.mark.parametrize("science,money,can_build", [(3, 0, True), (0, 3, True), (2, 2, False)])
def test_gnats_build_affordability_includes_legal_trades(make_game, run, science, money, can_build):
    game = _build_game(make_game, ["blue-orb"], materials=0, science=science, money=money)
    player = game.get_player(1)
    assert (TurnButtons.gnatsBlocker(game, player, "build") is None) == can_build
    game.gamestate["player_count"] = 1
    channel = FakeChannel()
    run(TurnButtons.finishAction(player, game, FakeInteraction(channel), player_helper(game, "blue")))
    assert ("FCIDblue_gnatsAction_build" in buttons(channel)) == can_build
