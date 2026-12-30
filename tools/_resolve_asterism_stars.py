"""Одноразовый скрипт: резолв HR-номеров звёзд стартового набора астеризмов.

V/50 не содержит собственных имён (Name = флаги BSC), поэтому резолв по
координатам (J2000, approximate позиции известных звёзд) +nearest-neighbor.
"""
import json
import math
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

stars = json.load(open('data/stars/bsc.json'))['stars']

# (имя, RA°, Dec°) — J2000, округлённо до ~0.1°
TARGETS = [
    # Ковш (Большая Медведица)
    ('Dubhe',   166.99,  61.75),
    ('Merak',   165.46,  56.38),
    ('Phecda',  178.46,  53.69),
    ('Megrez',  183.86,  57.03),
    ('Alioth',  193.51,  55.96),
    ('Mizar',   200.98,  54.93),
    ('Alkaid',  206.89,  49.31),
    # Пояс Ориона
    ('Alnitak',  85.19,  -1.94),
    ('Alnilam',  84.05,  -1.20),
    ('Mintaka',  83.00,  -0.30),
    # Южный Крест
    ('Acrux',   186.65, -63.10),
    ('Mimosa',  191.93, -59.69),
    ('Gacrux',  187.79, -57.11),
    ('Delta Cru', 186.65, -58.75),
    # Треугольник (Денеб–Вега–Альтайр)
    ('Vega',    279.23,  38.78),
    ('Deneb',   310.36,  45.28),
    ('Altair',  297.70,   8.87),
]


def angular_sep(ra1, dec1, ra2, dec2):
    return math.degrees(math.acos(max(-1.0, min(1.0,
        math.sin(math.radians(dec1)) * math.sin(math.radians(dec2)) +
        math.cos(math.radians(dec1)) * math.cos(math.radians(dec2)) *
        math.cos(math.radians(ra1 - ra2))))))


for name, ra, dec in TARGETS:
    best = min(stars, key=lambda s: angular_sep(ra, dec, s['ra_deg'], s['dec_deg']))
    d = angular_sep(ra, dec, best['ra_deg'], best['dec_deg'])
    flag = 'OK' if d < 0.3 else '!! ПРОВЕРИТЬ'
    print(f"{name:10s} -> HR {best['hr']:5d}  sep={d:.3f}°  vmag={best['vmag']:5.2f}  {flag}")