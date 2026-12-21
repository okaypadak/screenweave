"""Geometry shared by ScreenWeave's display-layout tools."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Display:
    device: str
    name: str
    x: int
    y: int
    width: int
    height: int

    def __post_init__(self):
        if not self.device or not self.name or self.width <= 0 or self.height <= 0:
            raise ValueError("Invalid display")


def neighbor(displays, source, edge, coordinate):
    """Find the display adjoining a particular point on an edge.

    Coordinate and result use the common layout coordinate space. Half-open
    intervals avoid ambiguous transitions at corners.
    """
    if edge not in ("left", "right", "top", "bottom"):
        raise ValueError("Invalid edge")
    vertical = edge in ("left", "right")
    low = source.y if vertical else source.x
    high = low + (source.height if vertical else source.width)
    if not low <= coordinate < high:
        return None
    matches = []
    for target in displays:
        if target == source:
            continue
        adjacent = {
            "left": target.x + target.width == source.x,
            "right": target.x == source.x + source.width,
            "top": target.y + target.height == source.y,
            "bottom": target.y == source.y + source.height,
        }[edge]
        start = target.y if vertical else target.x
        end = start + (target.height if vertical else target.width)
        if adjacent and start <= coordinate < end:
            matches.append(target)
    if len(matches) > 1:
        raise ValueError("Ambiguous overlapping display edges")
    return matches[0] if matches else None


def transition(displays, source, edge, coordinate):
    """Return the adjacent display and its entry pixel in layout coordinates.

    Edges use half-open intervals, and the destination pixel is inside the
    target. No transition occurs where the two display edges do not overlap.
    """
    target = neighbor(displays, source, edge, coordinate)
    if target is None:
        return None
    if edge == "left":
        return target, target.x + target.width - 1, coordinate
    if edge == "right":
        return target, target.x, coordinate
    if edge == "top":
        return target, coordinate, target.y + target.height - 1
    return target, coordinate, target.y
