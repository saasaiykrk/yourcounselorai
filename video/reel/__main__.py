"""Command line: python -m video.reel <video> <job folder> [--model small] [--language en]"""
import argparse
import json

from .pipeline import run
from .transcribe import FasterWhisper

p = argparse.ArgumentParser(prog="python -m video.reel")
p.add_argument("video")
p.add_argument("job")
p.add_argument("--model", default="small")
p.add_argument("--language", default=None)
p.add_argument("--mode", choices=["edited", "full"], default="edited")
a = p.parse_args()
print(json.dumps(run(a.video, a.job, FasterWhisper(a.model), language=a.language, mode=a.mode), indent=2))
