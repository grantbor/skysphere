# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry Nodes-группы, генерируемые программно (этап 3).

nss_stars — NSS_Stars: инстансинг звёздного поля; switch'ы в интерфейсе
группы: 'Main Only' (видимость) и 'Uniform Size' (Magnitude | Uniform
по весу vertex group 'Size').
nss_constlines — NSS_ConstLines: точечные линии созвездий (инстансы
иккосфер вдоль полилиний; пунктир отложен до эклиптики).
Дальше: billboard Луны.
"""