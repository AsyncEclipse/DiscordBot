"""Faction-channel reference text, posted to the Faction Reference thread."""
import json
from functools import lru_cache

from helpers import FactionData


@lru_cache(maxsize=2)
def faction_references(community_factions=True):
    references = []

    def send_community_sheet(message, board_file):
        if community_factions:
            references.append((message, board_file))

    with open("data/sectors.json") as sector_file:
        sectors = json.load(sector_file)

    message = "\n".join(["# Eridani Empire",
                         FactionData.starting_sector_line("eri", sectors),
                         "- 2🛡 Draw two random Reputation Tiles before the game starts,"
                         + " and place them facedown on your Reputation Track.",
                         "- -2 🔴 Start with two fewer Influence Discs"
                         + " (leave your two leftmost Influence Track spaces empty).",
                         "- These Ship Blueprints have additional Energy Production:",
                         "  - **Interceptor** - 1⚡",
                         "  - **Cruiser** - 1⚡",
                         "  - **Dreadnought** - 1⚡"])
    references.append((message, "eridani_board.png"))

    message = "\n".join(["# Hydran Progress",
                         FactionData.starting_sector_line("hyd", sectors),
                         "- ⚗️ During game setup, place a Population Cube in the"
                         + " Advanced Science Population Square on your Starting Sector."])
    references.append((message, "hydran_board.png"))

    message = "\n".join(["# Planta",
                         FactionData.starting_sector_line("pla", sectors),
                         "- Your Population Cubes are automatically destroyed by"
                         + " opponent Ships at the end of the Combat Phase.",
                         "- 1 extra VP for each Controlled Sector at the end of the game.",
                         "- All Ship Blueprints have reduced Initiative Bonuses.",
                         "- All Ship Blueprints have additional Computers and Energy Production"
                         + " but have one less Ship Part Space:",
                         "  - **Interceptor**, **Cruiser**, **Dreadnought** - +1⬜ 2⚡",
                         "  - **Starbase** - +1⬜ 5⚡"])
    references.append((message, "planta_board.png"))

    message = "\n".join(["# Descendants of Draco",
                         FactionData.starting_sector_line("dra", sectors),
                         "- __Explore Action__: For each Activation, you may flip"
                         + " two Sectors from which to choose one (or none)to place."
                         + " Unplaced Sectors are discarded faceup in the corresponding Sector Discard Pile.",
                         "- 1 VP per Ancient on the game board at the end of the game.",
                         "- You may have Ships in Sectors containing Ancients"
                         + " but are not allowed to battle the Ancients."
                         + " Your ships are not Pinned by Ancients."
                         + " You may place Influence Discs in Sectors with Ancients;"
                         + " you are not allowed to collect Discovery Tiles from Sectors containing Ancients."])
    references.append((message, "draco_board.png"))

    message = "\n".join(["# Mechanema",
                         FactionData.starting_sector_line("mec", sectors),
                         "- Cheaper Building costs (instead of):",
                         "  - **Interceptor**: 2🔧 (3)",
                         "  - **Cruiser**: 4🔧 (5)",
                         "  - **Dreadnought**: 7🔧 (8)",
                         "  - **Starbase**: 2🔧 (3)",
                         "  - **Orbital**: 3🔧 (4)",
                         "  - **Monolith**: 8🔧 (10)"])
    references.append((message, "mechanema_board.png"))

    message = "\n".join(["# Orion Hegemony",
                         FactionData.starting_sector_line("ori", sectors),
                         "- Start with a Cruiser in your Starting Sector instead of an Interceptor.",
                         "- All Ship Blueprints have increased Initiative Bonuses.",
                         "- These Ship Blueprints have additional Energy Production:",
                         "  - **Interceptor**: 1⚡",
                         "  - **Cruiser**: 2⚡",
                         "  - **Dreadnought**: 3⚡"])
    references.append((message, "orion_board.png"))

    message = "\n".join(["# Wardens of Magellan",
                         FactionData.starting_sector_line("mag", sectors),
                         "- Start with a Discovery Tile facedown on the Discovery Tile Symbol"
                         + " on the top Tech Track of your Species Board.",
                         "- Resolve the Discovery Tile on your Species Board the first time"
                         + " you place a fourth Tech on one of your Tech Tracks."
                         + " If the Discovery Tile allows you to place something in a Sector"
                         + " (such as Ancient Cruiser or Ancient Orbital), place it in your Starting Sector."
                         + " If you do not control your Starting Sector, you must take the tile as 2VP.",
                         "- 1 VP at the end of the game per Discovery Tile you used as a Ship Part.",
                         "- At any time, you may flip unused Colony Ships to gain"
                         + " one Resource of your choice per Colony Ship flipped."
                         + " (Note: only refresh 1 colony ship with the influence action)"])
    references.append((message, "magellan_board.png"))
    message = "\n".join(["# Enlightened of Lyra",
                         FactionData.starting_sector_line("lyr", sectors),
                         "- 1 VP per Shrine\\* you control at the end of the game.",
                         "- During the Combat Phase, you may flip unused Colony Ships"
                         + " to reroll one of your own dice per Colony Ship flipped.",
                         "## - \\*Shrines",
                         "- You start the game with nine Shrines (special Structures)"
                         + " on the indicated spaces of your Shrine Board])",
                         "- With each **Research** Action, you may additionally place "
                         + "one Shrine from your Shrine Board"
                         + " in any Sector you Control by paying its indicated cost"
                         + " and adhering to the following restrictions:",
                         "  - Shrines must be placed next to a planet of the same color"
                         + " as the Resource used to place the Shrine (or a gray planet).",
                         "  - Each planet may have only one Shrine.",
                         "- Shrines cannot be placed using the **Build** Action.",
                         "- When you place the last Shrine from a row of the Shrine Board,"
                         + " gain the indicated bonus:",
                         "  - __Wormhole Generator ability__: You may Explore, Move to, and Influence "
                         + "adjacent Sectors if the edges connecting the Sectors contain one Wormhole.",
                         "  - __Discovery Tile__: If the Discovery Tile allows you to place something in a Sector"
                         + " (such as Ancient Cruiser or Ancient Orbital), place it in your Starting Sector."
                         + " If you do not control your Starting Sector, you must take the tile as 2VP.",
                         "  - __Extra Influence Disc__: You receive one additional Influence Disc,"
                         + " placed immediately on your Influence Track"
                         + " (you start with 4 extra Influence Discs in your Species Tray instead of 3)."])
    references.append((message, "lyra_board.png"))
    message = "\n".join(["# The Exiles",
                         FactionData.starting_sector_line("exl", sectors),
                         "- Start with an Orbital in your Starting Sector.",
                         "- 1 VP for each Orbital with your Population Cube at the end of the game.",
                         "- Orbitals with your Population Cubes are considered Ships:",
                         "  - They have their own Blueprints but are unable to receive Drive Ship Part Tiles",
                         "  - When destroyed in battle, return your Population Cube to the"
                         + " Science or Money Graveyard, but do not remove the Orbital miniature.",
                         "  - our destroyed Orbitals each add 1 to your opponent’s Reputation Tile draw (max 5).",
                         "- You cannot construct Starbases.",
                         "- Your Orbitals have Ship Blueprints."])
    references.append((message, "exile_board.png"))

    message = "\n".join(["# Rho Indi Syndicate",
                         FactionData.starting_sector_line("rho", sectors),
                         "- Start with two Interceptors in your Starting Sector.",
                         "- You have only two Ambassador Tiles.",
                         "- After drawing Reputation Tiles, gain Money equal to"
                         + " the number of Reputation Tiles you drew minus 1.",
                         "- You do not lose VP for holding the Traitor Card at the end of the game.",
                         "- You cannot construct Dreadnoughts.",
                         "- Increased Building costs (instead of):",
                         "  - **Interceptor**: 4🔧 (3)",
                         "  - **Cruiser**: 6🔧 (5)",
                         "  - **Starbase**: 4🔧 (3)",
                         "- Interceptor and Cruiser Ship Blueprints have increased Initiative Bonuses.",
                         "- All Ship Blueprints have additional **Gauss Shields**:",
                         "  - **Interceptor**: -1⬛",
                         "  - **Cruiser**: -1⬛",
                         "  - **Dreadnought**: -1⬛"])
    references.append((message, "rho_board.png"))

    message = "\n".join(["# Terrans",
                         FactionData.starting_sector_line("ter2", sectors)])
    references.append((message, "terran_conglomerate_board.png"))

    message = "\n".join(["# Atlantians",
                         FactionData.starting_sector_line("atl", sectors),
                         "- Start with Ancient Labs in the Nano Tech track.",
                         "- **Ancient Spirit:** Draw two discovery tiles and choose one to resolve. "
                         "Replace any +6 Materials or Ancient Cruiser tile with another draw.",
                         "- **Ancient Instinct:** After a Research action, you may perform Upgrade 1 "
                         "using a technology researched during that action.",
                         "- **Ancient Power:** Gain 1 VP for each discovery tile installed on a Ship Blueprint.",
                         "- **Price of Power:** Each ship costs 1 additional Materials for each discovery tile "
                         "beyond the first installed on its Ship Blueprint."])
    send_community_sheet(message, "atlantians_board.png")

    message = "\n".join(["# Remnants of Ra",
                         FactionData.starting_sector_line("ra", sectors),
                         "- Start with Plasma Cannon in the Military Tech track.",
                         "- **Power of the Ancients:** An additional population cube of any type in a sector"
                         " with an artifact key (placed on top of the influence disk)."
                         " This includes your home sector.",
                         "- **Secrets of the Ancients:** Gain 1 additional VP for each sector you control"
                         " with an artifact key.",
                         "- You flip only 1 colony ship per Influence action."])
    send_community_sheet(message, "ra_board.png")

    message = "\n".join(["# Techno-Mages",
                         FactionData.starting_sector_line("tm", sectors),
                         "- Start with no technologies. You may spend part of your initial science to buy"
                         " 1 technology before the game begins if you wish.",
                         "- **Technology finds a Way:** Use 2 Colony Ships to place a resource cube of the"
                         " correct type on an Advanced planet you could not normally populate.",
                         "- **Techno-Magic:** At the start of each combat, you may temporarily Upgrade 1 on"
                         " each ship blueprint. Place the new part upside down so that you remember to"
                         " remove it after the battle. You may not remove ship parts and you cannot place"
                         " Ancient ship parts. Normal power restrictions apply. Where timing matters"
                         " (e.g. vs Spiral), the Defender chooses last.",
                         "- **Limited Manufacturing:** You only get 1 Activation with a Build Action, and you"
                         " may only flip 1 Colony Ship with an Influence action."])
    send_community_sheet(message, "tm_board.png")

    message = "\n".join(["# The Wulfen",
                         FactionData.starting_sector_line("wul", sectors),
                         "- **Spine Cannons:** Each ship has two dedicated Spine Cannon slots. The"
                         " Cannon Slot fires normally; the Augment Slot's weapon does not fire, but"
                         " before firing each turn choose +X to Hit or +X Damage, where X is that"
                         " weapon's damage. Spine slots hold guns only (no Missiles or Rift weapons).",
                         "- **Wolf Pack:** 3 Move activations. Anytime you roll a 6, convert a miss from"
                         " the same attack pool into a Hit, or save a reroll for a ship firing later"
                         " in the round.",
                         "- No Interceptors. Cruisers: 6 maximum, one fewer ship part slot, cost 4.",
                         "- Start with 3 Money / 3 Science / 2 Materials and a Cruiser instead of an"
                         " Interceptor.",
                         "- Start with Fusion Source in the Grid tech track.",
                         "- 5 reputation slots (2 can hold ambassadors).",
                         "- Home sector Lupis (252)."])
    send_community_sheet(message, "wulfen_board.png")

    message = "\n".join(["# Turtugan",
                         FactionData.starting_sector_line("tur", sectors),
                         "- **Deep Space Explorers:** Keep 2 extra S3 sectors in a separate hidden stack."
                         " When exploring an outer-sector position, you may draw the next tile from"
                         " this reserve instead of the normal stack, even if the normal stack is empty.",
                         "- **Harvesters:** Starbases are Harvesters. They can move 1 activation per Explore"
                         " action and may be placed over an unsettled planet in their sector at the end of"
                         " any Turn. During Production, they generate 1 resource of any type that planet"
                         " produces, even on Advanced Planets you cannot populate. Harvesters cannot remove"
                         " their Drive.",
                         "- **Carapace Shields:** At the start of any combat or engagement round you may"
                         " engage or disengage Carapace Shields for any class of ship in the battle."
                         " Once engaged, that ship gets the following: -1 Damage from all its weapons"
                         " (Min = 0); -1 Damage from all successful attacks against it (Min=1)."
                         " Missiles may instead get -1 to Hit (attacker's choice).",
                         "- Start with a Harvester (Starbase) instead of an Interceptor.",
                         "- Modified ship designs: Slower, offboard Hull & Computer.",
                         "- Initial Technology: Starbase.",
                         "- Home sector Turtuga: the print numbers it 252; the bot uses 253 because"
                         " 252 is Lupis."])
    send_community_sheet(message, "turtugan_board.png")

    message = "\n".join(["# Kurita Prefecture",
                         FactionData.starting_sector_line("kur", sectors),
                         "- Start with Phase Shields, 3 Colony Ships, and 2 Money / 3 Science / 4 Materials.",
                         "- **Honour your enemy with the first shot:** Your opponents take their missile round"
                         " & first engagement round BEFORE you shoot. Then you take your missile round &"
                         " first engagement round. From the 2nd engagement round onwards normal speed rules apply.",
                         "- **Honour the Victorious, Fight to the Death:**",
                         "  - +1 to Battle Rep score for winning battles"
                         " (a 2-value tile is 3 VP if you win, 1 if you lost). Place a Dmg Cube next to the"
                         " Battle Rep tile if it was a win.",
                         "  - -1 to Battle Rep score for losing battles.",
                         "  - If you retreat any ship you do not draw Battle Reputation at all, regardless of"
                         " ships destroyed.",
                         "  - The Traitor card is worth -4 VPs.",
                         "- **Elite Warriors:** +1 to Hit off-board on all ships.",
                         "- **Ships:** Starbases have an extra Hull.",
                         "- Standard trade (3:1). Home system Edo (#251)."])
    send_community_sheet(message, "kurita_board.png")

    message = "\n".join(["# Heralds of Ragnarok",
                         FactionData.starting_sector_line("her", sectors),
                         "- Start with Neutron Bombs in the Military Tech track.",
                         "- Start with a Cruiser in your starting sector instead of an Interceptor.",
                         "- **Raid:** Move actions include a build activation.",
                         "- **Regroup:** Build actions include a move activation.",
                         "- **Interceptor:** Cost 4 Materials instead of 3. One additional blueprint slot"
                         " containing a Hull. Initiative bonus 1 instead of 2.",
                         "- **Cruiser:** Cost 4 Materials instead of 5. One less Hull blueprint slot."
                         " Initiative bonus 2 instead of 1.",
                         "- 5 reputation slots: 1 ambassador-only, 2 mixed, 2 reputation-only."])
    send_community_sheet(message, "heralds_board.png")

    message = "\n".join(["# The Wraith",
                         FactionData.starting_sector_line("wra", sectors),
                         "- Start with **Phase Module** in the Military Tech track.",
                         "- **Phase Technology:** You may swap subsequent Build activations for Upgrade"
                         " activations during any Build Action (you may swap all but the first).",
                         "- **Ghosts:** The Wraith may retreat immediately when it is their turn to fire"
                         " (there is no extra round of shooting).",
                         "- **Soul-Hunters:** Wraith capture the souls of planets they attack. To use Neutron Bombs"
                         " you must research and have 2 available blueprint Power using the Phase Module. You get +1 offboard"
                         " power and +1 VP per sector you destroy with enemy population cubes in it (increment"
                         " the Dice on your faction board). It does not matter if you do not settle the sector"
                         " or lose it later. Offboard power permanently adds energy to every blueprint, including"
                         " for upgrades, and is never consumed.",
                         "- **Phase Module:** This is built into all your ships, and you use it for a range of"
                         " benefits, limited by how much Power you have: **Always:** Cloaking Device;"
                         " **for 1 Power each:** +1 to Hit, +1 Shield; **for 2 Power:** Neutron Bombs if"
                         " researched, +2 Initiative; **for 3 Power:** Ignore Shields. Declare options at the"
                         " start of each combat per blueprint.",
                         "- **Ships:** +1 Cost, Phase Module. The card prints 1 Diplomat; the board"
                         " prints 1 INF activation and 2 colony ships flipped per Influence action.",
                         "- The board prints home sector 225; the bot uses the free sector 254"
                         " (226 is the Planta home)."])
    send_community_sheet(message, "wraith_board.png")

    message = "\n".join(["# Children of Cog",
                         FactionData.starting_sector_line("cog", sectors),
                         "- Start with Nanorobots in the Nano Tech track.",
                         "- **Mechanical Mind:** Alternative tech board, prioritising breadth over depth.",
                         "- **Infinite Possibilities:** Upgrade 3. Gain an additional upgrade activation as the"
                         " first or last activation when you perform a Build or Move action.",
                         "- **Adaptive Transformation:** Using an upgrade activation, replace two Interceptors"
                         " with a Cruiser gaining 1 Material; or two Cruisers with a Dreadnought gaining"
                         " 2 Materials. Using an upgrade activation and 1 Material, replace a Cruiser with two"
                         " Interceptors; or for 2 Materials replace a Dreadnought with two Cruisers. All ships"
                         " must be in the same sector.",
                         "- The board prints home sector 254; the bot uses the free sector 256"
                         " (254 is the Wraith home)."])
    send_community_sheet(message, "cog_board.png")

    message = "\n".join(["# Legion of Midas",
                         FactionData.starting_sector_line("mid", sectors),
                         "- Start with Advanced Economy in the Grid Tech track.",
                         "- **Midas Touch:** Before you perform an action, you can spend money to perform an"
                         " additional activation of the same type: Explore 4, Research 3, Upgrade 1, Build 1,"
                         " Move 1, Influence 1 (an additional action disk). With 7 or fewer action disks left,"
                         " each cost is 1 higher.",
                         "- **Money is Power:** During game setup, place a Population Cube in the Advanced"
                         " Money Population Square on your Starting Sector.",
                         "- **All That Glitters:** Midas earn 1 Money instead of 2 when passing first."])
    send_community_sheet(message, "midas_board.png")

    message = "\n".join(["# The Horde",
                         FactionData.starting_sector_line("hor", sectors),
                         "- Start with Neutron Bombs in the Military Tech track and Nanorobots in the Nano"
                         " Tech track.",
                         "- **Built for War:** +1 damage when you hit with an unmodified 6. Does not apply to"
                         " Rift weapons.",
                         "- **Reduced Initiative:** Interceptors, Cruisers and Starbases have 1 less initiative.",
                         "- **Raid:** Move actions include a Build activation.",
                         "- **Call To Arms:** Gain Materials when your ships are destroyed in a sector you do"
                         " not control: Interceptor 1, Cruiser 2, Dreadnought 3.",
                         "- **Battle Focus:** Upgrade activations must be spent on different ship classes.",
                         "- **Alternative Tech Board:** 4 slots per track, with discounts -1, -3, -5.",
                         "- Home sector 288"
                         " (Kassus Gar Rift)."])
    send_community_sheet(message, "horde_board.png")

    message = "\n".join(["# Vorlons",
                         FactionData.starting_sector_line("vor", sectors),
                         "- Start with Regenerative Hull in the Nano Tech track.",
                         "- **Tech Masters:** For an increased Science cost, you may put a Tech in the wrong"
                         " Tech Tray. The extra cost is 2 the first time, then 1 more each subsequent time"
                         " (3 the second, 4 the third). This extra cost cannot be reduced by discounts.",
                         "- **Organic Tech:** Whenever you research a new Tech, you may have 1 free Upgrade"
                         " activation for that Tech only.",
                         "- **Few in Number:** Only flip back 1 Colony Ship on an Influence action.",
                         "- **Regenerative Hull:** All ships start with it. Heal does not work against Ancients,"
                         " but does against Guardians and the GCDS.",
                         "- **Research Discounts are all 1 more.**",
                         "- **Centre Bonus:** 2 VP if you or an Ally control the Centre.",
                         "- Trade 4:1. Four reputation slots."])
    send_community_sheet(message, "vorlons_board.png")

    message = "\n".join(["# Hegemony of the Highest Cushion",
                         FactionData.starting_sector_line("heg", sectors),
                         "- Start with Fusion Drive in the Nano Tech track.",
                         "- **Nine Lives:** You may flip a Colony Ship to make an attacker reroll a Damage dice.",
                         "- **Pounce:** +1 to Hit in the first engagement round (not the Missile round) if you shoot first.",
                         "- **Solitary Hunter:** +1 to Hit if there is only 1 Hegemony ship in the battle"
                         " (attacking or defending).",
                         "- **Pride:** +2 Bonus VPs if you control the Centre at the end of the game.",
                         "- **Reduced Initiative:** Interceptors, Cruisers and Starbases have 1 less initiative.",
                         "- Start with 2 Materials / 3 Science / 3 Money, 3 Colony Ships,"
                         " standard ships otherwise and standard trade (3:1). Four reputation slots.",
                         "- Home system The Cattery (#276)."])
    send_community_sheet(message, "hegemony_board.png")

    message = "\n".join(["# Dread Armada",
                         FactionData.starting_sector_line("dre", sectors),
                         "- Start with Plasma Cannon in the Military Tech track, and 1 Cruiser in place of the"
                         " Interceptor.",
                         "- **Bloodlust:** Their focus on killing at their own expense results in an extra +1 to"
                         " Hit and a +1 to be Hit. This applies after shields etc, so the Armada always hit on at"
                         " least a 5, and are hit on at least a 5.",
                         "- **Armada Orders:** Build & Upgrade: The first 3 activations may not be spent on the"
                         " same class of ships. Move: Each must be a different ship, and 2 of the activations must"
                         " be on a smaller class of ship than the other.",
                         "- **Call to Glory:** The Armada get Bonus Materials for each ship lost in battles in"
                         " sectors they do not control. INT=1 Mat, CRU=2 Mats, DREAD=3 Mats",
                         "- Start with 2 Money / 3 Science / 3 Materials, 3 Colony Ships, standard trade (3:1)."
                         " Five reputation slots: two Mixed, three Reputation only.",
                         "- Activations: Explore 1, Research 1, Upgrade 3, Build 3, Move 3, Influence 2.",
                         "- Ships: -1 Cost, -1 Speed, Less Power (Dread exempt).",
                         "- Home system Apocalypse Rift (#237). The printed #234 is taken, so the bot uses 237."])
    send_community_sheet(message, "dread_board.png")

    message = "\n".join(["# The Spiral",
                         FactionData.starting_sector_line("spi", sectors),
                         "- Start with the cheapest tech.",
                         "- **Mind:** Has single tech line that can contain tech from any tray. When selected as"
                         " your empire, take a Tech Tile with the lowest printed cost (in case of ties, you choose).",
                         "- **Body:** Instead of a computer (Ion Cannon for interceptor), each ship has a shift port."
                         " Before combat in each sector, for the shift port on each class of ship, select Ion"
                         " Cannon/Hull/Basic Computer. After researching your 5th technology, the options become"
                         " Plasma Cannon/ Improved Hull/Positron Computer. You can only shift into options you can power.",
                         "- Start with 3 Materials / 2 Science / 2 Money, 3 Colony Ships, standard ships."
                         " Trade: Science 2:1, Money and Materials 3:1. Four reputation slots.",
                         "- Activations: Explore 1, Research 1, Upgrade 2, Build 2, Move 2, Influence 2."
                         " Influence flips 1 Colony Ship.",
                         "- Home system Spiralis (#257). The printed #255 is taken, so the bot uses 257."])
    send_community_sheet(message, "spiral_board.png")

    message = "\n".join(["# The Swarm",
                         FactionData.starting_sector_line("swa", sectors),
                         "- Start with the Orbital in the Nano Tech track, an Orbital and an Interceptor in the"
                         " home sector, and 4 Colony Ships (one populates the Orbital).",
                         "- **Larval Hive:** You may only place gold (Money) into Orbitals. Ships can only be built"
                         " in sectors with an Orbital (one built in the same Build action counts). Orbital cost 3.",
                         "- **Plague:** Up to 12 Interceptors, 6 Cruisers, 3 Dreadnoughts and 6 Starbases, with"
                         " reduced capabilities, slots and cost. Minor Species do not reduce Swarm build costs.",
                         "- **Swarm:** Move activations from a single action must be spent on different ships.",
                         "- **Kill Em All:** Excess damage done to Swarm ships is applied to another ship of the"
                         " same class.",
                         "- **Gnats:** Interceptors cannot equip an upgrade that includes hull. After any regular"
                         " action you may take one extra Build or Move activation that can only be spent on an"
                         " Interceptor. 2 Swarm Interceptors count as one ship for pinning. Each Interceptor can"
                         " destroy only one planet, regardless of guns or Neutron Bombs. An Interceptor can be"
                         " sacrificed to reduce damage done to another ship in the same sector by 1.",
                         "- Start with 2 Materials / 3 Science / 3 Money, standard trade (3:1). Four reputation"
                         " slots: one Mixed, three Reputation only.",
                         "- Activations: Explore 1, Research 1, Upgrade 2, Build 2, Move 3, Influence 2.",
                         "- Home system Hive Cluster X-IV (#258). The printed #252 is taken, so the bot uses 258."
                         " The printed ringed Money square is the Orbital's cube."])
    send_community_sheet(message, "swarm_board.png")

    message = "\n".join(["# The Hive",
                         FactionData.starting_sector_line("hiv", sectors),
                         "- Start with Neutron Bombs in the Military Tech track, and the Queen instead of an"
                         " Interceptor. No Starbases. Interceptors have 1 less slot; Cruisers and Dreadnoughts"
                         " cost 1 more.",
                         "- **Queen:** You are only ever allowed 1 Queen. She is the \"biggest\" ship (a Starbase"
                         " with initiative 0 and hull 0 that can move and retreat) and is worth 3 Battle Rep tiles."
                         " She starts with 4 slots (3 parts and 1 open); the other 5 are Locked. Each unique sector"
                         " Harvested unlocks 1 Locked slot of your choice (Max 9 slots; Max Harvest Score 5)."
                         " She gets a -1 Shield for each other Hive ship present.",
                         "- **Queen killed:** Reduce your Harvest Score by 1 and put a Locked tile over ANY Queen"
                         " slot. You may convert a ship into a Queen by paying the difference between its cost and"
                         " 10 Materials; this takes a full Build action (Build menu: \"Queen (convert)\").",
                         "- **Harvest:** At the end of the Combat Phase, press Harvest for a sector your Queen is in"
                         " and you control (unless previously harvested). Place or replace any cube type on any"
                         " square you could normally populate, each using a Colony Ship (normal or Harvest-only)."
                         " Grants 1 Upgrade activation for the Queen. The sector keeps a Harvest marker and is"
                         " worth +1 VP for each unique sector harvested.",
                         "- **Symbiotes:** When a ship moves as part of a Move action, a smaller unpinned ship may"
                         " be teleported from the same start to the same end sector (Symbiote button after the move).",
                         "- **Hive Mind:** Each ship gets +1 to Hit for each larger Hive ship class present"
                         " (Interceptor < Cruiser < Dreadnought < Queen).",
                         "- **Trophy:** The last player to kill a Queen gets a Bonus 2 VPs.",
                         "- Start with 3 Materials / 3 Science / 2 Money, 2 Colony Ships plus 2 Harvest-only"
                         " Colony Ships. Four reputation slots (the first may hold an Ambassador).",
                         "- The board prints home sector 227 (LV-426); the bot uses the free sector 239"
                         " (227 is the Terran Republic home)."])
    send_community_sheet(message, "hive_board.png")
    message = "\n".join(["# Goblin Confederacy",
                         FactionData.starting_sector_line("gob", sectors),
                         "- Start with Gauss Shield in the Grid Tech track and Nanorobots in the Nano Tech track.",
                         "- **Buy 1 Get 1 Free:** When you research, you may select a second tech in a different tray"
                         " up to the same cost (after discounts) for free.",
                         "- **Halve Science** (round up) from Discovery Tiles or Artifact Keys.",
                         "- **Goblin Weapons:** Non-Rift weapons do +1 Damage on a 6 and cost the Goblins 1 Damage"
                         " on a Blank (a 1).",
                         "- **Fragile:** Each Damage Dice which hits does +1 Damage vs Goblins.",
                         "- **Pest:** Goblins may NOT take Minor Alliances (Minor Species).",
                         "- **Move:** 3 activations. **Science production wheel:** 16/14/12/11/9/8/7/6/5/4/3/2/0.",
                         "- Ships cost 1 less (2/4/7/2); Interceptors and Starbases have 1 less Initiative."
                         " Research Discounts are 1 less.",
                         "- Trade 3:1, but 6:1 to Science.",
                         "- Start with 3 Materials / 2 Science / 3 Money, 3 Colony Ships and four reputation"
                         " slots (the last is reputation-only).",
                         "- Home system Maglubiyet (#249)."])
    send_community_sheet(message, "goblin_board.png")
    message = "\n".join(["# The Sentinels",
                         FactionData.starting_sector_line("sent", sectors),
                         "- Start with a Starbase instead of an Interceptor,"
                         " and with Starbase in the Military Tech track.",
                         "- **Mobile Monasteries:** Your Starbases have a Move of 1, but may only move between sectors"
                         " you control. All Reacts (Move, Build and Upgrade) get 1 bonus activation useable only on"
                         " Starbases.",
                         "- **Favour of the Fates:** In battles, you may reroll 1 Damage Die per Round (Missile and"
                         " Engagement Rounds), including hits, misses and Rift dice.",
                         "- Start with 3 Materials / 3 Science / 3 Money, 3 Colony Ships, standard ships and standard"
                         " trade (3:1). Five reputation slots: 1 ambassador-only, 4 mixed.",
                         "- Home system Galedon (#219)."])
    send_community_sheet(message, "sentinels_board.png")

    return references
