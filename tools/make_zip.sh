#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Сборка zip-архива расширения Cosmos для «Install from Disk».
#
# Исключения (в zip не попадают):
#   - .git/                — история репозитория;
#   - __pycache__/ и *.pyc — байт-код;
#   - tests/               — юнит-тесты (в рантайме расширения не нужны);
#   - DEV.md               — внутренние заметки разработки (gitignored).
#
# Структура архива: blender_manifest.toml КОРНЕМ архива (требование
# системы расширений Blender 5.3 — см. DEV.md «Грабли»).
#
# Запуск из корня репозитория (или из любого места — пути абсолютные):
#
#     tools/make_zip.sh                # -> ../blender-skysphere.zip
#     tools/make_zip.sh /path/out.zip  # свой путь результата
#
# Результат перезаписывается; в конце печатается версия из манифеста,
# число файлов и проверка расположения манифеста.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$(dirname "$REPO_ROOT")/blender-skysphere.zip}"
MANIFEST="$REPO_ROOT/blender_manifest.toml"

if [[ ! -f "$MANIFEST" ]]; then
    echo "❌ blender_manifest.toml не найден в $REPO_ROOT" >&2
    exit 1
fi

VERSION="$(grep -m1 '^version' "$MANIFEST" | sed 's/.*=\s*"\(.*\)"/\1/')"

echo "Сборка расширения cosmos v${VERSION}"
echo "  репозиторий: $REPO_ROOT"
echo "  результат:    $OUT"

rm -f "$OUT"
cd "$REPO_ROOT"
zip -q -r "$OUT" . \
    -x ".git/*" \
    -x "*__pycache__/*" \
    -x "*.pyc" \
    -x "tests/*" \
    -x "DEV.md" \
    -x "*.zip"

# --- контроль результата ---
if ! unzip -l "$OUT" | grep -qE '\sblender_manifest\.toml\s*$'; then
    echo "❌ blender_manifest.toml НЕ в корне архива — установка не сработает" >&2
    exit 1
fi

FILE_COUNT="$(unzip -l "$OUT" | tail -1 | awk '{print $2}')"
SIZE="$(du -h "$OUT" | cut -f1)"

# страховка от просочившихся исключений
LEAKED="$(unzip -l "$OUT" | grep -E '\.git/|__pycache__|\.pyc|DEV\.md|tests/' || true)"
if [[ -n "$LEAKED" ]]; then
    echo "❌ в архив попали исключаемые файлы:" >&2
    echo "$LEAKED" >&2
    exit 1
fi

echo "✅ готово: $FILE_COUNT файлов, $SIZE"
echo "   Установка: Preferences → Get Extensions → Install from Disk → $OUT"