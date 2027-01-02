"""Shared build payment and spend validation."""
from tests.fakes import buttons, reload


def test_trading_part_of_a_build_cost_does_not_overcharge_materials(start_game, press):
    game, channel = start_game(factions=["gob", "eri"])
    player = game.get_player(1)
    player.update(materials=12, science=0, money=6)
    game.update()
    press(channel, 1, "FCIDblue_startBuild")
    press(channel, 1, "FCIDblue_buildIn_201")
    inter = press(channel, 1, "FCIDblue_buildShip_none_0_201_Interceptor")
    finish = next(child.custom_id for child in inter.message.edited["view"].children
                  if child.custom_id.startswith("FCIDblue_finishBuild_"))
    press(channel, 1, finish, inter.message)
    money = next(cid for cid in buttons(channel)
                 if "convertResource" in cid and cid.endswith("_Money"))
    paid_money = press(channel, 1, money)
    labels = {child.label: child.custom_id for child in paid_money.message.edited["view"].children}
    assert "Materials (1)" in labels
    paid_mat = press(channel, 1, labels["Materials (1)"], paid_money.message)
    done = next(child.custom_id for child in paid_mat.message.edited["view"].children
                if child.custom_id.startswith("FCIDblue_finishSpendForBuild_"))
    press(channel, 1, done, paid_mat.message)
    player = reload(game).get_player(1)
    assert player["materials"] == 11 and player["money"] == 3
    assert "blue-int" in reload(game).gamestate["board"]["201"]["player_ships"]
