from django import template

from pages.evacuation_data import EVACUATION_CENTERS
from pages.reports_data import REPORTS
from pages.map_data import RIVER, ZONES, CENTERS

register = template.Library()


@register.simple_tag
def evacuation_centers():
    return EVACUATION_CENTERS


@register.simple_tag
def flood_reports():
    return REPORTS

@register.simple_tag
def flood_map():
    return {
        "river": " ".join(f"{x},{y}" for x, y in RIVER),
        "zones": list(enumerate(ZONES, start=1)),
        "centers": list(zip("ABCDEFGH", CENTERS)),
    }