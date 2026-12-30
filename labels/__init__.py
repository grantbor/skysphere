# SPDX-License-Identifier: GPL-3.0-or-later
"""Модуль Cosmos — Label Generator.

Динамические текстовые метки объектов коллекции с постоянным
визуальным размером (Empty-родитель с ограничениями + дочерний текст
со scale-драйверами по расстоянию до камеры).

register()/unregister() делегируют label_generator; защита от
повторной регистрации — внутри label_generator.register().
"""

from . import label_generator


def register():
    label_generator.register()


def unregister():
    label_generator.unregister()