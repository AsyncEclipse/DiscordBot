import json
from helpers import FactionData
from helpers.PlayerHelper import PlayerHelper


def ship_damage_slots(tile, ship):
    """Return per-ship damage, keeping empty slots so pending hit buttons stay valid."""
    ship = ship.removesuffix("adv")
    tracker = tile.get("damage_tracker", {})
    saved = tracker.get(ship, tracker.get(ship + "adv", 0))
    count = sum(unit.removesuffix("adv") == ship for unit in tile.get("player_ships", []))
    if isinstance(saved, list):
        return saved + [0] * (count - sum(damage is not None for damage in saved))
    # Legacy saves placed all accumulated damage on one ship of each type.
    return [saved] + [0] * (count - 1)


class Ship:
    def __init__(self):
        self.range = 0
        self.speed = 0
        self.energy = 0
        self.dice = []
        self.dice_sources = []
        self.computer = 0
        self.shield = 0
        self.missile = []
        self.hull = 0
        self.repair = 0
        self.total_energy = 0
        self.external = 0
        self.cost = 0
        self.jumpdrive = 0

    def build_ship_stats(self, ship_parts, exclude_dice_indices=()):
        with open("data/parts.json", "r") as f:
            part_dict = json.load(f)
        for index, part in enumerate(ship_parts):
            if part in ("empty", "lck"):
                continue
            if part == "jud":
                self.jumpdrive = 1
            part_stats = part_dict[part]
            self.range += part_stats["range"]
            self.speed += part_stats["speed"]
            self.energy += part_stats["nrg_src"]
            self.total_energy += part_stats["nrg_src"]
            self.energy -= part_stats["nrg_use"]
            if part_stats["dice"] and index not in exclude_dice_indices:
                for die in part_stats["dice"]:
                    self.dice.append(die)
                    self.dice_sources.append(index)
            self.computer += part_stats["comp"]
            self.shield += part_stats["shield"]
            if part_stats["missile"]:
                for die in part_stats["missile"]:
                    self.missile.append(die)
            self.hull += part_stats["hull"]
            self.repair += part_stats["repair"]
            self.external += part_stats["external"]

    def take_damage(self, damage):
        self.hull -= damage
        return self.hull

    def is_destroyed(self):
        if self.hull < 0:
            return True
        return False


class PlayerShip(Ship):
    def __init__(self, player, ship_type, pos=None):
        super().__init__()
        self.player = player
        self.color = player["color"]
        self.ship_type = self.ship_type_fixer(ship_type)
        self.speed = player[f"base_{self.ship_type}_speed"]
        # a printed Move on the blueprint itself (Mobile Monasteries' Starbase), before any drive part
        self.range = player.get(f"base_{self.ship_type}_range", 0)
        self.energy = player[f"base_{self.ship_type}_nrg"]
        if FactionData.has(player, "soul_hunters"):
            self.energy += player.get("wraithSouls", 0)
        self.total_energy = self.energy
        self.base_computer = player[f"base_{self.ship_type}_comp"]
        self.computer = self.base_computer

        # added for Outcast factions
        try:
            self.shield = player[f"base_{self.ship_type}_shield"]
        except KeyError:
            pass
        try:
            self.hull = player[f"base_{self.ship_type}_hull"]
        except KeyError:
            pass

        self.ship_parts = player[f"{self.ship_type}_parts"]
        spine = PlayerHelper.get_spine_cannon_slots(player, self.ship_type)
        # the augment slot's weapon only feeds its own cannon slot, never a die of its own
        # a shift port is the part chosen at combat start, nothing before then (Combat.offerPhaseModule)
        shifted = PlayerShip.shift_ports(player, pos).get(self.ship_type, "empty")
        self.build_ship_stats([shifted if part == "shp" else part for part in self.ship_parts],
                              [spine[1]] if len(spine) > 1 else [])
        base_cost = 5 if "orb" in self.ship_type else None
        self.cost = PlayerHelper.get_ship_cost(player, self.ship_type, base_cost)

    @staticmethod
    def shift_ports(player, pos):
        """This sector's shift port choices ({class: part}); a flat old-save dict is read as is."""
        ports = player.get("shiftPorts", {})
        return ports.get(pos, {}) if ports and all(isinstance(v, dict) for v in ports.values()) else ports

    def spine_augment(self):
        """(cannon slot, augment slot, augment die colour) or None."""
        spine = PlayerHelper.get_spine_cannon_slots(self.player, self.ship_type)
        if len(spine) < 2:
            return None
        with open("data/parts.json", "r") as f:
            part_dict = json.load(f)
        augment = self.ship_parts[spine[1]]
        if augment == "empty" or not part_dict.get(augment, {}).get("dice"):
            return None
        return spine[0], spine[1], part_dict[augment]["dice"][0]

    def getRange(self):
        return self.range

    def check_valid_ship(self):
        spine = PlayerHelper.get_spine_cannon_slots(self.player, self.ship_type)
        if any(index >= len(self.ship_parts) or not PlayerHelper.is_spine_gun(self.ship_parts[index])
               for index in spine):
            return False
        return not any([self.range <= 0 and self.ship_type not in ["starbase", "orb"]
                        and "shp" not in self.ship_parts,  # a shift port may become the cannon
                        self.energy < 0,
                        # Only a Harvester or Queen may add a drive beyond its printed Move.
                        self.range > self.player.get(f"base_{self.ship_type}_range", 0)
                        and self.ship_type in ["starbase", "orb"]
                        and not (self.ship_type == "starbase"
                                 and (FactionData.has(self.player, "harvester")
                                      or FactionData.has(self.player, "queen")))])

    def getJumpDrive(self):
        return self.jumpdrive
    '''
    Parameters
    ----------
        player : dict
            Takes in a player dictionary to pull out the ship stats
        ship_type : str
            Choose which ship type to create from the player. interceptor, cruiser, dread, starbase
    '''

    def ship_type_fixer(self, ship_type):
        """

        :param ship_type: Added to take in any of the various naming systems. Should be able to also take in "color-int"
        ship naming system we created.Preferred to type in the name recommended above but, I think this will be useful
        when parsing battles (directly able to build with "player_ships" in sector)
        :return:
        """
        if "-" in ship_type:
            temp = ship_type.split("-")
            ship = temp[1]
        else:
            ship = ship_type

        if ship == "int":
            return "interceptor"
        elif ship == "cru":
            return "cruiser"
        elif ship == "drd" or ship == "dreadnought":
            return "dread"
        elif ship == "sb":
            return "starbase"
        elif ship == "orbital":
            return "orb"
        else:
            return ship_type


class AI_Ship(Ship):
    def __init__(self, ship_type, advanced=False, wa=False):
        super().__init__()
        with open("data/AI_ships.json", "r") as f:
            AI_parts = json.load(f)
        if "ai-" not in ship_type:
            ship_type = f"ai-{ship_type}"
        if advanced:
            if "adv" not in ship_type:
                ship_type += "adv"
            ship_parts = AI_parts[ship_type]
        if wa:
            if "wa" not in ship_type:
                ship_type += "wa"
            ship_parts = AI_parts[ship_type]
        else:
            ship_parts = AI_parts[ship_type]
        self.dice = ship_parts["dice"]
        self.missile = ship_parts["missile"]
        self.speed = ship_parts["speed"]
        self.computer = ship_parts["computer"]
        self.hull = ship_parts["hull"]
        self.shield = ship_parts["shield"]

    '''
    Parameters
    ----------
        ship_type : string
            Takes in an ai ship type. Options are "ai-anc", "ai-grd", and "ai-gcds"
        advanced : bool
            Decides if the AI ships are of the advanced form or not. Set to True for advanced stats, default is False.
    '''
