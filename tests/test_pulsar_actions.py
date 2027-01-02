"""A Pulsar sector's free Move action.

A Pulsar lets its owner take a free Move action: one ship moves, no move activation
is spent and no influence disc is paid. Reported from the official server: pressing
"Do Pulsar Move" offered no ships at all and said the player had 0 activations left.
"""
import pytest

from tests.fakes import buttons, reload


def pulsar_game(start_game):
    game, channel = start_game(factions=["atl", "eri"])
    game.add_tile("301", 0, "202")
    game.gamestate["board"]["201"].update({"type": "pulsar", "currentAction": "upgrade"})
    game.update()
    return game, channel


def test_pulsar_move_offers_a_ship_to_move(start_game, press):
    game, channel = pulsar_game(start_game)

    press(channel, 1, "FCIDblue_pulsarAction_201_move")

    assert "FCIDblue_moveFrom_201_8" in buttons(channel)


def test_pulsar_move_moves_one_ship_for_free(start_game, press):
    game, channel = pulsar_game(start_game)
    discs = game.get_player(1)["influence_discs"]

    press(channel, 1, "FCIDblue_pulsarAction_201_move")
    press(channel, 1, "FCIDblue_moveFrom_201_8")
    press(channel, 1, "FCIDblue_moveThisShip_201_interceptor_8_all")
    press(channel, 1, next(cid for cid in buttons(channel)
                           if cid.startswith("FCIDblue_moveTo_201_interceptor_301_8")))

    state = reload(game)
    assert state.gamestate["board"]["301"]["player_ships"] == ["blue-int"]
    assert state.get_player(1)["influence_discs"] == discs
    # A free move is not a Move action, so it neither opens a second ship nor an extra activation.
    assert not any("startMove" in cid or "moveFrom" in cid for cid in buttons(channel))


@pytest.mark.parametrize("faction", ["gob", "sent"])
def test_pulsar_upgrade_after_a_finished_action_is_one_free_activation(start_game, press, faction):
    game, channel = start_game(factions=[faction, "eri"])
    player = game.get_player(1)
    player.update(upgradeActionActive=False, upgradeActivationsUsed=2,
                  upgradeActionCharged=False, reactUpgradeNeedsStarbase=True)
    game.gamestate["board"]["201"]["currentAction"] = "build"
    game.update()
    discs = player["influence_discs"]
    counters = player["upgrade_action_counters"]

    press(channel, 1, "FCIDblue_pulsarAction_201_upgrade")
    inter = press(channel, 1, "FCIDblue_upgradeShip_1_interceptor_dummy")
    assert not inter.followup.sent
    press(channel, 1, "FCIDblue_selectOldPart_1_interceptor_empty_dummy_3")
    press(channel, 1, "FCIDblue_chooseUpgrade_1_interceptor_empty_hul_3_dummy")

    player = reload(game).get_player(1)
    assert player["interceptor_parts"][3] == "hul"
    assert player["influence_discs"] == discs
    assert player["upgrade_action_counters"] == counters
    assert not any("upgradeShip" in cid for cid in buttons(channel))

    inter = press(channel, 1, "FCIDblue_upgradeShip_1_cruiser_dummy")
    assert "No Upgrade activations remain" in inter.followup.sent[-1][0]

    press(channel, 1, "FCIDblue_undoUpgrade_1_dummy")
    assert reload(game).get_player(1)["interceptor_parts"][3] == "empty"
    press(channel, 1, "FCIDblue_chooseUpgrade_1_interceptor_empty_hul_3_dummy")
    press(channel, 1, "FCIDblue_finishAction")
    assert not reload(game).get_player(1).get("pulsarUpgrade")
