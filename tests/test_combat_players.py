"""Orphaned colors must be reported before combat setup changes the save."""
import copy

import pytest

from Buttons.Turn import TurnButtons
from commands.game_commands import GameCommands
from helpers.CombatHelper import Combat
from tests.fakes import FakeInteraction, POS, board_tile, player_helper, players, reload


@pytest.mark.parametrize("units, owner", [
    (["blue-cru", "yellow-cru"], 0),
    (["blue-cru"], "yellow"),
])
def test_start_combats_reports_orphan_colors_without_changing_state(make_game, run, units, owner):
    game = make_game({"players": players("blue", "red"), "board": board_tile(units, owner),
                      "activePlayerColor": ["blue"], "tilesToResolve": [999],
                      "queuedQuestions": ["pending"], "queuedDraws": ["pending"],
                      "peopleToCheckWith": ["red"]})
    before = copy.deepcopy(game.gamestate)
    interaction = FakeInteraction()

    assert run(Combat.startCombatThreads(game, interaction)) is False

    assert reload(game).gamestate == before
    assert not interaction.channel.threads
    report = interaction.channel.sent[-1][0]
    assert f"yellow in position {POS}" in report
    assert "no matching player" in report


@pytest.mark.parametrize("action", ["passForRound", "endTurn"])
def test_round_end_can_retry_combat_after_orphan_color_is_corrected(start_game, run, action):
    game, channel = start_game(factions=["swa", "hiv"])
    game.gamestate["board"]["201"]["player_ships"].append("yellow-cru")
    game.get_player(2)["passed"] = True
    if action == "endTurn":
        game.get_player(1)["passed"] = True
    game.update()
    interaction = FakeInteraction(channel, user_id=1, role_names=[game.game_id])
    blue = game.get_player(1)
    money_before = blue["money"]

    if action == "endTurn":
        run(TurnButtons.endTurn(blue, game, interaction))
    else:
        run(TurnButtons.passForRound(blue, game, interaction, player_helper(game, "blue")))

    assert not channel.threads
    assert interaction.message.id not in channel.deleted
    assert not any("runUpkeep" == getattr(item, "custom_id", None)
                   for content, kwargs in channel.sent
                   for item in getattr(kwargs.get("view"), "children", []))

    game = reload(game)
    units = game.gamestate["board"]["201"]["player_ships"]
    units[units.index("yellow-cru")] = "red-cru"
    game.update()
    run(TurnButtons.passForRound(game.get_player(1), game, interaction, player_helper(game, "blue")))

    assert channel.threads
    assert reload(game).get_player(1)["money"] == money_before
    assert any("Combat will occur" in content for content, kwargs in channel.sent if content)


def test_upkeep_cannot_bypass_an_orphan_color_without_a_battle(start_game, run):
    game, channel = start_game()
    game.gamestate["board"]["201"]["player_ships"] = ["yellow-cru"]
    for player in game.gamestate["players"].values():
        player["passed"] = True
    game.update()
    before = copy.deepcopy(game.gamestate)

    run(TurnButtons.runUpkeep(game, FakeInteraction(channel)))

    assert reload(game).gamestate == before
    assert "yellow in position 201" in channel.sent[-1][0]


def test_start_combats_command_does_not_report_success_for_orphan_colors(make_game, run):
    game = make_game({"players": players("blue", "red"),
                      "board": board_tile(["blue-cru", "yellow-cru"], 0)})
    interaction = FakeInteraction()
    interaction.channel.name = f"{game.game_id}-actions"
    command = GameCommands(None)

    run(command.start_combats.callback(command, interaction))

    assert not interaction.followup.sent
    assert "no matching player" in interaction.channel.sent[-1][0]
