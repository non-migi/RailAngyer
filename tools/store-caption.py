#!/usr/bin/env python3
"""ストアの絵に載せる言葉を1行で返す（見出し<TAB>補足）。

`make-store-slides.sh` から呼ぶ。フォルダ名はアプリ側の呼び名（`en`）、
`store-captions.json` の鍵は App Store 側の呼び名（`en-US`）なので、ここで直す。
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
name, locale = sys.argv[1], sys.argv[2]
captions = json.load(open(os.path.join(HERE, "store-captions.json"), encoding="utf-8"))
asc = {"en": "en-US", "de": "de-DE", "es": "es-ES", "fr": "fr-FR"}.get(locale, locale)
head, sub = (captions.get(name, {}).get(asc) or ["", ""])[:2]
print(f"{head}\t{sub}")
