"""The Sentinels: Mobile Monasteries and Favour of the Fates."""
import pytest

from Buttons.Build import BuildButtons
from Buttons.Move import MoveButtons
from Buttons.Upgrade import UpgradeButtons
from commands.player_commands import PlayerCommands
from helpers.CombatHelper import Combat
from tests.fakes import (FakeInteraction, POS, buttons, player_helper, player_stats,
                         reload)


@pytest.fixture
def monastery(start_game):
    """The Sentinels at 201 with an owned neighbour 301 and an unowned neighbour 302."""
    game, channel = start_game(factions=["sent", "eri"])
    game.add_tile("301", 0, "102", "blue")
    game.add_tile("302", 0, "103")
    return game, channel


def destinations(channel, ship):
    return {cid.split("_")[4] for cid in buttons(channel) if cid.startswith(f"FCIDblue_moveTo_201_{ship}_")}


@pytest.mark.parametrize("ship, expected", [("starbase", {"301"}), ("cruiser", {"301", "302"})])
def test_only_the_starbase_is_kept_to_controlled_sectors(monastery, press, ship, expected):
    game, channel = monastery
    game.gamestate["board"]["201"]["player_ships"].append("blue-cru")
    game.update()
    press(channel, 1, "FCIDblue_startMove")
    press(channel, 1, "FCIDblue_moveFrom_201_1")
    press(channel, 1, f"FCIDblue_moveThisShip_201_{ship}_1_all")
    assert destinations(channel, ship) == expected


def test_a_starbase_in_a_sector_you_do_not_control_cannot_move(monastery, press):
    game, channel = monastery
    game.gamestate["board"]["201"]["owner"] = 0
    game.update()
    press(channel, 1, "FCIDblue_startMove")
    press(channel, 1, "FCIDblue_moveFrom_201_1")
    press(channel, 1, "FCIDblue_moveThisShip_201_starbase_1_all")
    assert destinations(channel, "starbase") == set()


def test_a_react_move_adds_one_starbase_only_activation(monastery, press):
    game, channel = monastery
    game.gamestate["board"]["201"]["player_ships"].append("blue-cru")
    game.get_player(1)["passed"] = True
    game.update()
    press(channel, 1, "FCIDblue_startMove")
    press(channel, 1, "FCIDblue_moveFrom_201_1")
    press(channel, 1, "FCIDblue_moveThisShip_201_cruiser_1_all")
    press(channel, 1, "FCIDblue_moveTo_201_cruiser_302_1_q0_all")
    assert "FCIDblue_startMove_2_sb" in buttons(channel)
    assert not any(cid.startswith("FCIDblue_startMove_") and not cid.endswith("_sb") for cid in buttons(channel))

    press(channel, 1, "FCIDblue_startMove_2_sb")
    press(channel, 1, "FCIDblue_moveFrom_201_2_sb")
    assert [label for label in buttons(channel).values() if "Range" in label] == ["Starbase (Range: 1)"]
    press(channel, 1, "FCIDblue_moveThisShip_201_starbase_2_sb")
    press(channel, 1, "FCIDblue_moveTo_201_starbase_301_2_q0_sb")
    state = reload(game)
    assert "blue-sb" in state.gamestate["board"]["301"]["player_ships"]
    assert not any(cid.startswith("FCIDblue_startMove") for cid in buttons(channel))
    assert state.get_player(1)["move_action_counters"] == 1  # one disc for the whole react


def test_other_factions_get_no_react_bonus(start_game, press):
    game, channel = start_game(factions=["tur", "eri"])
    game.add_tile("301", 0, "102", "blue")
    game.get_player(1)["passed"] = True
    game.update()
    press(channel, 1, "FCIDblue_startMove")
    press(channel, 1, "FCIDblue_moveFrom_201_1")
    press(channel, 1, "FCIDblue_moveThisShip_201_starbase_1_all")
    press(channel, 1, "FCIDblue_moveTo_201_starbase_301_1_q0_all")
    assert "FCIDblue_startMove_2_sb" not in buttons(channel)


@pytest.mark.parametrize("faction, second, allowed", [
    ("sent", "Starbase", True), ("sent", "Cruiser", False), ("tur", "Starbase", False)])
def test_a_react_build_adds_one_starbase_unit(start_game, press, faction, second, allowed):
    game, channel = start_game(factions=[faction, "eri"])
    game.get_player(1)["passed"] = True
    game.update()
    first = press(channel, 1, "FCIDblue_buildShip_none_0_201_Interceptor")
    assert "Total cost so far of 3" in first.message.edited["content"]
    inter = press(channel, 1, f"FCIDblue_buildShip_blue-int_3_201_{second}")
    assert ("Total cost so far" in inter.message.edited["content"]) == allowed


def test_a_react_build_never_takes_a_third_unit(start_game, press):
    game, channel = start_game(factions=["sent", "eri"])
    game.get_player(1)["passed"] = True
    game.update()
    third = press(channel, 1, "FCIDblue_buildShip_blue-int;blue-sb_6_201_Starbase")
    assert "cannot build any more" in third.message.edited["content"]


def test_a_react_upgrade_adds_one_starbase_only_activation(start_game, run):
    game, channel = start_game(factions=["sent", "eri"])
    game.get_player(1)["passed"] = True
    game.update()
    state = reload(game)
    run(UpgradeButtons.chooseUpgrade(state, state.get_player(1), FakeInteraction(channel),
                                     "chooseUpgrade_2_interceptor_empty_hul_3_dummy",
                                     player_helper(state, "blue")))
    assert [label for cid, label in buttons(channel).items() if "upgradeShip" in cid] == ["Starbase"]
    state = reload(game)
    run(UpgradeButtons.chooseUpgrade(state, state.get_player(1), FakeInteraction(channel),
                                     "chooseUpgrade_1_starbase_empty_hul_3_dummy",
                                     player_helper(state, "blue")))
    assert not any("upgradeShip" in cid for cid in buttons(channel))


def test_other_factions_react_upgrade_stays_a_single_activation(start_game, run):
    game, channel = start_game(factions=["tur", "eri"])
    game.get_player(1)["passed"] = True
    game.update()
    state = reload(game)
    run(UpgradeButtons.chooseUpgrade(state, state.get_player(1), FakeInteraction(channel),
                                     "chooseUpgrade_2_cruiser_empty_hul_1_dummy",
                                     player_helper(state, "blue")))
    assert not any("upgradeShip" in cid for cid in buttons(channel))


def test_changing_ship_cannot_bypass_starbase_only_bonus(start_game, press):
    game, channel = start_game(factions=["sent", "eri"])
    game.get_player(1).update(passed=True, upgrade_apt=4)
    game.update()
    press(channel, 1, "FCIDblue_startUpgrade")
    assert "FCIDblue_upgradeShip_2_interceptor_dummy" in buttons(channel)
    press(channel, 1, "FCIDblue_upgradeShip_2_interceptor_dummy")
    part = press(channel, 1, "FCIDblue_selectOldPart_2_interceptor_empty_dummy_3")
    press(channel, 1, "FCIDblue_chooseUpgrade_2_interceptor_empty_hul_3_dummy", part.message)
    press(channel, 1, "FCIDblue_upgradeShip_1_starbase_dummy")
    press(channel, 1, "FCIDblue_chooseDifferentShip_1_dummy")
    offered = channel.sent[-1][1]["view"].children
    assert [child.label for child in offered if "_upgradeShip_" in child.custom_id] == ["Starbase"]
    rejected = press(channel, 1, "FCIDblue_chooseUpgrade_1_cruiser_empty_hul_2_dummy")
    assert "Starbases only" in rejected.followup.sent[-1][0]
    assert reload(game).get_player(1)["cruiser_parts"][2] == "empty"
    press(channel, 1, "FCIDblue_upgradeShip_1_starbase_dummy")
    part = press(channel, 1, "FCIDblue_selectOldPart_1_starbase_empty_dummy_3")
    press(channel, 1, "FCIDblue_chooseUpgrade_1_starbase_empty_hul_3_dummy", part.message)
    assert reload(game).get_player(1)["upgrade_action_counters"] == 1


def fates_game(make_game, no_random, rolls, ships=("blue-int",), faction="sent", extra=None):
    blue = player_stats(faction, color="blue", interceptor_parts=["ioc", "hul"], base_interceptor_speed=4,
                        colony_ships=3)
    red = player_stats("hyd", color="red", interceptor_parts=["ioc", "hul"], base_interceptor_speed=4)
    tile = {"owner": 0, "sector": 101, "disctile": 0, "player_ships": [*ships, "red-int"],
            "attacker": "blue", "defender": "red", "combatants": ["blue", "red"]}
    tile.update(extra or {})
    game = make_game({"advanced_ai": 0, "wa_ai": 0, "player_count": 2, "rift_cannon": 1,
                      "players": {"1": blue, "2": red}, "board": {POS: tile}})
    no_random(rolls)
    return game


def roll(game, run, inter=None):
    inter = inter or FakeInteraction()
    run(Combat.rollDice(game, f"rollDice_{POS}_blue_4_deleteMsg", inter))
    return inter


def pending_fates(game):
    return game.gamestate["board"][POS].get("nineLivesPending", [])


def click(game, run, entry, mode, inter):
    helper = player_helper(game, "blue")
    run(Combat.resolveNineLives(game, helper, inter, f"nineLives_{POS}_{mode}_{entry['token']}"))


@pytest.mark.parametrize("parts, face, rerolled, die, damage", [
    (["ioc", "hul"], 2, 6, "yellow", 1), (["ioc", "hul"], 6, 2, "yellow", 0), (["rican", "hul"], 5, 2, "pink", 0)])
def test_any_damage_die_is_offered_one_free_reroll(make_game, no_random, quiet_combat, run,
                                                   parts, face, rerolled, die, damage):
    """A miss, a hit and a Rift die are all eligible."""
    game = fates_game(make_game, no_random, [face, rerolled])
    game.gamestate["players"]["1"]["interceptor_parts"] = parts
    inter = roll(game, run)
    [entry] = pending_fates(game)
    assert entry["fates"] and entry["dieNum"] == face and entry["dieColor"] == die
    assert "damage_tracker" not in game.gamestate["board"][POS]  # the die waits for the choice

    click(game, run, entry, "reroll", inter)

    board = game.gamestate["board"][POS]
    assert board["fatesUsed"] == {"blue": "1"}
    assert board.get("damage_tracker", {}).get("red-int", 0) == damage
    assert game.getPlayerObjectFromColor("blue")["colony_ships"] == 3  # unlike Lyra, it costs nothing


def test_keeping_a_hit_assigns_it(make_game, no_random, quiet_combat, run):
    game = fates_game(make_game, no_random, [6])
    inter = roll(game, run)
    [entry] = pending_fates(game)
    click(game, run, entry, "pass", inter)
    assert game.gamestate["board"][POS]["damage_tracker"]["red-int"] == 1
    assert "fatesUsed" not in game.gamestate["board"][POS]


def test_one_reroll_per_round_voids_the_other_prompts(make_game, no_random, quiet_combat, run):
    game = fates_game(make_game, no_random, [6, 6, 2], ships=("blue-int", "blue-int"))
    inter = roll(game, run)
    first, second = pending_fates(game)

    click(game, run, first, "reroll", inter)
    click(game, run, second, "reroll", inter)  # the round's reroll is gone: the original 6 hits

    board = game.gamestate["board"][POS]
    assert board["damage_tracker"]["red-int"] == 1


def test_only_the_sentinels_get_the_free_reroll(make_game, no_random, quiet_combat, run):
    game = fates_game(make_game, no_random, [2], faction="hyd")
    roll(game, run)
    assert not pending_fates(game)


def test_bombing_is_not_a_round(make_game, no_random, quiet_combat, run):
    game = fates_game(make_game, no_random, [2])
    assert not Combat.fatesAvailable(game, POS, "blue", 1000)
    assert Combat.fatesAvailable(game, POS, "blue", 4)


def test_the_upgrade_command_gives_a_react_the_starbase_bonus(start_game, run):
    game, channel = start_game(factions=["sent", "eri"])
    game.get_player(1)["passed"] = True
    game.update()
    cog = PlayerCommands(None)
    run(cog.upgrade.callback(cog, FakeInteraction(channel, user_id=1)))
    assert any(cid.startswith("FCIDblue_upgradeShip_2_") for cid in buttons(channel))


def test_the_bonus_starbase_build_may_go_in_another_sector(start_game, press):
    game, channel = start_game(factions=["sent", "eri"])
    game.add_tile("301", 0, "102", "blue")
    game.get_player(1)["passed"] = True
    game.update()
    press(channel, 1, "FCIDblue_buildShip_none_0_201_Interceptor")
    finish = press(channel, 1, "FCIDblue_finishBuild_blue-int_3_201")
    spend = next(cid for cid in buttons(channel) if cid.startswith("FCIDblue_spendMaterial_"))
    paid = press(channel, 1, spend, finish.message)
    done = next(child.custom_id for child in paid.message.edited["view"].children
                if child.custom_id.startswith("FCIDblue_finishSpendForBuild_"))
    press(channel, 1, done, paid.message)
    assert "startBuild2_deleteMsg" in buttons(channel)
    press(channel, 1, "startBuild2_deleteMsg")
    cruiser = press(channel, 1, "FCIDblue_buildShip_none_0_301_Cruiser")
    assert "cannot build any more" in cruiser.message.edited["content"]
    starbase = press(channel, 1, "FCIDblue_buildShip_none_0_301_Starbase")
    assert "Total cost so far" in starbase.message.edited["content"]


def test_a_react_build_menu_offers_only_a_starbase_after_another_unit(start_game, press):
    game, channel = start_game(factions=["sent", "eri"])
    game.get_player(1).update(passed=True, materials=20)
    game.update()
    first = press(channel, 1, "FCIDblue_buildShip_none_0_201_Interceptor")
    labels = [child.label for child in first.message.edited["view"].children]
    assert any(label.startswith("Starbase") for label in labels)
    assert not any(label.startswith(("Interceptor", "Cruiser", "Dreadnought")) for label in labels)


def test_the_bonus_starbase_move_names_mobile_monasteries(monastery, press):
    game, channel = monastery
    game.get_player(1)["passed"] = True
    game.update()
    press(channel, 1, "FCIDblue_startMove_2_sb")
    press(channel, 1, "FCIDblue_moveFrom_201_2_sb")
    press(channel, 1, "FCIDblue_moveThisShip_201_starbase_2_sb")
    press(channel, 1, "FCIDblue_moveTo_201_starbase_301_2_q0_sb")
    assert any("Mobile Monasteries bonus" in content for content, _ in channel.sent)


def test_the_missile_summary_is_posted_before_the_fates_prompt(make_game, no_random, quiet_combat, run):
    game = fates_game(make_game, no_random, [2])
    game.gamestate["players"]["1"]["interceptor_parts"] = ["anm", "hul"]
    inter = FakeInteraction()
    run(Combat.rollDice(game, f"rollDice_{POS}_blue_103_deleteMsg", inter))
    assert pending_fates(game)
    assert "rolled the following missiles" in inter.channel.sent[0][0]


def test_a_starbase_first_react_move_leaves_the_normal_move_available(monastery, press):
    game, channel = monastery
    game.gamestate["board"]["201"]["player_ships"].append("blue-cru")
    game.get_player(1)["passed"] = True
    game.update()
    press(channel, 1, "FCIDblue_startMove")
    press(channel, 1, "FCIDblue_moveFrom_201_1")
    press(channel, 1, "FCIDblue_moveThisShip_201_starbase_1_all")
    press(channel, 1, "FCIDblue_moveTo_201_starbase_301_1_q0_all")
    assert "FCIDblue_startMove_2" in buttons(channel)
    assert "FCIDblue_startMove_2_sb" not in buttons(channel)
    press(channel, 1, "FCIDblue_startMove_2")
    press(channel, 1, "FCIDblue_moveFrom_201_2")
    assert "FCIDblue_moveThisShip_201_cruiser_2_all" in buttons(channel)
    press(channel, 1, "FCIDblue_moveThisShip_201_cruiser_2_all")
    press(channel, 1, "FCIDblue_moveTo_201_cruiser_301_2_q0_all")
    assert reload(game).get_player(1)["move_action_counters"] == 1


def test_a_starbase_first_react_upgrade_leaves_the_normal_upgrade_available(start_game, run, press):
    game, channel = start_game(factions=["sent", "eri"])
    game.get_player(1)["passed"] = True
    game.update()
    press(channel, 1, "FCIDblue_startUpgrade")
    press(channel, 1, "FCIDblue_upgradeShip_2_starbase_dummy")
    press(channel, 1, "FCIDblue_selectOldPart_2_starbase_empty_dummy_3")
    press(channel, 1, "FCIDblue_chooseUpgrade_2_starbase_empty_hul_3_dummy")
    assert "FCIDblue_upgradeShip_1_interceptor_dummy" in buttons(channel)
    press(channel, 1, "FCIDblue_upgradeShip_1_interceptor_dummy")
    press(channel, 1, "FCIDblue_selectOldPart_1_interceptor_empty_dummy_3")
    press(channel, 1, "FCIDblue_chooseUpgrade_1_interceptor_empty_hul_3_dummy")
    state = reload(game)
    assert state.get_player(1)["interceptor_parts"][3] == "hul"
    assert state.get_player(1)["upgrade_action_counters"] == 1


def test_a_forged_starbase_move_cannot_enter_an_uncontrolled_sector(monastery, run):
    game, channel = monastery
    player = game.get_player(1)
    inter = FakeInteraction(channel)
    run(MoveButtons.moveTo(game, player, inter, "moveTo_201_starbase_302_1_q0_all",
                           player_helper(game, "blue")))
    assert "cannot move" in inter.followup.sent[-1][0]
    assert "blue-sb" in reload(game).gamestate["board"]["201"]["player_ships"]
    assert "blue-sb" not in reload(game).gamestate["board"]["302"]["player_ships"]


def test_a_stale_move_to_after_finish_cannot_duplicate_a_starbase(monastery, press, run):
    game, channel = monastery
    press(channel, 1, "FCIDblue_startMove")
    press(channel, 1, "FCIDblue_moveFrom_201_1")
    press(channel, 1, "FCIDblue_moveThisShip_201_starbase_1_all")
    press(channel, 1, "FCIDblue_moveTo_201_starbase_301_1_q0_all")
    stock = reload(game).get_player(1)["ship_stock"][3]
    press(channel, 1, "FCIDblue_finishAction")
    state = reload(game)
    inter = FakeInteraction(channel)
    run(MoveButtons.moveTo(state, state.get_player(1), inter,
                           "moveTo_201_starbase_301_2_q0_all", player_helper(state, "blue")))
    after = reload(game)
    assert after.gamestate["board"]["301"]["player_ships"].count("blue-sb") == 1
    assert after.get_player(1)["ship_stock"][3] == stock
    assert "already finished" in inter.followup.sent[-1][0]


def test_the_react_bonus_move_is_starbase_only_even_through_a_stale_id(monastery, press, run):
    game, channel = monastery
    game.gamestate["board"]["201"]["player_ships"].append("blue-cru")
    game.get_player(1)["passed"] = True
    game.update()
    press(channel, 1, "FCIDblue_startMove")
    press(channel, 1, "FCIDblue_moveFrom_201_1")
    press(channel, 1, "FCIDblue_moveThisShip_201_cruiser_1_all")
    press(channel, 1, "FCIDblue_moveTo_201_cruiser_302_1_q0_all")
    assert "FCIDblue_startMove_2_sb" in buttons(channel)
    state = reload(game)
    inter = FakeInteraction(channel)
    run(MoveButtons.moveTo(state, state.get_player(1), inter,
                           "moveTo_302_cruiser_201_2_q0_all", player_helper(state, "blue")))
    after = reload(game)
    assert "Starbases only" in inter.followup.sent[-1][0]
    assert "blue-cru" in after.gamestate["board"]["302"]["player_ships"]
    assert "blue-cru" not in after.gamestate["board"]["201"]["player_ships"]


def test_a_stale_upgrade_id_cannot_bypass_the_react_cap_or_starbase_bonus(start_game, press, run):
    game, channel = start_game(factions=["sent", "eri"])
    game.get_player(1)["passed"] = True
    game.update()
    press(channel, 1, "FCIDblue_startUpgrade")
    press(channel, 1, "FCIDblue_upgradeShip_2_interceptor_dummy")
    press(channel, 1, "FCIDblue_selectOldPart_2_interceptor_empty_dummy_3")
    press(channel, 1, "FCIDblue_chooseUpgrade_2_interceptor_empty_hul_3_dummy")
    state = reload(game)
    inter = FakeInteraction(channel)
    run(UpgradeButtons.upgradeShip(state, state.get_player(1), inter,
                                   "upgradeShip_2_cruiser_dummy", player_helper(state, "blue")))
    assert "Starbases only" in inter.followup.sent[-1][0]
    state = reload(game)
    run(UpgradeButtons.chooseUpgrade(state, state.get_player(1), FakeInteraction(channel),
                                     "chooseUpgrade_1_starbase_empty_hul_3_dummy",
                                     player_helper(state, "blue")))
    assert reload(game).get_player(1)["upgrade_action_counters"] == 1
    state = reload(game)
    inter = FakeInteraction(channel)
    run(UpgradeButtons.upgradeShip(state, state.get_player(1), inter,
                                   "upgradeShip_2_starbase_dummy", player_helper(state, "blue")))
    assert "No Upgrade activations remain" in inter.followup.sent[-1][0]


def test_a_stale_build_spend_cannot_build_free_duplicates(start_game, run):
    game, channel = start_game(factions=["sent", "eri"])
    player = game.get_player(1)
    player.update(passed=True, materials=24, science=10, money=10)
    game.update()
    run(BuildButtons.finishBuild(game, player, FakeInteraction(channel),
                                 "finishBuild_blue-sb;blue-int_6_201"))
    state = reload(game)
    p = state.get_player(1)
    first = FakeInteraction(channel)
    run(BuildButtons.finishSpendForBuild(
        state, p, first, "finishSpendForBuild_blue-sb;blue-int_201_24_10_10", player_helper(state, "blue")))
    after_first = reload(game)
    ships = list(after_first.gamestate["board"]["201"]["player_ships"])
    assert ships.count("blue-sb") == 2 and ships.count("blue-int") == 1
    state = reload(game)
    p = state.get_player(1)
    second = FakeInteraction(channel)
    run(BuildButtons.finishSpendForBuild(
        state, p, second, "finishSpendForBuild_blue-sb;blue-int_201_24_10_10", player_helper(state, "blue")))
    after_second = reload(game)
    assert list(after_second.gamestate["board"]["201"]["player_ships"]) == ships
    assert after_second.get_player(1)["materials"] == 24
    assert "already finished" in second.channel.sent[-1][0]


def test_spent_favour_reroll_voids_the_sibling_prompt(make_game, no_random, quiet_combat, run):
    game = fates_game(make_game, no_random, [6, 6, 2], ships=("blue-int", "blue-int"))
    inter = roll(game, run)
    first, second = pending_fates(game)
    second_message_id = second["message_id"]
    click(game, run, first, "reroll", inter)
    assert pending_fates(game) == []
    second_message = next(m for m in inter.channel.messages if m.id == second_message_id)
    assert second_message.edited.get("view") is None
    assert "already used" in second_message.edited.get("content", "")
    assert game.gamestate["board"][POS]["damage_tracker"]["red-int"] == 1
