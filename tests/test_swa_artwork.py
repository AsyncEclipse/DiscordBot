from pathlib import Path

import pytest
from PIL import Image

SWA_ARTWORK = {
    "images/resources/components/factions/swarm_board.png": ((4400, 2475), "RGB"),
    "images/resources/components/factions/swarm_info.png": ((1855, 957), "RGB"),
    "images/resources/components/factions/swarm_ambassador.png": ((512, 512), "RGBA"),
    "images/resources/components/layouts/factionImages/swarm_image.png": ((512, 512), "RGBA"),
    "images/resources/components/layouts/faction_titles/name_trade_swarm.png": ((1186, 177), "RGBA"),
    "images/resources/components/layouts/blueprints/classes/swarm_interceptor_class.png": ((300, 115), "RGBA"),
    "images/resources/components/layouts/blueprints/classes/swarm_cruiser_class.png": ((300, 115), "RGBA"),
    "images/resources/components/layouts/blueprints/classes/swarm_dreadnought_class.png": ((315, 148), "RGBA"),
    "images/resources/components/layouts/blueprints/classes/swarm_starbase_class.png": ((300, 115), "RGBA"),
    "images/resources/hexes/258.png": ((1024, 890), "RGBA"),
    "images/resources/hexes/numberless/258.png": ((1024, 890), "RGBA"),
}


@pytest.mark.parametrize("path,expected", SWA_ARTWORK.items())
def test_swarm_artwork_exists_and_matches_its_target(path, expected):
    size, mode = expected
    assert Path(path).is_file(), path
    with Image.open(path) as image:
        assert image.size == size, path
        assert image.mode == mode, path
        image.load()


def test_swarm_ambassador_is_one_cut_out_tile():
    with Image.open("images/resources/components/factions/swarm_ambassador.png") as image:
        alpha = image.convert("RGBA").getchannel("A")
        assert alpha.getpixel((0, 0)) == 0
        assert alpha.getpixel((256, 256)) == 255


@pytest.mark.parametrize("path", [p for p in SWA_ARTWORK if p.endswith("_class.png")])
def test_swarm_class_images_have_visible_pixels(path):
    with Image.open(path) as image:
        assert image.getchannel("A").getextrema()[1] > 0, path
