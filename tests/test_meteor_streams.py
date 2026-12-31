# SPDX-License-Identifier: GPL-3.0-or-later
"""Верификация astro/meteor_streams.py — каталога и механики метеорных потоков.

Проверяется:
1. Целостность bundled-каталога (12 потоков, уникальные IAU-номера,
   связанные орбиты, согласованность a(1−e)=q из источника).
2. Конвертация (epoch, ma) → tp_jd: r(tp) = q через полный конвейер
   comet_heliocentric (сквозной инвариант, а не тавтология формулы).
3. Физика Персеид: в августе поток пересекает орбиту Земли.
4. Детерминизм сэмплирования частиц и фазовое «растекание» (phase
   mixing) при a_rel > 0.
5. Сценный transform совпадает с формулами Solar System (Rx(−ε), z×z_scale).
"""

import math
import unittest

from astro import meteor_streams as MS
from astro.ephemeris import (
    K_GAUSS,
    comet_heliocentric,
    jd_from_calendar,
    planet_heliocentric,
)


def _dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


class TestCatalog(unittest.TestCase):
    def setUp(self):
        self.showers = MS.load_showers()

    def test_catalog_loads(self):
        self.assertEqual(len(self.showers), 12)
        iaus = [s.iau_number for s in self.showers]
        self.assertEqual(len(set(iaus)), len(iaus), "IAU-номера уникальны")
        for s in self.showers:
            self.assertTrue(s.name)
            self.assertRegex(s.date, r"^\d{4}$", "дата пика MMDD")

    def test_orbits_bound_and_consistent(self):
        for s in self.showers:
            o = s.orbit
            self.assertLess(o.e, 1.0, s.name)
            self.assertGreater(o.e, 0.0, s.name)
            self.assertGreater(o.q, 0.0, s.name)
            # a(1−e) = q — согласованность элементов из источника
            self.assertAlmostEqual(o.a * (1.0 - o.e), o.q, delta=1e-9,
                                   msg=f"a(1-e)!=q для {s.name}")

    def test_tp_conversion_perihelion(self):
        """Сквозной инвариант: в tp_jd частица точно в перигелии (r=q)."""
        for s in self.showers:
            pos = comet_heliocentric(s.orbit, s.orbit.tp_jd)
            r = math.sqrt(sum(c * c for c in pos))
            self.assertAlmostEqual(r, s.orbit.q, delta=1e-6, msg=s.name)

    def test_mean_anomaly_at_epoch_matches_catalog(self):
        """M(epoch) = ma каталога (модуль 360°)."""
        import json
        with open(MS.SHOWERS_JSON, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        by_name = {s.name: s for s in self.showers}
        for raw in doc["showers"]:
            s = by_name[raw["name"]]
            m = MS.mean_anomaly_deg(s.orbit, float(raw["orbit"]["epoch"]))
            expected = float(raw["orbit"]["ma"]) % 360.0
            diff = abs(m - expected)
            diff = min(diff, 360.0 - diff)
            self.assertLess(diff, 1e-9, raw["name"])


class TestPerseidsPhysics(unittest.TestCase):
    """Персеиды (IAU-7): Земля пересекает поток ~12 августа."""

    def setUp(self):
        showers = MS.load_showers()
        self.perseids = next(s for s in showers if s.iau_number == 7)
        self.particles = MS.sample_particles(
            self.perseids.orbit, 2000, MS.StreamSpread(), seed=42
        )

    def test_stream_crosses_earth_orbit_in_august(self):
        """В окне 1–25 августа частицы потока проходят вблизи позиции Земли.

        Геометрия: кривая орбиты родителя в августе проходит в 0.12–0.17 а.е.
        от Земли (сверено эмпирически, 2026-12-31). Частиц в области
        пересечения мало по определению: она занимает ~0.2% 133-летней
        орбиты, стратификация M0 даёт там ~2 частицы из 2000 — допуск
        поэтому эмпирический, не «физический».
        """
        best = None
        for day in range(1, 26):
            jd = jd_from_calendar(2026, 8, day + 0.0)
            earth = planet_heliocentric(jd, "earth")
            for pos in MS.particle_positions(self.particles, jd):
                d = _dist(pos, earth)
                if best is None or d < best:
                    best = d
        self.assertLess(best, 0.4, f"мин. сближение с Землёй {best} а.е.")

    def test_particles_are_bound(self):
        for p in self.particles:
            self.assertLess(p.e, 1.0)
            self.assertGreaterEqual(p.e, 0.0)

    def test_perihelion_preserved(self):
        """Дисперсия в (a, q): перигелии частиц близки к родительскому q.

        Регрессия граблей 2026-12-31: абсолютная дисперсия e
        схлопывала q высокоэксцентриситетных потоков до 0.13 а.е.
        """
        q0 = self.perseids.orbit.q
        for p in self.particles:
            self.assertLess(abs(p.q - q0) / q0, 0.05,
                            "q частицы слишком далеко от родительского")


class TestSampling(unittest.TestCase):
    def setUp(self):
        showers = MS.load_showers()
        self.orbit = next(s for s in showers if s.iau_number == 7).orbit

    def test_count_and_determinism(self):
        ps1 = MS.sample_particles(self.orbit, 100, seed=7)
        ps2 = MS.sample_particles(self.orbit, 100, seed=7)
        ps3 = MS.sample_particles(self.orbit, 100, seed=8)
        self.assertEqual(len(ps1), 100)
        self.assertEqual(ps1, ps2, "один seed — идентичные частицы")
        self.assertNotEqual(ps1, ps3, "разный seed — другие частицы")

    def test_stratified_phases(self):
        """Стратификация: 360 частиц дают 360 различных фаз (без скученностей)."""
        ps = MS.sample_particles(self.orbit, 360, MS.StreamSpread(a_rel=0.0),
                                 seed=0)
        positions = MS.particle_positions(ps, self.orbit.tp_jd + 100.0)
        unique = {tuple(round(c, 6) for c in p) for p in positions}
        self.assertEqual(len(unique), 360, "все фазы различны")

    def test_phase_mixing_spreads_stream(self):
        """a_rel > 0 → разброс периодов растёт со временем (phase mixing)."""
        spread = MS.StreamSpread(a_rel=0.05)
        ps = MS.sample_particles(self.orbit, 500, spread, seed=1)
        periods = [2.0 * math.pi * abs(p.a) ** 1.5 / K_GAUSS for p in ps]
        self.assertGreater(max(periods) - min(periods), 0.1)
        # Нулевая дисперсия a → все периоды одинаковы
        ps0 = MS.sample_particles(self.orbit, 50,
                                  MS.StreamSpread(a_rel=0.0), seed=1)
        p0 = [2.0 * math.pi * abs(p.a) ** 1.5 / K_GAUSS for p in ps0]
        self.assertLess(max(p0) - min(p0), 1e-9)

    def test_empty_stream(self):
        self.assertEqual(MS.sample_particles(self.orbit, 0), [])


class TestSceneTransform(unittest.TestCase):
    def test_to_scene_identity_rotation(self):
        got = MS.to_scene((1.0, 2.0, 3.0), 0.2)
        self.assertAlmostEqual(got[0], 1.0, places=12)
        self.assertAlmostEqual(got[1], 2.0, places=12)
        self.assertAlmostEqual(got[2], 0.6, places=12)

    def test_rotation_matrix_matches_solar_formula(self):
        """Rx(−ε): та же формула, что solar_get_ecliptic_rotation_matrix."""
        m = MS.ecliptic_rotation_matrix()
        obliq = math.radians(MS.OBLIQUITY_DEG)
        expected = (1, 0, 0, 0, math.cos(-obliq), -math.sin(-obliq),
                    0, math.sin(-obliq), math.cos(-obliq))
        for got, exp in zip(m, expected):
            self.assertAlmostEqual(got, exp, places=12)

    def test_rotation_preserves_length(self):
        pos = (1.3, -2.7, 0.9)
        rot = MS.rotate_ecliptic(pos, MS.ecliptic_rotation_matrix())
        self.assertAlmostEqual(_dist(pos, (0, 0, 0)), _dist(rot, (0, 0, 0)),
                               places=12)


class TestStreamStateConstructible(unittest.TestCase):
    """Регрессия боевого бага 2027-01-01: поле dataclass БЕЗ аннотации
    в теле class = обращение к имени → NameError при импорте модуля
    ('name "mesh" is not defined' в register()). py_compile такой баг
    пропускает; тест исполняет тело класса _StreamState из meteors.py
    через AST (bpy не нужен) и конструирует экземпляр.
    """

    def test_stream_state_class_body_executes(self):
        import ast
        import pathlib
        from dataclasses import dataclass

        src = (pathlib.Path(MS._REPO_ROOT) / "meteors" / "meteors.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(src)
        node = next(
            n for n in tree.body
            if isinstance(n, ast.ClassDef) and n.name == "_StreamState"
        )
        mod = ast.Module(body=[node], type_ignores=[])
        ns: dict = {"dataclass": dataclass}
        exec(compile(mod, "<stream_state>", "exec"), ns)  # NameError здесь
        state = ns["_StreamState"](
            particles=[], epoch_jd=0.0, days_per_frame=1.0,
            z_scale=0.2, rot=None, mesh_name="",
        )
        self.assertEqual(state.days_per_frame, 1.0)
        self.assertEqual(state.z_scale, 0.2)


if __name__ == "__main__":
    unittest.main()