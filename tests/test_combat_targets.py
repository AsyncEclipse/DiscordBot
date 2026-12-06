"""Combat target buttons label each same-type ship by its remaining hit points."""
from helpers.CombatHelper import Combat
from tests.fakes import FakeInteraction, buttons, player_stats


def test_same_type_targets_show_remaining_hp(make_game, run):
    blue = player_stats("hor", color="blue")
    red = player_stats("hyd", color="red", name="Hydran Progress",
                       cruiser_parts=["ioc", "nus", "nud", "hul", "hul"])
    game = make_game({
        "advanced_ai": 0, "wa_ai": 0, "player_count": 2,
        "players": {"1": blue, "2": red},
        "board": {"101": {"owner": 0, "sector": 101, "disctile": 0,
                          "player_ships": ["blue-cru", "red-cru", "red-cru", "red-cru"],
                          "attacker": "blue", "defender": "red",
                          "damage_tracker": {"red-cru": [0, 0, 2]}}},
    }, game_id="aeb1")

    interaction = FakeInteraction()
    run(Combat.offerHitPrompt(game, interaction, "101", "blue", ["red-cru"], 6, 4))

    assert sorted(buttons(interaction.channel).values()) == [
        "Hit cruiser #1 (3/3 HP)",
        "Hit cruiser #2 (3/3 HP)",
        "Hit cruiser #3 (1/3 HP)",
    ]
