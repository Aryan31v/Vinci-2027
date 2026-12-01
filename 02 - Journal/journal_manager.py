#!/usr/bin/env python3
"""
Vinci Journal Manager
─────────────────────
Automatically detects current IST date/time (UTC+5:30), ensures the monthly Markdown file
exists (e.g. 2026-12-December.md), and checks today's journal entry status.
"""

import os
from datetime import datetime, timezone, timedelta
from pathlib import Path

JOURNAL_DIR = Path("/mnt/sdcard/Download/AI/Vinci-2027/02 - Journal")

def get_ist_now():
    # IST is UTC+5:30
    ist_offset = timedelta(hours=5, minutes=30)
    ist_tz = timezone(ist_offset)
    return datetime.now(ist_tz)

def main():
    JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
    now = get_ist_now()
    
    month_filename = now.strftime("%Y-%m-%B.md") # e.g. 2026-12-December.md
    month_filepath = JOURNAL_DIR / month_filename
    
    month_name = now.strftime("%B %Y")
    month_emoji = "🎄" if now.month == 12 else "🗓️"
    
    # Check if monthly file exists, if not create it
    if not month_filepath.exists():
        header = f"# {month_emoji} {month_name}\n> *\"The trial of you vs you.\"*\n\n---\n\n"
        month_filepath.write_text(header, encoding="utf-8")
        print(f"Created new monthly journal file: {month_filename}")
    else:
        print(f"Monthly journal file exists: {month_filename}")

    today_str = now.strftime("📅 %A, %d %B %Y")
    content = month_filepath.read_text(encoding="utf-8")
    
    if today_str in content:
        print(f"Today's entry ({today_str}) is already present in the journal.")
    else:
        print(f"Today's entry ({today_str}) not found.")

if __name__ == "__main__":
    main()
