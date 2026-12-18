"""dev/play.py smoke test: new -> show -> press -> img, on real renders."""
import asyncio

import pytest

from dev.play import Msg, Session, main
from helpers.EmojiHelper import Emoji
from helpers.GamestateHelper import GamestateHelper


@pytest.mark.render
def test_play_new_show_press_img(tmp_path, capsys, games_dir):
    root = str(tmp_path / "games")
    main(["new", "--factions", "swa,hiv", "--community", "--seed", "1"], root)
    game = capsys.readouterr().out.split()[0]
    main(["show", game, "1"], root)
    assert "preGameOrbital_money" in capsys.readouterr().out
    main(["press", game, "1", "money"], root)  # case-insensitive label
    assert "started their turn" in capsys.readouterr().out
    main(["press", game, "1", "explore"], root)  # "Explore (1)" without its count
    assert "exploreTile" in capsys.readouterr().out
    main(["show", game, "1"], root)
    live = capsys.readouterr().out
    main(["show", game, "1", "--all"], root)
    assert len(live) < len(capsys.readouterr().out)  # stale posts hidden by default
    thread = asyncio.run(Msg(Session(game).log, Session(game).main, 2).create_thread("T, Combat"))
    asyncio.run(thread.send("hi"))
    main(["show", game, "1"], root)
    assert "[T, Combat] hi" in capsys.readouterr().out  # thread posts are logged and shown
    main(["img", game, "player", "1"], root)
    assert (tmp_path / "games" / game / "out" / "player_1.png").stat().st_size > 0


def test_dummy_buttons_are_visible_and_labels_pick_the_newest_post(tmp_path, capsys, games_dir):
    root = str(tmp_path / "games")
    main(["new", "--factions", "swa,hiv", "--community", "--seed", "1"], root)
    game = capsys.readouterr().out.split()[0]
    session = Session(game)
    sent = lambda cid, label: session.log.write({
        "op": "send", "id": max(session.log.entries) + 1, "where": "channel", "private": None, "content": "",
        "buttons": [[label, cid, False]], "embeds": [], "files": [], "deleted": False})
    sent("FCIDdummy_declareWinner", "Declare Winner")
    assert any(b[1] == "FCIDdummy_declareWinner" for rec in session.visible("2") for b in rec["buttons"])
    from dev.play import press
    capsys.readouterr()
    press(session, "2", "declare winner")
    assert "pressed FCIDdummy_declareWinner" in capsys.readouterr().out
    colour = session.colour("1")
    sent(f"FCID{colour}_old", "Go")
    sent(f"FCID{colour}_new", "Go")
    press(session, "1", "go")
    assert f"pressed FCID{colour}_new" in capsys.readouterr().out


def test_stage_remove_game_missing_tile_and_dice_names(tmp_path, capsys, games_dir):
    root = str(tmp_path / "games")
    main(["new", "--factions", "swa,hiv", "--community", "--seed", "1"], root)
    game = capsys.readouterr().out.split()[0]
    with pytest.raises(SystemExit, match="stage .* tile 999"):
        main(["stage", game, "units", "999", "blue-int"], root)
    main(["stage", game, "game", '{"roundNum": 8}'], root)
    assert GamestateHelper(None, game).gamestate["roundNum"] == 8
    pos = next(p for p, t in GamestateHelper(None, game).gamestate["board"].items() if t.get("owner"))
    colour = Session(game).colour("1")
    main(["stage", game, "units", pos, f"{colour}-cru"], root)
    main(["stage", game, "remove", pos, f"{colour}-cru"], root)
    assert f"{colour}-cru" not in GamestateHelper(None, game).gamestate["board"][pos]["player_ships"]
    assert Emoji._app["dice_antimatter_5"] and ":dice_antimatter_5:" in Session.describe(
        {"id": 1, "private": None, "where": "channel", "content": Emoji._app["dice_antimatter_5"],
         "embeds": [], "files": [], "buttons": []})
