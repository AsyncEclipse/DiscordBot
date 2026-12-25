import json

import pytest

from helpers.DrawHelper import DrawHelper
from tests.fakes import buttons, reload


@pytest.fixture
def cog_reaction(start_game, press, monkeypatch):
    monkeypatch.setattr(DrawHelper, "player_area", lambda *args: None)
    monkeypatch.setattr(DrawHelper, "show_player_ship", lambda *args: None)
    game, channel = start_game(factions=["cog", "eri"])
    state = reload(game)
    state.gamestate["board"]["201"]["player_ships"] = ["blue-int"] * 4
    state.get_player(1)["passed"] = True
    state.update()
    press(channel, 1, "FCIDblue_startUpgrade")
    return state, channel, state.get_player(1)["influence_discs"]


def test_adaptive_transformation_is_the_whole_reaction(cog_reaction, press):
    game, channel, discs = cog_reaction

    press(channel, 1, "FCIDblue_adaptiveStart_3_dummy")
    press(channel, 1, "FCIDblue_adaptiveSector_201_3_dummy")
    press(channel, 1, "FCIDblue_adaptiveSwap_int_cru_201_3_dummy")

    assert sorted(buttons(channel)) == ["FCIDblue_finishAction", "FCIDblue_undoAdaptive"]
    assert reload(game).get_player(1)["influence_discs"] == discs - 1


def test_no_adaptive_transformation_after_a_reaction_part(cog_reaction, press):
    game, channel, discs = cog_reaction

    press(channel, 1, "FCIDblue_upgradeShip_3_interceptor_dummy")
    press(channel, 1, "FCIDblue_chooseUpgrade_3_interceptor_empty_hul_3_dummy")

    assert not any("_adaptiveStart_" in custom_id for custom_id in buttons(channel))
    assert reload(game).get_player(1)["influence_discs"] == discs - 1


@pytest.fixture
def influence(start_game, press):
    game, channel = start_game()
    state = reload(game)
    for position in ("102", "103"):
        state.add_tile(position, 0, "102")
    state.add_control("blue", "102")
    state.update()

    def click(custom_id):
        press(channel, 1, f"FCIDblue_{custom_id}")

    def owners():
        board = reload(state).gamestate["board"]
        return [board[position]["owner"] for position in ("102", "103")]

    click("startInfluence")
    return click, owners, state


def test_a_sector_cannot_be_left_and_retaken_in_one_action(influence):
    click, owners, game = influence

    click("removeInfluenceFinish_102_normal")
    click("addInfluenceFinish_102")

    assert owners() == [0, 0]
    # moving the disc on to another sector is still the same single activation
    click("addInfluenceFinish_103")
    assert owners() == [0, "blue"]
    assert reload(game).get_player(1)["influenceActionUsed"] == 1


def test_a_sector_cannot_be_taken_and_left_in_one_action(influence):
    click, owners, game = influence

    click("addInfluenceFinish_103")
    click("removeInfluenceFinish_103_normal")

    assert owners() == ["blue", "blue"]


@pytest.mark.parametrize("ending", ["finishInfluenceAction", "restartTurn"])
def test_used_sectors_are_forgotten_when_the_action_ends(influence, ending):
    click, owners, game = influence
    click("removeInfluenceFinish_102_normal")

    click(ending)

    assert "influenceActionSectors" not in reload(game).get_player(1)


def _research(start_game, press, faction, science_short, money, materials=0):
    game, channel = start_game(factions=[faction, "eri"])
    with open("data/techs.json") as f:
        cost = json.load(f)["fus"]["base_cost"]
    state = reload(game)
    state.gamestate["available_techs"] = ["fus"]
    state.get_player(1).update(science=cost - science_short, money=money, materials=materials, grid_tech=[])
    state.update()
    press(channel, 1, "FCIDblue_startResearch")
    press(channel, 1, "FCIDblue_getTech_fus_grid")

    def pay(resource):
        press(channel, 1, f"FCIDblue_payAtRatio_{resource}")
        return reload(state).get_player(1)

    return pay


@pytest.mark.parametrize("faction, kept", [("rho", 1), ("hyd", 0)])
def test_paying_one_science_with_money(start_game, press, faction, kept):
    pay = _research(start_game, press, faction, science_short=1, money=6)

    player = pay("money")

    assert (player["money"], player["science"]) == (6 - player["trade_value"], kept)


def test_rho_surplus_counts_earlier_payments(start_game, press):
    pay = _research(start_game, press, "rho", science_short=2, money=3, materials=3)

    assert pay("materials")["science"] == 0
    assert pay("money")["science"] == 1
