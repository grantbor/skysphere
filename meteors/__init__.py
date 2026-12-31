# SPDX-License-Identifier: GPL-3.0-or-later
"""Модуль Meteor Showers (Cosmos): облака частиц метеорных потоков.

Референс: meteorshowers.org. Каталог — data/meteors/showers.json,
механика — astro/meteor_streams.py, GN-рендер — nodes/nss_meteors.py.
"""

from . import meteors


def register() -> None:
    meteors.register()


def unregister() -> None:
    meteors.unregister()