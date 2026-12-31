# SPDX-License-Identifier: GPL-3.0-or-later
"""Статическая защита bpy-модулей от опечаток в именах.

bpy-модули (anim/, gen/, nodes/, ui/) нельзя импортировать в юнит-тестах
(нет bpy в песочнице), а класс багов «константу переименовали в одном
 module, старый Name остался в другом» (реальный баг этапа 5:
PLANET_OBJECT_PREFIX vs PLANETS_OBJECT_PREFIX — NameError убивал
frame-хэндлер планет/Луны/Солнца) юнит-тестами не ловится.

Два статических Checks:
  1. все ALL-CAPS Name-ссылки в bpy-модулях определены (imports /
     присваивания / def / class / аргументы) — ловит опечатки-NameError;
  2. имена объектов-констант согласованы между gen/ (создание) и
     anim/ (обновление) — ловит рассинхрон при переименовании.
"""

import ast
import builtins
import pathlib
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent

BPMODULES = [
    "anim/__init__.py",
    "ui/__init__.py",
    "gen/__init__.py",
    "gen/sun.py",
    "gen/planets.py",
    "gen/moon.py",
    "gen/starfield.py",
    "gen/constellations.py",
    "gen/asterisms.py",
    "gen/sky_layers.py",
    "gen/materials.py",
    "nodes/nss_stars.py",
    "nodes/nss_constlines.py",
    "nodes/nss_astelines.py",
    "nodes/nss_dashline.py",
    "nodes/nss_horizon.py",
    "nodes/nss_planets.py",
    "nodes/nss_moon.py",
    "nodes/nss_meteors.py",
    "meteors/meteors.py",
]


def _module_defined_names(tree: ast.Module) -> set[str]:
    """Имена, которые могут быть разрешены в модуле (грубо, но полно)."""
    defined = set(dir(builtins))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            defined.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                defined.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                               ast.ClassDef)):
            defined.add(node.name)
        elif isinstance(node, ast.arg):
            defined.add(node.arg)
    return defined


def _module_constant_strings(path: pathlib.Path) -> dict[str, str]:
    """Модульные константы {ИМЯ: строковое значение} из ast."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for node in tree.body:
        if (isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    out[target.id] = node.value.value
    return out


class TestNoUndefinedModuleConstants(unittest.TestCase):
    def test_all_caps_names_are_defined(self):
        for rel in BPMODULES:
            path = REPO_ROOT / rel
            self.assertTrue(path.exists(), f"нет файла {rel}")
            tree = ast.parse(path.read_text(encoding="utf-8"))
            defined = _module_defined_names(tree)
            used = {
                node.id for node in ast.walk(tree)
                if isinstance(node, ast.Name)
                and isinstance(node.ctx, ast.Load)
            }
            undefined = {u for u in used if u.isupper() and u not in defined}
            self.assertEqual(
                undefined, set(),
                f"{rel}: не определены ALL-CAPS имена {sorted(undefined)}",
            )


class TestObjectNameConsistency(unittest.TestCase):
    """gen/ создаёт объекты с одними именами, anim/ ищет другие — баг."""

    def test_planets_prefix_matches(self):
        gen = _module_constant_strings(REPO_ROOT / "gen/planets.py")
        anim = _module_constant_strings(REPO_ROOT / "anim/__init__.py")
        self.assertEqual(
            anim["PLANETS_OBJECT_PREFIX"], gen["OBJECT_NAME_PREFIX"],
            "префикс объектов планет разошёлся между gen/ и anim/",
        )

    def test_moon_name_matches(self):
        gen = _module_constant_strings(REPO_ROOT / "gen/moon.py")
        anim = _module_constant_strings(REPO_ROOT / "anim/__init__.py")
        self.assertEqual(anim["MOON_OBJECT_NAME"], gen["OBJECT_NAME"])
        self.assertEqual(anim["MOON_MATERIAL_NAME"], gen["MATERIAL_NAME"])

    def test_sun_name_matches(self):
        gen = _module_constant_strings(REPO_ROOT / "gen/sun.py")
        anim = _module_constant_strings(REPO_ROOT / "anim/__init__.py")
        self.assertEqual(anim["SUN_OBJECT_NAME"], gen["OBJECT_NAME"])


if __name__ == "__main__":
    unittest.main()