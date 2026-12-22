import json

from PIL import Image


def swarm_home():
    with open("data/sectors.json") as f:
        return json.load(f)["258"]


def test_swarm_home_sector_data():
    sector = swarm_home()
    assert sector["name"] == "Hive Cluster X-IV"
    assert sector["type"] == "home"
    assert sector["ring"] == 2
    assert sector["vp"] == 3
    assert sector["artifact"] == 1
    assert sector["wormholes"] == [0, 1, 3, 4]
    assert sector["material_pop"] == [1]
    # the ringed money square is the Orbital's cube, so it is not a planet
    for resource in ("money", "moneyadv", "science", "scienceadv", "materialadv", "neutral", "neutraladv"):
        assert sector[f"{resource}_pop"] == []
    assert sector["orb_snap"] == [650, 245]
    for key, coords in sector.items():
        if key.endswith("_snap") and coords:
            assert len(coords) == 2, f"{key} {coords} is not a point"
            assert 0 <= coords[0] <= 1024 and 0 <= coords[1] <= 890, f"{key} {coords} is off the tile"


def test_swarm_home_tile_art():
    sector = swarm_home()
    for path in ("images/resources/hexes/258.png", "images/resources/hexes/numberless/258.png"):
        with Image.open(path) as tile:
            assert tile.size == (1024, 890)
            assert tile.mode == "RGBA"
            rgba = tile.convert("RGBA")
            assert rgba.getpixel((0, 0))[3] == 0
            for key in ("material1_snap", "orb_snap", "ai_snap", "int_snap", "cru_snap",
                        "drd_snap", "sb_snap", "mon_snap", "number_snap"):
                assert rgba.getpixel(tuple(sector[key]))[3] > 0, key
            tile.load()
