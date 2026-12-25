"""Upgrade menus name the slot by the part removing it restores, not by an opaque index."""
from tests.fakes import buttons


def edited_menu(interaction):
    return {child.custom_id: child.label for child in interaction.message.edited["view"].children}


def test_upgrade_menu_says_what_removing_restores(start_game, press):
    game, channel = start_game(factions=["kur", "eri"])
    player = game.get_player(1)
    player["old_cruiser_parts"] = list(player["cruiser_parts"])
    player["cruiser_parts"][4] = "ioc"  # an Ion Cannon covers the printed Hull
    player["cruiser_parts"][2] = "hul"  # a Hull covers an empty slot
    game.update()

    press(channel, 1, "FCIDblue_startUpgrade")
    inter = press(channel, 1, next(cid for cid in buttons(channel)
                                   if cid.startswith("FCIDblue_upgradeShip_") and "cruiser" in cid))
    labels = edited_menu(inter)
    assert "Ion Cannon → Hull" in labels.values()
    assert "Hull → Empty" in labels.values()
    assert "Ion Cannon" in labels.values()  # the printed one is not marked

    covered = next(cid for cid, label in labels.items() if label == "Ion Cannon → Hull")
    inter = press(channel, 1, covered, inter.message)
    assert "Empty (restores Hull)" in edited_menu(inter).values()
