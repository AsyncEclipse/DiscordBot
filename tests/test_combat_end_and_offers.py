"""Battles that ended twice or never, early repairs, and tiles or techs that may not be offered."""
import random

import pytest

from Buttons.Draft import DraftButtons
from helpers.CombatHelper import Combat
from helpers.GamestateHelper import GamestateHelper
from setup.GameInit import GameInit
from tests.fakes import (FakeChannel, FakeInteraction, POS, offered_ids, player_stats, reload)


@pytest.fixture
def table(make_game, press):
    """A hand-written save plus a channel; buttons go through ButtonListener."""
    def make(players, ships, **tile):
        game = make_game({"advanced_ai": 0, "wa_ai": 0, "player_count": len(players), "rift_cannon": 1,
                          "players": {str(i): p for i, p in enumerate(players, 1)},
                          "board": {POS: {"owner": 0, "sector": 101, "disctile": 0, "player_ships": ships,
                                          **tile}}})
        channel = FakeChannel("t-actions")
        seats = {p["color"]: i for i, p in enumerate(players, 1)}

        def click(color, button):
            return press(channel, seats[color], f"FCID{color}_{button}")
        return game, channel, click
    return make


def ids(channel, part):
    return [c.custom_id for _, kw in channel.sent for c in getattr(kw.get("view"), "children", [])
            if part in c.custom_id]


def engage(game, channel, run):
    game.setCombatants([c for side in Combat.currentPairing(game, POS) for c in side], POS)
    run(Combat.startCombat(game, channel, POS))


def test_damage_is_kept_for_bombing(table, run, no_random):
    blue = player_stats("hyd", color="blue", base_cruiser_speed=1, cruiser_parts=["rican", "ioc", "hul"])
    red = player_stats("hyd", color="red", base_interceptor_speed=5, interceptor_parts=["ioc"],
                       owned_tiles=[POS])
    game, channel, click = table([blue, red], ["red-int", "blue-cru"], owner="red", money_pop=[1])
    engage(game, channel, run)
    no_random([6, 3, 6, 1, 1])  # red hits; blue: rift blank, ion kills; bombing: rift 1 (backfire), ion miss
    click("red", f"rollDice_{POS}_red_5_deleteMsg")
    assert reload(game).gamestate["board"][POS]["damage_tracker"] == {"blue-cru": 1}
    click("blue", f"rollDice_{POS}_blue_1_deleteMsg")
    bombing = ids(channel, f"rollDice_{POS}_blue_1000")[-1]
    click("blue", bombing.split("_", 1)[1])
    assert any("against the population" in (c or "") for c, _ in channel.sent)
    ships = reload(game).gamestate["board"][POS]["player_ships"]
    assert "blue-cru" not in ships, f"1 damage + 1 backfire on a 1-hull Cruiser, yet it survived: {ships}"


def test_one_draw_per_player_when_a_later_ship_type_wins(table, run, no_random):
    blue = player_stats("hyd", color="blue", base_interceptor_speed=4, base_cruiser_speed=4,
                        interceptor_parts=["rican", "hul"], cruiser_parts=["ioc"])
    red = player_stats("hyd", color="red", base_interceptor_speed=1)
    game, channel, click = table([blue, red], ["red-int", "blue-int", "blue-cru"])
    engage(game, channel, run)
    no_random([1, 6])  # interceptor's rift die backfires, then the cruiser's ion kills the last enemy
    click("blue", ids(channel, "_blue_4")[-1].split("_", 1)[1])
    offers = [(o["color"], o["count"]) for o in reload(game).gamestate["reputationOffers"].values()]
    assert sorted(c for c, _ in offers) == ["blue", "red"], f"reputation offers: {offers}"


def test_declining_the_last_lyra_reroll_ends_the_battle(table, run, no_random):
    blue = player_stats("lyr", color="blue", base_cruiser_speed=5, cruiser_parts=["ioc", "ioc"])
    red = player_stats("hyd", color="red", base_interceptor_speed=1)
    game, channel, click = table([blue, red], ["red-int", "blue-cru"])
    engage(game, channel, run)
    no_random([2, 2, 6])  # both dice miss; the first reroll kills the only enemy
    click("blue", f"rollDice_{POS}_blue_5_deleteMsg")
    click("blue", f"lyraReroll_{POS}_1")
    assert "red-int" not in reload(game).gamestate["board"][POS]["player_ships"]
    click("blue", f"lyraDecline_{POS}_2")
    state = reload(game).gamestate
    assert not state["board"][POS].get("lyraRerollPending")
    assert state.get("reputationOffers"), "battle has one side left but no reputation was ever offered"


def lose_home_and_give(game, disc):
    game.remove_control("blue", "201")
    game.remove_units(["blue-int"], "201")
    game.add_control("red", "201")
    game.gamestate["discTiles"].append(disc)
    game.update()


def test_no_ship_in_a_lost_starting_sector(start_game, press):
    game, channel = start_game()
    player = game.getPlayerObjectFromColor("blue")
    player["science"] = 30
    game.gamestate["available_techs"].append("anl")  # Ancient Labs
    lose_home_and_give(game, "cru")
    press(channel, 1, "FCIDblue_startResearch")
    press(channel, 1, ids(channel, "getTech_anl")[0])
    press(channel, 1, "FCIDblue_getTech_anl_nano")  # a Rare Tech asks which row
    assert "anl" in reload(game).getPlayerObjectFromColor("blue")["nano_tech"]
    use = ids(channel, "usedDiscForAbility_cru_201")
    if use:
        press(channel, 1, use[0])
    ships = reload(game).gamestate["board"]["201"]["player_ships"]
    assert "blue-cru" not in ships, f"blue's Cruiser was placed in red's sector: {ships}"


def test_ancient_tech_never_grants_a_rare_tech(start_game, press):
    game, channel = start_game()
    player = game.getPlayerObjectFromColor("blue")
    player["military_tech"] = ["neb", "stb"]
    player["grid_tech"] = ["gas", "fus"]
    player["nano_tech"] = ["nar", "fud"]
    game.gamestate["available_techs"] = ["ans", "imh", "poc"]  # Antimatter Splitter is rare, cost 5
    game.gamestate["discTiles"].append("tec")
    game.addDiscTile("201")
    press(channel, 1, "FCIDblue_exploreDiscoveryTile_201")
    press(channel, 1, "FCIDblue_usedDiscForAbility_tec_201")
    for button in ids(channel, "getFreeTech_ans_nano")[:1]:
        press(channel, 1, button)
    after = reload(game)
    blue = after.getPlayerObjectFromColor("blue")
    owned = blue["military_tech"] + blue["grid_tech"] + blue["nano_tech"]
    assert "ans" not in owned, f"rare tech granted by Ancient Tech: {owned}"


def guardians_of(run, players):
    names = [[i, f"<@{i}>"] for i in range(1, players + 1)]
    GameInit("g", names, "def", True, True, False, False).create_game()
    game = GamestateHelper(None, "aeb1")
    game.setup_techs_and_outer_rim(max(players, 2), False, False)  # as /setup does
    run(DraftButtons.generalSetup(FakeInteraction(), game, list(range(1, players + 1)), ["hyd", "eri"][:players]))
    return sorted(t["sector"] for t in reload(game).gamestate["board"].values() if t["sector"].startswith("27"))


@pytest.mark.parametrize("seed", range(8))
def test_no_guardian_sector_is_placed_twice(games_dir, run, seed):
    random.seed(seed)
    assert guardians_of(run, 2) == ["271", "272", "273", "274"]


def test_a_solo_game_still_gets_its_five_guardians(games_dir, run):
    assert len(guardians_of(run, 1)) == 5


def test_rift_backfire_waits_for_the_hit_to_be_aimed(table, run, no_random):
    blue = player_stats("hyd", color="blue", base_interceptor_speed=5, interceptor_parts=["rican"])
    red = player_stats("hyd", color="red", base_interceptor_speed=1, base_cruiser_speed=1)
    game, channel, click = table([blue, red], ["red-int", "red-cru", "blue-int"])
    engage(game, channel, run)
    no_random([6])  # 3 damage on a red ship of blue's choice, 1 backfire kills blue's only ship
    click("blue", f"rollDice_{POS}_blue_5_deleteMsg")
    early = [(o["color"], o["count"]) for o in reload(game).gamestate.get("reputationOffers", {}).values()]
    click("blue", ids(channel, "assignHitTo_101_blue_red-int")[0].split("_", 1)[1])
    final = [(o["color"], o["count"]) for o in reload(game).gamestate["reputationOffers"].values()]
    assert not early and sorted(final) == [("blue", 2), ("red", 2)], f"before aiming {early}; after {final}"


def exploded(start_game, *ships):
    game, channel = start_game()
    game.add_tile("102", 0, "supernovaExploded")
    for ship in ships:
        game.add_units([ship], "102")
    return game, channel


def test_passing_works_with_a_ship_in_an_exploded_supernova(start_game, press):
    game, channel = exploded(start_game, "blue-int")
    press(channel, 1, "FCIDblue_passForRound")
    assert reload(game).getPlayerObjectFromColor("blue")["passed"]
    assert Combat.findUnownedTilesToTakeOver(reload(game)) == []  # it takes no Influence Disc


def test_a_battle_in_an_exploded_supernova_can_finish(start_game, press, run, no_random):
    game, channel = exploded(start_game, "blue-int", "red-int")
    run(Combat.startCombatThreads(game, FakeInteraction(channel, role_names=["aeb1"])))
    game = reload(game)
    game.destroy_ship("red-int", "102", "blue")
    run(Combat.checkCombatEnd(game, FakeInteraction(channel, role_names=["aeb1"]), "102", 2))
    state = reload(game).gamestate
    assert sorted(o["color"] for o in state["reputationOffers"].values()) == ["blue", "red"]
    assert not ids(channel, "addInfluenceFinish_102")


@pytest.mark.parametrize("has_shrines", [False, True])
def test_lyra_shrines_let_ships_retreat_through_one_wormhole(start_game, has_shrines):
    game, _ = start_game()
    blue = game.getPlayerObjectFromColor("blue")
    blue["faction"], blue["shrine_in_storage"] = "lyr", [0 if has_shrines else 1] * 3 + [1] * 6
    game.add_tile("101", 0, "101")
    game.add_control("blue", "101")
    game.update()
    board = game.gamestate["board"]
    board["101"]["wormholes"], board["101"]["player_ships"] = list(range(6)), []
    game.add_tile("102", 0, "102")
    board["102"]["wormholes"] = []
    assert ("101" in Combat.getRetreatTiles(game, "102", "blue")) is has_shrines
