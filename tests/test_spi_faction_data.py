from tests.fakes import FACTIONS


def test_spiral_faction_stats_match_printed_card():
    spi = FACTIONS["spi"]
    assert spi["name"] == "The Spiral"
    assert spi["artwork"] == "spiral"
    assert spi["setup_color"] == "white"
    assert spi["community"] is True
    assert spi["abilities"] == ["mind", "shift_ports"]
    assert (spi["materials"], spi["science"], spi["money"]) == (3, 2, 2)
    assert (spi["colony_ships"], spi["base_colony_ships"]) == (3, 3)
    assert spi["influence_colony_ships"] == 1
    assert spi["home_planet"] == "257"
    assert (spi["military_tech"], spi["grid_tech"], spi["nano_tech"]) == ([], [], [])
    assert [spi[key] for key in ("explore_apt", "research_apt", "upgrade_apt",
                                 "build_apt", "move_apt", "influence_apt")] == [1, 1, 2, 2, 2, 2]
    assert spi["trade_value"] == 3
    assert spi["influence_discs"] == 12
    assert spi["reputation_track"] == ["mixed", "mixed", "mixed", "mixed"]
    assert spi["reputation_only_slots"] == []
    assert (spi["money_pop_cubes"], spi["material_pop_cubes"], spi["science_pop_cubes"]) == (11, 11, 11)
    # printed cells 0, -1, -2, -3, -4, -6, -8 read from the last slot, as for the other factions
    assert spi["tech_track"] == [-8, -6, -4, -3, -2, -1, 0]
    assert spi["tech_track_max"] == 7
    # badges: 1 at 4 techs, 2 at 6, 3 at 7, plus the +5 marker at the end of the line
    assert spi["tech_track_vp"] == [0, 0, 0, 1, 1, 2, 3, 5]
    assert [spi[key] for key in ("cost_orbital", "cost_monolith", "cost_interceptor",
                                 "cost_cruiser", "cost_dread", "cost_starbase")] == [4, 10, 3, 5, 8, 3]
    assert spi["ship_stock"] == [7, 4, 2, 4]


def test_spiral_blueprints_use_the_shift_port():
    spi = FACTIONS["spi"]
    assert spi["interceptor_parts"] == ["shp", "nus", "nud", "empty"]
    assert spi["cruiser_parts"] == ["shp", "ioc", "empty", "nus", "hul", "nud"]
    assert spi["dread_parts"] == ["shp", "ioc", "ioc", "empty", "nus", "hul", "hul", "nud"]
    assert spi["starbase_parts"] == ["shp", "ioc", "hul", "empty", "hul"]
