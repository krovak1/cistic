"""Společné typy a skupiny pro položky úklidu (Linux i Windows)."""
from dataclasses import dataclass, field

from .i18n import tr as _
from .winutil import WIN

DAY = 86400

G_SYS, G_WEB, G_APP, G_DEV, G_GAMES, G_CUSTOM, G_ROOT = "sys", "web", "app", "dev", "games", "custom", "root"


def group_title(g):
    return {G_SYS: _("Systém"), G_WEB: _("Prohlížeče"), G_APP: _("Aplikace"), G_DEV: _("Vývoj"), G_GAMES: _("Hry a multimédia"),
            G_CUSTOM: _("Vlastní pravidla"), G_ROOT: _("Systém (vyžaduje správce)") if WIN else _("Systém (vyžaduje heslo)")}[g]


GROUPS = [G_SYS, G_WEB, G_APP, G_DEV, G_GAMES, G_CUSTOM, G_ROOT]


@dataclass
class Item:
    id: str
    group: str
    title: str
    desc: str
    targets: list = field(default_factory=list)   # (glob, režim): contents | self | tmp
    default: bool = True
    apps: tuple = ()                               # procesy, které položku blokují
    root_cmd: str = ""                             # pevný příkaz spouštěný přes pkexec
    root_globs: list = field(default_factory=list)
    min_age_days: int = 0
    special: str = ""                              # Windows: "recyclebin" = koš přes systémové API
    tool: tuple = ()                               # Windows: systémový nástroj spouštěný správcem
    slow: bool = False                             # drahá analýza – jen když je položka označená


@dataclass
class Analysis:
    size: int = 0
    files: int = 0
    roots: list = field(default_factory=list)
    blocked: str = ""
    unknown: bool = False                          # velikost nejde zjistit bez práv správce
