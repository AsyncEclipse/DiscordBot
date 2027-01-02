"""Goblin Confederacy: Goblin Weapons, Fragile, Pest, Halve Science, 6:1 science trade, Buy 1 Get 1 Free."""
import json

import pytest

from Buttons.DiplomaticRelations import DiplomaticRelationsButtons
from Buttons.DiscoveryTile import DiscoveryTileButtons
from Buttons.Move import MoveButtons
from Buttons.Research import ResearchButtons
from Buttons.Turn import TurnButtons
from Buttons.Upgrade import UpgradeButtons
from helpers import FactionData
from helpers.CombatHelper import Combat
from helpers.PlayerHelper import PlayerHelper
from tests.fakes import POS, FakeInteraction, buttons, player_helper, player_stats, reload


def _combat(make_game, ships, attacker, defender, blue="gob", red="eri"):
    return make_game({
        "advanced_ai": 0, "wa_ai": 0, "player_count": 2, "activePlayerColor": ["blue"],
        "players": {"1": player_stats(blue, color="blue"), "2": player_stats(red, color="red")},
        "board": {"101": {"owner": 0, "sector": 101, "disctile": 0, "player_ships": list(ships),
                          "attacker": attacker, "defender": defender, "engagementRound": 2}},
    }, game_id="aeb1")


def _roll(game, run, color, rolls, no_random):
    ships = game.gamestate["board"]["101"]["player_ships"]
    speed = next(s for s, owner_ship, _n in Combat.getCombatantShipsBySpeed(game, color, ships, "101")
                 if owner_ship == "cru")
    no_random(rolls)
    run(Combat.rollDice(game, f"rollDice_101_{color}_{speed}_deleteMsg", FakeInteraction()))
    return game.gamestate["board"]["101"]


def test_goblin_six_does_one_extra_damage(make_game, no_random, run, quiet_combat):
    game = _combat(make_game, ["blue-cru", "red-cru"], "blue", "red")
    tile = _roll(game, run, "blue", [6], no_random)
    assert "red-cru" not in tile["player_ships"]  # 1 + 1 damage beats the cruiser's 1 hull


def test_goblin_blank_hurts_the_goblins(make_game, no_random, run, quiet_combat):
    game = _combat(make_game, ["blue-cru", "red-cru"], "blue", "red")
    tile = _roll(game, run, "blue", [1], no_random)
    assert tile["damage_tracker"] == {"blue-cru": 1}


def test_fragile_adds_damage_against_goblins_only(make_game, no_random, run, quiet_combat):
    game = _combat(make_game, ["blue-cru", "red-cru"], "red", "blue")
    tile = _roll(game, run, "red", [6], no_random)
    assert "blue-cru" not in tile["player_ships"]  # 1 + 1 Fragile
    game = _combat(make_game, ["blue-cru", "red-cru"], "red", "blue", blue="hyd")
    tile = _roll(game, run, "red", [6], no_random)
    assert tile["damage_tracker"] == {"blue-cru": 1}


def test_pest_refuses_minor_alliances(make_game, run):
    game = make_game({"players": {"1": player_stats("gob")}, "minor_species": ["Cruiser Discount"]})
    player = game.gamestate["players"]["1"]
    inter = FakeInteraction()
    run(DiplomaticRelationsButtons.startMinorRelations(game, player, inter))
    assert "Pest" in inter.channel.sent[-1][0] and not buttons(inter.channel)
    run(DiplomaticRelationsButtons.formMinorRelations(game, player, inter, "formMinorRelations_Cruiser Discount",
                                                      PlayerHelper("1", player)))
    assert player["reputation_track"] == ["mixed", "mixed", "mixed", "rep"]


def test_discovery_science_is_halved_rounding_up():
    gob, hyd = player_stats("gob"), player_stats("hyd")
    assert [FactionData.discovery_science(gob, n) for n in (1, 2, 3, 5)] == [1, 1, 2, 3]
    assert FactionData.discovery_science(hyd, 3) == 3


def test_gain_resource_buttons_halve_only_science(make_game, run):
    game = make_game({"players": {"1": player_stats("gob", science=0, money=0)}})
    player = game.gamestate["players"]["1"]
    inter = FakeInteraction()
    run(ResearchButtons.gain3resource(game, player, PlayerHelper("1", player), inter,
                                      "gain3resource_science_201"))
    run(ResearchButtons.gain5resource(game, player, PlayerHelper("1", player), inter, "gain5resource_science"))
    run(ResearchButtons.gain5resource(game, player, PlayerHelper("1", player), inter, "gain5resource_money"))
    assert (player["science"], player["money"]) == (2 + 3, 5)


def test_science_trades_at_six_to_one(make_game, run):
    game = make_game({"players": {"1": player_stats("gob", science=1, materials=13, money=6)}})
    player = game.gamestate["players"]["1"]
    assert ResearchButtons.getPlayerTotalAvailableScience(player, game) == 1 + 1 + 2
    run(ResearchButtons.payAtRatio(game, player, PlayerHelper("1", player), FakeInteraction(),
                                   "payAtRatio_materials_6"))
    assert player["materials"] == 7
    # a button posted before the ratio rode in the id still trades at the normal value
    run(ResearchButtons.payAtRatio(game, player, PlayerHelper("1", player), FakeInteraction(), "payAtRatio_materials"))
    assert player["materials"] == 4


def test_buy_one_get_one_free_offers_one_cheaper_tech_in_another_tray(make_game, run):
    game = make_game({"players": {"1": player_stats("gob", science=10)},
                      "available_techs": ["orb", "plc", "fus", "nar", "adm"]})
    player = game.gamestate["players"]["1"]
    inter = FakeInteraction()
    tech = {"base_cost": 6, "min_cost": 4, "name": "Orbital", "track": "nano",
            "art_pt": 0, "infdisc": 0, "activ1": 0, "dtile": 0}
    run(ResearchButtons.handle_specific_tech_selection(inter, game, player, PlayerHelper("1", player),
                                                       tech, "nano", "orb"))
    assert player["science"] == 10 - 7  # first cell of the track costs +1
    offered = buttons(inter.channel)
    # military and grid at most 7; nothing for the same (nano) tray, nothing over the cost
    assert set(offered) == {"FCIDblue_getTech_plc_military_free", "FCIDblue_getTech_fus_grid_free",
                            "FCIDblue_declineFreeTech"}
    run(ResearchButtons.getTech(game, player, PlayerHelper("1", player), inter, "getTech_fus_grid_free"))
    assert player["grid_tech"] == ["fus"] and player["science"] == 3  # free
    run(ResearchButtons.getTech(game, player, PlayerHelper("1", player), inter, "getTech_plc_military_free"))
    assert player["military_tech"] == []  # the offer is used up


def test_the_free_tech_offer_skips_techs_the_goblins_own(make_game, run):
    game = make_game({"players": {"1": player_stats("gob", science=10, grid_tech=["fus"])},
                      "available_techs": ["plc", "plc", "fus", "orb"]})
    player = game.gamestate["players"]["1"]
    inter = FakeInteraction()
    run(ResearchButtons.offerFreeSecondTech(game, player, inter, "nano", 7))
    offered = inter.channel.sent[0][1]["view"].children
    assert [button.custom_id for button in offered] == [
        "FCIDblue_getTech_plc_military_free", "FCIDblue_declineFreeTech"]


@pytest.mark.parametrize("finish", ["declineFreeTech", "finishAction", "endTurn"])
def test_free_tech_offer_expires_on_decline_or_turn_completion(start_game, run, press, finish):
    game, channel = start_game(factions=["gob", "eri"])
    with open("data/techs.json") as source:
        game.gamestate["available_techs"] = list(json.load(source))
    game.update()
    run(ResearchButtons.offerFreeSecondTech(game, game.get_player(1), FakeInteraction(channel), "nano", 20))
    assert len(channel.messages) > 1
    stale_button = channel.sent[0][1]["view"].children[0].custom_id
    decline = channel.message_with("FCIDblue_declineFreeTech")
    press(channel, 1, f"FCIDblue_{finish}", decline)
    assert "freeTechOffer" not in reload(game).get_player(1)
    press(channel, 1, stale_button)
    tech = stale_button.split("_")[2]
    assert tech not in PlayerHelper("1", reload(game).get_player(1)).getTechs()


@pytest.mark.parametrize("mode", ["manual", "auto", "lyra", "fates", "targets", "two_dice"])
def test_split_damage_die_applies_fragile_once(make_game, run, press, quiet_combat, no_random, mode):
    faction = {"lyra": "lyr", "fates": "sent"}.get(mode, "hyd")
    game = _combat(make_game, ["blue-int", "red-drd"], "blue", "red", blue=faction, red="gob")
    game.get_player(1).update(interceptor_parts=["anc", "fus", "nud", "empty"], military_tech=["ans"])
    game.get_player(2)["dread_parts"] = ["imh"] * 5 + ["fus", "ioc", "nud"]
    if mode == "targets":
        game.gamestate["board"][POS]["player_ships"].append("red-drd")
    if mode == "two_dice":
        game.gamestate["board"][POS]["player_ships"].append("blue-int")
    no_random([2, 6] if mode == "lyra" else [6, 6])
    inter = FakeInteraction()
    run(Combat.rollDice(game, "rollDice_101_blue_3_deleteMsg", inter, auto=mode == "auto"))
    tile = game.gamestate["board"][POS]
    if mode == "lyra":
        token = next(iter(tile["lyraRerollPending"]))
        run(Combat.resolveLyraReroll(game, inter, POS, token))
    elif mode == "fates":
        [entry] = tile["nineLivesPending"]
        run(Combat.resolveNineLives(game, PlayerHelper("1", game.get_player(1)), inter,
                                    f"nineLives_101_reroll_{entry['token']}"))
    elif mode == "targets":
        choices = [next(child.custom_id for child in kwargs["view"].children if "red-drd:1" in child.custom_id)
                   for content, kwargs in inter.channel.sent if kwargs.get("view")]
        assert len(choices) == 4
        for choice in reversed(choices):
            press(inter.channel, 1, choice)
        assert reload(game).gamestate["board"][POS]["damage_tracker"]["red-drd"] == [0, 5]
        return
    assert tile["damage_tracker"]["red-drd"] == (10 if mode == "two_dice" else 5)


def test_the_free_tech_is_named_in_its_message(make_game, run):
    game = make_game({"players": {"1": player_stats("gob")}, "available_techs": ["plc"]})
    player = game.gamestate["players"]["1"]
    player["freeTechOffer"] = {"tray": "nano", "max_cost": 7}
    inter = FakeInteraction()
    run(ResearchButtons.getTech(game, player, PlayerHelper("1", player), inter, "getTech_plc_military_free"))
    assert "Buy 1 Get 1 Free" in inter.channel.sent[0][0]


def test_the_hit_prompt_shows_fragile_damage_against_goblins(make_game, run):
    game = _combat(make_game, ["blue-cru", "blue-int", "red-cru"], "red", "blue")
    inter = FakeInteraction()
    run(Combat.offerHitPrompt(game, inter, POS, "red", ["blue-cru", "blue-int"], 5, 1))
    assert "You will deal 2 damage." in inter.channel.sent[0][0]


def test_a_goblin_blank_message_names_goblin_weapons(make_game, no_random, run, quiet_combat):
    game = _combat(make_game, ["blue-cru", "red-cru"], "blue", "red")
    inter = FakeInteraction()
    run(Combat.assignHitTo(game, f"assignHitTo_{POS}_blue_blue-cru_1_1", inter, False))
    assert any("Goblin Weapons" in content for content, _ in inter.channel.sent)


@pytest.mark.parametrize("faction, shown", [("gob", False), ("eri", True)])
def test_the_goblins_get_no_minor_species_button(start_game, faction, shown):
    game, _channel = start_game(factions=[faction, "hyd"])
    game.gamestate["minor_species"] = ["Cruiser Discount"]
    view = TurnButtons.getStartTurnButtons(game, game.get_player(1), "red")
    assert ("FCIDblue_startMinorRelations" in [item.custom_id for item in view.children]) == shown


@pytest.mark.parametrize("faction, gained", [("gob", 3), ("hyd", 5)])
def test_a_science_discovery_tile_is_halved_for_the_goblins(make_game, run, faction, gained):
    game = make_game({"players": {"1": player_stats(faction, science=0)}, "player_count": 1,
                      "board": {POS: {"sector": 101, "disctile": 1, "owner": 0, "player_ships": []}}})
    player = game.gamestate["players"]["1"]
    run(DiscoveryTileButtons.usedDiscForAbility(game, PlayerHelper("1", player), FakeInteraction(),
                                                f"usedDiscForAbility_sci_{POS}", player))
    assert player["science"] == gained


def test_goblin_blank_hits_only_the_firing_ship_type(make_game, no_random, run, quiet_combat):
    game = _combat(make_game, ["blue-int", "blue-drd", "red-cru"], "blue", "red")
    speed = next(s for s, ship, _n in Combat.getCombatantShipsBySpeed(
        game, "blue", game.gamestate["board"]["101"]["player_ships"], "101") if ship == "int")
    no_random([1])
    run(Combat.rollDice(game, f"rollDice_101_blue_{speed}_deleteMsg", FakeInteraction()))
    tile = game.gamestate["board"]["101"]
    assert "blue-int" not in tile["player_ships"]
    assert "blue-drd" in tile["player_ships"]
    assert tile.get("damage_tracker", {}).get("blue-drd", 0) == 0


def test_goblin_trade_prompt_names_the_science_rate(make_game, run, quiet_combat):
    game = make_game({"players": {"1": player_stats("gob", science=0, materials=30)},
                      "available_techs": ["plc"], "board": {}})
    player = game.gamestate["players"]["1"]
    tech = {"base_cost": 4, "min_cost": 3, "name": "Plasma Cannon", "track": "military",
            "art_pt": 0, "infdisc": 0, "activ1": 0, "dtile": 0}
    inter = FakeInteraction()
    run(ResearchButtons.handle_specific_tech_selection(
        inter, game, player, PlayerHelper("1", player), tech, "military", "plc"))
    assert any("6:1" in content for content, _ in inter.channel.sent)


def test_ai_allocation_accounts_for_fragile(make_game, monkeypatch):
    from types import SimpleNamespace
    import helpers.CombatHelper as combat_helper
    game = make_game({
        "players": {"1": player_stats("gob", color="blue")},
        "board": {"101": {"owner": 0, "sector": 101, "disctile": 0,
                          "player_ships": ["ai-anc", "blue-cru", "blue-int"]}},
    })
    monkeypatch.setattr(Combat, "getOpponentUnitsThatCanBeHit", staticmethod(
        lambda *args: ["blue-cru", "blue-int"]))
    monkeypatch.setattr(combat_helper, "PlayerShip", lambda player, ship_type, _pos=None: SimpleNamespace(
        ship_type="cruiser" if ship_type == "cru" else "interceptor",
        hull=1 if ship_type == "cru" else 0, cost=4 if ship_type == "cru" else 2, dice=[]))
    assert Combat.getAIHitAllocation(game, "ai", "101", 2, [[5, 1, "yellow"]], 0) == ["blue-cru"]


def test_goblin_research_payment_tracks_and_requires_the_full_cost(start_game, press):
    game, channel = start_game(factions=["gob", "eri"])
    game.gamestate["available_techs"] = ["fud"]
    player = game.get_player(1)
    player.update(science=0, materials=24, money=0)
    game.update()
    press(channel, 1, "FCIDblue_startResearch")
    press(channel, 1, "FCIDblue_getTech_fud_nano")
    assert reload(game).get_player(1)["researchOwed"] == 4
    assert any("4 Science still owed" in (content or "") for content, _ in channel.sent)

    press(channel, 1, "FCIDblue_finishAction")
    assert "actionFinished" not in reload(game).get_player(1)
    assert any("pay the remaining 4 Science" in (content or "") for content, _ in channel.sent)

    for _ in range(4):
        press(channel, 1, "FCIDblue_payAtRatio_materials_6_research")
    player = reload(game).get_player(1)
    assert player["materials"] == 0 and player["researchOwed"] == 0
    assert any("paid in full" in (content or "") for content, _ in channel.sent)

    press(channel, 1, "FCIDblue_payAtRatio_materials_6_research")
    assert reload(game).get_player(1)["materials"] == 0
    game = reload(game)
    game.gamestate["lastButton"] = ""
    game.update()
    press(channel, 1, "FCIDblue_finishAction")
    player = reload(game).get_player(1)
    assert player.get("actionFinished") is True and "researchOwed" not in player


def test_a_passed_goblin_cannot_take_a_second_react_move(start_game, run):
    game, channel = start_game(factions=["gob", "eri"])
    game.add_tile("301", 0, "202")
    player = game.get_player(1)
    player["passed"] = True
    game.update()
    inter = FakeInteraction()
    run(MoveButtons.startMove(game, player, inter, "startMove_2", False))
    assert "No move activations remain" in inter.followup.sent[-1][0]
    assert not any("moveFrom" in cid for cid in buttons(inter.channel))


def test_a_forged_fourth_goblin_move_does_not_move_a_ship(start_game, run):
    game, channel = start_game(factions=["gob", "eri"])
    game.add_tile("301", 0, "202")
    player = game.get_player(1)
    inter = FakeInteraction()
    run(MoveButtons.moveTo(game, player, inter, "moveTo_201_interceptor_301_4_q0_all",
                           PlayerHelper("1", player)))
    assert "No move activations remain" in inter.followup.sent[-1][0]
    assert reload(game).gamestate["board"]["201"]["player_ships"] == ["blue-int"]


def test_a_passed_goblin_cannot_replay_a_second_upgrade(start_game, press, run):
    game, channel = start_game(factions=["gob", "eri"])
    game.get_player(1)["passed"] = True
    game.update()
    press(channel, 1, "FCIDblue_startUpgrade")
    press(channel, 1, "FCIDblue_upgradeShip_2_interceptor_dummy")
    press(channel, 1, "FCIDblue_selectOldPart_2_interceptor_empty_dummy_3")
    press(channel, 1, "FCIDblue_chooseUpgrade_2_interceptor_empty_hul_3_dummy")
    assert reload(game).get_player(1)["upgrade_action_counters"] == 1
    state = reload(game)
    inter = FakeInteraction(channel)
    run(UpgradeButtons.upgradeShip(state, state.get_player(1), inter, "upgradeShip_2_interceptor_dummy",
                                   player_helper(state, "blue")))
    assert "No Upgrade activations remain" in inter.followup.sent[-1][0]


def test_split_die_fragile_preview_does_not_promise_extra_on_every_hit(make_game, no_random, run, quiet_combat):
    game = _combat(make_game, ["blue-int", "red-drd"], "blue", "red", blue="hyd", red="gob")
    game.get_player(1).update(interceptor_parts=["anc", "fus", "nud", "empty"], military_tech=["ans"])
    game.gamestate["board"][POS]["player_ships"].append("red-sb")
    no_random([6])
    inter = FakeInteraction()
    run(Combat.rollDice(game, "rollDice_101_blue_3_deleteMsg", inter))
    prompts = [content for content, _kwargs in inter.channel.sent
               if content and "choose what ship to hit" in content]
    assert len(prompts) == 4
    assert all("Fragile adds +1 once to this die." in content for content in prompts)
    assert all("You will deal 2 damage." not in content for content in prompts)
