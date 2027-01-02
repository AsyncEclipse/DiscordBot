import math
import discord
from io import BytesIO
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from jproperties import Properties
import json
import os
from discord.ui import View, Button

from helpers import FactionData, Hive
from helpers.ImageCache import ImageCacheHelper
from helpers.PlayerHelper import PlayerHelper
from helpers.ShipHelper import PlayerShip, ship_damage_slots


_properties_cache = {}

BLUEPRINT_COORDS = {
    "interceptor": [(78, 39), (20, 87), (78, 97), (136, 87), (148, 39)],
    "cruiser": [(215, 58), (271, 44), (328, 58), (215, 116), (271, 102), (328, 116), (388, 10)],
    "dreadnought": [(435, 58), (492, 44), (550, 44), (607, 58), (435, 116),
                    (492, 102), (550, 102), (607, 116), (628, 15)],
    "starbase": [(705, 39), (821, 39), (705, 97), (763, 60), (821, 97), (815, 0)],
    "orbital": [(764, 68), (821, 40), (706, 97), (816, 100)],
}
BLUEPRINT_OFFSETS = {"interceptor": (-5, 8), "cruiser": (35, 0), "dreadnought": (47, 0),
                     "starbase": (78, 8), "orbital": (78, 8)}
PART_KEY = {"interceptor": "interceptor_parts", "cruiser": "cruiser_parts",
            "dreadnought": "dread_parts", "starbase": "starbase_parts", "orbital": "orb_parts"}
MUON_SIZE = 56


def load_properties(path):
    if path not in _properties_cache:
        configs = Properties()
        with open(path, "rb") as f:
            configs.load(f)
        _properties_cache[path] = configs
    return _properties_cache[path]


def ship_paste_origin(snap, ship_type, offset=0, mult=1024 / 345):
    """Top-left corner where board_tile_image pastes a ship of this type."""
    size = int(70 * mult)
    x, y = snap
    if "drd" in ship_type or "cru" in ship_type:
        x -= 30
        y -= 30
    if "sb" in ship_type:
        y -= 30
    if ship_type in ("orb", "ai"):
        size = int(110 * mult)
    return (int(345 / 1024 * mult * x + offset - size / 2),
            int(345 / 1024 * mult * y + offset - size / 2))


_resized_cache = {}

class DrawHelper:
    def __init__(self, gamestate):
        self.gamestate = gamestate

    def use_resized_image(self, filename, size):
        key = (filename, size)
        if key not in _resized_cache:
            _resized_cache[key] = self.use_image(filename).resize(size)
        return _resized_cache[key].copy()

    def use_image(self, filename):
        image_cache = ImageCacheHelper("images/resources")  # Get the singleton instance
        image = image_cache.get_image(filename)
        fineToGetOrig = any(["Alone" in filename,
                             "masks" in filename,
                             "basic_ships" in filename,
                             "factions" in filename,
                             "reference" in filename,
                             "technology" in filename,
                             "upgrades" in filename])
        if image:
            if fineToGetOrig:
                return image
            else:
                return image.copy()
        else:
            filename = filename.split("/")[len(filename.split("/")) - 1]
            image = image_cache.get_image(filename)
            if image:
                if fineToGetOrig:
                    return image
                else:
                    return image.copy()
            else:
                print(filename)

    def base_tile_image(self, sector):
        filepath = f"images/resources/hexes/{str(sector)}.png"
        if os.path.exists(filepath):
            tile_image = self.use_image(filepath)
            return tile_image

    def base_tile_image_with_rotation(self, sector, rotation, wormholes):
        wormholeCode = ""
        filepath = f"images/resources/hexes/{str(sector)}.png"
        if os.path.exists(filepath):
            tile_image = self.use_image(filepath)
        mult = 1024/345
        closedpath = "images/resources/masks/closed_wh_mask.png"
        openpath = "images/resources/masks/open_wh_mask.png"
        closed_mask = self.use_image(closedpath)
        open_mask = self.use_image(openpath)
        for wormhole in wormholes:
            wormholeCode += str(wormhole)
        for i in range(6):
            tile_orientation_index = (i + 6 + int(rotation / 60)) % 6
            if tile_orientation_index in wormholes:
                tile_image.paste(open_mask, (int(154 * mult), 0), mask=open_mask)
            else:
                tile_image.paste(closed_mask, (int(154 * mult), 0), mask=closed_mask)
            tile_image = tile_image.rotate(60)
        return tile_image

    def draw_possible_oritentations(self, tileID, position, playerTiles, view: View, player):
        count = 1
        mult = 1
        context = Image.new("RGBA", (int(345 * 3 * 3 * mult),
                                     int(300 * 3 * 2 * mult) + int(10 * mult)),
                            (255, 255, 255, 0))
        configs = Properties()
        configs2 = Properties()
        with open("data/tileAdjacencies.properties", "rb") as f:
                configs2.load(f)
        if self.gamestate.get("5playerhyperlane"):
            if self.gamestate.get("player_count") == 5:
                with open("data/tileAdjacencies_5p.properties", "rb") as f:
                    configs.load(f)
            elif self.gamestate.get("player_count") == 4:
                with open("data/tileAdjacencies_4p.properties", "rb") as f:
                    configs.load(f)
            else:
                with open("data/tileAdjacencies.properties", "rb") as f:
                    configs.load(f)
        else:
            with open("data/tileAdjacencies.properties", "rb") as f:
                configs.load(f)
        with open("data/sectors.json") as f:
            tile_data = json.load(f)
        tile = tile_data[tileID]
        # needs one wormhole on the shared edge, on either side, instead of two
        wormHoleGen = PlayerHelper.has_wormhole_generator(player)
        wormholeStringsViewed = []

        def contains_all_chars(wormhole_string1, wormhole_string2):
            set1 = set(wormhole_string1)
            set2 = set(wormhole_string2)

            return set1.issubset(set2)
        for x in range(6):
            rotation = 60 * x
            wormholeString = ''.join(str((wormhole + x) % 6) for wormhole in tile["wormholes"])
            alreadyFound = False
            for string in wormholeStringsViewed:
                if contains_all_chars(string, wormholeString):
                    alreadyFound = True
            if alreadyFound and tile.get("type") != "nebula":
                continue
            wormholeStringsViewed.append(wormholeString)
            rotationWorks = False
            for index, adjTile in enumerate(configs.get(position)[0].split(",")):
                adjTileWormholeNum = (index + x) % 6
                if rotationWorks:
                    continue
                connected = adjTile in playerTiles
                neighbor = self.gamestate["board"].get(adjTile, {})
                if "nebula_internal" in neighbor:
                    connected = any(position in self.gamestate["board"][source]["adjacent"]
                                    for source in [adjTile] + neighbor["nebula_internal"] if source in playerTiles)
                facing = adjTileWormholeNum in tile["wormholes"]
                if connected and facing and wormHoleGen:
                    rotationWorks = True
                elif connected and (facing or wormHoleGen):
                    for index2, adjTile2 in enumerate(configs.get(adjTile)[0].split(",")):
                        tile_orientation_index2 = (index2 +
                                                   int(self.gamestate["board"][adjTile]["orientation"]) // 60) % 6
                        if all([adjTile2 == position,
                                tile_orientation_index2 in self.gamestate["board"][adjTile]["wormholes"]]):
                            rotationWorks = True
                            break
            if rotationWorks:
                context2 = self.base_tile_image_with_rotation_in_context(rotation, tileID, tile, count,
                                                                         configs, position, configs2)
                context.paste(context2, (int(345 * 3 * ((count - 1) % 3) * mult),
                                         int(910 * (int((count - 1) / 3)) * mult)),
                              mask=context2)
                view.add_item(Button(label="Option #" + str(count),
                                     style=discord.ButtonStyle.green,
                                     custom_id=f"FCID{player['color']}_placeTile_{position}_{tileID}_{rotation}"))
                count += 1
        byteData = BytesIO()
        if 1 < count < 5:
            context = context.crop((0, 0, int(345 * 3 * (count - 1) * mult), int(300 * 3 * mult)))
        context.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="tile_image.webp")
        return view, file

    def base_tile_image_with_rotation_in_context(self, rotation, tileID, tile, count, configs, position, configs2):
        mult = 1
        context = Image.new("RGBA", (int(345 * 3 * mult), int(300 * 3 * mult)), (255, 255, 255, 0))
        image = self.base_tile_image_with_rotation(tileID, rotation, tile["wormholes"])
        if tile.get("type") == "nebula":
            image = image.rotate(rotation)
            self.label_nebula_subsectors(image, position, rotation)
        image = image.resize((345, 300))
        context.paste(image, (int(345 * mult), int(300 * mult)), mask=image)
        coords = [(int(345 * mult), 0),
                  (int(605 * mult), int(150 * mult)),
                  (int(605 * mult), int(450 * mult)),
                  (int(345 * mult), int(600 * mult)),
                  (int(85 * mult), int(450 * mult)),
                  (int(85 * mult), int(150 * mult))]
        
        for index, adjTile in enumerate(configs.get(position)[0].split(",")):
            additionalRot = 0
            adjTile2 = configs2.get(position)[0].split(",")[index]
            if adjTile != adjTile2:
                additionalRot = 60
                if position in ["105", "208", "312","415", "303","202","102","403"]:
                    additionalRot = -60
            if adjTile in self.gamestate["board"]:
                adjTileImage = self.board_tile_image(adjTile, additionalRot).resize((345, 300))
                context.paste(adjTileImage, coords[index], mask=adjTileImage)
        font = ImageFont.truetype("images/resources/arial.ttf", size=80)
        ImageDraw.Draw(context).text((10, 10), f"Option #{count}", (255, 255, 255), font=font,
                                     stroke_width=2, stroke_fill=(0, 0, 0))
        return context

    def board_tile_image_file(self, position):
        final_context = self.board_tile_image(position)
        bytes_io = BytesIO()
        final_context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="tile_image.webp")

    def availablePartsFile(self, available_parts):
        available_parts.discard("empty")
        amount = len(available_parts)
        result = math.ceil(math.sqrt(amount))
        height = math.ceil(amount / result)
        context = Image.new("RGBA", (262 * result, 262 * height), (255, 255, 255, 0))

        with open("data/parts.json", "r") as f:
            part_data = json.load(f)
        for count, part in enumerate(available_parts):
            part_details = part_data.get(part)
            partName = part_details["name"].lower().replace(" ", "_") if part_details else part
            part_path = f"images/resources/components/upgrades/{partName}.png"
            part_image = Image.open(part_path).resize((256, 256))
            x = count % result
            y = int(count / result)
            context.paste(part_image, (262 * x, 262 * y))
        # context = Image.new("RGBA", (260 * (len(available_parts)), 256), (255, 255, 255, 0))

        # for x,part in enumerate(available_parts):
        #     part_details = part_data.get(part)
        #     partName = part_details["name"].lower().replace(" ", "_") if part_details else part
        #     part_path = f"images/resources/components/upgrades/{partName}.png"
        #     part_image = Image.open(part_path).resize((256,256))
        #     context.paste(part_image,(x * 259, 0))

        bytes_io = BytesIO()
        context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="parts.webp")

    def mergeLocationsFile(self, locations):
        locations = list(dict.fromkeys(self.gamestate["board"][pos].get("nebula_parent", pos)
                                       for pos in locations))
        amount = len(locations)
        mult = 1024 / 345
        result = math.ceil(math.sqrt(amount))
        height = math.ceil(amount / result)
        context = Image.new("RGBA", (int(360 * mult * result), int(315 * mult * height)), (255, 255, 255, 0))

        for count, tile in enumerate(locations):
            image = self.board_tile_image(tile)
            x = count % result
            y = int(count / result)
            context.paste(image, (int(360 * mult * x), int(315 * mult * y)))
        bytes_io = BytesIO()
        context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="tiles.webp")

    def board_tile_image(self, position, additionalRot:int=0):
        if "nebula_parent" in self.gamestate["board"].get(position, {}):
            return self.board_tile_image(self.gamestate["board"][position]["nebula_parent"], additionalRot)
        sector = self.gamestate["board"][position]["sector"]
        filepath2 = f"images/resources/hexes/{sector}.png"
        filepath = f"images/resources/hexes/numberless/{sector}.png"
        numberless = True
        mult = 1024 / 345
        if not os.path.exists(filepath):
            filepath = filepath2
            numberless = False
        if os.path.exists(filepath):
            tile_image = self.use_image(filepath)
            tile = self.gamestate["board"][position]
            rotation = (int(tile["orientation"])+additionalRot+360)%360

            if position.isdigit() and int(position) // 100 == 2 and int(position) % 2 == 1 and self.gamestate["player_count"] < 7:
                hsMask2 = Image.open("images/resources/masks/hsmaskTrip.png").convert("RGBA").resize((210, 210))
                tile_image.paste(hsMask2, (int(138 * mult), int(115 * mult)), mask=hsMask2)
            if tile.get("disctile", 0) > 0:
                discPath = "images/resources/components/discovery_tiles/discovery_2ptback.png"
                discTile = self.use_image(discPath)
                discTile = discTile.rotate(315, expand=True)
                if "bh" in tile.get("type", []):
                    tile_image.paste(discTile, (int(12 * mult), int(89 * mult)), mask=discTile)
                else:
                    tile_image.paste(discTile, (int(108 * mult), int(89 * mult)), mask=discTile)

            text_position = (int(280 * mult), int(132 * mult))
            if tile.get("number_snap"):
                text_position = tuple(tile["number_snap"])
            bannerPath = "images/resources/masks/banner.png"
            banner = self.use_image(bannerPath)
            if not numberless and "back" not in sector:
                tile_image.paste(banner, (int(247 * mult), int(126 * mult)), mask=banner)

            font = ImageFont.truetype("images/resources/arial.ttf", size=int(30 * mult))
            text = str(position)
            stroke_color = (0, 0, 0)
            stroke_width = 6
            text_color = (255, 255, 255)
            textDrawableImage = ImageDraw.Draw(tile_image)
            if tile.get("type") != "nebula":
                textDrawableImage.text(text_position, text, text_color, font=font,
                                       stroke_width=stroke_width, stroke_fill=stroke_color)

            wormholeCode = ""
            closedpath = "images/resources/masks/closed_wh_mask.png"
            openpath = "images/resources/masks/open_wh_mask.png"
            greenpath = "images/resources/masks/orange_open_wh_mask.png"
            closed_mask = self.use_image(closedpath)
            open_mask = self.use_image(openpath)
            green = self.use_image(greenpath)
            if self.gamestate.get("5playerhyperlane"):
                if self.gamestate.get("player_count") == 5:
                    configs = load_properties("data/tileAdjacencies_5p.properties")
                elif self.gamestate.get("player_count") == 4:
                    configs = load_properties("data/tileAdjacencies_4p.properties")
                else:
                    configs = load_properties("data/tileAdjacencies.properties")
            else:
                configs = load_properties("data/tileAdjacencies.properties")
            if "wormholes" in tile and tile.get("type","")!="exploded":
                for wormhole in tile["wormholes"]:
                    wormholeCode += str(wormhole)
                for i in range(6):
                    tile_orientation_index = (i + int(rotation / 60)) % 6
                    if tile_orientation_index in tile["wormholes"]:
                        found = False
                        for x, adjTile in enumerate(configs.get(position)[0].split(",")):
                            if x == i and self.areTwoTilesAdjacent(position, adjTile, configs) and additionalRot==0:
                                tile_image.paste(green, (int(152 * mult), 0), mask=green)
                                found = True
                                break
                        if not found:
                            tile_image.paste(open_mask, (int(152 * mult), 0), mask=open_mask)
                    else:
                        tile_image.paste(closed_mask, (int(152 * mult), 0), mask=closed_mask)
                    if isinstance(tile.get("owner"), str):
                        if not self.gamestate.get("turnOffLines"):
                            colorOwner = tile["owner"]
                            playerObj = self.getPlayerObjectFromColor(colorOwner)
                            for x, adjTile in enumerate(configs.get(position)[0].split(",")):
                                if x == i:
                                    if adjTile not in playerObj["owned_tiles"]:
                                        linepath = f"images/resources/masks/{colorOwner}_line.png"
                                        line = self.use_image(linepath)
                                        tile_image.paste(line, (int(78 * mult), 0), mask=line)
                                    break
                    tile_image = tile_image.rotate(60)
            if "warpDisc" in tile or "warpPoint" in tile:
                warppath = "images/resources/all_boards/Warp_picture.png"
                warp_mask = self.use_image(warppath)
                tile_image.paste(warp_mask, (int(20 * mult), int(140 * mult)), mask=warp_mask)
            def paste_ships(ship_tile):
                counts = {}  # To track counts for each ship type
                damage_by_ship = {}
                damage_markers = []
                for ship in ship_tile["player_ships"]:
                    if "-" not in ship:
                        continue
                    ship_type = ship.split("-")[1]  # Extract ship type
                    unit = ship.removesuffix("adv")
                    if unit not in damage_by_ship:
                        damage_by_ship[unit] = iter(damage for damage in ship_damage_slots(ship_tile, unit)
                                                    if damage is not None)
                    damage = next(damage_by_ship[unit])
                    if ship_type in ["gcds", "gcdsadv", "anc", "ancadv", "grd", "grdadv"]:
                        ship = ship_type.replace("adv", "")
                        ship_type = "ai"
                    if ship_type == "orb" or ship_type == "mon":
                        ship = ship_type
                        if ship_type == "orb":
                            if ship_tile["owner"] != 0:
                                owner = self.getPlayerObjectFromColor(ship_tile["owner"])
                                if all([FactionData.has(owner, "orbital_pop_ships"),
                                        ship_tile.get("orbital_pop", [0])[0] == 1]):
                                    ship = f"{FactionData.artwork_name(owner['name'])}_orb"
                                
                    filepathShip = f"images/resources/components/fancy_ships/fancy_{ship}.png"
                    if self.gamestate.get("fancy_ships") and os.path.exists(filepathShip):
                        filepathShip = f"images/resources/components/fancy_ships/fancy_{ship}.png"
                    else:
                        filepathShip = f"images/resources/components/basic_ships/{ship}.png"
                    if ship_type == "None":
                        continue
                    ship_image = self.use_image(filepathShip)

                    coords = ship_tile[f"{ship_type}_snap"]

                    if ship_type not in counts:
                        counts[ship_type] = 0
                    x, y = ship_paste_origin(coords, ship_type, counts[ship_type], mult)
                    tile_image.paste(ship_image, (x, y), mask=ship_image)
                    damage_markers.extend((x + int((15 + 10 * marker) * mult), y + int(35 * mult))
                                          for marker in range(damage))
                    counts[ship_type] += int(10 * mult)
                    if ship_type == "ai":
                        counts[ship_type] += int(20 * mult)
                if damage_markers:
                    damage_image = self.use_image("images/resources/components/basic_ships/marker_damage.png")
                    for location in damage_markers:
                        tile_image.paste(damage_image, location, mask=damage_image)
            if len(tile.get("player_ships", [])) > 0:
                paste_ships(tile)
            if "nebula_internal" in tile:
                for sib in tile["nebula_internal"]:
                    sib_tile = self.gamestate["board"][sib]
                    if sib_tile.get("disctile", 0) > 0:
                        discTile = self.use_image("images/resources/components/discovery_tiles/discovery_2ptback.png")
                        discTile = discTile.rotate(315, expand=True)
                        diamond = sib_tile["disc_snap"]
                        tile_image.paste(discTile, (int(diamond[0] - discTile.width / 2),
                                                    int(diamond[1] - discTile.height / 2)), mask=discTile)
                    if len(sib_tile.get("player_ships", [])) > 0:
                        paste_ships(sib_tile)

            def paste_resourcecube(tile, tile_image, resource_type, color, disc_center):
                if tile.get(f"{resource_type}_pop", 0):
                    if f"{resource_type}_shrine" in tile:
                        shrine_path = "images/resources/components/factions/shrine.png"
                        shrine_image = self.use_resized_image(shrine_path, (60, 60))
                        coords = tile[f"{resource_type}1_snap"]
                        if coords is None or coords == []:
                            coords = tile[f"{resource_type}adv1_snap"]
                        tile_image.paste(shrine_image, (int(345 / 1024 * mult * coords[0] - int(38 * mult)),
                                                        int(345 / 1024 * mult * coords[1] - int(38 * mult))),
                                         mask=shrine_image)
                    popSize = tile[f"{resource_type}_pop"][0]
                    if len(tile[f"{resource_type}_pop"]) > 1:
                        popSize += tile[f"{resource_type}_pop"][1]
                    for x in range(popSize):
                        if x + 1 <= len(tile[f"{resource_type}_pop"]):
                            pop_path = f"images/resources/components/all_boards/popcube_{color}.png"
                            pop_image = self.use_image(pop_path)
                            if resource_type == "orbital":
                                coords = tile["orb_snap"]
                            elif resource_type == "disc" or (tile.get("sector") == "277" and resource_type == "moneyadv"):
                                coords = disc_center if resource_type == "disc" else tile[f"{resource_type}{x + 1}_snap"]
                                alpha = pop_image.getchannel("A")
                                outlined_cube = Image.new("RGBA", pop_image.size, (235, 235, 235))
                                outlined_cube.putalpha(alpha.filter(ImageFilter.MaxFilter(9)))
                                dark_outline = Image.new("RGBA", pop_image.size, (20, 20, 20))
                                dark_outline.putalpha(alpha.filter(ImageFilter.MaxFilter(5)))
                                outlined_cube.alpha_composite(dark_outline)
                                outlined_cube.alpha_composite(pop_image)
                                pop_image = outlined_cube
                            else:
                                coords = tile[f"{resource_type}{x + 1}_snap"]
                            tile_image.paste(pop_image, (int(345 / 1024 * mult * coords[0] - int(18 * mult)),
                                                         int(345 / 1024 * mult * coords[1] - int(18 * mult))),
                                             mask=pop_image)
                            # a Hive Harvest can put any cube type on any square
                            cube_type = tile.get("harvestTypes", {}).get(f"{resource_type}{x + 1}",
                                                                         resource_type.replace("adv", ""))
                            if cube_type in ("money", "science", "material"):
                                resource_type2 = cube_type + "_Alone"
                                pop_path = f"images/resources/components/resourcesymbols/{resource_type2}.png"
                                pop_image = self.use_image(pop_path)
                                tile_image.paste(pop_image, (int(345 / 1024 * mult * coords[0] - int(13 * mult)),
                                                             int(345 / 1024 * mult * coords[1] - int(13 * mult))),
                                                 mask=pop_image)

            if tile.get("owner", 0) != 0:
                color = tile["owner"]
                inf_path = f"images/resources/components/all_boards/influence_disc_{color}.png"
                inf_image = self.use_image(inf_path)
                if "currentAction" in tile:
                    if tile["currentAction"] == "move":
                        disc_position = (202, 30)
                    elif tile["currentAction"] == "build":
                        disc_position = (202, 180)
                    else:
                        disc_position = (82, 148)
                else:
                    disc_position = (153, 130)
                tile_image.paste(inf_image, (int(disc_position[0] * mult), int(disc_position[1] * mult)),
                                 mask=inf_image)
                disc_center = (disc_position[0] * mult + inf_image.width / 2,
                               disc_position[1] * mult + inf_image.height / 2)
                for resource in ["neutral", "neutraladv", "money", "moneyadv", "science", "scienceadv",
                                 "material", "materialadv", "orbital", "disc"]:
                    paste_resourcecube(tile, tile_image, resource, color, disc_center)
            if tile.get("harvested"):  # Hive harvest marker, stays for the rest of the game
                mark = self.use_image("images/resources/components/layouts/factionImages/hive_image.png")
                mark = mark.resize((int(40 * mult), int(40 * mult)))
                tile_image.paste(mark, (int(262 * mult), int(92 * mult)), mask=mark if mark.mode == "RGBA" else None)
            draw = ImageDraw.Draw(tile_image)
            for player in self.gamestate["players"].values():
                for placement in player.get("harvester_placements", []):
                    if placement["position"] != position:
                        continue
                    x, y = (345 / 1024 * mult * c for c in
                            tile[f"{placement['square']}{int(placement['index']) + 1}_snap"])
                    radius = 30 * mult
                    ring = int(5 * mult)
                    border = int(2 * mult)
                    # a thin black ring inside and outside the coloured one, so it pops
                    draw.ellipse((x - radius - border, y - radius - border,
                                  x + radius + border, y + radius + border),
                                 outline=(0, 0, 0), width=border)
                    draw.ellipse((x - radius, y - radius, x + radius, y + radius),
                                 outline=player["color"], width=ring)
                    draw.ellipse((x - radius + ring, y - radius + ring,
                                  x + radius - ring, y + radius - ring),
                                 outline=(0, 0, 0), width=border)
            engaged = [(color, ship_class)
                       for color, state in tile.get("carapaceShields", {}).items()
                       for ship_class in ("interceptor", "cruiser", "dread", "starbase")
                       if state.get(ship_class)]
            if engaged:
                label = ", ".join(f"{ship_class} ({color})" for color, ship_class in engaged)
                shield_font = ImageFont.truetype("images/resources/arial.ttf", size=int(18 * mult))
                draw.text((int(20 * mult), int(20 * mult)), f"Carapace Shields: {label}",
                          (255, 255, 255), font=shield_font, stroke_width=3, stroke_fill=(0, 0, 0))
            if tile.get("type") == "nebula":
                tile_image = tile_image.rotate(rotation)
                self.label_nebula_subsectors(tile_image, position, rotation)
            return tile_image

    @staticmethod
    def label_nebula_subsectors(image, position, rotation):
        angle = math.radians(rotation)
        center_x, center_y = image.width / 2, image.height / 2
        font = ImageFont.truetype("images/resources/arial.ttf", size=int(30 * 1024 / 345))
        draw = ImageDraw.Draw(image)
        for suffix, (x, y) in zip("ABC", [(865, 445), (335, 139), (335, 751)]):
            x, y = x - center_x, y - center_y
            point = (center_x + x * math.cos(angle) + y * math.sin(angle),
                     center_y - x * math.sin(angle) + y * math.cos(angle))
            draw.text(point, f"{position}-{suffix}", fill="white", font=font, anchor="mm",
                      stroke_width=6, stroke_fill="black")

    def areTwoTilesAdjacent(self, tile1, tile2, configs):
        def is_adjacent(tile_a, tile_b):
            if tile_a in configs and tile_a in self.gamestate["board"]:
                for index, adjTile in enumerate(configs.get(tile_a)[0].split(",")):
                    tile_orientation_index = (index + int(self.gamestate["board"][tile_a]["orientation"] // 60)) % 6
                    if all([adjTile == tile_b,
                            tile_orientation_index in self.gamestate["board"][tile_a].get("wormholes", [])]):
                        return True
            return False

        return is_adjacent(tile1, tile2) and is_adjacent(tile2, tile1)

    def display_techs(self, message:str, techs):
        context = Image.new("RGBA", (2500 * 3, 450 * 3), (0, 0, 0, 255))
        techsAvailable = techs
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        with open("data/parts.json", "r") as f:
            part_data = json.load(f)

        tech_groups = {
            "nano": [],
            "grid": [],
            "military": [],
            "any": []
        }
        # Group techs by type and calculate their costs
        for tech in techsAvailable:
            tech_details = tech_data.get(tech)
            if tech_details:
                tech_type = tech_details["track"]
                cost = tech_details["base_cost"]
                tech_groups[tech_type].append((tech, tech_details["name"], cost))
        x1 = -0.7
        x2 = -0.7
        x3 = -0.7
        x4 = -0.7
        largestX = 760
        ultimateX = 0
        text_drawable_image = ImageDraw.Draw(context)
        font = ImageFont.truetype("images/resources/arial.ttf", size=100)
        stroke_color = (0, 0, 0)
        stroke_width = 2
        text_drawable_image.text((60, 0), message, (255, 255, 255), font=font,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)
        for tech_type in tech_groups:
            sorted_techs = sorted(tech_groups[tech_type], key=lambda x: x[2])  # Sort by cost
            size = 290
            last_tech = "bleh"
            for tech, tech_name, cost in sorted_techs:
                tech_details = tech_data.get(tech)
                techName = tech_details["name"].lower().replace(" ", "_") if tech_details else tech
                if tech_type == "military":
                    y = int(size * 0.25)
                    x1 += 1
                    if techName == last_tech:
                        x1 -= 0.7
                    ultimateX = int(x1 * size)
                if tech_type == "grid":
                    y = int(size * 1.25)
                    x2 += 1
                    if techName == last_tech:
                        x2 -= 0.7
                    ultimateX = int(x2 * size)
                elif tech_type == "nano":
                    y = int(size * 2.25)
                    x3 += 1
                    if techName == last_tech:
                        x3 -= 0.7
                    ultimateX = int(x3 * size)
                elif tech_type == "any":
                    y = int(size * 3.25)
                    x4 += 1
                    if techName == last_tech:
                        x4 -= 0.7
                    ultimateX = int(x4 * size)

                tech_path = f"images/resources/components/technology/{tech_type}/tech_{techName}.png"
                ultimateX += 50
                y += 50
                if not os.path.exists(tech_path):
                    tech_path = f"images/resources/components/technology/rare/tech_{techName}.png"
                tech_image = Image.open(tech_path)
                # tech_image = self.use_image(tech_path)
                # tech_image = tech_image.resize((73,73))
                context.paste(tech_image, (ultimateX, y), mask=tech_image)
                # if part_data.get(tech, {}).get("nrg_use", 0) > 0:
                #     energy_image = self.use_image("images/resources/components/energy/" +
                #                                   f"{str(part_data[tech]['nrg_use'])}energy.png")
                #     context.paste(energy_image, (ultimateX + 207, y + 50), mask=energy_image)
                largestX = max(largestX, ultimateX + 270)
                last_tech = techName
        context = context.crop((0, 0, largestX, 450 * 3))
        return context

    def display_remaining_discoveries(self):
        tiles = self.gamestate["discTiles"][:]
        sorted_tiles = sorted(tiles)
        context = Image.new("RGBA", (85 * len(tiles), 90), (0, 0, 0, 255))
        count = 0
        with open("data/discoverytiles.json") as f:
            discTile_data = json.load(f)
        for tile in sorted_tiles:
            discName = discTile_data[tile]["name"]
            part_path = ("images/resources/components/discovery_tiles/discovery"
                         f"_{discName.replace(' ', '_').lower()}.png")
            part_image = self.use_resized_image(part_path, (80, 80))
            context.paste(part_image, (85 * count, 0), mask=part_image)
            count += 1
        return context

    def faction_portrait(self, faction):
        if any(row.get("artwork") == faction and row.get("portrait_image") for row in FactionData.FACTIONS.values()):
            return self.use_image(f"images/resources/components/layouts/factionImages/{faction}_image.png")
        return self.use_image(f"images/resources/components/factions/{faction}_board.png").crop((49, 252, 154, 357))

    @staticmethod
    def action_annotation(player, action):
        """The extra activation the Heralds print under a count: Raid adds a build to a move,
        Regroup adds a move to a build."""
        if action == "build" and FactionData.has(player, "regroup"):
            return "+1 MOV"
        if action == "move" and FactionData.has(player, "raid"):
            return "+1 BUI"
        if action in ("build", "move") and FactionData.has(player, "infinite_possibilities"):
            return "+1 UPG"
        if action in ("build", "move") and FactionData.has(player, "gnats"):
            return "+1 INT"
        if action == "research" and FactionData.has(player, "organic_tech"):
            return "1* UPG"
        if action == "move" and FactionData.has(player, "symbiotes"):
            return "+ SYMBIOTE"  # the board prints "2+": a teleport rides along
        return None

    @staticmethod
    def blueprint_cell(origin, col, row):
        """Top-left of a (column, half-row) cell of the 817px blueprint art, scaled to the 424px pasted blueprint."""
        return int(origin[0] + (18 + 262 * col) * 0.52), int(origin[1] + (160 + 65.5 * row) * 0.52)

    @staticmethod
    def external_part_anchor(player, ship_type, coords, cells, ref_x=2220, square_size=137):
        """Top-left for an external part (Muon Source) in its own blueprint, clear of slots and ship stock."""
        slot = {"interceptor": 0, "cruiser": 1, "dreadnought": 2, "starbase": 3, "orbital": 4}[ship_type]
        origin = 2250 + 550 * slot + {"starbase": 161, "orbital": -389}.get(ship_type, 0)
        if cells is None:
            printed = FactionData.BY_NAME.get(player.get("name"), {}).get(PART_KEY[ship_type]) or []
            x_off, y_off = BLUEPRINT_OFFSETS[ship_type]
            slots = [(ref_x + int((x + x_off) * square_size / 58),
                      int((y + y_off) * square_size / 58) + 50) for x, y in coords[:len(printed)]]
            if ship_type in ("interceptor", "orbital") and len(coords) > len(printed):
                # the printed interceptor/orbital keeps the old 2024 spare slot inside the art
                x, y = coords[len(printed)]
                x, y = ref_x + int((x + x_off) * square_size / 58), int((y + y_off) * square_size / 58) + 50
                if all(x + MUON_SIZE <= sx or sx + square_size <= x or y + MUON_SIZE <= sy
                       or sy + square_size + 8 <= y for sx, sy in slots):
                    return x, y
            # the other printed blueprints have no blank inside; 2024 put the source in the top bar
            return origin + 430, 85
        # custom layouts have no printed blank: take the top-right free square inside the art, left of the stock
        stock_x = 2670 + 550 * slot + (161 if ship_type in ("dreadnought", "starbase") else 0)
        occupied = [(x - 7, y - 7, x + 143, y + 143) for x, y in cells] + [
            (stock_x - 4, 150, stock_x + 124, 470)]
        for y in range(155, 470 - MUON_SIZE + 1, 2):
            for x in range(origin + 424 - MUON_SIZE, origin - 1, -2):
                if all(x + MUON_SIZE <= r[0] or x >= r[2] or y + MUON_SIZE <= r[1] or y >= r[3]
                       for r in occupied):
                    return x, y
        if ship_type in ("starbase", "orbital"):
            # the last blueprint has no stock after it: use the gap beyond its own slots
            return (max(x for x, _ in cells) + 136 + 7 + 8,
                    (min(y for _, y in cells) + max(y for _, y in cells) + 136) // 2 - MUON_SIZE // 2)
        return origin + 430, 85

    @staticmethod
    def draw_blueprint_slots(context, origin, layout):
        """Draw a faction's own slot shape under a blueprint header and return each slot's top-left."""
        size = 136
        cells = [DrawHelper.blueprint_cell(origin, col, row) for col, row in layout]
        draw = ImageDraw.Draw(context)
        for x, y in cells:
            draw.rectangle((x - 7, y - 7, x + size + 7, y + size + 7), fill=(35, 61, 85))
        for x, y in cells:
            draw.rectangle((x, y, x + size, y + size), fill=(108, 145, 165), outline=(225, 225, 225), width=2)
        return cells

    def display_turn_order(self):
        context = Image.new("RGBA", (900, 290), (0, 0, 0, 255))
        if len(self.gamestate.get("activePlayerColor", [])) == 1:
            activeColor = self.gamestate["activePlayerColor"][0]
        else:
            return context
        for activePlayer in self.gamestate["players"].values():
            if activePlayer["color"] == activeColor:
                break
        else:
            return context

        if len(self.gamestate.get("turn_order", [])) < self.gamestate["player_count"]:
            listHS = [201, 203, 205, 207, 209, 211]
            if self.gamestate["player_count"] > 6:
                listHS = [302,304,306,308,310,312,314,316,318]
            playerHSID = activePlayer["home_planet"]
            tileLoc = next((tile for tile in self.gamestate["board"]
                                     if self.gamestate["board"][tile]["sector"] == str(playerHSID)), None)
            if tileLoc == None:
                return context
            tileLocation = int(tileLoc)
            index = listHS.index(tileLocation)
            if index is None:
                return context
            listHS = listHS[index:] + listHS[:index]
            playerOrder = []
            for number in listHS:
                if str(number) not in self.gamestate["board"]:
                    continue
                tileID = self.gamestate["board"][str(number)]["sector"]
                nextPlayer = next((player for player in self.gamestate["players"].values()
                                   if player["home_planet"] == str(tileID)), None)
                if nextPlayer is not None:
                    playerOrder.append(nextPlayer)
        else:
            listPlayers = self.gamestate["turn_order"]
            if activePlayer["player_name"] not in listPlayers:
                return context
            index = listPlayers.index(activePlayer["player_name"])
            listPlayers = listPlayers[index:] + listPlayers[:index]
            playerOrder = []
            for player_name in listPlayers:
                nextPlayer = next((player for player in self.gamestate["players"].values()
                                   if player["player_name"] == player_name), None)
                if nextPlayer is not None:
                    playerOrder.append(nextPlayer)

        text_drawable_image = ImageDraw.Draw(context)
        font = ImageFont.truetype("images/resources/arial.ttf", size=70)
        font_smaller = ImageFont.truetype("images/resources/arial.ttf", size=35)
        stroke_color = (0, 0, 0)
        stroke_width = 2
        text_drawable_image.text((0, 0), "Turn Order:", (255, 255, 255), font=font,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)

        for n, player in enumerate(playerOrder):
            border = 6
            faction = FactionData.artwork_name(player["name"])
            pop_path = f"images/resources/components/all_boards/popcube_{player['color']}.png"
            pop_image = self.use_image(pop_path)
            pop_image = pop_image.crop((32, 32, pop_image.width - 32, pop_image.height - 32))
            pop_image = pop_image.resize((90, 90))
            context.paste(pop_image, (95*n, 85), mask=pop_image)
            face_tile_image = self.faction_portrait(faction).resize((90 - 2 * border, 90 - 2 * border))
            context.paste(face_tile_image, (95 * n + border, 85 + border), mask=face_tile_image)
            if player["passed"]:
                draw = ImageDraw.Draw(context)
                draw.line((95 * n, 85, 95 * n + 90, 85 + 90), (0, 0, 0), 8)
                draw.line((95 * n, 85 + 90, 95 * n + 90, 85), (0, 0, 0), 8)
                draw.line((95 * n, 85, 95 * n + 90, 85 + 90), (255, 255, 255), 4)
                draw.line((95 * n, 85 + 90, 95 * n + 90, 85), (255, 255, 255), 4)

        if len(self.gamestate.get("pass_order", [])) == 0:
            return context

        text_drawable_image.text((0, 195), "Next", (0, 255, 0), font=font_smaller,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)
        text_drawable_image.text((0, 225), "Round:", (0, 255, 0), font=font_smaller,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)

        for n, player_name in enumerate(self.gamestate["pass_order"]):
            player = next((player for player in self.gamestate["players"].values()
                           if player["player_name"] == player_name), None)
            if player is None:
                continue
            border = 4
            faction = FactionData.artwork_name(player["name"])
            pop_path = f"images/resources/components/all_boards/popcube_{player['color']}.png"
            pop_image = self.use_image(pop_path)
            pop_image = pop_image.crop((32, 32, pop_image.width - 32, pop_image.height - 32))
            pop_image = pop_image.resize((60, 60))
            context.paste(pop_image, (130 + 65 * n, 200), mask=pop_image)
            face_tile_image = self.faction_portrait(faction).convert("L").convert("RGBA")
            face_tile_image = face_tile_image.resize((60 - 2 * border, 60 - 2 * border))
            context.paste(face_tile_image, (130 + 65 * n + border, 200 + border), mask=face_tile_image)

        return context

    def display_remaining_tiles(self):
        # Tall enough for the turn order (290px) pasted under the minor species block at y 250;
        # at 500 it clipped its "Next Round" row, which the player areas below then covered.
        context = Image.new("RGBA", (1900, 560), (0, 0, 0, 255))

        filepath = "images/resources/hexes/sector3backblank.png"
        tile_image = self.use_resized_image(filepath, (172, 150))
        context.paste(tile_image, (370, 115), mask=tile_image)
        text_drawable_image = ImageDraw.Draw(context)
        font = ImageFont.truetype("images/resources/arial.ttf", size=70)
        stroke_color = (0, 0, 0)
        stroke_width = 2
        amount = len(self.gamestate["tile_deck_300"])

        if "tile_discard_deck_300" in self.gamestate:
            amount += len(self.gamestate["tile_discard_deck_300"])

        text_drawable_image.text((565, 140), str(amount), (255, 255, 255), font=font,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)
        text_drawable_image.text((0, 140), "Remaining           :", (255, 255, 255), font=font,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)
        if "roundNum" in self.gamestate:
            rnd = self.gamestate["roundNum"]
        else:
            rnd = 1
        text_drawable_image.text((0, 0), "Round #" + str(rnd), (255, 255, 255), font=font,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)

        text_drawable_image.text((0, 270), "AI Stats:", (255, 255, 255), font=font,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)
        x = 0
        for ship_type in ["anc", "grd", "gcds"]:
            adv = ""
            if self.gamestate["advanced_ai"]:
                adv = "adv"
            if self.gamestate.get("wa_ai"):
                adv = "wa"
            if ship_type+"_type" in self.gamestate:
                advanced = "adv" in self.gamestate[ship_type+"_type"]
                worldsafar ="wa" in self.gamestate[ship_type+"_type"]
                if advanced:
                    adv = "adv"
                if worldsafar:
                    adv = "wa"
            ship = "ai-" + ship_type + adv
            filepathShip = f"images/resources/components/basic_ships/{ship}.png"
            ship_image = self.use_image(filepathShip)
            context.paste(ship_image, (25 + x, 350), mask=ship_image)
            x += 145
        minorSpeciesSize = 670
        heightSpecies = 0
        if len(self.gamestate.get("minor_species", [])) > 0:
            heightSpecies=250
            text_drawable_image.text((640, 0), "Minor Species:", (255, 255, 255), font=font,
                                     stroke_width=stroke_width, stroke_fill=stroke_color)
            minor_species = self.gamestate["minor_species"]
            count = 0
            for species in minor_species:
                tile_image = Image.open("images/resources/components/minor_species/minorspecies_" +
                                        f"{species.replace(' ', '_').lower()}.png").convert("RGBA").resize((100, 100))
                context.paste(tile_image, (660 + 120 * count, 85), mask=tile_image)
                count += 1
        turnOrder = self.display_turn_order()
        context.paste(turnOrder, (640, heightSpecies),mask=turnOrder)
        text_drawable_image.text((630 +minorSpeciesSize, 0), "Parts Reference:", (255, 255, 255), font=font,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)
        filepathRef = "images/resources/components/reference_sheets/upgrade_reference1.png"
        ref_image = self.use_image(filepathRef)
        context.paste(ref_image, (660+minorSpeciesSize, 80), mask=ref_image)
        filepathRef = "images/resources/components/reference_sheets/upgrade_reference2.png"
        ref_image = self.use_image(filepathRef)
        context.paste(ref_image, (970+minorSpeciesSize, 85), mask=ref_image)

        

        return context

    def getPlayerObjectFromColor(self, color):
        for i in self.gamestate["players"]:
            if self.gamestate["players"][i]["color"] == color:
                return self.gamestate["players"][i]

    def display_cube_track_reference(self, player):
        context = Image.new("RGBA", (1690, 125), (0, 0, 0, 0))

        spaces = [28, 24, 21, 18, 15, 12, 10, 8, 6, 4, 3, 2, 0]
        pop_path = f"images/resources/components/all_boards/popcube_{player['color']}.png"

        font = ImageFont.truetype("images/resources/arial.ttf", size=50)
        stroke_color = (0, 0, 0)

        if player['color'] == "purple" or player['color'] == "blue":
            color = (255, 255, 255)
        else:
            color = (0, 0, 0)
        stroke_width = 1
        # pop_image = self.use_image(pop_path).resize((220, 75))
        # context.paste(pop_image, (0, 25), mask=pop_image)
        # text_drawable_image = ImageDraw.Draw(context)
        # text_drawable_image.text((18, 35), "Income:", color, font=font,
        #                          stroke_width=stroke_width, stroke_fill=stroke_color)
        # Resource details: [(image_path, text_color, player_key, amount_key)]
        resources = [
            ("images/resources/components/resourcesymbols/money.png",
             "images/resources/components/all_boards/popcube_orange.png",
             "money_pop_cubes", (-10, 0)),
            ("images/resources/components/resourcesymbols/material.png",
             "images/resources/components/all_boards/mats_brown.png",
             "material_pop_cubes", (20, 0)),
             ("images/resources/components/resourcesymbols/science.png",
             "images/resources/components/all_boards/science_pink.png",
             "science_pop_cubes", (50, 0))
        ]
        draw = ImageDraw.Draw(context)  
        def draw_resourceCube(context, pop_path, amount_key):
            population_track = FactionData.income_track(player, amount_key.split("_")[0])
            amount_index = player[amount_key] - 1
            if 0 <= amount_index < len(population_track):
                population_value = population_track[amount_index]
            else:
                population_value = 2
            ind = spaces.index(population_value) + 1
            x= 1315 - 106 * ind
            y = 18
            box_size = 100
            border = 10
            bordercolor = (150, 75, 0, 255)
            if "orange" in pop_path:
                border = 15
                bordercolor = (255, 215, 0, 255)
            if "pink" in pop_path:
                border = 5
                bordercolor = (255, 192, 203, 255)
            #context.paste(pop_image, (x,y))
            draw.rectangle([x, y, x+box_size, y+box_size],   
                            outline=bordercolor,   
                            width=border) 

        def draw_resource(context, img_path, amount_key, position):
            image = self.use_resized_image(img_path, (30, 30))
            population_track = FactionData.income_track(player, amount_key.split("_")[0])
            amount_index = player[amount_key] - 1
            if 0 <= amount_index < len(population_track):
                population_value = population_track[amount_index]
            else:
                population_value = 2
            ind = spaces.index(population_value) + 1
            context.paste(image, (position[0] + 1330 - 106 * ind, position[1]))

        if "science_population_track" in FactionData.of(player):  # drawn on its own row
            resources = resources[:2]
        for img_path, color_path, amount_key, position in resources:
            draw_resourceCube(context, color_path, amount_key)
        for img_path, color_path, amount_key, position in resources:
            draw_resource(context, img_path, amount_key, position)

        # pop_image = self.use_image(pop_path).resize((75, 75))
        # for count, num in enumerate(spaces):
        #     x = 1310 - 90 * count
        #     context.paste(pop_image, (x, 25), mask=pop_image)
        #     mod = 0
        #     if num > 9:
        #         mod = 12
        #     text_drawable_image.text((x + 20 - mod, 35), str(num), color, font=font,
        #                              stroke_width=stroke_width, stroke_fill=stroke_color)
        return context

    SCIENCE_ROW_EXTRA = 135  # extra player-area height for the Goblin SCIENCE row
    PINK = (255, 192, 203, 255)

    def insert_science_row(self, context, layout):
        """Goblin: grow the canvas, shift the UPKEEP art down, and open a gap under INCOME for the SCIENCE row."""
        extra = self.SCIENCE_ROW_EXTRA
        grown = Image.new("RGBA", (context.width, context.height + extra), (0, 0, 0, 255))
        grown.paste(context, (0, 0))
        context = grown
        # the printed bottom edge moves to the new bottom; the UPKEEP art (right of the left panel, left of the
        # reputation track) moves with it so its drawn discs still line up
        edge = layout.crop((0, 785, layout.width, layout.height))
        context.paste((0, 0, 0, 255), (0, 785, context.width, 800))
        context.paste(edge, (0, 785 + extra))
        section = (2230, 632, 3790, 785)
        context.paste((0, 0, 0, 255), section)
        context.paste(layout.crop(section), (section[0], section[1] + extra))
        return context

    def draw_science_row(self, context, layout, player):
        """Goblin SCIENCE row: INCOME's cell strip and marker layout, pink, in the gap insert_science_row opened."""
        top = 632 + 20  # marker 20px above the cells, as on INCOME
        context.paste(layout.crop((2370, 515, 3770, 625)), (2370, top - 5))
        draw = ImageDraw.Draw(context)
        digits = self.board_digits(layout)
        marked = player["science_pop_cubes"] - 1
        for i, value in enumerate(FactionData.income_track(player, "science")):
            x = 3753 - 106 * (i + 1)
            draw.rectangle([x, top, x + 100, top + 100], fill=(0, 0, 0, 255), outline=self.PINK,
                           width=8 if i == marked else 3)
            glyphs = [digits[c] for c in str(value)]
            gx = x + 50 - (sum(g.width for g in glyphs) + 4 * (len(glyphs) - 1)) // 2
            for g in glyphs:
                context.paste(g, (gx, top + 50 - g.height // 2), mask=g)
                gx += g.width + 4
        board_font = "images/resources/LiberationSansNarrow-Bold.ttf"  # SIL OFL; the board art has no "S" to reuse
        label_font = ImageFont.truetype(board_font, size=40)
        draw.text((2355, top + 40), "SCIENCE", fill=self.PINK, font=label_font, anchor="rs")
        draw.line([(2235, top + 50), (2355, top + 50)], fill=self.PINK, width=2)
        icon = self.use_resized_image("images/resources/components/resourcesymbols/science.png", (30, 30))
        context.paste(icon, (3753 - 106 * (marked + 1) + 20, top - 20), mask=icon)

    @staticmethod
    def board_digits(layout):
        """Digits cut from the printed INCOME numbers (7 from UPKEEP; 9 is the 6 turned), so the SCIENCE row
        matches the board's lettering."""
        def cut(box):
            glyph = layout.crop(box).convert("RGBA")
            whiteness = Image.eval(glyph.convert("L"), lambda v: max(0, min(255, (v - 110) * 3)))
            white = Image.new("RGBA", glyph.size, (255, 255, 255, 255))
            white.putalpha(whiteness)
            return white.crop(whiteness.getbbox())
        # INCOME cells 0, 2, 3, 4, 6, 8, and the 1 and 5 of "15"
        cells = {"0": (2412, 545, 2432, 595), "2": (2518, 545, 2537, 595), "3": (2624, 545, 2643, 595),
                 "4": (2728, 545, 2750, 595), "6": (2836, 545, 2855, 595), "8": (2945, 545, 2965, 595),
                 "1": (3251, 545, 3264, 595), "5": (3272, 545, 3291, 595), "7": (3053, 695, 3075, 745)}
        digits = {c: cut(box) for c, box in cells.items()}
        digits["9"] = digits["6"].rotate(180)
        return digits

    def display_upkeep_track_reference(self, player):
        context = Image.new("RGBA", (1890, 145), (0, 0, 0, 0))
        draw = ImageDraw.Draw(context)  
        influenceTrack = [0,0,1,2,3,5,7,10,13,17,21,25,30]
        inf_path = "images/resources/components/all_boards/influence_disc_" + player["color"] + ".png"
        font = ImageFont.truetype("images/resources/arial.ttf", size=50)



        radius = 59
        border_width = 0  
        spacing = 2
        diameter = 2 * radius 
        discs = player["influence_discs"]

        inf_image = self.use_resized_image(inf_path, (diameter-1,diameter-1))
        for count, num in enumerate(influenceTrack):
            x = 296+spacing + count * (diameter-14 + spacing)  
            y = 80 
            number = str(num)   
            text_bbox = draw.textbbox((0,0), number, font=font)  
            text_width = text_bbox[2] - text_bbox[0]  
            text_height = text_bbox[3] - text_bbox[1]  
            text_x = x - text_width // 2  
            text_y = y - text_height // 2  
            if 13-discs-1 < count:
                context.paste(inf_image,(x-radius,y-radius),mask=inf_image)
                draw.text((text_x, text_y-10), number, fill=(255,255,255,255), font=font)
        return context

    @staticmethod
    def getShipFullName(shipAbbreviation):
        if shipAbbreviation == "int":
            return "interceptor"
        elif shipAbbreviation == "cru":
            return "cruiser"
        elif shipAbbreviation == "drd":
            return "dreadnought"
        elif shipAbbreviation == "sb":
            return "starbase"
        elif shipAbbreviation == "orb":
            return "orbital"
        elif shipAbbreviation == "mon":
            return "monolith"
        else:
            return shipAbbreviation

    def draw_square_boxes(self, values):  
        box_size = 100  
        border_width = 10  
        spacing = 10  
        rows, cols = 3, 7  
        
        width = (box_size + spacing) * cols + spacing  
        height = (box_size + spacing) * rows + spacing  
        
        image = Image.new('RGBA', (width, height), (0, 0, 0, 0))  
        draw = ImageDraw.Draw(image)  

        font = ImageFont.truetype("arial.ttf", 50)  
        
        for row in range(rows):  
            for col in range(cols):  
                x = spacing + col * (box_size + spacing)  
                y = spacing + row * (box_size + spacing)  

                draw.rectangle([x, y, x+box_size, y+box_size],   
                            outline=(255,255,255,255),   
                            width=border_width)  
                value_index =  col  
                if value_index < len(values):  
                    number = str(values[value_index])   
                    text_bbox = draw.textbbox((0,0), number, font=font)  
                    text_width = text_bbox[2] - text_bbox[0]  
                    text_height = text_bbox[3] - text_bbox[1]  
                    text_x = x + (box_size - text_width) // 2  
                    text_y = y + (box_size - text_height) // 2  
                    
                    draw.text((text_x, text_y), number, fill=(255,255,255,255), font=font)  
        
        return image  

    def draw_tech_track(self, context, player, tech_data, x0):
        """Paste the tray printed on the faction's board when it is not the shared seven-slot template."""
        draw = ImageDraw.Draw(context)
        draw.rectangle((x0 - 10, 0, x0 + 7 * 196 + 90, 700), fill=(0, 0, 0, 255))
        # the tray on every 4400px *_board.png: slots 348px apart, first slot's corner at (136, 30) in the crop
        scale = 196 / 348
        # the image cache holds boards at 895px, too small for the tray, so read the full art
        tray = Image.open(f"images/resources/components/factions/{FactionData.artwork_name(player['name'])}_board.png")
        mind = FactionData.has(player, "mind")
        crop = (1450, 948, 3920, 2130) if mind else (1340, 980, 4020, 2130)
        tray = tray.convert("RGBA").crop(crop)
        tray = tray.resize((int(tray.width * scale), int(tray.height * scale)))
        origin = (x0 + 30 - int(136 * scale), 20 - int(30 * scale))
        if mind:
            origin = (x0, 0)
            context.paste(tray, origin)
            # one diagonal line on the board; cell corners in board pixels, techs of every tray fill it in order
            cells = [(1475, 999), (1823, 999), (2171, 999), (2520, 1386), (2868, 1769), (3216, 1769), (3565, 1769)]
            tray_of = {tech: tray for tray in ("military", "grid", "nano") for tech in player[f"{tray}_tech"]}
            owned = [(tech, tray_of[tech]) for tech in FactionData.tech_line(player)]
            for (tech, tray_name), (cx, cy) in zip(owned, cells):
                tech_details = tech_data.get(tech)
                tech_name = tech_details["name"].lower().replace(" ", "_") if tech_details else tech
                path = f"images/resources/components/technology/{tray_name}/tech_{tech_name}.png"
                if not os.path.exists(path):
                    path = f"images/resources/components/technology/rare/tech_{tech_name}.png"
                tile = self.use_image(path)
                context.paste(tile, (origin[0] + int((cx - crop[0]) * scale) + 2, origin[1] + int((cy - crop[1]) * scale) + 6),
                              mask=tile)
            return
        context.paste(tray, origin)
        # the Horde's four slots sit on every other printed position
        step = 6 // (len(FactionData.tech_track_display(player)) - 1)
        for row, tech_type in enumerate(("military", "grid", "nano")):
            if FactionData.has(player, "tech_masters"):
                # The supplied Vorlons board overprints 6 and 9 in the last discount badge.
                center = (origin[0] + int(2293 * scale), origin[1] + int((275 + 386 * row) * scale))
                draw.ellipse((center[0] - 27, center[1] - 27, center[0] + 27, center[1] + 27),
                             fill="black", outline=(225, 160, 190), width=3)
                draw.text(center, "-9", fill="white", font=ImageFont.truetype("images/resources/arial.ttf", 35),
                          anchor="mm")
            printed = FactionData.BY_NAME.get(player["name"], {}).get(f"{tech_type}_tech", [])
            for index, tech in enumerate(player[f"{tech_type}_tech"]):
                if index < len(printed) and printed[index] == tech:
                    continue  # the board already prints its starting techs
                tech_details = tech_data.get(tech)
                tech_name = tech_details["name"].lower().replace(" ", "_") if tech_details else tech
                path = f"images/resources/components/technology/{tech_type}/tech_{tech_name}.png"
                if not os.path.exists(path):
                    path = f"images/resources/components/technology/rare/tech_{tech_name}.png"
                tile = self.use_image(path)
                context.paste(tile, (origin[0] + int((136 + 348 * step * index) * scale) - 1,
                                     origin[1] + int((30 + 386 * row) * scale) - 1), mask=tile)

    def player_area(self, player):
        
        faction = FactionData.artwork_name(player["name"])
        context = Image.new("RGBA", (5000, 800), (0, 0, 0, 255))
        layout_path = f"images/resources/components/layouts/player_layout.png"
        layout_image = self.use_image(layout_path)
        context.paste(layout_image, (0,0))
        has_science_row = "science_population_track" in FactionData.of(player)
        if has_science_row:
            context = self.insert_science_row(context, layout_image)
        referenceX = 140
        border = 5
        pop_path = f"images/resources/components/all_boards/popcube_{player['color']}.png"
        pop_image = self.use_image(pop_path)
        pop_image = pop_image.crop((32, 32, pop_image.width - 32, pop_image.height - 32))
        imageSize = 100
        pop_image = pop_image.resize((imageSize, imageSize))
        context.paste(pop_image, (referenceX+10, 150), mask=pop_image)
        face_tile_path = f"images/resources/components/layouts/factionImages/{faction}_image.png"
        face_tile_image = self.use_image(face_tile_path)
        #face_tile_image = face_tile_image.crop((49, 252, 154, 357))
        face_tile_image = face_tile_image.resize((imageSize - 2 * border, imageSize - 2 * border))
        context.paste(face_tile_image, (referenceX + border+10, 150 + border), mask=face_tile_image)


       
        if "username" in player:
            font = ImageFont.truetype("images/resources/arial.ttf", size=50)
            stroke_color = (0, 0, 0)
            color = (255, 255, 255)
            stroke_width = 5
            text_drawable_image = ImageDraw.Draw(context)
            username = player["username"]
            if player.get("traitor"):
                text_drawable_image.text((10, 320), "TRAITOR", color, font=font,
                                        stroke_width=stroke_width, stroke_fill=stroke_color)
            text_drawable_image.text((10, 260), username, color, font=font,
                                        stroke_width=stroke_width, stroke_fill=stroke_color)
        

        
        if "disc_tiles_for_points" in player:
            discTile = Image.open("images/resources/components/discovery_tiles/discovery_2ptback.png")
            discTile = discTile.convert("RGBA").rotate(315, expand=True).resize((80, 80))
            for discT in range(player["disc_tiles_for_points"]):
                context.paste(discTile, (10 + 30 * discT, 370), mask=discTile)

        font = ImageFont.truetype("images/resources/arial.ttf", size=90)
        stroke_color = (0, 0, 0)
        stroke_width = 2
        textHeightForP = 670
        text_drawable = ImageDraw.Draw(context)
        if FactionData.has(player, "deep_space_explorers"):
            reserve_font = ImageFont.truetype("images/resources/arial.ttf", size=20)
            # Between discovery tiles (ending at 450) and action icons (starting at 470).
            text_drawable.text((10, 451), f"S3 reserve: {len(player.get('deep_space_sectors', []))}",
                               fill=(255, 255, 255), font=reserve_font, anchor="lt")
        if player.get("passed"):
            text_drawable.text((10, textHeightForP), "Passed", fill=(255, 0, 0), font=font,
                               stroke_width=stroke_width, stroke_fill=stroke_color)
        if player.get("eliminated"):
            text_drawable.text((10, textHeightForP), "Eliminated", fill=(255, 0, 0), font=font,
                               stroke_width=stroke_width, stroke_fill=stroke_color)
        colorActive = "nada"
        if "activePlayerColor" in self.gamestate:
            colorActive = self.gamestate.get("activePlayerColor")
        if player["color"] in colorActive:
            text_drawable.text((10, textHeightForP), "Active", fill=(0, 255, 0), font=font,
                               stroke_width=stroke_width, stroke_fill=stroke_color)

        with open("data/discoverytiles.json") as f:
            discTile_data = json.load(f)
        listOfAncient = player["ancient_parts"]
        if "discoveryTileBonusPointTiles" in player:
            listOfAncient = listOfAncient + player["discoveryTileBonusPointTiles"]
        newX = 500
        for part in listOfAncient:
            discName = discTile_data[part]["name"]
            part_path = ("images/resources/components/discovery_tiles/discovery"
                         f"_{discName.replace(' ', '_').lower()}.png")
            part_image = self.use_resized_image(part_path, (80, 80))
            context.paste(part_image, (newX, 700), mask=part_image)
            newX += 85
        title_path = f"images/resources/components/layouts/faction_titles/name_trade_{faction}.png"
        title_image = self.use_image(title_path)
        context.paste(title_image, (0,50))

        publicPoints = self.get_public_points(player,False)
        text_drawable_image = ImageDraw.Draw(context)
        font = ImageFont.truetype("images/resources/arial.ttf", size=60)
        stroke_color = (0, 0, 0)
        color = (0, 0, 0)
        stroke_width = 2
        letX = referenceX - 75
        if publicPoints > 9:
            letX = letX -15
        text_drawable_image.text((letX, 165), str(publicPoints), color, font=font,
                                 stroke_width=stroke_width, stroke_fill=stroke_color)
        bonus = self.centre_bonus(player)
        if bonus:
            ability = "Pride" if FactionData.has(player, "solitary_hunter") else "Centre"
            text_drawable_image.text((280, 235), f"{ability}: +{bonus} VP", fill="white",
                                     font=ImageFont.truetype("images/resources/arial.ttf", size=26),
                                     stroke_width=1, stroke_fill="black")
        
        colonyPath = "images/resources/components/all_boards/colony_ship.png"
        colonyShip = self.use_image(colonyPath)

        for i in range(player["colony_ships"]):
            context.paste(colonyShip, (referenceX+145+ 90 * i, 155), colonyShip)
        # the Hive's Harvest-only colony ships are drawn red after the normal ones
        red, green, blue, alpha = colonyShip.split()
        harvestShip = Image.merge("RGBA", (red, green.point(lambda v: v // 3), blue.point(lambda v: v // 3), alpha))
        for i in range(player.get("harvest_colony_ships", 0)):
            context.paste(harvestShip, (referenceX+145+ 90 * (player["colony_ships"] + i), 155), harvestShip)
        if FactionData.has(player, "harvest"):
            emblem = self.use_resized_image("images/resources/components/layouts/factionImages/hive_image.png",
                                            (44, 44))
            # beside the RESOURCES title: the row under the colony ships has no free space
            context.paste(emblem, (505, 276), mask=emblem)
            ImageDraw.Draw(context).text((555, 282), f"Harvests: {Hive.harvest_vp(player)}/{Hive.MAX_HARVEST_SCORE}",
                                         fill="white", font=ImageFont.truetype("images/resources/arial.ttf", size=26),
                                         stroke_width=1, stroke_fill="black")


        
        resources = [
             ("images/resources/components/resourcesymbols/material.png",
             (101, 67, 33), "materials", "material_pop_cubes"),
            ("images/resources/components/resourcesymbols/money.png",
             (255, 255, 0), "money", "money_pop_cubes"),
            ("images/resources/components/resourcesymbols/science.png",
             (255, 192, 203), "science", "science_pop_cubes")
           
        ]
        font = ImageFont.truetype("images/resources/arial.ttf", size=70)
        stroke_color = (255, 255, 255)
        stroke_width = 1
        def draw_resource(context, img_path, color, player_key, amount_key, position):
            buffer = 0
            if player[player_key] < 10:
                buffer = 20
            text_drawable_image.text((position[0] + buffer, position[1]), f"{player[player_key]}", color, font=font,
                                     stroke_width=stroke_width, stroke_fill=stroke_color)

        y=390
        referenceX = 280
        for img_path, text_color, player_key, amount_key in resources:
            draw_resource(context, img_path, text_color, player_key, amount_key, (referenceX, y))
            referenceX += 110


        sizeOfTech = 210
        referenceX = 750
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        if (FactionData.tech_track(player) != FactionData.TECH_TRACK
                or FactionData.tech_track_max(player) != 7):
            self.draw_tech_track(context, player, tech_data, referenceX)
        else:
            def process_tech(tech_list, tech_type, start_y):
                for counter, tech in enumerate(tech_list):
                    tech_details = tech_data.get(tech)
                    techName = tech_details["name"].lower().replace(" ", "_") if tech_details else tech
                    tech_path = f"images/resources/components/technology/{tech_type}/tech_{techName}.png"
                    if not os.path.exists(tech_path):
                        tech_path = f"images/resources/components/technology/rare/tech_{techName}.png"
                    #tech_image = self.use_image(tech_path)
                    tech_image = self.use_image(tech_path)
                    context.paste(tech_image, (referenceX + 196 * counter+30, start_y+8), mask=tech_image)
            process_tech(player["nano_tech"], "nano", sizeOfTech*2+35)
            process_tech(player["grid_tech"], "grid", sizeOfTech+30)
            process_tech(player["military_tech"], "military", 20)
        context3 = self.display_upkeep_track_reference(player)
        context.paste(context3, (2130, 643 + self.SCIENCE_ROW_EXTRA * has_science_row), mask=context3)
        if has_science_row:
            self.draw_science_row(context, layout_image, player)
        context2 = self.display_cube_track_reference(player)
        context.paste(context2, (2438, 500),mask=context2)

        inf_path = "images/resources/components/all_boards/influence_disc_" + player["color"] + ".png"
        inf_image = self.use_resized_image(inf_path, (120, 120))
        text_drawable_image = ImageDraw.Draw(context)
        
        stroke_color = (0, 0, 0)
        color = (255, 255, 255)
        stroke_width = 2
        for x, action in enumerate(["explore", "research", "upgrade", "build", "move", "influence"]):
            if f"{action}_action_counters" in player:
                num = player[f"{action}_action_counters"]
                if num > 0:
                    context.paste(inf_image, (34 + int(116 * x), 470), mask=inf_image)
                if num > 1:
                    font = ImageFont.truetype("images/resources/arial.ttf", size=50)
                    text_drawable_image.text((70 + int(116 * x), 500), f"x{num}", color, font=font,
                                             stroke_width=stroke_width, stroke_fill=stroke_color)
            action_activation = FactionData.action_apt(player, action)
            font = ImageFont.truetype("images/resources/arial.ttf", size=35)
            text_drawable_image.text((50 + int(116 * x), 607), f"{action_activation}", color, font=font,
                                             stroke_width=stroke_width, stroke_fill=stroke_color)
            annotation = DrawHelper.action_annotation(player, action)
            if annotation:
                annotation_font = ImageFont.truetype("images/resources/arial.ttf", size=28)
                text_drawable_image.text((50 + int(116 * x) + 10, 672), annotation, color, font=annotation_font,
                                         anchor="mm", stroke_width=stroke_width, stroke_fill=stroke_color)
        font = ImageFont.truetype("images/resources/arial.ttf", size=35)
        # the colony ships one Influence action may flip (Buttons/Influence.py)
        text_drawable_image.text((618, 417), f"{FactionData.of(player).get('influence_colony_ships', 2)}",
                                 color, font=font, stroke_width=stroke_width, stroke_fill=stroke_color)
            





        reputation_path = "images/resources/components/all_boards/reputation.png"
        amb_empty_path = "images/resources/components/layouts/ambassador_only_empty.png"
        mixed_empty_path = "images/resources/components/layouts/mixed_empty.png"
        reputation_image = self.use_image(reputation_path)
        amb_empty_image = self.use_resized_image(amb_empty_path, (120,120))
        mixed_empty_image = self.use_resized_image(mixed_empty_path, (120,120))
        rep_only_image = self.use_resized_image("images/resources/components/layouts/reputation_only.png", (120,120))
        reputationX = 3850
        for x, reputation in enumerate(player["reputation_track"]):
            if PlayerHelper.is_reputation_only_slot(player, x):
                context.paste(rep_only_image, (reputationX+x*150, 600), mask=rep_only_image)
            elif isinstance(reputation, int) or "mixed" in reputation:
                context.paste(mixed_empty_image, (reputationX+x*150, 600), mask=mixed_empty_image)
            else:
                context.paste(amb_empty_image, (reputationX+x*150, 600), mask=amb_empty_image)
            if isinstance(reputation, int):
                if "gameEnded" in self.gamestate:
                    pointsPath = "images/resources/components/all_boards/points.png"
                    points = self.use_resized_image(pointsPath, (120,120))
                    context.paste(points, (reputationX+x*150, 600), mask=points)
                    font = ImageFont.truetype("images/resources/arial.ttf", size=90)
                    stroke_color = (0, 0, 0)
                    color = (0, 0, 0)
                    stroke_width = 2
                    text_drawable_image = ImageDraw.Draw(context)
                    text_drawable_image.text((reputationX+x*150+30, 600), str(reputation), color, font=font,
                                             stroke_width=stroke_width, stroke_fill=stroke_color)
                else:
                    context.paste(reputation_image, (reputationX+x*150, 600), mask=reputation_image)
            if not isinstance(reputation, int) and "-" in reputation:
                faction = reputation.split("-")[1]
                color = reputation.split("-")[2]

                if faction == "minor":
                    amb_tile_path = ("images/resources/components/minor_species/minorspecies_"
                                     f"{color.replace(' ', '_').lower()}.png")
                    amb_tile_image = self.use_resized_image(amb_tile_path, (110,110))
                else:
                    amb_tile_path = f"images/resources/components/factions/{faction}_ambassador.png"
                    amb_tile_image = self.use_resized_image(amb_tile_path, (110,110))
                context.paste(amb_tile_image, (reputationX+x*150, 600), mask=amb_tile_image)
                if faction != "minor" or "cube" in color:
                    if "cube" in color:
                        color = player["color"]
                    pop_path = f"images/resources/components/all_boards/popcube_{color}.png"
                    pop_image = self.use_resized_image(pop_path, (42,42))
                    context.paste(pop_image, (reputationX+x*150+30, 600+60), mask=pop_image)

        font = ImageFont.truetype("images/resources/arial.ttf", size=50)
        for slot, bonus in player.get("reputationBonuses", {}).items():
            if isinstance(player["reputation_track"][int(slot)], int):
                text_drawable_image.text((reputationX + int(slot) * 150 + 110, 710), f"{bonus:+d}",
                                         (255, 255, 255), font=font, anchor="mm", stroke_width=3,
                                         stroke_fill=(0, 0, 0))
        if FactionData.has(player, "soul_hunters"):
            bonus = player.get("wraithSouls", 0)
            points = self.use_resized_image("images/resources/components/all_boards/points.png", (120, 120))
            bonus_x = reputationX + len(player["reputation_track"]) * 150
            context.paste(points, (bonus_x, 600), mask=points)
            text_drawable_image.text((bonus_x + 60, 660), f"{bonus:+d}", (0, 0, 0), font=font,
                                     anchor="mm")

            source_x = bonus_x + 150
            source = self.use_resized_image(
                "images/resources/components/upgrades/wraith_soul_count.png", (120, 120))
            context.paste(source, (source_x, 600), mask=source)
            count_font = ImageFont.truetype("images/resources/arial.ttf", size=35 if bonus < 10 else 25)
            text_drawable_image.text((source_x + 40, 688), str(bonus), (255, 255, 255),
                                     font=count_font, anchor="mm", stroke_width=1, stroke_fill=(0, 0, 0))

        # Alliance tiles sit to the right of the reputation track and soul counter.
        allianceX = 4750 if FactionData.has(player, "soul_hunters") else 4600
        for allianceTile, betrayed in player.get("alliances", {}).items():
            side = "betrayed" if betrayed else "ally"
            alliance_path = (f"images/resources/components/alliances/"
                             f"alliances_{allianceTile}_{side}.png")
            alliance_image = self.use_resized_image(alliance_path, (120, 120))
            context.paste(alliance_image, (allianceX, 600), mask=alliance_image)
            allianceX += 130
        if self.gamestate.get("queenTrophy") == player["color"]:
            trophy = self.use_resized_image("images/resources/components/all_boards/hive_trophy.png", (120, 120))
            context.paste(trophy, (allianceX, 600))
            allianceX += 130

        faction = FactionData.artwork_name(player["name"])
        ships = ["int", "cru", "drd", "sb","orb"]
        stroke_color = (0, 0, 0)
        color = (255, 255, 255)
        stroke_width = 2
        font = ImageFont.truetype("images/resources/arial.ttf", size=35)
        # Blueprint geometry is static faction data. Older saves can retain a
        # removed layout, so read it from the current faction definition.
        blueprint_slots = FactionData.BY_NAME.get(player["name"], {}).get("blueprint_slots", {})
        slot_cells = {}
        for slot, ship in enumerate(ships):
            shipFullName = self.getShipFullName(ship)
            if ship == "orb" and faction != "exile":
                continue
            # A faction without an Interceptor blueprint (Wulfen) leaves its space empty.
            if ship == "int" and not player.get("interceptor_parts"):
                continue
            ship_blueprint_path = f"images/resources/components/layouts/blueprints/blueprint_{shipFullName}.png"
            if faction == "planta":
                ship_blueprint_path = ship_blueprint_path.replace(".png","_planta.png")
            ship_blueprint = self.use_image(ship_blueprint_path)
            if ship == "drd":
                if faction == "rho":
                    continue
            mod = 0
            if ship == "sb" and faction == "exile":
                continue
            if ship =="sb" or ship =="orb":
                mod = 161
                if ship == "orb":
                    mod = -389
            layout = blueprint_slots.get(PlayerHelper.blueprint_key(ship))
            if layout:
                # keep the stat header, draw the faction's own slot shape below it
                ship_blueprint = ship_blueprint.crop((0, 0, ship_blueprint.width, 83))
                slot_cells[ship] = self.draw_blueprint_slots(context, (2250 + 550 * slot + mod, 70), layout)
            if ship == "sb" and FactionData.has(player, "queen"):
                # the Queen is not a Starbase: wipe the cost circle and the word STARBASE, the class art says Queen
                ship_blueprint = ship_blueprint.copy()
                ship_blueprint.paste((0, 0, 0, 0), (0, 0, 172, 38))
            if ship == "sb" and player.get("base_starbase_range"):
                # a printed Move (Mobile Monasteries): swap the template's crossed-out drive icon for the Cruiser's
                ship_blueprint = ship_blueprint.copy()
                drive_box = (112, 40, 190, 76)
                ship_blueprint.paste(self.use_image(ship_blueprint_path.replace("starbase", "cruiser")).crop(drive_box),
                                     drive_box[:2])
            context.paste(ship_blueprint, (2250 + 550 * slot+mod, 70))
            counter = slot
            shipMod = PlayerShip(player, shipFullName)
            total_energy = shipMod.total_energy
            usedEnergy = total_energy - shipMod.energy
            speed = str(shipMod.speed)
            drive = str(shipMod.range)
            hull = str(shipMod.hull)
            computer = str(shipMod.computer)
            shield = str(shipMod.shield)
            cost = str(shipMod.cost)
            text_drawable_image.text((2250 + 550 * slot+mod+40, 70+42), f"{usedEnergy}/{total_energy}", color, font=font,
                                             stroke_width=stroke_width, stroke_fill=stroke_color)
            if drive != "0":
                text_drawable_image.text((2250 + 550 * slot+mod+155, 70+42), f"{drive}", color, font=font,
                                                stroke_width=stroke_width, stroke_fill=stroke_color)

            text_drawable_image.text((2250 + 550 * slot+mod+230, 70+42), f"{hull}", color, font=font,
                                             stroke_width=stroke_width, stroke_fill=stroke_color)
            text_drawable_image.text((2250 + 550 * slot+mod+295, 70+42), f"{computer}", color, font=font,
                                             stroke_width=stroke_width, stroke_fill=stroke_color)
            text_drawable_image.text((2250 + 550 * slot+mod+375, 70+42), f"{shield}", color, font=font,
                                             stroke_width=stroke_width, stroke_fill=stroke_color)
            text_drawable_image.text((2250 + 550 * slot+mod+375, 68), f"{speed}", color, font=font,
                                             stroke_width=stroke_width, stroke_fill=stroke_color)
            if ship =="drd":
                mod += 5
            if not (ship == "sb" and FactionData.has(player, "queen")):  # the Queen is not bought: no cost circle
                text_drawable_image.text((2250 + 550 * slot+mod+10, 70), f"{cost}", color, font=font,
                                                 stroke_width=stroke_width, stroke_fill=stroke_color)
            shortF = faction
            if "terran" in shortF:
                shortF = "terran"
            shipClassPath = f"images/resources/components/layouts/blueprints/classes/{shortF}_{shipFullName}_class.png"
            shipClass = self.use_image(shipClassPath)
            context.paste(shipClass, (2250 + 550 * slot+mod+175, 74), mask=shipClass)


            if ship != "orb":
                filepath = f"images/resources/components/fancy_ships/fancy_{player['color']}-{ship}.png"
                if self.gamestate.get("fancy_ships") and os.path.exists(filepath):
                    filepath = f"images/resources/components/fancy_ships/fancy_{player['color']}-{ship}.png"
                else:
                    filepath = f"images/resources/components/basic_ships/{player['color']}-{ship}.png"
                ship_image = self.use_resized_image(filepath, (120, 120))
                if ship == "drd":
                    ship_image = ship_image.rotate(270,expand=True)
                # the Queen's slots fill the Starbase stock spot
                stock = 0 if ship == "sb" and FactionData.has(player, "queen") else player["ship_stock"][counter]
                step = min(35, 250 // max(stock - 1, 1))  # a big stock squeezes up instead of overflowing the income track
                for shipCounter in range(stock):
                    mod = 0
                    if ship == "drd" or ship =="sb":
                        mod = 161

                    context.paste(ship_image, (2670 + 550 * slot+mod, 150+step * shipCounter), ship_image)



        
        interceptCoord = list(BLUEPRINT_COORDS["interceptor"])
        cruiserCoord = list(BLUEPRINT_COORDS["cruiser"])
        dreadCoord = list(BLUEPRINT_COORDS["dreadnought"])
        sbCoord = list(BLUEPRINT_COORDS["starbase"])
        if faction == "exile":
            orbCoord = list(BLUEPRINT_COORDS["orbital"])

        if player["name"] == "Planta":
            interceptCoord.pop(2)
            cruiserCoord.pop(3)
            dreadCoord.pop(4)
            sbCoord.pop(2)

        with open("data/parts.json", "r") as f:
            part_data = json.load(f)

        def process_parts(parts, coords, refX, square_size, shipType, cells=None):
            muon_anchor = (self.external_part_anchor(player, shipType, coords, cells, refX, square_size)
                           if "mus" in parts else None)
            muon_count = 0
            for counter, part in enumerate(parts):
                is_phase_module = counter in PlayerHelper.get_phase_module_slots(
                    player, "dread" if shipType == "dreadnought" else shipType)
                if part == "empty" and not is_phase_module:
                    continue
                part_details = part_data.get(part)
                partName = part_details["name"].lower().replace(" ", "_") if part_details else part
                part_path = f"images/resources/components/upgrades/{partName}.png"
                if is_phase_module:
                    part_path = "images/resources/components/factions/wraith_phase_module.png"
                part_image = self.use_resized_image(part_path, (square_size,square_size+8))
                if part == "mus":
                    # external part: no slot to fill, so put it inside the blueprint it belongs to
                    part_image = part_image.resize((MUON_SIZE, MUON_SIZE))
                    context.alpha_composite(part_image.convert("RGBA"),
                                            (muon_anchor[0], muon_anchor[1] + muon_count * (MUON_SIZE + 4)))
                    muon_count += 1
                    continue
                # blend, don't paste: a masked paste copies an overlay part's alpha into the slot
                if cells:
                    context.alpha_composite(part_image.convert("RGBA"), cells[counter])
                    continue

                # Scale coordinates based on square size, original square was 58
                x, y = coords[counter]
                x_off, y_off = BLUEPRINT_OFFSETS[shipType]
                scaled_x = refX + int((x + x_off) * square_size / 58)
                scaled_y = int((y + y_off) * square_size / 58)
                context.alpha_composite(part_image.convert("RGBA"), (scaled_x, scaled_y + 50))
        referenceX = 2220
        sizeOfSquare = 137
        if player.get("interceptor_parts"):
            process_parts(player["interceptor_parts"], interceptCoord, referenceX,sizeOfSquare,"interceptor",
                          slot_cells.get("int"))
        cruiser_parts = player["cruiser_parts"]
        dread_parts = player["dread_parts"]
        if faction in ("cog", "midas", "horde") and player.get("blueprint_slots"):
            # Existing saves stored parts in the temporary custom-layout order.
            cruiser_parts = [cruiser_parts[index] for index in (1, 0, 5, 3, 2, 4)]
            dread_parts = [dread_parts[index] for index in (2, 0, 1, 7, 5, 3, 4, 6)]
        process_parts(cruiser_parts, cruiserCoord,referenceX,sizeOfSquare,"cruiser", slot_cells.get("cru"))
        process_parts(dread_parts, dreadCoord,referenceX,sizeOfSquare,"dreadnought", slot_cells.get("drd"))
        if faction == "exile":
            process_parts(player["orb_parts"], orbCoord,referenceX,sizeOfSquare,"orbital")
        else:
            process_parts(player["starbase_parts"], sbCoord,referenceX,sizeOfSquare,"starbase", slot_cells.get("sb"))

        draw = ImageDraw.Draw(context)
        for ship, cells in slot_cells.items():
            # Spine Cannon slots keep the board's red (cannon) and yellow (augment) frame over the part
            # the augment frame sits below the cannon's, wrapping down past its slot as printed
            for index, frame, drop in zip(PlayerHelper.get_spine_cannon_slots(player, ship),
                                          [(220, 30, 30), (240, 190, 20)], [0, 12]):
                x, y = cells[index]
                draw.rectangle((x - 3, y - 3 + drop, x + 139, y + 139 + drop), outline=frame, width=6)
        if "shrine_in_storage" in player:
            shrine_board_path = "images/resources/components/factions/shrine_board.png"
            shrine_board_image = self.use_image(shrine_board_path)
            context.paste(shrine_board_image, (4600, 50))
            shrine_path = "images/resources/components/factions/shrine.png"
            shrine_image = self.use_image(shrine_path)
            for shrineCount, val in enumerate(player["shrine_in_storage"]):
                place = shrineCount
                widthOfShrine = 24*2
                xspacing = 23*2
                yspacing = 28*2
                xLoc = 4600+place % 3 * (xspacing + widthOfShrine)
                yLoc = place // 3 * (yspacing + widthOfShrine)
                if val == 1:
                    context.paste(shrine_image, (50 + xLoc, 96+ yLoc))


        return context



        

    def centre_bonus(self, player):
        color = player["color"]
        vp = FactionData.of(player)
        tile_map = self.gamestate["board"]
        centre = next((tile for tile in tile_map.values() if tile.get("sector") == "001"), None)
        if centre and isinstance(centre.get("owner"), str):
            owner = centre["owner"]
            allied = owner == color
            if not allied:
                owner_player = next((p for p in self.gamestate.get("players", {}).values()
                                     if p.get("color") == owner), None)
                if owner_player:
                    from helpers.GamestateHelper import areAlliedByPlayer
                    allied = areAlliedByPlayer(player, owner_player)
            if allied and (owner == color or vp.get("vp_per_centre_allies", True)):
                return vp.get("vp_per_centre", 0)
        return 0

    def get_public_points(self, player, showPrivateRegardless:bool):
        points = 0
        tile_map = self.gamestate["board"]
        color = player["color"]
        vp = FactionData.of(player)
        for tile in tile_map:
            if tile_map[tile].get("owner") == color:
                points += tile_map[tile]["vp"]
                if "shrines" in tile_map[tile]:
                    points += vp.get("vp_per_shrine", 0) * tile_map[tile]["shrines"]
                if tile_map[tile].get("orbital_pop", [0])[0] == 1:
                    points += vp.get("vp_per_orbital_pop", 0)
                if "warpPoint" in tile_map[tile]:
                    points += tile_map[tile]["warpPoint"]
                if "warpDisc" in tile_map[tile]:
                    points += tile_map[tile]["warpDisc"]
                if all(["art" in player.get("discoveryTileBonusPointTiles", []),
                        tile_map[tile]["artifact"] == 1]):
                    points += 1
                if "player_ships" in tile_map[tile]:
                    for ship in tile_map[tile]["player_ships"]:
                        if "mon" in ship:
                            points += 3
                points += vp.get("vp_per_owned_tile", 0)
                if tile_map[tile]["artifact"] == 1:
                    points += vp.get("vp_per_artifact_tile", 0)
            if vp.get("vp_per_ancient_ship") and "player_ships" in tile_map[tile]:
                for ship in tile_map[tile]["player_ships"]:
                    if "anc" in ship:
                        points += vp["vp_per_ancient_ship"]
        techTypes = ["military_tech", "grid_tech", "nano_tech"]
        tech_vp = FactionData.tech_track_vp(player)
        for tType in techTypes[:1] if FactionData.has(player, "mind") else techTypes:
            count = FactionData.tech_count(player, tType.replace("_tech", ""))
            if count < len(tech_vp):
                points += tech_vp[count]
        points += self.centre_bonus(player)
        points += Hive.harvest_vp(player) + Hive.trophy_vp(self.gamestate, player)
        if "disc_tiles_for_points" in player:
            points += player["disc_tiles_for_points"] * 2
        points += vp.get("discovery_part_vp", 0) * PlayerHelper.installed_discovery_part_count(player)
        reputationPoints = 0
        ambass = 0
        repu = 0
        countAmb = False
        countRep = False
        for reputation in player["reputation_track"]:
            if isinstance(reputation, int):
                repu += 1
                if "gameEnded" in self.gamestate or showPrivateRegardless:
                    points += reputation
                    reputationPoints += reputation
            if not isinstance(reputation, int) and "-" in reputation:
                reputation = reputation.lower()
                points += 1
                ambass += 1
                if "three" in reputation:
                    points += 2
                if "per ambassador" in reputation:
                    countAmb = True
                    points -= 1
                if "per rep" in reputation:
                    countRep = True
                    points -= 1
        if countAmb:
            points += ambass
        if countRep:
            points += repu
        if "magPartPoints" in player:
            points += player["magPartPoints"]
        if "gameEnded" in self.gamestate or showPrivateRegardless:
            points += FactionData.battle_rep_points(player)
        points += player.get("wraithSouls", 0)

        if "rep" in player.get("discoveryTileBonusPointTiles", []):
            points += reputationPoints // 3
        for betrayed in player.get("alliances", {}).values():
            # A faceup Alliance Tile is worth 2 VP, a Betrayer tile costs 3. Rho Indi
            # gets no exemption here, unlike the Traitor Card.
            points += -3 if betrayed else 2
        if player.get("traitor") and not FactionData.has(player, "no_traitor_vp_penalty"):
            points += vp.get("traitor_vp_penalty", -2)
        return points

    def show_game(self):
        def load_tile_coordinates():
            return load_properties("data/tileImageCoordinates.properties")

        def paste_tiles(context, tile_map, hyperlane, player_count):
            configs = load_tile_coordinates()
            min_x = float('inf')
            min_y = float('inf')
            max_x = float('-inf')
            max_y = float('-inf')
            if hyperlane:
                hyperImage = self.use_resized_image("images/resources/hexes/5playerhyperlane.png", (1125, 900))
                context.paste(hyperImage, (1820, 2850), mask=hyperImage)
                if player_count == 4:
                    hyperImageRot = self.use_resized_image("images/resources/hexes/5playerhyperlane.png", (1125, 900)).rotate(180)
                    context.paste(hyperImageRot, (1560,1650), mask=hyperImageRot)
                min_x = min(min_x, 1560)
                min_y = min(min_y, 1650)
                max_x = max(max_x, 1820 + hyperImage.width)
                max_y = max(max_y, 2850 + hyperImage.height)
            for tile in tile_map:
                if "nebula_parent" in self.gamestate["board"][tile]:
                    continue
                tile_image = self.board_tile_image(tile).resize((345, 300))
                x, y = map(int, configs.get(tile)[0].split(","))
                context.paste(tile_image, (x, y), mask=tile_image)
                # Update bounding box coordinates
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x + tile_image.width)
                max_y = max(max_y, y + tile_image.height)
            return min_x, min_y, max_x, max_y
        context = Image.new("RGBA", (4160, 5100), (0, 0, 0, 255))
        hyperlane5 = False
        if self.gamestate.get("5playerhyperlane"):
            hyperlane5 = True
        min_x, min_y, max_x, max_y = paste_tiles(context, self.gamestate["board"], hyperlane5, self.gamestate["player_count"])
        cropped_context = context.crop((min_x, min_y, max_x, max_y))

        def create_player_area():
            pCount = len(self.gamestate["players"])
            pLength = 850
            player_area_length = pCount * pLength + self.SCIENCE_ROW_EXTRA * sum(
                "science_population_track" in FactionData.of(p) for p in self.gamestate["players"].values())
            # if pCount > 6:
            #     player_area_length = 2250
            width = 5420 #if (pCount != 2 and pCount != 4) else 2980
            context2 = Image.new("RGBA", (width, player_area_length), (0, 0, 0, 255))
            x, y, count = 100, 50, 0
            for player in self.gamestate["players"]:
                player_image = self.player_area(self.gamestate["players"][player])
                # if "username" in self.gamestate["players"][player]:
                #     font = ImageFont.truetype("images/resources/arial.ttf", size=50)
                #     stroke_color = (0, 0, 0)
                #     color = (255, 165, 0)
                #     stroke_width = 2
                #     text_drawable_image = ImageDraw.Draw(context2)
                #     username = self.gamestate["players"][player]["username"]

                #     if self.gamestate["players"][player].get("traitor"):
                #         username += " (TRAITOR)"
                #     text_drawable_image.text((x, y), username, color, font=font,
                #                              stroke_width=stroke_width, stroke_fill=stroke_color)
                context2.paste(player_image, (x, y), mask=player_image)
                y += pLength + player_image.height - 800  # taller (Goblin) areas push the next one down
                #count += 1
                # if count % 2 == 0 and pCount == 4:
                #     x = 100
                #     y += 700
                # elif count % 3 == 0 and pCount != 4:
                #     x = 100
                #     y += 700
                # else:
                #     x += 1440
            return context2
        context2 = create_player_area()
        context3 = self.display_techs("Available Techs",self.gamestate["available_techs"])
        width = int(context3.size[0] * 500/context3.size[1])
        context3 = context3.resize((width, 500))
        context4 = self.display_remaining_tiles()
        context5 = self.display_remaining_discoveries()
        #context6 = self.display_turn_order()
        # context5 = self.display_cube_track_reference()
        pCount = len(self.gamestate["players"])
        width = 4150 if (pCount != 2 and pCount != 4) else 2800
        width = max([context2.size[0], context3.size[0] + context4.size[0] + 150,
                     cropped_context.size[0], context5.size[0]])
        # The map's bottom edge must not crowd the round/turn order strip below it.
        mapGap = 60
        height = (cropped_context.size[1] + context2.size[1] + mapGap +
                  max(context3.size[1], context4.size[1]) + 90)
        final_context = Image.new("RGBA", (width, height), (0, 0, 0, 255))
        centering = int((width - cropped_context.size[0])/2)
        final_context.paste(cropped_context, (centering, 0))
        #final_context.paste(context6, (0, 0))
        final_context.paste(context2, (0, cropped_context.size[1] + mapGap +
                                       max(context3.size[1],context4.size[1])))
        final_context.paste(context3, (0, cropped_context.size[1] + mapGap))
        # final_context.paste(context5, (50, context2.size[1] - 20))
        final_context.paste(context4, (context3.size[0] + 150,
                                       cropped_context.size[1] + mapGap))
        final_context.paste(context5,
                            (0, cropped_context.size[1] + mapGap + context2.size[1] + max(
                                context3.size[1], context4.size[1])))
        bytes_io = BytesIO()
        final_context.save(bytes_io, format="WEBP", quality=80, method=1)
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="map_image.webp")

    async def show_map(self):
        def load_tile_coordinates():
            return load_properties("data/tileImageCoordinates.properties")

        def paste_tiles(context, tile_map):
            configs = load_tile_coordinates()
            min_x = float('inf')
            min_y = float('inf')
            max_x = float('-inf')
            max_y = float('-inf')
            for tile in tile_map:
                if "nebula_parent" in self.gamestate["board"][tile]:
                    continue
                tile_image = self.board_tile_image(tile)
                x, y = map(int, configs.get(tile)[0].split(","))
                context.paste(tile_image, (x, y), mask=tile_image)
                # Update bounding box coordinates
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x + tile_image.width)
                max_y = max(max_y, y + tile_image.height)
            return min_x, min_y, max_x, max_y
        context = Image.new("RGBA", (4160, 5100), (0, 0, 0, 255))
        min_x, min_y, max_x, max_y = paste_tiles(context, self.gamestate["board"])
        cropped_context = context.crop((min_x, min_y, max_x, max_y))
        # cropped_context=cropped_context.resize([int((max_x - min_x) / 2), int((max_y - min_y) / 2)])
        bytes_io = BytesIO()
        cropped_context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="map_image.webp")

    def get_file(self, imageName: str):
        bytes_io = BytesIO()
        image = self.use_image(imageName)
        image.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="image.webp")

    def append_images(self, images):
        image1 = images[0]
        context = Image.new("RGBA", ((image1.size[0] + 10) * len(images), image1.size[1]), (255, 255, 255, 0))
        for x, image in enumerate(images):
            context.paste(image, (x * (image1.size[0] + 10), 0), mask=image)
        bytes_io = BytesIO()
        context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="image.webp")

    async def show_stats(self):
        def create_player_area():
            pCount = len(self.gamestate["players"])
            row_extra = self.SCIENCE_ROW_EXTRA * any("science_population_track" in FactionData.of(p)
                                                     for p in self.gamestate["players"].values())
            player_area_length = (1500 if pCount > 3 else 750) + row_extra * (2 if pCount > 3 else 1)
            width = 4420 if (pCount != 2 and pCount != 4) else 2980
            context2 = Image.new("RGBA", (width, player_area_length), (0, 0, 0, 255))
            x, y, count = 100, 50, 0
            for player in self.gamestate["players"]:
                player_image = self.player_area(self.gamestate["players"][player])
                if "username" in self.gamestate["players"][player]:
                    font = ImageFont.truetype("images/resources/arial.ttf", size=50)
                    stroke_color = (0, 0, 0)
                    color = (255, 165, 0)
                    stroke_width = 2
                    text_drawable_image = ImageDraw.Draw(context2)
                    username = self.gamestate["players"][player]["username"]

                    if self.gamestate["players"][player].get("traitor"):
                        username += " (TRAITOR)"
                    text_drawable_image.text((x, y), username, color, font=font,
                                             stroke_width=stroke_width, stroke_fill=stroke_color)
                context2.paste(player_image, (x, y + 50), mask=player_image)
                count += 1
                if count % 2 == 0 and pCount == 4:
                    x = 100
                    y += 700 + row_extra
                elif count % 3 == 0 and pCount != 4:
                    x = 100
                    y += 700 + row_extra
                else:
                    x += 1440
            return context2
        context2 = create_player_area()
        context3 = self.display_techs("Available Techs",self.gamestate["available_techs"])
        context4 = self.display_remaining_tiles()
        # context5 = self.display_cube_track_reference()
        pCount = len(self.gamestate["players"])
        width = 4150 if (pCount != 2 and pCount != 4) else 2800
        width = max(context2.size[0], context3.size[0] + context4.size[0] + 150)
        final_context = Image.new("RGBA",
                                  (width, context2.size[1] + max(context3.size[1], context4.size[1])),
                                  (0, 0, 0, 255))
        final_context.paste(context2, (0, 0))
        final_context.paste(context3, (0, context2.size[1]))
        # final_context.paste(context5, (50, context2.size[1] - 20))
        final_context.paste(context4, (context3.size[0] + 150, context2.size[1]))

        bytes_io = BytesIO()
        final_context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="stats_image.webp")

    def show_available_techs(self):
        context = self.display_techs("Available Techs",self.gamestate["available_techs"])
        bytes_io = BytesIO()
        context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)

        return discord.File(bytes_io, filename="techs_image.webp")
    

    def show_select_techs(self, message:str, techs):
        context = self.display_techs(message,techs)
        bytes_io = BytesIO()
        context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)

        return discord.File(bytes_io, filename="techs_image.webp")

    def show_single_tile(self, tile_image):
        mult = 1024 / 345
        context = Image.new("RGBA", (int(345 * mult), int(299 * mult)), (255, 255, 255, 0))
        context.paste(tile_image, (0, 0), mask=tile_image)
        byteData = BytesIO()
        context.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="tile_image.webp")
        return file

    def show_minor_species(self):
        minor_species = self.gamestate["minor_species"]
        context = Image.new("RGBA", (300 * len(minor_species), 260), (255, 255, 255, 0))
        count = 0
        for species in minor_species:
            tile_image = Image.open("images/resources/components/minor_species/minorspecies_" +
                                    f"{species.replace(' ', '_').lower()}.png").convert("RGBA").resize((260, 260))
            context.paste(tile_image, (300 * count, 0), mask=tile_image)
            count += 1
        byteData = BytesIO()
        context.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="disc_tile_image.webp")
        return file

    def show_shrine_board(self, player):
        context = Image.new("RGBA", (927, 847), (255, 255, 255, 0))

        shrine_board_path = "images/resources/components/factions/shrine_board.png"
        shrine_board_image = Image.open(shrine_board_path)
        context.paste(shrine_board_image, (0, 0))
        shrine_path = "images/resources/components/factions/shrine.png"
        shrine_image = Image.open(shrine_path).resize((119, 119))
        for shrineCount, val in enumerate(player["shrine_in_storage"]):
            place = shrineCount
            widthOfShrine = 24 * 5
            xspacing = 23 * 5
            yspacing = 28 * 5
            xLoc = (place % 3) * (xspacing + widthOfShrine)
            yLoc = (place // 3) * (yspacing + widthOfShrine)
            if val == 1:
                context.paste(shrine_image, (26 * 5 + xLoc, 25 * 5 + yLoc))

        byteData = BytesIO()
        context.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="shrine_image.webp")
        return file

    def show_disc_tile(self, disc_tile_name: str):
        context = Image.new("RGBA", (260, 260), (255, 255, 255, 0))
        tile_image = Image.open("images/resources/components/discovery_tiles/discovery_" +
                                f"{disc_tile_name.replace(' ', '_').lower()}.png").convert("RGBA").resize((260, 260))
        context.paste(tile_image, (0, 0), mask=tile_image)
        byteData = BytesIO()
        context.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="disc_tile_image.webp")
        return file

    def show_player_area(self, player_area):
        byteData = BytesIO()
        player_area.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="player_area.webp")
        return file

    def show_player_ship_area(self, player_area):
        player_area = player_area.crop((2250, 70, 3900+424+250, 470))
        byteData = BytesIO()
        player_area.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="player_area.webp")
        return file

    def show_player_ship(self, player_area, ship, factionName):
        # the Hive's 9-slot Queen blueprint is wider and taller than a standard Starbase
        queen = FactionData.has({"name": factionName}, "queen")
        player_area = player_area.crop((2250, 70, 4700 if queen else 3900+424+250, 520 if queen else 470))
        if "intercept" in ship:
            player_area = player_area.crop((0, 0, 424, 400))
        if "cru" in ship:
                player_area = player_area.crop((550, 0, 550+424+100, 400))
        if "dread" in ship:
            player_area = player_area.crop((1100, 0, 1100+561,400))
        if "starbase" in ship or "orb" in ship:
            player_area = player_area.crop((1800, 0, 1800+424+100+(100 if queen else 0), 450 if queen else 400))
        byteData = BytesIO()
        player_area.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="player_area.webp")
        return file

    def show_AI_stats(self):
        ai_ships = self.display_remaining_tiles().crop((40, 350, 480, 500))
        byteData = BytesIO()
        ai_ships.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="ai_ships.webp")
        return file

    @staticmethod
    def show_ref(ref_type):
        filepath = f"images/resources/components/reference_sheets/{ref_type}_referenceOrig.png"
        ref_image = Image.open(filepath)
        context = Image.new("RGBA", (1600, 2919), (255, 255, 255, 0))
        context.paste(ref_image, (0, 0), mask=ref_image)
        byteData = BytesIO()
        context.save(byteData, format="WEBP")
        byteData.seek(0)
        file = discord.File(byteData, filename="reference_image.webp")
        return file

    @staticmethod
    def show_tech_ref_image(tech_name, tech_type):
        context = Image.new("RGBA", (259, 257), (255, 255, 255, 0))
        fixed_name = tech_name.lower().replace(" ", "_")
        if tech_type == "any":
            filepath = f"images/resources/components/technology/rare/tech_{fixed_name}.png"
        else:
            filepath = f"images/resources/components/technology/{tech_type}/tech_{fixed_name}.png"
        tech_image = Image.open(filepath)
        context.paste(tech_image, (0, 0), mask=tech_image)
        bytes_io = BytesIO()
        context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="tech_image.webp")

    @staticmethod
    def show_part_ref_image(part_name):
        context = Image.new("RGBA", (256, 256), (255, 255, 255, 0))
        fixed_name = part_name.lower().replace(" ", "_")
        filepath = f"images/resources/components/upgrades/{fixed_name}.png"
        part_image = Image.open(filepath).convert("RGBA")
        context.paste(part_image, (0, 0), mask=part_image)
        bytes_io = BytesIO()
        context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="part_image.webp")

    @staticmethod
    def show_disc_tile_ref_image(tile_name):
        context = Image.new("RGBA", (256, 256), (255, 255, 255, 0))
        fixed_name = "discovery_"+tile_name.lower().replace(" ", "_")
        filepath = f"images/resources/components/discovery_tiles/{fixed_name}.png"
        tile_image = Image.open(filepath).convert("RGBA")
        context.paste(tile_image, (0, 0), mask=tile_image)
        bytes_io = BytesIO()
        context.save(bytes_io, format="WEBP")
        bytes_io.seek(0)
        return discord.File(bytes_io, filename="tile_image.webp")
