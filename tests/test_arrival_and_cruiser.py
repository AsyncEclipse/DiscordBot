"""Arrival order in a Sector (who defends, who draws Reputation first), and the Ancient Cruiser's supply."""
import pytest

from tests.fakes import FakeInteraction, POS, player_stats, reload


def ids(channel, part):
    return [c.custom_id for _, kw in channel.sent for c in getattr(kw.get("view"), "children", [])
            if part in c.custom_id]


def move(press, channel, seat, color, origin, destination):
    press(channel, seat, f"FCID{color}_moveTo_{origin}_interceptor_{destination}_1")


def contested_sector(start_game):
    """Position 102 explored and empty; blue and red each have a spare Interceptor at home."""
    game, channel = start_game()
    game.add_tile("102", 0, "102")
    game.gamestate["board"]["102"]["player_ships"] = []
    game.update()
    game.add_units(["blue-int"], "201")
    game.add_units(["red-int"], "203")
    return game, channel


def attacker_after_combat_starts(game, channel, run):
    from helpers.CombatHelper import Combat
    game = reload(game)
    run(Combat.startCombatThreads(game, FakeInteraction(channel, role_names=["aeb1"])))
    return reload(game).gamestate["board"]["102"]


def test_an_abandoned_sector_goes_back_to_arrival_order(start_game, press, run):
    """Red controls 102 (no ships), blue's ship arrives first, red's second, red removes its disc."""
    game, channel = contested_sector(start_game)
    game.add_control("red", "102")
    move(press, channel, 1, "blue", "201", "102")
    move(press, channel, 2, "red", "203", "102")
    press(channel, 2, "FCIDred_removeInfluenceFinish_102_normal")
    tile = attacker_after_combat_starts(game, channel, run)
    assert tile["owner"] == 0 and tile["entryOrder"] == ["blue", "red"]
    assert tile["attacker"] == ["red"], f"attacker is {tile['attacker']}, ships {tile['player_ships']}"


def test_a_monolith_does_not_count_as_entering(start_game, press, run, no_random):
    game, channel = contested_sector(start_game)
    game.add_control("blue", "102")
    blue = game.getPlayerObjectFromColor("blue")
    blue["materials"] = 30
    blue["nano_tech"].append("mon")
    game.update()
    press(channel, 1, "FCIDblue_startBuild")
    press(channel, 1, ids(channel, "buildIn_102")[0])
    press(channel, 1, ids(channel, "_102_Monolith")[0])
    press(channel, 1, "FCIDblue_finishBuild_blue-mon_10_102")  # offered on the edited build message
    press(channel, 1, ids(channel, "spendMaterial")[-1])
    press(channel, 1, "FCIDblue_finishSpendForBuild_blue-mon_102_20_6_2")
    assert "blue-mon" in reload(game).gamestate["board"]["102"]["player_ships"]
    press(channel, 1, "FCIDblue_removeInfluenceFinish_102_normal")  # blue abandons; the Monolith stays
    move(press, channel, 2, "red", "203", "102")  # red's Ship is the first to enter
    move(press, channel, 1, "blue", "201", "102")
    tile = attacker_after_combat_starts(game, channel, run)
    assert tile["attacker"] == ["blue"]
    no_random([6] * 4)
    for _ in range(4):
        state = reload(game).gamestate
        if state.get("reputationOffers"):
            break
        tile = state["board"]["102"]
        seat = {"blue": 1, "red": 2}[tile["currentRoller"]]
        press(channel, seat, f"FCID{tile['currentRoller']}_rollDice_102_{tile['currentRoller']}_"
                             f"{tile['currentSpeed']}_deleteMsg")
    offers = sorted(reload(game).gamestate["reputationOffers"].values(), key=lambda o: o["order"])
    assert [o["color"] for o in offers] == ["red", "blue"], f"draw order: {[o['color'] for o in offers]}"


def test_an_exiles_orbital_arrives_when_it_gets_its_cube(make_game):
    exiles = player_stats("exl", color="blue", owned_tiles=[POS])
    red = player_stats("hyd", color="red")
    game = make_game({"player_count": 2, "players": {"1": exiles, "2": red}, "board": {
        POS: {"owner": "blue", "sector": 101, "disctile": 0, "player_ships": []}}})
    game.add_units(["blue-orb"], POS)
    assert game.getEntryOrder(POS) == []
    game.add_pop_specific("orbital", "money", 0, POS, "1")
    game.add_units(["red-int"], POS)
    assert game.getEntryOrder(POS) == ["blue", "red"]
    game.remove_pop(["orbital_pop"], POS, "1", True)
    assert game.getEntryOrder(POS) == ["red"]
    game.add_pop_specific("orbital", "money", 0, POS, "1")
    assert game.getEntryOrder(POS) == ["red", "blue"]


@pytest.mark.parametrize("unbuilt", [0, 1])
def test_an_ancient_cruiser_needs_an_unbuilt_cruiser(start_game, run, unbuilt):
    """Rulebook, Discovery Tiles: "Place one of your Unbuilt Cruisers in the Sector where found"."""
    from Buttons.DiscoveryTile import DiscoveryTileButtons
    game, channel = start_game()
    blue = game.getPlayerObjectFromColor("blue")
    blue["ship_stock"][1] = unbuilt
    run(DiscoveryTileButtons.sendDiscoveryTileOptions(game, "201", FakeInteraction(channel), blue, "cru"))
    assert bool(ids(channel, "usedDiscForAbility_cru")) == bool(unbuilt)
    assert ids(channel, "keepDiscForPoints_201")
