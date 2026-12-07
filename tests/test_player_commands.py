import pytest

from commands.player_commands import PlayerCommands
from helpers.DrawHelper import DrawHelper
from helpers.ShipHelper import PlayerShip
from tests.fakes import FakeChannel, FakeInteraction, player_stats, reload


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
