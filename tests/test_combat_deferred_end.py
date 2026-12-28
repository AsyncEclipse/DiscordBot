"""A deferred multi-target hit must still end the pairing when it kills the last ship.

Carapace missiles and rift dice defer combat-end checks until their target button is
pressed. If that hit removes the last ship of a side, the deferred path must call
`checkCombatEnd`; otherwise the pairing never advances.
"""
import pytest
from discord.ui import Button, View

from helpers.CombatHelper import Combat
from tests.fakes import FakeInteraction, POS, offered_ids, player_stats


def test_deferred_multi_target_hit_that_ends_the_side_calls_check_combat_end(make_game, monkeypatch, run):
    blue = player_stats("hyd", color="blue", name="Hydran Progress")
    red = player_stats("hyd", color="red", name="Hydran Progress")
    game = make_game({
        "advanced_ai": 0,
        "wa_ai": 0,
        "player_count": 2,
        "players": {"1": blue, "2": red},
        "board": {POS: {"owner": 0, "sector": 101, "disctile": 0,
                        "player_ships": ["red-int"],
                        "attacker": "blue", "defender": "red",
                        "combatants": ["blue", "red"]}},
    })

    checked = []
    prompted = []

    async def check(game, interaction, pos, old_length):
        checked.append((pos, old_length))

    async def prompt(*args, **kwargs):
        prompted.append(True)

    monkeypatch.setattr(Combat, "checkCombatEnd", staticmethod(check))
    monkeypatch.setattr(Combat, "promptNextSpeed", staticmethod(prompt))

    run(Combat.assignHitTo(game, f"assignHitTo_{POS}_blue_red-int_6_5_defer",
                           FakeInteraction(), True))

    assert "red-int" not in game.gamestate["board"][POS]["player_ships"]
    assert checked == [(POS, 1)]
    assert not prompted


def test_mixed_rift_and_ion_salvo_ends_the_combat_once(make_game, no_random, run):
    """A rift die defers the salvo's combat-end check; a later ion killing hit must
    not declare the winner a second time, which offered an extra reputation draw."""
    blue = player_stats("hyd", color="blue", name="Hydran Progress",
                        cost_cruiser=5, base_cruiser_speed=4, base_cruiser_comp=1,
                        cruiser_parts=["rican", "ioc", "hul", "hul", "hul"])
    red = player_stats("hyd", color="red", name="Hydran Progress")
    game = make_game({
        "advanced_ai": 0,
        "wa_ai": 0,
        "rift_cannon": 1,
        "player_count": 2,
        "players": {"1": blue, "2": red},
        "board": {POS: {"owner": 0, "sector": 101, "disctile": 0,
                        "player_ships": ["blue-cru", "ai-anc"],
                        "attacker": "blue", "defender": "ai",
                        "combatants": ["blue", "ai"]}},
    })

    no_random([4, 5])  # rift 4 damages the Ancient, ion 5 kills it
    inter = FakeInteraction()
    run(Combat.rollDice(game, f"rollDice_{POS}_blue_4_deleteMsg", inter))

    draws = [cid for cid in offered_ids(inter) if "drawReputation" in cid]
    assert draws == ["FCIDblue_drawReputation_2_101_1_blue"]


@pytest.mark.parametrize("choices, survivors", [
    (("no", "no"), 1), (("no", "yes"), 1), (("yes", "no"), 2), (("yes", "yes"), 1),
])
@pytest.mark.parametrize("enemy, has_waiting_opponent", [
    ("ai-anc", False), ("ai-anc", True), ("ai-gcds", False),
])
def test_swarm_rift_backfire_choices_offer_one_reputation_draw(
        make_game, no_random, run, choices, survivors, enemy, has_waiting_opponent):
    """aeb58 round 5: two sixes kill an Ancient and backfire on two Interceptors."""
    game = make_game({
        "advanced_ai": False, "wa_ai": False, "player_count": 2,
        "rift_cannon": 1,
        "players": {"1": player_stats("swa", interceptor_parts=["rican", "nud"]),
                    "2": player_stats("hyd", color="red")},
        "board": {"202": {"owner": 0, "sector": 211, "disctile": 0,
                          "player_ships": [enemy, "blue-int", "blue-int", "blue-int"],
                          "attacker": ["blue"], "defender": ["ai"],
                          "combatants": ["ai", "blue"]}},
    })
    if has_waiting_opponent:
        game.gamestate["board"]["202"]["player_ships"].append("red-int")
    interaction = FakeInteraction()
    no_random([6, 3, 6])
    run(Combat.rollDice(game, "rollDice_202_blue_1_deleteMsg", interaction))
    tile = game.gamestate["board"]["202"]
    assert len(tile["gnatsPending"]) == 2
    assert not game.gamestate.get("reputationOffers")
    tokens = [entry["token"] for entry in tile["gnatsPending"]]
    for index, (token, choice) in enumerate(zip(tokens, choices)):
        run(Combat.resolveGnatSacrifice(game, interaction, f"gnatsSacrifice_202_{choice}_{token}"))
        if index == 0:
            assert not game.gamestate.get("reputationOffers")
            assert tile["unresolvedHits"] == 1

    assert tile["player_ships"].count("blue-int") == survivors
    assert not tile.get("gnatsPending")
    assert not tile.get("gnatsDecided")
    if has_waiting_opponent or enemy == "ai-gcds":
        assert Combat.pairingStillPresent(game, "202")
        assert not game.gamestate.get("reputationOffers")
        assert any("rollDice_202_" in cid for cid in offered_ids(interaction))
        return
    offers = list(game.gamestate.get("reputationOffers", {}).values())
    assert [(offer["count"], offer["system"], offer["color"]) for offer in offers] == [
        (2, 211, "blue")]
    assert [cid for cid in offered_ids(interaction) if "drawReputation" in cid] == [
        "FCIDblue_drawReputation_2_211_1_blue"]

    run(Combat.resolveGnatSacrifice(game, interaction, f"gnatsSacrifice_202_no_{tokens[-1]}"))
    run(Combat.assignHitTo(game, "assignHitTo_202_blue_ai-anc_6_3_defer", interaction, True))
    assert len(game.gamestate["reputationOffers"]) == 1


def _press_stale_hit(game, run, monkeypatch, suffix):
    """Press a hit button whose only target is already destroyed."""
    hit = f"assignHitTo_{POS}_blue_red-int_4_1{suffix}"
    view = View()
    view.add_item(Button(label="x", custom_id=f"FCIDblue_{hit}"))
    monkeypatch.setattr(View, "from_message", classmethod(lambda cls, message: view))
    inter = FakeInteraction()
    run(Combat.assignHitTo(game, hit, inter, True))
    return [cid for cid in offered_ids(inter) if "drawReputation" in cid]


@pytest.mark.parametrize("suffix, draws_at_kill, draws_at_stale_hit", [("_defer", 0, 2), ("", 2, 0)])
def test_a_last_hit_without_a_target_ends_the_battle_once(make_game, run, monkeypatch, suffix,
                                                          draws_at_kill, draws_at_stale_hit):
    game = make_game({
        "advanced_ai": 0,
        "wa_ai": 0,
        "player_count": 2,
        "players": {"1": player_stats("hyd", color="blue", name="Hydran Progress"),
                    "2": player_stats("hyd", color="red", name="Hydran Progress")},
        "board": {POS: {"owner": 0, "sector": 101, "disctile": 0,
                        "player_ships": ["blue-cru", "red-int"],
                        "attacker": "blue", "defender": "red",
                        "combatants": ["blue", "red"], "unresolvedHits": 2}},
    })
    inter = FakeInteraction()
    run(Combat.assignHitTo(game, f"assignHitTo_{POS}_blue_red-int_6_9{suffix}", inter, True))
    assert game.gamestate["board"][POS]["player_ships"] == ["blue-cru"]
    assert len([cid for cid in offered_ids(inter) if "drawReputation" in cid]) == draws_at_kill

    assert len(_press_stale_hit(game, run, monkeypatch, suffix)) == draws_at_stale_hit
