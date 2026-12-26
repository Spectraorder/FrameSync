"""The interface's icons as vector shapes, for systems without Windows' icon font.

Each icon is drawn in a 16 x 16 box: outlines with a pen of LINE units, or filled shapes.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker, QTransform

LINE = 1.3


def _lines(*polylines, width=LINE):
    p = QPainterPath()
    for points in polylines:
        p.moveTo(*points[0])
        for q in points[1:]:
            p.lineTo(*q)
    return _stroke(p, width)


def _stroke(path, width=LINE):
    s = QPainterPathStroker()
    s.setWidth(width)
    s.setCapStyle(Qt.RoundCap)
    s.setJoinStyle(Qt.RoundJoin)
    return s.createStroke(path).simplified()


def _solid(*points, round_=1.0):
    """A filled polygon with rounded corners."""
    p = QPainterPath()
    p.moveTo(*points[0])
    for q in points[1:]:
        p.lineTo(*q)
    p.closeSubpath()
    return p.united(_stroke(p, round_)).simplified()


def _speaker():
    p = QPainterPath()
    p.moveTo(1.2, 5.8)
    for q in ((3.8, 5.8), (7.4, 2.6), (7.4, 13.4), (3.8, 10.2), (1.2, 10.2)):
        p.lineTo(*q)
    p.closeSubpath()
    return _stroke(p)


def _volume():
    out = _speaker()
    for r in (2.6, 5.2):
        arc = QPainterPath()
        box = QRectF(8.6 - r, 8 - r, 2 * r, 2 * r)
        arc.arcMoveTo(box, 45)
        arc.arcTo(box, 45, -90)
        out = out.united(_stroke(arc))
    return out


def _gear():
    teeth, p = 8, QPainterPath()
    for i in range(teeth):
        a = 2 * math.pi * i / teeth
        for r, d in ((5.2, -0.26), (6.9, -0.17), (6.9, 0.17), (5.2, 0.26)):
            pt = QPointF(8 + r * math.cos(a + d), 8 + r * math.sin(a + d))
            p.lineTo(pt) if p.elementCount() else p.moveTo(pt)
    p.closeSubpath()
    hole = QPainterPath()
    hole.addEllipse(QPointF(8, 8), 2.3, 2.3)
    return _stroke(p, 1.2).united(_stroke(hole, 1.2))


def _folder():
    p = QPainterPath()
    p.moveTo(1.5, 12.3)
    for q in ((1.5, 3.4), (6.0, 3.4), (7.6, 5.2), (14.5, 5.2), (14.5, 12.8), (1.5, 12.8)):
        p.lineTo(*q)
    p.closeSubpath()
    return _stroke(p)


def _trash():
    return _lines([(2.2, 4), (13.8, 4)], [(6, 3.8), (6, 2), (10, 2), (10, 3.8)],
                  [(3.6, 4.2), (4.4, 14), (11.6, 14), (12.4, 4.2)], [(6.6, 6.8), (6.6, 11.4)], [(9.4, 6.8), (9.4, 11.4)])


def _scissors():
    out = _lines([(4.6, 10.6), (11.6, 1.6)], [(11.4, 10.6), (4.4, 1.6)])
    for x in (3.7, 12.3):
        ring = QPainterPath()
        ring.addEllipse(QPointF(x, 12.4), 2.1, 2.1)
        out = out.united(_stroke(ring))
    return out


def _list():
    return _lines(*[[(5.4, y), (14.4, y)] for y in (3.4, 8, 12.6)],
                  *[[(1.8, y), (2.0, y)] for y in (3.4, 8, 12.6)])


def _skip(mirror=False):
    p = _solid((3.2, 3.2), (3.2, 12.8), (10.2, 8)).united(_lines([(12.6, 3), (12.6, 13)], width=1.5))
    return QTransform(-1, 0, 0, 1, 16, 0).map(p) if mirror else p


SHAPES = {
    "play": lambda: _solid((4, 2.4), (4, 13.6), (13.4, 8)),
    "pause": lambda: _lines([(5, 3), (5, 13)], [(11, 3), (11, 13)], width=2.2),
    "prev": lambda: _skip(mirror=True),
    "next": _skip,
    "vol": _volume,
    "mute": lambda: _speaker().united(_lines([(10.2, 5.8), (14.6, 10.2)], [(14.6, 5.8), (10.2, 10.2)])),
    "gear": _gear,
    "list": _list,
    "full": lambda: _lines([(9.4, 2), (14, 2), (14, 6.6)], [(14, 2), (9.6, 6.4)],
                           [(6.6, 14), (2, 14), (2, 9.4)], [(2, 14), (6.4, 9.6)]),
    "exitfull": lambda: _lines([(14, 6.6), (9.4, 6.6), (9.4, 2)], [(9.4, 6.6), (14, 2)],
                               [(2, 9.4), (6.6, 9.4), (6.6, 14)], [(6.6, 9.4), (2, 14)]),
    "folder": _folder,
    "add": lambda: _lines([(8, 1.8), (8, 14.2)], [(1.8, 8), (14.2, 8)]),
    "trash": _trash,
    "cut": _scissors,
    "close": lambda: _lines([(2.4, 2.4), (13.6, 13.6)], [(13.6, 2.4), (2.4, 13.6)], width=1.6),
    "check": lambda: _lines([(1.8, 8.6), (6, 12.8), (14.2, 3.8)], width=1.5),
    "down": lambda: _lines([(2.4, 5.2), (8, 10.8), (13.6, 5.2)], width=1.5),
    "left": lambda: _lines([(10.8, 2.4), (5.2, 8), (10.8, 13.6)], width=1.5),
    "right": lambda: _lines([(5.2, 2.4), (10.8, 8), (5.2, 13.6)], width=1.5),
}

_cache = {}


def path(name: str, px: float) -> QPainterPath:
    """The icon scaled so its 16-unit box is `px` pixels wide."""
    if name not in _cache:
        _cache[name] = SHAPES[name]()
    return QTransform.fromScale(px / 16, px / 16).map(_cache[name])
