import os
import re
import subprocess
import sys
import argparse

sys.stdout.reconfigure(encoding='utf-8')

def get_video_duration(file_path):
    cmd = [
        "ffprobe", 
        "-v", "error", 
        "-show_entries", "format=duration", 
        "-of", "default=noprint_wrappers=1:nokey=1", 
        file_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return float(result.stdout.strip())
    except Exception as e:
        return 0.0

def format_duration(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    else:
        return f"{minutes:02d}:{secs:02d}"

def main():
    parser = argparse.ArgumentParser(description="Calculate video durations in numbered folders.")
    parser.add_argument("--dir", "-d", default=".", help="Base directory of the video folders.")
    args = parser.parse_args()
    
    base_dir = os.path.abspath(args.dir)
    if not os.path.exists(base_dir):
        print(f"Error: Directory '{base_dir}' does not exist.")
        sys.exit(1)
        
    # Find folders starting with digits
    folders = []
    try:
        for entry in os.scandir(base_dir):
            if entry.is_dir() and re.match(r"^\d+", entry.name):
                folders.append(entry.name)
    except Exception as e:
        print(f"Error reading directory '{base_dir}': {e}")
        sys.exit(1)
        
    # Sort folders naturally
    folders.sort()
    
    if not folders:
        print(f"No folders starting with numbers found in '{base_dir}'.")
        sys.exit(0)
        
    episode_stats = []
    device_stats = {
        "GoPro": {"count": 0, "duration": 0.0},
        "Phone": {"count": 0, "duration": 0.0},
        "Other": {"count": 0, "duration": 0.0}
    }
    
    total_all_duration = 0.0
    total_all_count = 0
    
    for folder in folders:
        folder_path = os.path.join(base_dir, folder)
        folder_duration = 0.0
        video_count = 0
        
        try:
            files = [f for f in os.listdir(folder_path) if f.lower().endswith(('.mp4', '.mov', '.avi', '.mkv'))]
        except Exception as e:
            continue
            
        for filename in files:
            file_path = os.path.join(folder_path, filename)
            duration = get_video_duration(file_path)
            
            if duration > 0:
                folder_duration += duration
                video_count += 1
                total_all_count += 1
                
                # Determine device
                name_lower = filename.lower()
                if name_lower.startswith("gx") or name_lower.startswith("gopr"):
                    device_stats["GoPro"]["count"] += 1
                    device_stats["GoPro"]["duration"] += duration
                elif re.match(r"^\d{8}_\d{6}", filename):  # e.g., 20260101_120000.mp4
                    device_stats["Phone"]["count"] += 1
                    device_stats["Phone"]["duration"] += duration
                else:
                    device_stats["Other"]["count"] += 1
                    device_stats["Other"]["duration"] += duration
                    
        episode_stats.append({
            "episode": folder,
            "count": video_count,
            "duration": folder_duration
        })
        total_all_duration += folder_duration
        
    # Generate Markdown Report
    report = []
    report.append("### Отчёт по длительности исходных видеофайлов\n")
    report.append("#### 1. Отчёт по эпизодам (папкам)\n")
    report.append("| Эпизод (Папка) | Кол-во видео | Длительность | Секунды |")
    report.append("| :--- | :---: | :---: | :---: |")
    
    for ep in episode_stats:
        formatted = format_duration(ep["duration"])
        report.append(f"| **{ep['episode']}** | {ep['count']} | {formatted} | {ep['duration']:.2f} сек |")
        
    formatted_total = format_duration(total_all_duration)
    report.append(f"| **ОБЩИЙ ИТОГ** | **{total_all_count}** | **{formatted_total}** | **{total_all_duration:.2f} сек** |\n")
    
    report.append("#### 2. Отчёт в разрезе устройств\n")
    for dev, stats in device_stats.items():
        if stats["count"] > 0:
            formatted = format_duration(stats["duration"])
            device_label = "GoPro" if dev == "GoPro" else ("Телефон" if dev == "Phone" else "Другие устройства")
            report.append(f"* **{device_label}**: {stats['count']} видео, длительность: {formatted} ({stats['duration']:.2f} сек)")
            
    print("\n".join(report))

if __name__ == "__main__":
    main()
