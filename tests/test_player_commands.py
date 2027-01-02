import pytest

from Buttons.Research import ResearchButtons
from Buttons.Turn import TurnButtons
from Buttons.Upgrade import upgrade_activation_limit
from commands.player_commands import PlayerCommands
from helpers.DrawHelper import DrawHelper
from helpers.ShipHelper import PlayerShip
from tests.fakes import FakeChannel, FakeInteraction, buttons, player_stats, reload


@pytest.mark.parametrize("faction, field, counter", [
    ("wra", "wraithSouls", None),
    ("mag", "magPartPoints", "mag_points"),
])
def test_adjust_faction_counter_persists_on_old_saves(make_game, run, faction, field, counter):
    player = player_stats(faction)
    del player[field]
    del player["faction_counters"]
    game = make_game({"players": {"1": player, "2": player_stats("hyd", color="red")}, "board": {}})
    interaction = FakeInteraction(FakeChannel("t-actions"), user_id=1)
    command = PlayerCommands(None)
    points_before = DrawHelper(game.gamestate).get_public_points(player, False)
    power_before = PlayerShip(player, "int").total_energy

    run(command.adjust_faction_counter.callback(command, interaction, 2, counter=counter))

    state = reload(game)
    updated = state.get_player(1)
    assert updated[field] == 2
    assert DrawHelper(state.gamestate).get_public_points(updated, False) == points_before + 2
    if faction == "wra":
        assert PlayerShip(updated, "int").total_energy == power_before + 2
    assert "from 0 to 2" in interaction.followup.sent[-1][0]

    other_player = FakeInteraction(interaction.channel, user_id=2)
    run(command.adjust_faction_counter.callback(command, other_player, -3, player=interaction.user))

    assert reload(game).get_player(1)[field] == 0


def test_adjust_faction_counter_changes_the_vorlons_next_tech_masters_surcharge(make_game, run):
    player = player_stats("vor")
    player.pop("faction_counters", None)
    game = make_game({"players": {"1": player}})
    interaction = FakeInteraction(FakeChannel("t-actions"), user_id=1)
    command = PlayerCommands(None)
    tech = {"track": "grid", "base_cost": 6, "min_cost": 4}
    cost_before = ResearchButtons.calculate_cost(tech, "military", player)

    run(command.adjust_faction_counter.callback(command, interaction, 2))

    updated = reload(game).get_player(1)
    assert updated["techMasterUses"] == 2
    assert ResearchButtons.calculate_cost(tech, "military", updated) == cost_before + 2


@pytest.mark.parametrize("faction, counter, feedback", [
    ("hyd", None, "has no adjustable faction counters"),
    ("wra", "money", "Available counters are `souls`"),
])
def test_adjust_faction_counter_allows_only_registered_counters(make_game, run, faction, counter, feedback):
    player = player_stats(faction)
    game = make_game({"players": {"1": player}})
    interaction = FakeInteraction(FakeChannel("t-actions"), user_id=1)
    command = PlayerCommands(None)

    run(command.adjust_faction_counter.callback(command, interaction, 2, counter=counter))

    assert reload(game).get_player(1) == player
    assert feedback in interaction.followup.sent[-1][0]


@pytest.mark.parametrize("faction, passed, activations", [
    ("gob", False, 1), ("gob", True, 1), ("sent", False, 1), ("sent", True, 2),
])
def test_upgrade_command_starts_a_fresh_action_with_its_own_limit(start_game, run, press,
                                                               faction, passed, activations):
    game, channel = start_game(factions=[faction, "eri"])
    player = game.get_player(1)
    player.update(passed=passed, actionFinished=True, upgradeActionActive=False,
                  upgradeActivationsUsed=3, upgradeActionCharged=True,
                  reactUpgradeNeedsStarbase=True, battleFocusUsed=["int"])
    game.update()
    discs = player["influence_discs"]
    counters = player["upgrade_action_counters"]
    command = PlayerCommands(None)
    interaction = FakeInteraction(channel, user_id=1)
    interaction.message = None

    run(command.upgrade.callback(command, interaction))
    assert f"FCIDblue_upgradeShip_{activations}_interceptor_dummy" in buttons(channel)
    inter = press(channel, 1, f"FCIDblue_upgradeShip_{activations}_interceptor_dummy")
    assert not inter.followup.sent
    press(channel, 1, f"FCIDblue_selectOldPart_{activations}_interceptor_empty_dummy_3")
    press(channel, 1, f"FCIDblue_chooseUpgrade_{activations}_interceptor_empty_hul_3_dummy")
    if activations == 2:
        assert "FCIDblue_upgradeShip_1_starbase_dummy" in buttons(channel)
        inter = press(channel, 1, "FCIDblue_upgradeShip_1_cruiser_dummy")
        assert "Starbases only" in inter.followup.sent[-1][0]
        press(channel, 1, "FCIDblue_upgradeShip_1_starbase_dummy")
        press(channel, 1, "FCIDblue_selectOldPart_1_starbase_empty_dummy_3")
        press(channel, 1, "FCIDblue_chooseUpgrade_1_starbase_empty_hul_3_dummy")

    saved = reload(game).get_player(1)
    assert saved["interceptor_parts"][3] == "hul"
    assert saved["influence_discs"] == discs - 1
    assert saved["upgrade_action_counters"] == counters + 1
    assert not any("upgradeShip" in cid for cid in buttons(channel))
    inter = press(channel, 1, "FCIDblue_upgradeShip_1_cruiser_dummy")
    assert "No Upgrade activations remain" in inter.followup.sent[-1][0]

    press(channel, 1, "FCIDblue_finishAction")
    state = reload(game)
    TurnButtons.startNewTurn(state.get_player(1), state)
    press(channel, 1, "FCIDblue_startUpgrade")
    saved = reload(game).get_player(1)
    assert upgrade_activation_limit(saved) == (activations if passed else saved["upgrade_apt"])


def test_move_command_opens_one_free_move_after_a_finished_action(start_game, run, press):
    game, channel = start_game(factions=["gob", "eri"])
    game.add_tile("301", 0, "202")
    player = game.get_player(1)
    player.update(actionFinished=True, moveActionActive=False, movesThisAction=3)
    game.update()
    discs = player["influence_discs"]
    counters = player["move_action_counters"]
    command = PlayerCommands(None)
    interaction = FakeInteraction(channel, user_id=1)
    interaction.message = None

    run(command.move.callback(command, interaction))
    assert "FCIDblue_moveFrom_201_8" in buttons(channel)
    press(channel, 1, "FCIDblue_moveFrom_201_8")
    press(channel, 1, "FCIDblue_moveThisShip_201_interceptor_8_all")
    press(channel, 1, next(cid for cid in buttons(channel)
                           if cid.startswith("FCIDblue_moveTo_201_interceptor_301_8")))

    state = reload(game)
    assert state.gamestate["board"]["301"]["player_ships"] == ["blue-int"]
    assert state.get_player(1)["influence_discs"] == discs
    assert state.get_player(1)["move_action_counters"] == counters
    assert not any("startMove" in cid for cid in buttons(channel))
