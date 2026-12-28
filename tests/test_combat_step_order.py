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


def tied_retreat_battle(make_game):
    """aeb1138, tile 106: the defender's initiative 2 ships leave while the attacker is tied at 2."""
    white = player_stats("hyd", color="white", owned_tiles=[POS, "211"], base_starbase_speed=4,
                         base_cruiser_speed=2, base_dread_speed=1, **{
                             f"{ship}_parts": ["ioc", "hul", "hul", "hul"]
                             for ship in ("cruiser", "dread", "starbase")})
    brown = player_stats("hyd", color="brown", base_cruiser_speed=2, cruiser_parts=["anc", "hul", "hul", "hul"])
    board = board_tile(["white-sb", "white-sb", "white-cru", "brown-cru", "brown-cru"], "white")
    board.update(board_tile([], "white", sector=211))
    game = make_game({"player_count": 2, "players": {"1": white, "2": brown}, "board": board})
    game.setAttackerAndDefender(["brown"], ["white"], POS)
    game.add_damage("white-sb", POS, 2)
    return game


def current(game):
    tile = game.gamestate["board"][POS]
    return tile["currentSpeed"], tile["currentRoller"]


def test_a_finished_retreat_does_not_skip_the_opponent_tied_at_that_initiative(make_game, no_random, run):
    game = tied_retreat_battle(make_game)
    interaction = FakeInteraction()

    def roll(color, speed):
        run(Combat.rollDice(game, f"rollDice_{POS}_{color}_{speed}_deleteMsg", interaction))

    no_random([1] * 20)
    run(Combat.promptNextSpeed(game, POS, interaction.channel, False))
    roll("white", 4)
    run(Combat.startToRetreatUnits(game, f"startToRetreatUnits_{POS}_white_2", interaction))
    assert current(game) == (2, "brown")
    roll("brown", 2)
    roll("white", 4)
    assert current(game) == (2, "white")

    run(Combat.completeRetreat(game, interaction, POS, "white", 2, "211"))

    assert "white-cru" in game.gamestate["board"]["211"]["player_ships"]
    assert current(game) == (2, "brown")
    roll("brown", 2)
    assert current(game) == (4, "white")


def test_an_announced_retreat_is_not_prompted_twice_when_the_tied_opponent_leaves(make_game, run):
    game = tied_retreat_battle(make_game)
    game.gamestate["board"][POS]["player_ships"].append("brown-sb")  # keeps the pairing alive at 4
    interaction = FakeInteraction()
    game.gamestate["board"][POS].update(currentSpeed=2, currentRoller="white")
    run(Combat.startToRetreatUnits(game, f"startToRetreatUnits_{POS}_white_2", interaction))
    assert current(game) == (2, "brown")

    run(Combat.completeRetreat(game, interaction, POS, "brown", 2, "211"))

    assert current(game) == (4, "white")


def test_a_confirmed_roll_out_of_order_fixes_a_wrong_turn(make_game, no_random, run):
    game = tied_retreat_battle(make_game)
    game.remove_units(["white-cru"], POS)
    game.gamestate["board"][POS].update(currentSpeed=4, currentRoller="white")  # the turn aeb1138 was stuck on
    interaction = FakeInteraction()
    no_random([1] * 20)

    run(Combat.rollDice(game, f"rollDice_{POS}_brown_2_attacker", interaction))
    assert current(game) == (4, "white")
    confirm = offered_ids(interaction)[-1]
    assert confirm.startswith("FCIDbrown_rollDice_") and "deleteMsg" in confirm

    run(Combat.rollDice(game, confirm.removeprefix("FCIDbrown_"), interaction))
    assert any("brown rolled the following" in content for content, _ in interaction.channel.sent if content)
    assert current(game) == (4, "white")

    # The same confirmation cannot roll twice, or skip a step it did not name.
    game.gamestate["board"][POS]["rolledSteps"] = [[2, "brown"]]
    run(Combat.rollDice(game, confirm.removeprefix("FCIDbrown_"), interaction))
    assert "already rolled" in interaction.channel.sent[-1][0]
    game.gamestate["board"][POS].update(currentSpeed=103, currentRoller="white", rolledSteps=[])
    run(Combat.rollDice(game, confirm.removeprefix("FCIDbrown_"), interaction))
    assert current(game) == (103, "white")
    assert offered_ids(interaction)[-1].endswith("_override-103-white")


def test_ships_that_left_cannot_roll_out_of_order(make_game, run):
    game = tied_retreat_battle(make_game)
    game.remove_units(["white-cru"], POS)
    game.gamestate["board"][POS].update(currentSpeed=4, currentRoller="white")
    interaction = FakeInteraction()
    run(Combat.rollDice(game, f"rollDice_{POS}_white_2_defender", interaction))
    assert current(game) == (4, "white")
    assert not offered_ids(interaction)


def test_an_old_retreat_button_cannot_skip_the_opponent(make_game, no_random, run):
    """resume_combat reposts the prompt, so copies of its Retreat button outlive the turn."""
    game = tied_retreat_battle(make_game)
    interaction = FakeInteraction()
    no_random([1] * 20)
    run(Combat.promptNextSpeed(game, POS, interaction.channel, False))
    run(Combat.refreshCombatPrompt(game, POS, interaction.channel))
    old = f"startToRetreatUnits_{POS}_white_4"
    assert offered_ids(interaction).count(f"FCIDwhite_rollDice_{POS}_white_4_deleteMsg") == 2
    run(Combat.rollDice(game, f"rollDice_{POS}_white_4_deleteMsg", interaction))
    run(Combat.startToRetreatUnits(game, f"startToRetreatUnits_{POS}_white_2", interaction))
    assert current(game) == (2, "brown")

    run(Combat.startToRetreatUnits(game, old, interaction))

    tile = game.gamestate["board"][POS]
    assert current(game) == (2, "brown")
    assert "retreatPenaltywhite" not in tile
    assert len(tile["unitsToRetreat"]) == 1


def test_an_old_retreat_button_cannot_abandon_pending_hits(make_game, run):
    game = tied_retreat_battle(make_game)
    interaction = FakeInteraction()
    game.gamestate["board"][POS].update(currentSpeed=4, currentRoller="white", rolledSteps=[[4, "white"]],
                                        unresolvedHits=1)
    run(Combat.startToRetreatUnits(game, f"startToRetreatUnits_{POS}_white_4", interaction))
    assert current(game) == (4, "white")


def test_an_old_destination_button_cannot_skip_the_opponent(make_game, run):
    game = tied_retreat_battle(make_game)
    interaction = FakeInteraction()
    player = game.getPlayerObjectFromColor("white")
    game.gamestate["board"][POS].update(currentSpeed=2, currentRoller="white", unitsToRetreat=[[2, "white"]])
    finish = f"finishRetreatingUnits_{POS}_white_2_211"
    run(Combat.finishRetreatingUnits(game, finish, interaction, player))
    assert current(game) == (2, "brown")
    run(Combat.finishRetreatingUnits(game, finish, interaction, player))
    assert current(game) == (2, "brown")


def test_catching_up_a_skipped_step_moves_on_to_the_next_unrolled_one(make_game):
    game = tied_retreat_battle(make_game)
    # 2 brown was skipped to roll 1 brown first; then 4 white is caught up out of order
    game.gamestate["board"][POS].update(currentSpeed=4, currentRoller="white",
                                        rolledSteps=[[2, "white"], [4, "white"]])
    assert Combat.nextInitiative(game, POS)[:2] == (2, "brown")
