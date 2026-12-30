"""Проверка HR-номеров стартового набора астеризмов по bsc.json."""
import json
import math
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

stars = {s['hr']: s for s in json.load(open('data/stars/bsc.json'))['stars']}


def sep(ra1, dec1, ra2, dec2):
    return math.degrees(math.acos(max(-1.0, min(1.0,
        math.sin(math.radians(dec1)) * math.sin(math.radians(dec2)) +
        math.cos(math.radians(dec1)) * math.cos(math.radians(dec2)) *
        math.cos(math.radians(ra1 - ra2))))))


def show(hr, note=''):
    s = stars.get(hr)
    if s is None:
        print(f"HR {hr}: НЕТ в bsc.json!")
        return
    print(f"HR {hr:5d} ra={s['ra_deg']:8.3f} dec={s['dec_deg']:8.3f} "
          f"vmag={s['vmag']:5.2f}  {note}")


# 1. Проверка по wiki-номерам + контрольные координаты
print('=== Проверка wiki-номеров ===')
show(4301, 'Dubhe? контроль (165.93, 61.75)')
print(f"   sep={sep(165.93, 61.75, stars[4301]['ra_deg'], stars[4301]['dec_deg']):.3f}°")
show(4656, 'Delta Cru? контроль (186.92, -58.75)')
print(f"   sep={sep(186.92, -58.75, stars[4656]['ra_deg'], stars[4656]['dec_deg']):.3f}°")

# 2. Nearest-neighbor с исправленными координатами
print('\n=== Nearest-neighbor (исправленные координаты) ===')
targets = [
    ('Dubhe', 165.93, 61.75),
    ('DeltaCru', 186.92, -58.75),
    # Большой квадрат Пегаса
    ('Alpheratz', 1.15, 29.09),    # alpha And (память: HR 15)
    ('Algenib', 3.30, 15.18),      # gamma Peg
    ('Markab', 346.19, 15.21),     # pi Peg
    ('Scheat', 345.97, 28.07),     # beta Peg
]
all_stars = list(stars.values())
for name, ra, dec in targets:
    best = min(all_stars, key=lambda s: sep(ra, dec, s['ra_deg'], s['dec_deg']))
    d = sep(ra, dec, best['ra_deg'], best['dec_deg'])
    print(f"{name:10s} -> HR {best['hr']:5d} sep={d:.3f}° vmag={best['vmag']:5.2f}"
          f"  {'OK' if d < 0.15 else '!! ПРОВЕРИТЬ'}")

# 3. Кросс-чек по lines.json: фигурные HR должны совпадать
print('\n=== Кросс-чек с lines.json ===')
lines = json.load(open('data/constellations/lines.json'))
confs = lines.get('constellations', lines)
for con in ('UMa', 'Ori', 'Crux', 'Peg'):
    figure = confs[con]
    hrs = sorted({hr for poly in figure for hr in poly})
    print(f"{con}: {hrs}")