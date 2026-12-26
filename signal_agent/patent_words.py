"""Stock words of patent claims. A phrase with one of them says nothing about a technology.

Words such as "memory", "unit" and "surface" are not here: they are part of real names.

Changing this file changes the counting rules, so pushing it counts all patent history again.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

STOCK = frozenset("""said wherein whereby thereof therein thereto therefrom thereon therewith herein comprise comprises comprising comprised
include includes included consisting consist consists plurality embodiment embodiments disclosed disclosure disclose
discloses invention inventions configured configuring configuration configurations adapted arranged disposed coupled
couple connected connecting connection positioned located mounted attached formed forming extending extends extend
apparatus apparatuses assemblies portion portions member members means side sides top bottom upper lower front rear
inner outer interior exterior adjacent opposite respective corresponding predetermined determining determine determined
determines receiving receive receives received generating generate generates generated obtaining transmitting transmit
transmits transmitted based responsive instructions readable non-transitory computer-readable computer-implemented
operation operations operate second third fourth fifth sixth plural associated indicating indication indicative
indicate indicates example examples exemplary aspect aspects implementation implementations step steps present relates
relate related describe described describes directions length width height substantially least selected group formula
making producing use uses using same etc one more amount value values""".split())
_WORD = re.compile(r"(?<![a-z0-9\-])(?:" + "|".join(sorted(map(re.escape, STOCK), key=len, reverse=True)) + r")(?![a-z0-9\-])", re.I)


def rules() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]


def tidy(p: dict) -> dict:
    """For counting only: every stock word ends a phrase. The stored text stays as published."""
    return p | {"title": _WORD.sub(" ; ", p["title"]), "text": _WORD.sub(" ; ", p["text"])}
