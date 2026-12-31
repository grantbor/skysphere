# SPDX-License-Identifier: GPL-3.0-or-later
"""Ориентация объектов: ортонормированный базис «взгляд + верх» (чистая математика).

Заменил Damped Track-констрейгент Луны (grant, 2026-12): констрейменты
трекинга дают неуправляемый доворот диска при прохождении через
особые положения. Здесь базис строится детерминированно:

    x̂ — направление, куда «смотрит» объект (у Луны — из Луны в центр мира);
    ẑ — up_ref, спроецированный на плоскость ⊥ x̂ и нормализованный;
    ŷ = ẑ × x̂  (правая тройка: x̂ × ŷ = ẑ).

Для Луны ẑ ≈ направление северного полюса Луны, спроецированное на плоскость
неба: доворот диска (position angle) получается физически корректным для
выбранной точки наблюдения и времени.

Опасное положение (up_ref ∥ x̂, например полярный объект в зените):
проекция вырождается — берём любой вектор, ортогональный x̂ (координата
up_ref отбрасывается). Для Луны недостижимо: угловое расстояние между
её полюсом и направлением на Луну ≥ ~38°.
"""

from __future__ import annotations

import math

Basis = tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(v) -> float:
    return math.sqrt(_dot(v, v))


def _unit(v):
    n = _norm(v)
    if n < 1e-12:
        raise ValueError("нулевой вектор")
    return (v[0] / n, v[1] / n, v[2] / n)


def look_basis(direction, up_ref) -> Basis:
    """Ортонормированный базис (x, y, z): x̂ вдоль direction, ẑ — верх из up_ref.

    :param direction: направление, куда смотрит объект (нормализуется).
    :param up_ref: желаемое направление локальной Z (проецируется ⊥ x̂).
    :return: (x̂, ŷ, ẑ) — единичные векторы, x̂ × ŷ = ẑ.
    """
    x = _unit(direction)
    # Проекция up_ref на плоскость ⊥ x̂
    z = (up_ref[0] - _dot(up_ref, x) * x[0],
         up_ref[1] - _dot(up_ref, x) * x[1],
         up_ref[2] - _dot(up_ref, x) * x[2])
    if _norm(z) < 1e-9:
        # Вырождение: up_ref ∥ x̂ — любой ортогональный вектор
        # (координата x̂ наименьшая → кросс-произведение максимально устойчиво)
        k = min(range(3), key=lambda i: abs(x[i]))
        e = [0.0, 0.0, 0.0]
        e[k] = 1.0
        z = _cross(x, tuple(e))
    z = _unit(z)
    y = _cross(z, x)  # ŷ = ẑ × x̂ (правая тройка)
    return (x, y, z)


def project_into_basis(basis: Basis, v) -> tuple[float, float, float]:
    """Компоненты вектора v в локальном базисе: (x̂·v, ŷ·v, ẑ·v).

    Если столбцы базиса — локальные оси в мировых координатах (матрица R),
    то это Rᵀ·v — т.е. координаты мирового вектора в системе объекта.
    """
    x, y, z = basis
    return (_dot(x, v), _dot(y, v), _dot(z, v))


def basis_is_orthonormal(basis: Basis, tol: float = 1e-9) -> bool:
    """Проверка: единичные векторы, попарно ⊥, правая тройка."""
    x, y, z = basis
    for v in (x, y, z):
        if abs(_norm(v) - 1.0) > tol:
            return False
    if abs(_dot(x, y)) > tol or abs(_dot(x, z)) > tol or abs(_dot(y, z)) > tol:
        return False
    cross_xy = _cross(x, y)
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(cross_xy, z))) < tol