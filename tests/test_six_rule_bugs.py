import pytest

from Buttons.BlackHole import BlackHoleButtons
from Buttons.DiplomaticRelations import DiplomaticRelationsButtons
from Buttons.Influence import InfluenceButtons
from Buttons.Upgrade import UpgradeButtons
from helpers.CombatHelper import Combat
from helpers.DrawHelper import DrawHelper
from helpers.PlayerHelper import PlayerHelper
from tests.fakes import POS, FakeInteraction, board_tile, buttons, offered_ids, players, reload


def _adjacencies(name):
    with open(f"data/tileAdjacencies{name}.properties") as f:
        return {key: value.split(",") for key, value in
                (line.strip().split("=") for line in f if "=" in line and not line.startswith("#"))}


@pytest.mark.parametrize("name", ["_4p", "_5p"])
def test_hyperlane_entries_keep_all_six_edges_and_link_both_ways(name):
    tiles = _adjacencies(name)
    for position, neighbours in tiles.items():
        assert len(neighbours) == 6, position
        # rings 10+ have one-way links copied from the standard map
        if int(position) < 1000:
            assert all(position in tiles[n] for n in neighbours if n in tiles), position
    # a removed neighbour must not shift the edges after it
    standard = _adjacencies("")
    for position in map(str, range(616, 623)):
        assert all(a in (b, "x") for a, b in zip(tiles[position], standard[position])), position


def test_off_map_placeholder_is_safe_next_to_a_nebula_and_a_black_hole(make_game):
    tile = {"sector": "1", "orientation": 0, "wormholes": [0, 1, 2, 3, 4, 5], "player_ships": []}
    nebula = dict(tile, adjacent=["x"], nebula_internal=[])
    game = make_game({"5playerhyperlane": True, "player_count": 5,
                      "board": {"616": tile, "617": nebula}})

    assert not InfluenceButtons.areTwoTilesAdjacent(game, "617", "x", {}, False)
    del game.gamestate["board"]["617"]
    # edge 5 of 616 is off the map: only its unexplored neighbours make it a border sector
    game.gamestate["board"]["616"]["wormholes"] = [5]
    view = BlackHoleButtons.findBlackHoleOptions(game, {"color": "blue"}, "blue-int", "border", "no")
    assert not view.children


def _relations_game(make_game, ships):
    board = {pos: {"sector": pos, "orientation": 0, "owner": owner, "wormholes": list(range(6)),
                   "player_ships": list(ships.get(pos, []))}
             for pos, owner in (("201", "blue"), ("302", "red"), ("101", 0))}
    seats = players("blue", "red", "green", "yellow")
    seats["1"]["owned_tiles"], seats["2"]["owned_tiles"] = ["201"], ["302"]
    return make_game({"player_count": 4, "players": seats, "board": board, "reputation_tiles": []})


@pytest.mark.parametrize("ships, allowed", [
    ({}, True),
    ({"101": ["ai-anc", "blue-int"], "302": ["red-int", "red-orb", "red-mon", "green-int"]}, True),
    ({"302": ["blue-int"]}, False),
    ({"201": ["red-int"]}, False),
    ({"101": ["blue-int", "red-int"]}, False),
])
def test_ships_forbid_diplomatic_relations(make_game, run, ships, allowed):
    game = _relations_game(make_game, ships)
    blue = game.getPlayerObjectFromColor("blue")
    assert DiplomaticRelationsButtons.shipsForbidRelations(game, "blue", "red") is not allowed
    assert DiplomaticRelationsButtons.shipsForbidRelations(game, "red", "blue") is not allowed

    inter = FakeInteraction()
    run(DiplomaticRelationsButtons.acceptRelationsWith(game, blue, inter, "acceptRelationsWith_red"))
    assert any("-red" in str(slot) for slot in reload(game).getPlayerObjectFromColor("blue")["reputation_track"]) \
        is allowed


def test_relations_are_not_offered_when_ships_forbid_them(make_game, monkeypatch):
    monkeypatch.setattr(InfluenceButtons, "areTwoTilesAdjacent", lambda *a: True)
    game = _relations_game(make_game, {"302": ["blue-int"]})
    blue = game.getPlayerObjectFromColor("blue")

    assert DiplomaticRelationsButtons.getPlayersWithWhichDiplomatcRelationsCanBeFormed(game, blue) == []


def test_declining_a_lyra_reroll_is_saved(make_game, run):
    tile = {"owner": 0, "sector": 101, "player_ships": [], "unresolvedHits": 1,
            "lyraRerollPending": {"1": {}, "2": {}}}
    game = make_game({"board": {"101": tile}})

    run(Combat.declineLyraReroll(game, FakeInteraction(), "101", "1"))

    assert list(reload(game).gamestate["board"]["101"]["lyraRerollPending"]) == ["2"]


def test_add_influence_is_offered_before_any_sector_is_eligible(start_game, run, monkeypatch):
    game, channel = start_game()
    monkeypatch.setattr(InfluenceButtons, "getTilesToInfluence", lambda *a: [])
    player = game.get_player(1)

    run(InfluenceButtons.startInfluence(game, player, FakeInteraction(channel)))
    assert "FCIDblue_addInfluenceStart" in buttons(channel)

    interaction = FakeInteraction(channel)
    run(InfluenceButtons.addInfluenceStart(game, player, interaction))
    content, kwargs = channel.sent[-1]
    assert "no sector" in content
    assert "view" not in kwargs


def test_free_removal_in_a_reaction_upgrade_keeps_the_activation(start_game, run, monkeypatch):
    monkeypatch.setattr(DrawHelper, "player_area", lambda *args: None)
    monkeypatch.setattr(DrawHelper, "show_player_ship", lambda *args: None)
    game, channel = start_game(factions=["tm", "eri"])
    player = game.get_player(1)
    player["passed"] = True
    player["old_interceptor_parts"] = list(player["interceptor_parts"])
    player["interceptor_parts"][3] = "hul"
    discs = player["influence_discs"]
    interaction = FakeInteraction(channel)

    run(UpgradeButtons.chooseUpgrade(game, player, interaction, "chooseUpgrade_2_interceptor_hul_empty_3_dummy",
                                     PlayerHelper("1", player)))

    assert "FCIDblue_upgradeShip_2_interceptor_dummy" in offered_ids(interaction)
    assert player["influence_discs"] == discs

    interaction = FakeInteraction(channel)
    run(UpgradeButtons.chooseUpgrade(game, player, interaction, "chooseUpgrade_2_interceptor_empty_hul_3_dummy",
                                     PlayerHelper("1", player)))

    assert player["influence_discs"] == discs - 1
    assert not any("_upgradeShip_" in custom_id for custom_id in buttons(channel))


def test_a_retreat_penalty_applies_once_every_group_has_announced(make_game, run):
    """RETREAT PENALTY: it is the attempt that counts, not whether the last ships get away."""
    board = board_tile(["blue-int", "blue-cru", "red-cru"], 0)
    board[POS].update(attacker=["blue"], defender=["red"])
    game = make_game({"player_count": 2, "players": players("blue", "red"), "board": board})
    groups = [speed for speed, owner in Combat.getBothCombatantShipsBySpeed(
        game, ["red"], ["blue"], ["blue-int", "blue-cru"], POS) if owner == "blue"]
    assert len(groups) == 2
    interaction = FakeInteraction()

    game.gamestate["board"][POS].update(currentSpeed=groups[0], currentRoller="blue")
    run(Combat.startToRetreatUnits(game, f"startToRetreatUnits_{POS}_blue_{groups[0]}", interaction))
    assert "retreatPenaltyblue" not in game.gamestate["board"][POS]

    game.gamestate["board"][POS].update(currentSpeed=groups[1], currentRoller="blue")
    run(Combat.startToRetreatUnits(game, f"startToRetreatUnits_{POS}_blue_{groups[1]}", interaction))
    assert game.gamestate["board"][POS]["retreatPenaltyblue"] is True


def test_starting_ships_entered_their_home_sector_first(start_game):
    game, _channel = start_game()
    game.add_units(["red-int"], "201")

    assert game.gamestate["board"]["201"]["player_ships"][0].startswith("blue")
    assert game.getEntryOrder("201") == ["blue", "red"]


@pytest.mark.parametrize("same_initiative", [True, False])
def test_a_starbase_left_behind_keeps_the_reputation_draw(make_game, run, same_initiative):
    board = board_tile(["blue-cru", "blue-sb", "red-cru"], "blue")
    board[POS].update(attacker=["red"], defender=["blue"])
    game = make_game({"player_count": 2, "players": players("blue", "red"), "board": board})

    def speeds():
        return {kind: speed for speed, kind, _ in
                Combat.getCombatantShipsBySpeed(game, "blue", ["blue-cru", "blue-sb"], POS)}

    if same_initiative:
        game.getPlayerObjectFromColor("blue")["base_starbase_speed"] += speeds()["cru"] - speeds()["sb"]
    assert (speeds()["cru"] == speeds()["sb"]) == same_initiative

    game.gamestate["board"][POS].update(currentSpeed=speeds()["cru"], currentRoller="blue")
    run(Combat.startToRetreatUnits(game, f"startToRetreatUnits_{POS}_blue_{speeds()['cru']}", FakeInteraction()))

    assert game.getReputationTilesToDraw(POS, "blue") == 1
