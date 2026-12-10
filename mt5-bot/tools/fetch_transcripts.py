"""Kendi bilgisayarında çalıştır (YouTube'a girişli tarayıcın varsa --browser ver).
    pip install yt-dlp
    python tools/fetch_transcripts.py --browser chrome
Altyazıları videolar/ altına .srt olarak indirir; sonra Claude'a "videolar/ klasörünü oku" de."""
import argparse
import subprocess
import sys

PLAYLISTS = [
    "https://www.youtube.com/playlist?list=PLI6WlRvF6Pu-KhvaGNDzkqelBFpJhDtKo",  # İleri Seviye ICT / Price Action
    "https://www.youtube.com/playlist?list=PLI6WlRvF6Pu8ZHocRh3SPRplBcrBiKSbO",  # ICT/SMC Konseptleri
]
ap = argparse.ArgumentParser()
ap.add_argument("--browser", help="chrome | firefox | edge | safari (kendi oturumunu kullanır)")
a = ap.parse_args()
for i, url in enumerate(PLAYLISTS, 1):
    cmd = [sys.executable, "-m", "yt_dlp", "--skip-download", "--write-subs", "--write-auto-subs",
           "--sub-langs", "tr,en", "--convert-subs", "srt", "--ignore-errors",
           "-o", f"videolar/pl{i}_%(playlist_index)02d_%(id)s_%(title).60s", url]
    if a.browser:
        cmd[3:3] = ["--cookies-from-browser", a.browser]
    subprocess.run(cmd)
