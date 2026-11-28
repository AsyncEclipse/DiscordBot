from pathlib import Path

import pytest
from PIL import Image

DRE_ARTWORK = {
    "images/resources/components/factions/dread_board.png": ((4400, 2475), "RGB"),
    "images/resources/components/factions/dread_info.png": ((1855, 957), "RGB"),
    "images/resources/components/factions/dread_ambassador.png": ((512, 512), "RGBA"),
    "images/resources/components/layouts/factionImages/dread_image.png": ((512, 512), "RGBA"),
    "images/resources/components/layouts/faction_titles/name_trade_dread.png": ((1186, 177), "RGBA"),
    "images/resources/components/layouts/blueprints/classes/dread_interceptor_class.png": ((300, 115), "RGBA"),
    "images/resources/components/layouts/blueprints/classes/dread_cruiser_class.png": ((300, 115), "RGBA"),
    "images/resources/components/layouts/blueprints/classes/dread_dreadnought_class.png": ((315, 148), "RGBA"),
    "images/resources/components/layouts/blueprints/classes/dread_starbase_class.png": ((300, 115), "RGBA"),
    "images/resources/hexes/237.png": ((1024, 890), "RGBA"),
    "images/resources/hexes/numberless/237.png": ((1024, 890), "RGBA"),
}

DRE_CLASS_ARTWORK = [path for path in DRE_ARTWORK if path.endswith("_class.png")]


@pytest.mark.parametrize("path,expected", DRE_ARTWORK.items())
def test_dread_artwork_exists_and_matches_its_target(path, expected):
    size, mode = expected
    assert Path(path).is_file(), path
    with Image.open(path) as image:
        assert image.size == size, path
        assert image.mode == mode, path
        image.load()


def test_dread_ambassador_uses_the_shared_tile_mask():
    with Image.open("images/resources/components/factions/dread_ambassador.png") as image:
        alpha = image.convert("RGBA").getchannel("A")
        assert alpha.getpixel((0, 0)) == 0
        assert alpha.getpixel((256, 256)) == 255


@pytest.mark.parametrize("path", DRE_CLASS_ARTWORK)
def test_dread_class_images_have_visible_pixels(path):
    with Image.open(path) as image:
        assert image.getchannel("A").getextrema()[1] > 0, path


def test_dread_home_tile_is_hexagon_with_wormhole_discs():
    with Image.open("images/resources/hexes/237.png") as tile:
        alpha = tile.convert("RGBA").getchannel("A")
        assert alpha.getpixel((0, 0)) == 0
        assert alpha.getpixel((512, 445)) == 255
        assert alpha.getpixel((512, 0)) == 255
