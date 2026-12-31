# Навыки Claude Code для тревел-видео

От идеи фильма до секвенции в Premiere Pro.

| Навык | Что делает |
|---|---|
| [travel-video-script](skills/travel-video-script/SKILL.md) | идея, структура, закадровый текст, страница в Notion |
| [travel-video-editing](skills/travel-video-editing/SKILL.md) | порядок кадров, крупности, длины, склейки, разбор секвенции |
| [travel-episode-assembly](skills/travel-episode-assembly/SKILL.md) | сборка эпизода по записанному голосу: цвет, звук, музыка, FCP XML, превью |
| [premiere-color-grading](skills/premiere-color-grading/SKILL.md) | цветокоррекция через собственные LUT |
| [video-duration-calculator](skills/video-duration-calculator/SKILL.md) | длительность исходников по эпизодам и устройствам |

## Установка

Скопируйте папки из `skills/` в `~/.claude/skills/`. Ставьте вместе: сборка эпизода использует навыки монтажа и цвета.

Нужны Python 3.10+, ffmpeg, `pip install numpy pillow faster-whisper`. Для Notion задайте `NOTION_TOKEN` и `NOTION_PARENT_PAGE`. MCP-сервер Premiere Pro необязателен.

## Под себя

Заполните `travel-video-script/references/voice.md` и `travel-video-editing/references/author-style.md`.
