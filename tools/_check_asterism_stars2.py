"""Резолв HR-номеров новых астеризмов (этап 3f, расширение набора).

Источники подтверждения: nearest-neighbor по J2000-координатам,
флажки BSC в имени bsc.json ('42    Ori' и т.п.), vmag.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

stars = json.load(open('data/stars/bsc.json'))['stars']


def sep(ra1, dec1, ra2, dec2):
    return math.degrees(math.acos(max(-1.0, min(1.0,
        math.sin(math.radians(dec1)) * math.sin(math.radians(dec2)) +
        math.cos(math.radians(dec1)) * math.cos(math.radians(dec2)) *
        math.cos(math.radians(ra1 - ra2))))))


def nearest(name, ra, dec, expect_vmag=None):
    best = min(stars, key=lambda s: sep(ra, dec, s['ra_deg'], s['dec_deg']))
    d = sep(ra, dec, best['ra_deg'], best['dec_deg'])
    flag = 'OK' if d < 0.1 else '!!'
    vmag_note = ''
    if expect_vmag is not None:
        vmag_note = f" (ожидалось {expect_vmag})"
        if abs(best['vmag'] - expect_vmag) > 0.3:
            flag = '!!MAG'
    print(f"{name:14s} -> HR {best['hr']:5d} sep={d:.3f}° vmag={best['vmag']:5.2f}"
          f" name={best['name']!r}{vmag_note} {flag}")
    return best['hr']


def by_bsc_name(fragment):
    """Звёзды с флажком BSC, содержащим фрагмент (пробелы игнорируются)."""
    frag = fragment.replace(' ', '')
    out = []
    for s in stars:
        n = s['name'].replace(' ', '')
        if frag and frag in n:
            out.append(s)
    return out


print('=== Флажки BSC (проверка фластедеров/баверовских букв) ===')
for frag in ('42Ori', 'IotOri', 'TetOri', 'GamAqr', 'ZetAqr', 'EtaAqr',
             'PiAqr', 'EpsLeo', 'MuLeo', 'ZetLeo', 'GamLeo', 'EtaLeo',
             'AlpLeo'):
    hits = by_bsc_name(frag)
    for s in hits:
        print(f"  {frag:8s} -> HR {s['hr']:5d} ra={s['ra_deg']:8.3f} "
              f"dec={s['dec_deg']:8.3f} vmag={s['vmag']:5.2f} name={s['name']!r}")
    if not hits:
        print(f"  {frag:8s} -> нет")

print('\n=== Nearest-neighbor ===')
nearest('Sirius', 101.29, -16.72, -1.46)
nearest('Procyon', 114.83, 5.22, 0.38)
nearest('Betelgeuse', 88.79, 7.41, 0.5)
nearest('Pollux', 116.33, 28.03, 1.14)
nearest('Castor', 113.65, 31.89, 1.62)
nearest('Menkalinan', 89.88, 44.95, 1.9)
nearest('Capella', 79.17, 46.0, 0.08)
nearest('Aldebaran', 68.98, 16.51, 0.85)
nearest('Rigel', 78.63, -8.2, 0.13)
nearest('Arcturus', 213.92, 19.18, -0.04)
nearest('Spica', 201.3, -11.16, 0.98)
nearest('Denebola', 177.26, 14.57, 2.14)
nearest('IotaOri', 83.78, -5.99, 3.0)
nearest('ThetaOri', 83.82, -5.39, 5.1)
nearest('42Ori?', 83.0, -3.5, None)  # предположение: северный край меча
nearest('GammaAqr', 325.02, 13.55, 3.8)
nearest('ZetaAqr', 326.48, -0.02, 3.6)
nearest('EtaAqr', 326.0, 0.08, 4.0)
nearest('PiAqr', 341.86, -13.87, 4.6)
nearest('EpsilonLeo', 146.46, 23.76, 2.98)
nearest('MuLeo', 148.19, 26.0, 3.9)
nearest('ZetaLeo', 154.99, 25.99, 3.4)
nearest('GammaLeo', 151.83, 23.77, 2.37)
nearest('EtaLeo', 150.2, 23.42, 3.5)
nearest('AlphaLeo', 151.83, 23.77, 1.4)  # контроль: Regulus