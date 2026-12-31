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

Нужен [Node.js](https://nodejs.org). Установщик [`skills`](https://github.com/vercel-labs/skills) спросит, для каких агентов ставить навыки:

```bash
npx skills add selesnow/claude-video-skills -g
```

Все навыки сразу для Claude Code, Codex и Cursor, без вопросов:

```bash
npx skills add selesnow/claude-video-skills -g -a claude-code codex cursor -s "*" -y
```

Только один навык:

```bash
npx skills add selesnow/claude-video-skills -g -s travel-video-editing
```

Ключ `-g` ставит навыки для всех проектов; без него они попадут только в текущую папку. Обновить: `npx skills update -g`. Без Node.js: скопируйте папки из `skills/` в `~/.claude/skills/` (или в папку навыков вашего агента).

Ставьте все вместе: сборка эпизода использует навыки монтажа и цвета.

Нужны Python 3.10+, ffmpeg, `pip install numpy pillow faster-whisper`. Для Notion задайте `NOTION_TOKEN` и `NOTION_PARENT_PAGE`. MCP-сервер Premiere Pro необязателен.

## Под себя

Заполните `travel-video-script/references/voice.md` и `travel-video-editing/references/author-style.md`.
