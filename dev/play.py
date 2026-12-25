"""Play the bot without Discord and dump real renders. Saves and logs live under dev/games/.

    python -m dev.play new --factions swa,hiv,hyd [--community] [--seed N]   # prints the game id
    python -m dev.play show aeb1 2                  # what seat 2 sees: posts, private replies, threads, buttons
    python -m dev.play press aeb1 2 "Explore"       # button label or custom_id; then shows the new state
    python -m dev.play state aeb1
    python -m dev.play img aeb1 board|player 2|tile 201|blueprints 2    # PNGs in dev/games/aeb1/out/
    python -m dev.play stage aeb1 tile 102 104 blue | units 102 blue-cru red-int | remove 102 blue-cru
        | player 2 '{"colony_ships": 3, "military_tech": [...]}' | game '{"roundNum": 8}'

Seats are player numbers (1..n). Run stage between presses. Built on the test fakes (tests/fakes.py).
"""
import argparse
import asyncio
import io
import itertools
import json
import pickle
import random
import re
import sys
from pathlib import Path

import config
import setup.GameInit
from Buttons.Draft import DraftButtons
from helpers.DrawHelper import DrawHelper
from helpers.EmojiHelper import Emoji
from helpers.GamestateHelper import GamestateHelper
from helpers.PlayerHelper import PlayerHelper
from listeners.ButtonListener import ButtonListener
from setup.GameInit import GameInit
from tests.fakes import FakeChannel, FakeClient, FakeInteraction, FakeMessage, FakeResponder

ROOT = Path("dev/games")
BLUEPRINT_BOX = (2200, 40, 4700, 500)  # ponytail: fixed crop of player_area; adjust if the layout moves


class Log:
    """Message log kept in log.jsonl: one line per send/edit/delete, replayed on load."""

    def __init__(self, folder):
        self.path, self.media = folder / "log.jsonl", folder / "media"
        self.entries = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                self.apply(json.loads(line))
        self.media.mkdir(parents=True, exist_ok=True)

    def apply(self, rec):
        if rec["op"] == "send":
            self.entries[rec["id"]] = rec
        else:
            self.entries[rec["id"]].update({k: v for k, v in rec.items() if k != "op"})

    def write(self, rec):
        self.apply(rec)
        with open(self.path, "a") as f:
            f.write(json.dumps(rec) + "\n")

    def fields(self, mid, content, kwargs, only_given=False):
        """The loggable parts of a send/edit; files are written out now (the fp is consumed later)."""
        rec = {}
        if not only_given or content is not None:
            rec["content"] = content
        if not only_given or "view" in kwargs:
            view = kwargs.get("view")
            rec["buttons"] = [[getattr(b, "label", None), getattr(b, "custom_id", None), bool(b.disabled)]
                              for b in getattr(view, "children", [])]
        embeds = ([kwargs["embed"]] if kwargs.get("embed") else []) + list(kwargs.get("embeds") or [])
        if embeds or not only_given:
            rec["embeds"] = [json.dumps(e.to_dict()) for e in embeds]
        files = ([kwargs["file"]] if kwargs.get("file") else []) + list(kwargs.get("files") or [])
        if files or not only_given:
            rec["files"] = []
            for file in files:
                path = self.media / f"{mid}_{file.filename}"
                position = file.fp.tell()
                path.write_bytes(file.fp.read())
                file.fp.seek(position)
                rec["files"].append(str(path))
        return rec

    def send(self, mid, where, private, content, kwargs):
        self.write({"op": "send", "id": mid, "where": where, "private": private, "deleted": False,
                    **self.fields(mid, content, kwargs)})


class Msg(FakeMessage):
    def __init__(self, log, channel, mid=None):
        super().__init__(channel)
        self.log = log
        self.id = mid or self.id

    async def delete(self):
        self.log.write({"op": "delete", "id": self.id, "deleted": True})
        await super().delete()

    async def edit(self, **kwargs):
        self.log.write({"op": "edit", "id": self.id, **self.log.fields(self.id, kwargs.get("content"), kwargs, True)})
        await super().edit(**kwargs)

    async def create_thread(self, name):
        thread = Chan(name, self.log, name)
        self.channel.threads.append(thread)
        return thread


class Chan(FakeChannel):
    def __init__(self, name, log, where="channel"):
        super().__init__(name)
        self.log, self.where = log, where

    async def send(self, content=None, **kwargs):
        self.sent.append((content, kwargs))
        self.messages.append(Msg(self.log, self))
        self.log.send(self.messages[-1].id, self.where, None, content, kwargs)
        return self.messages[-1]

    async def fetch_message(self, message_id):
        if message_id in self.log.entries and message_id not in self.deleted:
            return Msg(self.log, self, message_id)
        return await super().fetch_message(message_id)


class Resp(FakeResponder):
    """interaction.response / followup: ephemeral sends are logged as private to the seat."""

    def __init__(self, session, seat):
        super().__init__()
        self.session, self.seat = session, seat

    async def send(self, content=None, **kwargs):
        await super().send(content, **kwargs)
        if kwargs.get("ephemeral"):
            self.session.log.send(next(FakeMessage._ids), self.session.where, self.seat, content, kwargs)
        else:
            await self.session.channel_of(self.session.where).send(content, **kwargs)

    send_message = send


class Inter(FakeInteraction):
    def __init__(self, session, where, seat, custom_id=None, message=None):
        session.where = where
        chan = session.channel_of(where)
        super().__init__(chan, custom_id, int(seat), [session.game_id], message)
        self.response, self.followup = Resp(session, seat), Resp(session, seat)


class Session:
    def __init__(self, game_id):
        config.gamestate_path = str(ROOT)
        self.game_id, self.where = game_id, "channel"
        Emoji._app = {f"dice_{c}_{n}": f"<:dice_{c}_{n}:1>" for c in ("antimatter", "rift", "plasma", "soliton", "ion")
                      for n in range(1, 7)}  # so rolls print as :dice_red_5: instead of bare numbers
        self.dir = ROOT / game_id
        self.log = Log(self.dir)
        FakeMessage._ids = itertools.count(max(self.log.entries, default=0) + 1)
        FakeChannel._ids = itertools.count(1000)
        FakeClient.channels.clear()
        self.main = Chan(f"{game_id}-actions", self.log)
        self.chans = {"channel": self.main}
        for rec in self.log.entries.values():  # threads from earlier runs
            if rec["where"] not in self.chans:
                self.chans[rec["where"]] = Chan(rec["where"], self.log, rec["where"])
                self.main.threads.append(self.chans[rec["where"]])
            if rec["deleted"]:
                self.chans[rec["where"]].deleted.add(rec["id"])
        rng = self.dir / "rng.pkl"
        if rng.exists():
            random.setstate(pickle.loads(rng.read_bytes()))

    def channel_of(self, where):
        return self.chans.get(where) or next(t for t in self.main.threads if t.name == where)

    def save_rng(self):
        (self.dir / "rng.pkl").write_bytes(pickle.dumps(random.getstate()))

    def colour(self, seat):
        return GamestateHelper(None, self.game_id).gamestate["players"][seat]["color"]

    def visible(self, seat):
        """Live entries this seat can see, with other seats' FCID buttons dropped."""
        others = tuple(f"FCID{p['color']}_" for key, p in GamestateHelper(None, self.game_id).gamestate["players"].items()
                       if key != str(seat))  # FCIDdummy_ buttons (Declare Winner) stay visible to everyone
        for rec in self.log.entries.values():
            if rec["deleted"] or rec["private"] not in (None, seat):
                continue
            buttons = [b for b in rec["buttons"] if not (b[1] or "").startswith(others)]
            yield {**rec, "buttons": buttons}

    @staticmethod
    def describe(rec):
        tag = "private" if rec["private"] else rec["where"]
        lines = [f"#{rec['id']} [{tag}] {re.sub(r'<a?:(\w+):\d+>', r':\1:', rec['content'] or '')}"]
        lines += [f"  embed: {e}" for e in rec["embeds"]] + [f"  file: {f}" for f in rec["files"]]
        lines += [f"  [{label}] {cid}{' (disabled)' if off else ''}" for label, cid, off in rec["buttons"]]
        return "\n".join(lines)

    def show(self, seat, after=0, show_all=False):
        """Posts still carrying an enabled button, plus the last 5 for context; show_all lists the whole log."""
        recs = list(self.visible(seat))
        for rec in recs[:] if show_all else [r for r in recs if r["buttons"] and not all(b[2] for b in r["buttons"])
                                             or r in recs[-5:]]:
            if rec["id"] > after:
                print(self.describe(rec))


def new(factions, community, seed):
    random.seed(seed)  # the one and only seeding; later runs restore the saved state
    ROOT.mkdir(parents=True, exist_ok=True)
    config.gamestate_path = str(ROOT)
    config.game_number = 1 + max((int(p.stem[3:]) for p in ROOT.glob("aeb[0-9]*.json") if p.stem[3:].isdigit()), default=0)
    setup.GameInit.update_game_number = lambda: None  # keep config.json out of it
    count = len(factions)
    GameInit("Play", [[i, f"<@{i}>"] for i in range(1, count + 1)], "def", True, True, False, False,
             community_factions=community).create_game()
    game_id = f"aeb{config.game_number}"
    game = GamestateHelper(None, game_id)
    game.setup_techs_and_outer_rim(count, False, False)
    session = Session(game_id)
    asyncio.run(DraftButtons.generalSetup(Inter(session, "channel", 1), game, list(range(1, count + 1)), factions))
    asyncio.run(GamestateHelper(None, game_id).updateNamesAndOutRimTiles(Inter(session, "channel", 1)))  # as the real setup does
    session.save_rng()
    print(game_id, f"(seed {seed})")


async def settle(coro):
    """Await a coroutine and every background task it starts; their exceptions surface here."""
    await coro
    while tasks := asyncio.all_tasks() - {asyncio.current_task()}:
        await asyncio.gather(*tasks)


def plain(label):
    """A label as typed: lower case, without a trailing cost or count like "(2)"."""
    return re.sub(r"\s*\([^)]*\)$", "", label or "").strip().lower()


def press(session, seat, key):
    matches = {b[1]: (rec, b) for rec in session.visible(seat) for b in rec["buttons"]
               if key == b[1] or plain(key) == plain(b[0])}  # later posts win a repeated custom_id
    if len(matches) > 1 and not any(key == c for c in matches):  # a label: the newest live post wins
        newest = max((rec["id"] for rec, b in matches.values() if not b[2]), default=0)
        matches = {c: m for c, m in matches.items() if m[0]["id"] == newest and not m[1][2]}
    if not matches and key.startswith("FCID"):  # a save with no log (e.g. a live game): press the id on a stub post
        stub = asyncio.run(session.channel_of("channel").send(f"(stub post for {key})"))
        matches = {key: ({"id": stub.id, "where": "channel", "private": None}, (key, key, False))}
    if len(matches) != 1:
        for rec, b in matches.values():
            print(f"  [{b[0]}] {b[1]}  in #{rec['id']}: {(rec['content'] or '')[:80]!r}")
        raise SystemExit(f"{key!r} matches {len(matches) or 'no visible button'}; press one by custom_id")
    cid = next(iter(matches))
    rec, (_label, _cid, disabled) = matches[cid]
    if disabled:
        raise SystemExit(f"{cid} is disabled")
    chan = session.channel_of(rec["where"])
    message = Msg(session.log, chan, rec["id"])
    message.flags.ephemeral = bool(rec["private"])
    before = max(session.log.entries)
    inter = Inter(session, rec["where"], seat, cid, message)
    asyncio.run(settle(ButtonListener(None).resolveButton(inter)))
    print(f"pressed {cid}\n--- new ---")
    session.show(seat, before)
    print("--- show ---")
    session.show(seat)


def state(session):
    game = GamestateHelper(None, session.game_id).gamestate
    print({k: game.get(k) for k in ("roundNum", "activePlayerColor", "pre_game")})
    for seat, p in game["players"].items():
        print(seat, {k: p.get(k) for k in ("name", "color", "materials", "science", "money", "colony_ships",
                                           "influence_discs", "passed")})


def img(session, what, arg=None):
    game = GamestateHelper(None, session.game_id)
    draw = DrawHelper(game.gamestate)
    out = session.dir / "out"
    out.mkdir(exist_ok=True)
    if what == "board":
        from PIL import Image
        image, name = Image.open(draw.show_game().fp), "board"
    elif what == "tile":
        image, name = draw.board_tile_image(arg), f"tile_{arg}"
    else:
        image, name = draw.player_area(game.gamestate["players"][arg]), f"player_{arg}"
        if what == "blueprints":
            image, name = image.crop(BLUEPRINT_BOX), f"blueprints_{arg}"
    image.save(out / f"{name}.png")
    print(out / f"{name}.png")


def stage(game_id, op, *args):
    """Place a sector, add or remove ships, edit a player or the game in a saved game. Run it between presses."""
    game = GamestateHelper(None, game_id)
    if op == "tile":
        position, sector, *owner = args
        game.add_tile(position, 0, sector, *owner)
    elif op in ("units", "remove"):
        position, *units = args
        if position not in game.gamestate["board"]:
            raise SystemExit(f"no tile at {position}; run `stage {game_id} tile {position} <sector> [owner]` first")
        if op == "remove":
            for color in dict.fromkeys(unit.split("-")[0] for unit in units):
                game.remove_units([unit for unit in units if unit.startswith(color + "-")], position)
        for unit in units if op == "units" else []:
            color, ship = unit.split("-")
            assert f"{PlayerHelper.blueprint_key(ship)}_parts" in game.getPlayerObjectFromColor(color), \
                f"{color} has no {ship} blueprint"
        owner = game.gamestate["board"][position].get("owner")
        for color in dict.fromkeys(unit.split("-")[0] for unit in units if op == "units"):
            game.add_units([unit for unit in units if unit.startswith(color + "-")], position)
            if color != owner:
                game.noteUnitEntry(color, position)
    elif op == "player":
        seat, changes = args
        game.gamestate["players"][seat].update(json.loads(changes))
    elif op == "game":
        game.gamestate.update(json.loads(args[0]))
    elif op != "tile":
        raise SystemExit("op must be tile, units, remove, player or game")
    game.update()


def main(argv=None, root="dev/games"):
    global ROOT
    ROOT = Path(root)
    parser = argparse.ArgumentParser(prog="python -m dev.play")
    parser.add_argument("command", choices=["new", "show", "press", "state", "img", "stage"])
    parser.add_argument("--factions", default="")
    parser.add_argument("--community", action="store_true")
    parser.add_argument("--all", action="store_true", help="show: the full log, not just live prompts")
    parser.add_argument("--seed", type=int, default=random.randrange(2 ** 32))
    opts, rest = parser.parse_known_args(argv)
    if opts.command == "new":
        return new(opts.factions.split(","), opts.community, opts.seed)
    config.gamestate_path = str(ROOT)
    game_id, *args = rest
    if opts.command == "stage":
        return stage(game_id, *args)
    session = Session(game_id)
    try:
        {"show": lambda seat: session.show(seat, show_all=opts.all), "press": lambda *a: press(session, *a), "state": lambda: state(session),
         "img": lambda *a: img(session, *a)}[opts.command](*args)
    finally:
        session.save_rng()


if __name__ == "__main__":
    main(sys.argv[1:])
