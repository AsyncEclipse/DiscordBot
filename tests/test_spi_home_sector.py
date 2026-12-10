import json

from PIL import Image


def spiral_home():
    with open("data/sectors.json") as f:
        return json.load(f)["257"]


def test_spiral_home_sector_data():
    sector = spiral_home()
    assert sector["name"] == "Spiralis"
    assert sector["type"] == "home"
    assert sector["ring"] == 2
    assert sector["vp"] == 3
    assert sector["artifact"] == 1
    assert sector["wormholes"] == [0, 1, 3, 4]
    assert sector["money_pop"] == [1]
    assert sector["material_pop"] == [1]
    assert sector["science_pop"] == [1]
    assert sector["scienceadv_pop"] == [0]  # no starting tech unlocks the Advanced Science square
    assert sector["moneyadv_pop"] == [] and sector["materialadv_pop"] == []
    for key, coords in sector.items():
        if key.endswith("_snap") and coords:
            assert len(coords) == 2, f"{key} {coords} is not a point"
            assert 0 <= coords[0] <= 1024 and 0 <= coords[1] <= 890, f"{key} {coords} is off the tile"


def test_spiral_home_tile_art():
    path = "images/resources/hexes/257.png"
    with Image.open(path) as tile:
        assert tile.size == (1024, 890)
        assert tile.mode == "RGBA"
        rgba = tile.convert("RGBA")
        assert rgba.getpixel((0, 0))[3] == 0
        sector = spiral_home()
        for point in (sector["money1_snap"], sector["material1_snap"], sector["science1_snap"]):
            assert rgba.getpixel(tuple(point))[3] > 0
        tile.load()
