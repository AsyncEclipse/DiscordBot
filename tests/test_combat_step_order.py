"""The combat message lists every initiative step. Pressing one out of order must not
skip the step the battle is actually waiting for (a pending missile salvo).
"""
import pytest

from commands.tile_commands import TileCommands
from helpers.CombatHelper import Combat
from tests.fakes import FakeChannel, FakeInteraction, POS, board_tile, offered_ids, player_stats, players, reload


def missile_battle(make_game):
    game = make_game({"player_count": 2, "players": players("blue", "red"),
                      "board": board_tile(["blue-cru", "red-cru"], 0)})
    player = game.get_player_from_color("blue")
    game.gamestate["players"][str(player)]["cruiser_parts"] = ["ioc", "plm", "nus", "nud", "hul"]
    game.update()
    return game


def speeds(game):
    return Combat.getBothCombatantShipsBySpeed(game, ["red"], ["blue"],
                                               game.gamestate["board"][POS]["player_ships"], POS)


def test_a_later_card_step_does_not_skip_the_pending_missile_step(make_game, run):
    game = missile_battle(make_game)
    interaction = FakeInteraction()
    game.setAttackerAndDefender(["red"], ["blue"], POS)
    run(Combat.promptNextSpeed(game, POS, interaction.channel, False))

    tile = game.gamestate["board"][POS]
    pending = (tile["currentSpeed"], tile["currentRoller"])
    assert pending[0] > 99, pending          # the battle is waiting for a missile salvo

    ships_step = next(pair for pair in speeds(game) if pair[0] < 90)
    interaction.channel.sent.clear()
    run(Combat.rollDice(game, f"rollDice_{POS}_{ships_step[1]}_{ships_step[0]}_deleteMsg", interaction))

    assert (tile["currentSpeed"], tile["currentRoller"]) == pending
    assert [ships_step[0], ships_step[1]] not in tile.get("rolledSteps", [])
    assert not any("rolled the following" in content
                   for content, _kwargs in interaction.channel.sent if content)
    assert any("current" in content for content, _kwargs in interaction.channel.sent if content)


def test_the_pending_step_itself_still_rolls(make_game, run):
    game = missile_battle(make_game)
    interaction = FakeInteraction()
    game.setAttackerAndDefender(["red"], ["blue"], POS)
    run(Combat.promptNextSpeed(game, POS, interaction.channel, False))

    tile = game.gamestate["board"][POS]
    pending = (tile["currentSpeed"], tile["currentRoller"])
    interaction.channel.sent.clear()
    run(Combat.rollDice(game, f"rollDice_{POS}_{pending[1]}_{pending[0]}_deleteMsg", interaction))

    assert any("missiles" in content for content, _kwargs in interaction.channel.sent if content)
    assert [pending[0], pending[1]] in tile.get("rolledSteps", [])


def test_refreshed_roll_waits_for_missile_hit_assignment(make_game, no_random, run):
    game = missile_battle(make_game)
    game.add_units(["red-int"], POS)
    game.setAttackerAndDefender(["red"], ["blue"], POS)
    interaction = FakeInteraction()
    run(Combat.promptNextSpeed(game, POS, interaction.channel, False))

    tile = game.gamestate["board"][POS]
    missile_speed = tile["currentSpeed"]
    no_random([6, 1, 6])
    run(Combat.rollDice(game, f"rollDice_{POS}_blue_{missile_speed}_deleteMsg", interaction))
    assert tile["unresolvedHits"] == 1
    assert tile["rolledSteps"] == [[missile_speed, "blue"]]
    target_button = next(button for button in offered_ids(interaction)
                         if button.startswith(f"FCIDblue_assignHitTo_{POS}_blue_red-cru"))

    red_speed = next(speed for speed, color in speeds(game) if color == "red")
    run(Combat.refreshImage(game, f"refreshImage_{POS}", interaction))
    roll_button = f"FCIDred_rollDice_{POS}_red_{red_speed}_attacker"
    assert roll_button in offered_ids(interaction)
    red_roll = roll_button.removeprefix("FCIDred_")
    run(Combat.rollDice(game, red_roll, interaction))

    assert [red_speed, "red"] not in tile["rolledSteps"]
    assert interaction.channel.sent[-1][0] == "Assign the pending hits before rolling again."

    run(Combat.assignHitTo(game, target_button.removeprefix("FCIDblue_"), interaction, True))
    assert tile["unresolvedHits"] == 0
    run(Combat.rollDice(game, red_roll, interaction))
    assert [red_speed, "red"] in tile["rolledSteps"]



def test_new_combat_drops_a_leftover_hit_count(make_game, run):
    game = missile_battle(make_game)
    game.gamestate["board"][POS]["unresolvedHits"] = 2  # prompts nobody clicked last battle
    game.update()
    run(Combat.startCombat(game, FakeInteraction().channel, POS))
    assert "unresolvedHits" not in game.gamestate["board"][POS]

@pytest.mark.parametrize("resume", [False, True])
def test_new_matchup_pings_the_first_roller_after_refresh(make_game, run, resume):
    game = make_game({"player_count": 3, "players": {
        "1": player_stats("hyd", color="purple", player_name="<@1>", base_cruiser_speed=4),
        "2": player_stats("hyd", color="blue", base_cruiser_speed=1),
        "3": player_stats("hyd", color="yellow"),
    }, "board": board_tile(["purple-cru", "blue-cru", "yellow-cru"], "purple")})
    game.setAttackerAndDefender(["yellow"], ["blue"], POS)
    tile = game.gamestate["board"][POS]
    tile.update(currentSpeed=1, currentRoller="blue", rolledSteps=[[2, "blue"]])
    game.remove_units(["yellow-cru"], POS)
    game.add_damage("blue-cru", POS, 1)
    interaction = FakeInteraction(FakeChannel(f"{game.game_id}-Combat"))

    run(Combat.refreshImage(game, f"refreshImage_{POS}", interaction))
    assert tile["attacker"] == ["yellow"]

    if resume:
        run(TileCommands.resume_combat.callback(TileCommands(None), interaction, POS))
    else:
        run(Combat.checkCombatEnd(game, interaction, POS, 3))

    game = reload(game)
    tile = game.gamestate["board"][POS]
    assert tile["defender"] == ["purple"]
    assert (tile["currentSpeed"], tile["currentRoller"]) == (5, "purple")
    assert not tile.get("rolledSteps")
    assert game.add_damage("blue-cru", POS, 0) == 1
    assert f"FCIDpurple_rollDice_{POS}_purple_5_deleteMsg" in offered_ids(interaction)
    assert any("<@1>, it is your turn" in content for content, _ in interaction.channel.sent if content)


def test_explicit_restart_keeps_damage_and_refuses_pending_hits(make_game, run):
    game = missile_battle(make_game)
    game.setAttackerAndDefender(["blue"], ["red"], POS)
    ship_step = next(pair for pair in speeds(game) if pair[0] < 90)
    tile = game.gamestate["board"][POS]
    tile.update(currentSpeed=ship_step[0], currentRoller=ship_step[1], rolledSteps=[list(ship_step)])
    game.add_damage("blue-cru", POS, 1)
    game.setUnresolvedHits(1, POS)
    interaction = FakeInteraction(FakeChannel(f"{game.game_id}-Combat"))
    command = TileCommands.resume_combat.callback

    run(command(TileCommands(None), interaction, POS, restart=True))
    assert reload(game).gamestate["board"][POS]["rolledSteps"] == [list(ship_step)]
    assert "Resolve the pending hits" in interaction.channel.sent[-1][0]

    game.setUnresolvedHits(0, POS)
    run(command(TileCommands(None), interaction, POS, restart=True))
    game = reload(game)
    tile = game.gamestate["board"][POS]
    assert tile["currentSpeed"] > 99
    assert not tile.get("rolledSteps")
    assert game.add_damage("blue-cru", POS, 0) == 1


def test_a_second_ship_type_does_not_roll_once_the_battle_is_over(make_game, no_random, run):
    """Two ship types at the same initiative: the first salvo ends the battle, so the
    second type must not fire into it (the Hive Queen rolled after her Dreadnought won)."""
    game = make_game({"player_count": 2, "players": players("blue", "red"),
                      "board": board_tile(["blue-cru", "blue-drd", "ai-anc"], 0),
                      "advanced_ai": False, "wa_ai": False})
    blue = game.get_player_from_color("blue")
    game.gamestate["players"][str(blue)]["cruiser_parts"] = ["ioc", "ioc", "ioc", "nus", "hul"]
    game.gamestate["players"][str(blue)]["dreadnought_parts"] = ["ioc", "nus", "hul", "hul", "hul", "hul"]
    game.setAttackerAndDefender(["blue"], ["ai"], POS)
    game.update()
    interaction = FakeInteraction()

    no_random([6, 6, 6, 6, 6])
    run(Combat.rollDice(game, f"rollDice_{POS}_blue_1_deleteMsg", interaction))

    assert [content.splitlines()[0] for content, _kwargs in interaction.channel.sent
            if content and "rolled the following" in content] == [
                "blue rolled the following with their 1 cruiser on initiative 1:"]
    assert "ai-anc" not in game.gamestate["board"][POS]["player_ships"]


def test_a_retreat_penalty_applies_once_every_group_has_announced(make_game, run):
    """RETREAT PENALTY: it is the attempt that counts, not whether the last ships get away."""
    board = board_tile(["blue-int", "blue-cru", "red-cru"], 0)
    board[POS].update(attacker=["blue"], defender=["red"])
    game = make_game({"player_count": 2, "players": players("blue", "red"), "board": board})
    groups = [speed for speed, owner in Combat.getBothCombatantShipsBySpeed(
        game, ["red"], ["blue"], ["blue-int", "blue-cru"], POS) if owner == "blue"]
    assert len(groups) == 2
    interaction = FakeInteraction()

    run(Combat.startToRetreatUnits(game, f"startToRetreatUnits_{POS}_blue_{groups[0]}", interaction))
    assert "retreatPenaltyblue" not in game.gamestate["board"][POS]

    run(Combat.startToRetreatUnits(game, f"startToRetreatUnits_{POS}_blue_{groups[1]}", interaction))
    assert game.gamestate["board"][POS]["retreatPenaltyblue"] is True


def test_starting_ships_entered_their_home_sector_first(start_game):
    game, _channel = start_game()
    game.add_units(["red-int"], "201")

    assert game.gamestate["board"]["201"]["player_ships"][0].startswith("blue")
    assert game.getEntryOrder("201") == ["blue", "red"]
