"""The Hive's auto-roll must stop firing after the battle ends."""
import pytest

from helpers.CombatHelper import Combat
from tests.fakes import FakeInteraction, player_stats


def queen_battle(make_game):
    return make_game({
        "roundNum": 5, "advanced_ai": False, "wa_ai": False, "player_count": 1,
        "players": {"1": player_stats(
            "hiv", color="pink",
            starbase_parts=["ioc", "nud", "nus", "hul", "hul", "ioc", "lck", "lck", "lck"])},
        "board": {"310": {"owner": 0, "sector": 305, "disctile": 0,
                          "player_ships": ["ai-anc", "pink-sb", "pink-drd"],
                          "attacker": ["pink"], "defender": ["ai"],
                          "currentSpeed": 1, "currentRoller": "pink"}},
    })


@pytest.mark.parametrize("queen_first, rolls, expected", [
    (True, [6, 6], ["Queen"]),
    (True, [1, 1, 6, 6], ["Queen", "dread"]),
    (False, [6, 6], ["dread"]),
])
def test_queen_autoroll_stops_after_the_winning_ship_type(
        make_game, no_random, run, queen_first, rolls, expected):
    game = queen_battle(make_game)
    tile = game.gamestate["board"]["310"]
    if not queen_first:
        tile["player_ships"] = ["ai-anc", "pink-drd", "pink-sb"]
    no_random(rolls)
    interaction = FakeInteraction()

    run(Combat.autoRollCombat(game, "autoRollCombat_310", interaction, game.get_player(1)))

    salvos = [content.splitlines()[0] for content, kwargs in interaction.channel.sent
              if content and "rolled the following" in content]
    assert salvos == [f"pink rolled the following with their 1 {ship} on initiative 1:"
                      for ship in expected]
    assert tile["player_ships"] == (["pink-sb", "pink-drd"] if queen_first
                                    else ["pink-drd", "pink-sb"])
