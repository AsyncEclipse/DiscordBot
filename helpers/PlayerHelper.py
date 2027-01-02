import json

from helpers import FactionData
from helpers.EmojiHelper import Emoji


DISCOVERY_PART_IDS = frozenset({
    "anm", "axc", "cod", "fls", "hyg", "ins", "iod", "iom", "iot",
    "jud", "mos", "mus", "nod", "plt", "ricon", "shh", "socha", "som",
})


class PlayerHelper:
    def __init__(self, player_id, player_stats):
        self.stats = player_stats
        self.player_id = str(player_id)
        self.name = self.stats["player_name"]

    @staticmethod
    def is_reputation_only_slot(player, index):
        return index in FactionData.of(player).get("reputation_only_slots", [])

    @staticmethod
    def blueprint_key(ship_type):
        """A ship's key in per-blueprint faction data: int -> interceptor, drd -> dread."""
        return {"int": "interceptor", "cru": "cruiser", "drd": "dread", "sb": "starbase"}.get(ship_type, ship_type)

    @staticmethod
    def get_phase_module_slots(player, ship_type):
        return FactionData.of(player).get("phase_module_slots", {}).get(PlayerHelper.blueprint_key(ship_type), [])

    @staticmethod
    def get_spine_cannon_slots(player, ship_type):
        return FactionData.of(player).get("spine_cannon_slots", {}).get(PlayerHelper.blueprint_key(ship_type), [])

    @staticmethod
    def is_spine_gun(part):
        """A Spine Cannon slot holds a gun: dice, no missile rack, no rift die."""
        with open("data/parts.json", "r") as f:
            part_stats = json.load(f).get(part, {})
        return bool(part_stats.get("dice")) and not part_stats.get("missile") \
            and "pink" not in part_stats["dice"]

    @staticmethod
    def has_reputation_slot_for_relation(player):
        """A relation takes the first free ambassador slot, or replaces the lowest reputation tile."""
        for index, tile in enumerate(player["reputation_track"]):
            if PlayerHelper.is_reputation_only_slot(player, index):
                continue
            if isinstance(tile, str) and tile in ("amb", "mixed"):
                return True
            if isinstance(tile, int):
                return True
        return False

    def isTraitor(self):
        if self.stats.get("traitor"):
            return True
        else:
            return False

    def adjust_materials(self, adjustment):
        before = self.stats["materials"]
        self.stats["materials"] += adjustment
        emoji = Emoji.getEmojiByName("material")
        return f"\n> Adjusted {emoji} from {before} to {before + adjustment}"

    def adjust_science(self, adjustment):
        before = self.stats["science"]
        emoji = Emoji.getEmojiByName("science")
        self.stats["science"] += adjustment
        return (f"\n> Adjusted {emoji} from {before} to {before + adjustment}")

    def adjust_resource(self, resource, adjustment):
        if resource == "science":
            return self.adjust_science(adjustment)
        elif resource == "materials":
            return self.adjust_materials(adjustment)
        elif resource == "money":
            return self.adjust_money(adjustment)

    def adjust_money(self, adjustment):
        before = self.stats["money"]
        self.stats["money"] += adjustment
        emoji = Emoji.getEmojiByName("money")
        return f"\n> Adjusted {emoji} from {before} to {before + adjustment}"

    def getTechs(self):
        return self.stats["military_tech"] + self.stats["grid_tech"] + self.stats["nano_tech"]

    @staticmethod
    def has_wormhole_generator(player):
        """The Tech, or Lyra's first row of Shrines."""
        return ("wog" in player.get("nano_tech", []) + player.get("grid_tech", []) + player.get("military_tech", [])
                or not any(player.get("shrine_in_storage", [1])[:3]))

    def getTechType(self, tech: str):
        if tech in self.stats["nano_tech"]:
            return "nano"
        if tech in self.stats["grid_tech"]:
            return "grid"
        if tech in self.stats["military_tech"]:
            return "military"
        else:
            return None

    def adjust_material_cube(self, adjustment):
        before = self.stats["material_pop_cubes"]
        amount = min(self.stats["material_pop_cubes"] + adjustment, 13)
        amount = max(amount, 1)
        self.stats["material_pop_cubes"] = amount
        return (f"\n> Adjusted material cubes from {before} to {amount}")

    def adjust_science_cube(self, adjustment):
        before = self.stats["science_pop_cubes"]
        amount = min(self.stats["science_pop_cubes"] + adjustment, 13)
        amount = max(amount, 1)
        self.stats["science_pop_cubes"] = amount
        return (f"\n> Adjusted science cubes from {before} to {amount}")

    def adjust_money_cube(self, adjustment):
        before = self.stats["money_pop_cubes"]
        amount = min(self.stats["money_pop_cubes"] + adjustment, 13)
        amount = max(amount, 1)
        self.stats["money_pop_cubes"] = amount
        return (f"\n> Adjusted money cubes from {before} to {amount}")

    def adjust_influence(self, adjustment):
        before = self.stats["influence_discs"]
        amount = max(0, self.stats["influence_discs"] + adjustment)
        amount = min(15, amount)
        self.stats["influence_discs"] = amount
        return (f"\n> Adjusted influence discs from {before} to {amount}")
    
    def adjust_mag_points(self, adjustment):
        before, amount = self.adjust_counter("magPartPoints", adjustment)
        return f"\n> Adjusted magellan points for kept parts from {before} to {amount}"

    def adjust_wraith_souls(self, adjustment):
        before, amount = self.adjust_counter("wraithSouls", adjustment)
        return f"\n> Adjusted souls captured from {before} to {amount}"

    def adjust_counter(self, field, adjustment):
        before = self.stats.get(field, 0)
        amount = max(0, before + adjustment)
        self.stats[field] = amount
        return before, amount

    @staticmethod
    def wraith_soul_message(player, tile_label):
        return (f"Soul-Hunters: {player['player_name']} captured a soul in {tile_label}"
                f" (souls: {player.get('wraithSouls', 0)}). Each soul is +1 VP and"
                " +1 offboard power on every blueprint.")

    @staticmethod
    def capture_wraith_soul(player, tile, last_cube: bool = True):
        """Soul-Hunters: one soul for a sector whose enemy player population was destroyed.
        `last_cube` is False for the destroy-all path, where the cubes are removed afterwards."""
        if not FactionData.has(player, "soul_hunters"):
            return False
        owner = tile.get("owner")
        if not isinstance(owner, str) or owner == "ai" or owner == player.get("color"):
            return False
        has_player_pop = any(sum(tile.get(f"{kind}_pop", [])) > 0 for kind in (
            "money", "science", "material", "moneyadv", "scienceadv", "materialadv",
            "neutral", "neutraladv", "orbital", "disc"))
        if has_player_pop == last_cube:
            return False
        PlayerHelper(player.get("color"), player).adjust_wraith_souls(1)
        return True

    def spend_influence_on_action(self, action: str):
        self.adjust_influence(-1)
        self.stats["allianceLeaveClosed"] = True
        self.stats["lastAction"] = action
        self.stats["detailsOflastAction"] = ""
        counters = f"{action}_action_counters"
        if counters not in self.stats:
            self.stats[counters] = 0
        self.stats[counters] += 1

    def specifyDetailsOfAction(self, details: str):
        if self.stats.get("detailsOflastAction", "") != "":
            self.stats["detailsOflastAction"] = self.stats["detailsOflastAction"] + " " + details
        else:
            self.stats["detailsOflastAction"] = details

    def adjust_influence_on_action(self, action: str, amount: int):
        self.adjust_influence(-amount)
        counters = f"{action}_action_counters"
        if counters not in self.stats:
            self.stats[counters] = 0
        if self.stats[counters] + amount >= 0:
            self.stats[counters] += amount
        else:
            self.stats[counters] = 0

    def acquire_disc_tile_for_points(self):
        if "disc_tiles_for_points" not in self.stats:
            self.stats["disc_tiles_for_points"] = 0
        self.stats["disc_tiles_for_points"] = self.stats["disc_tiles_for_points"] + 1

    def modify_disc_tile_for_points(self, modification: int):
        if "disc_tiles_for_points" not in self.stats:
            self.stats["disc_tiles_for_points"] = 0
        result = max(0, self.stats["disc_tiles_for_points"] + modification)
        self.stats["disc_tiles_for_points"] = result

    def renameOldExileParts(self, ship):
        # old saves hold "iot_exile", whose underscore breaks custom_id parsing
        self.stats[f"{ship}_parts"] = ["iotexile" if p == "iot_exile" else p for p in self.stats[f"{ship}_parts"]]

    def setOldShipParts(self, ship):
        if f"old_{ship}_parts" not in self.stats:
            self.stats[f"old_{ship}_parts"] = self.stats[f"{ship}_parts"]

    @staticmethod
    def sync_blueprint_slots(player):
        """A faction's blueprint can gain a slot after a game starts; pad the save to what it prints now."""
        printed = FactionData.BY_NAME.get(player.get("name"), {})
        for ship in ("interceptor", "cruiser", "dread", "starbase", "orb"):
            slots = len(printed.get(f"{ship}_parts", []))
            for key in (f"{ship}_parts", f"old_{ship}_parts"):
                parts = player.get(key)
                if parts is None:
                    continue
                occupied_slots = len(parts) - parts.count("mus")
                if occupied_slots < slots:
                    index = parts.index("mus") if "mus" in parts else len(parts)
                    parts[index:index] = ["empty"] * (slots - occupied_slots)
                while len(parts) - parts.count("mus") > slots and "empty" in parts:
                    parts.remove("empty")  # a slot the board no longer prints (Swarm)

    @staticmethod
    def build_budget(player):
        """Materials available after the same resource trades offered when paying for a build."""
        return (player["materials"] + player["science"] // FactionData.trade_value(player, "science")
                + player["money"] // FactionData.trade_value(player, "money")
                * FactionData.of(player).get("money_trade_ratio", 1))

    def getAvailableShipParts(self):
        with open("data/parts.json", "r") as f:
            part_stats = json.load(f)
        available = ["ioc", "elc", "nud", "hul", "nus", "empty"]
        for part in part_stats:
            if part in self.getTechs() or part in self.stats.get("ancient_parts", []):
                available.append(part)
        return set(available)

    @staticmethod
    def installed_discovery_part_count(player, ship_type=None):
        ship_types = (ship_type,) if ship_type else (
            "interceptor", "cruiser", "dread", "starbase", "orb")
        return sum(
            part in DISCOVERY_PART_IDS
            for ship in ship_types
            for part in player.get(f"{ship}_parts", [])
        )

    @staticmethod
    def get_ship_cost(player, ship_type, base_cost=None):
        ship_type = {
            "int": "interceptor", "cru": "cruiser", "drd": "dread",
            "sb": "starbase",
        }.get(ship_type, ship_type)
        cost_type = {"orb": "orbital", "mon": "monolith"}.get(ship_type, ship_type)
        if base_cost is None:
            base_cost = player[f"cost_{cost_type}"]
        per_part = FactionData.of(player).get("discovery_part_ship_cost", 0)
        if not per_part:
            return base_cost
        discovery_parts = PlayerHelper.installed_discovery_part_count(player, ship_type)
        return base_cost + per_part * max(0, discovery_parts - 1)

    def passTurn(self, passed: bool):
        self.stats["passed"] = passed

    def setTraitor(self, traitor: bool):
        self.stats["traitor"] = traitor
    
    def setEliminated(self, eliminated: bool):
        self.stats["eliminated"] = eliminated

    def permanentlyPassTurn(self, passed: bool):
        self.stats["perma_passed"] = passed

    def setFirstPlayer(self, firstPlayerBool: bool):
        self.stats["firstPlayer"] = firstPlayerBool

    def adjust_colony_ships(self, adjustement):
        if (self.stats["colony_ships"] - adjustement) < 0:
            return False
        else:
            self.stats["colony_ships"] = self.stats["colony_ships"] - adjustement
            return self.stats["colony_ships"]

    def materials_income(self):
        track = FactionData.income_track(self.stats, "material")
        cubes = self.stats["material_pop_cubes"]
        return track[cubes - 1]

    def science_income(self):
        track = FactionData.income_track(self.stats, "science")
        cubes = self.stats["science_pop_cubes"]
        return track[cubes - 1]

    def money_income(self):
        track = FactionData.income_track(self.stats, "money")
        cubes = self.stats["money_pop_cubes"]
        return track[cubes - 1]

    def upkeepCosts(self):
        track = [30, 25, 21, 17, 13, 10, 7, 5, 3, 2, 1, 0, 0, 0, 0, 0]
        discs = self.stats["influence_discs"]
        if discs >= 13:
            return 0
        else:
            return track[discs]

    def checkBankrupt(self):
        return self.money_income() - self.upkeepCosts() + self.stats["money"] < 0

    def upkeep(self):
        self.adjust_money(self.money_income() - self.upkeepCosts())
        self.adjust_materials(self.materials_income())
        self.adjust_science(self.science_income())
        self.stats["colony_ships"] = self.stats["base_colony_ships"]
        if "harvest_colony_ships" in self.stats:
            self.stats["harvest_colony_ships"] = self.stats["base_harvest_colony_ships"]
        self.stats["passed"] = False
        self.stats["perma_passed"] = False
        self.stats["activatedPulsars"] = []
        neutralCubes = 0
        orbitalCubes = 0
        actions = ["influence", "build", "move", "upgrade", "explore", "research"]
        for action in actions:
            counters = f"{action}_action_counters"
            if counters not in self.stats:
                self.stats[counters] = 0
            else:
                count = self.stats[counters]
                self.stats[counters] = 0
                self.adjust_influence(count)
        if "graveYard" in self.stats:
            for cube in self.stats["graveYard"]:
                if cube == "orbital_pop" and FactionData.orbital_cube_types(self.stats) == ["money"]:
                    cube = "money_pop"
                if "neutral" not in cube and "orbital" not in cube and "disc" not in cube:
                    if self.stats[cube + "_cubes"] < 13:
                        self.stats[cube + "_cubes"] += 1
                    else:
                        neutralCubes += 1  # its track is full, so the owner picks another track
                else:
                    if ("neutral" not in cube and "disc" not in cube
                            and min(self.stats["money_pop_cubes"], self.stats["science_pop_cubes"]) < 13):
                        orbitalCubes += 1
                    else:
                        neutralCubes += 1
            self.stats["graveYard"] = []
        return neutralCubes, orbitalCubes
