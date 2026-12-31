---
name: video-duration-calculator
description: Use this skill whenever the user wants to calculate, sum up, or report video durations inside folders, especially for multi-episode directories or video project assets (GoPro, Samsung, etc.). It scans directories starting with numbers (episodes) and reads metadata using ffprobe to generate a comprehensive markdown duration report by folder and by device.
---

# Video Duration Calculator Skill

This skill calculates the total duration of video files (.mp4, .mov, etc.) across multiple episode/chapter directories (folders starting with numbers) and groups them by recording device.

## When to Trigger
- The user asks: "What is the total duration of my videos?"
- The user asks to: "Calculate video durations by folder/episode."
- The user asks to: "Get a report of recording times per device (e.g., GoPro vs. phone)."
- Any task requesting aggregating video metadata within a project workspace directory containing numbered subfolders.

## Quick Start
To use the bundled calculator script, run it in the project directory using Python:

```bash
python <skill_path>/scripts/calculate.py --dir <path_to_video_directory>
```

By default, the script will:
1. Scan the specified directory (or the current directory if omitted).
2. Filter for directories starting with a number (e.g., `00. Вступление`, `01. Дорога...`).
3. Query each video file's duration using `ffprobe`.
4. Classify files into device groups:
   - **GoPro**: File name starts with `GX` or `gx` or `GOPR`.
   - **Phone**: File name matches the date-time format (e.g., `20260101_120000.mp4`).
   - **Other**: Any other video files.
5. Print a beautifully formatted Markdown report summarizing total durations per folder and per device.

## Outputs and Verification
Always display the generated Markdown report directly in your response so the user gets a clean, professional, and readable overview of their footage.
