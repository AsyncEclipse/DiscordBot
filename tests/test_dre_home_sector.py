import json

from PIL import Image


def dread_home():
    with open("data/sectors.json") as f:
        return json.load(f)["237"]


def test_dread_armada_home_sector_data():
    sector = dread_home()
    assert sector["name"] == "Apocalypse Rift"
    assert sector["type"] == "home"
    assert sector["ring"] == 2
    assert sector["vp"] == 0
    assert sector["artifact"] == 0
    assert sector["wormholes"] == [0, 1, 3, 4]
    assert sector["money_pop"] == [1]
    assert sector["moneyadv_pop"] == [0]
    assert sector["material_pop"] == [1]
    assert sector["materialadv_pop"] == [0]
    assert sector["science_pop"] == [] and sector["scienceadv_pop"] == []
    for key, coords in sector.items():
        if key.endswith("_snap") and coords:
            assert len(coords) == 2, f"{key} {coords} is not a point"
            assert 0 <= coords[0] <= 1024 and 0 <= coords[1] <= 890, f"{key} {coords} is off the tile"


def test_dread_armada_home_tile_art():
    path = "images/resources/hexes/237.png"
    with Image.open(path) as tile:
        assert tile.size == (1024, 890)
        assert tile.mode == "RGBA"
        rgba = tile.convert("RGBA")
        assert rgba.getpixel((0, 0))[3] == 0
        sector = dread_home()
        for point in (sector["money1_snap"], sector["moneyadv1_snap"],
                      sector["material1_snap"], sector["materialadv1_snap"]):
            assert rgba.getpixel(tuple(point))[3] > 0
        tile.load()
