"""The floor plan reader's two text rules: what counts as a room number, and which floor a sheet title names."""
import pytest

from projectmodel.intake import floorplans


@pytest.mark.parametrize("text", ["109", "109A", "1109", "A109", "1C18", "2D05", "1AC1", "1B9", "1ES1", "3R01"])
def test_room_numbers(text):
    assert floorplans.ROOM_NO.match(text)


@pytest.mark.parametrize("text", ["2X4", "12X24", "1HP", "18", "1C", "VAV-1"])
def test_not_room_numbers(text):
    assert not floorplans.ROOM_NO.match(text)


@pytest.mark.parametrize("title, floor", [
    ("MECHANICAL PLAN - LEVEL 1", "L1"),
    ("MECHANICAL ROOF PLAN", "RF"),
    ("MECHANICAL PLAN - BASEMENT - OVERALL", "B1"),
    ("MECHANICAL AND ELECTRICAL PLAN - FIRST FLOOR", "L1"),
    ("MECHANICAL HVAC PLAN - HEADQUARTERS ROOF", "RF"),
])
def test_floor_named_in_the_title(title, floor):
    assert floorplans.floor_of("GENERAL PLAN NOTES\n" + title)[0] == floor


def test_another_building_is_not_a_floor():
    assert floorplans.floor_of("MECHANICAL PLAN - RADIO SHOP") is None
