# SPDX-License-Identifier: GPL-3.0-or-later
"""Модуль Cosmos — Solar System + Satellites.

Два генератора в одном подпакете (как в исходном аддоне
«Solar System Utils»): анимированная Солнечная система и спутниковые
группировки из TLE (Celestrak).

register()/unregister() делегируют solar_system; защита от повторной
регистрации — внутри solar_system.register().
"""

from . import solar_system


def register():
    solar_system.register()


def unregister():
    solar_system.unregister()