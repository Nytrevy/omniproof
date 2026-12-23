"""ask.py: send the user one message (stdin or argument) and print the reply."""
import sys,time,uuid
from pathlib import Path
box=Path(__file__).resolve().parent/"mail"; sys.stdin.reconfigure(encoding="utf-8",errors="replace"); sys.stdout.reconfigure(encoding="utf-8")
m=" ".join(sys.argv[1:]) or sys.stdin.read()
if not m.strip(): sys.exit("empty message")
i=uuid.uuid4().hex[:8]; (box/f"{i}.tmp").write_text(m,encoding="utf-8"); (box/f"{i}.tmp").rename(box/f"{i}.q")
for _ in range(400):
    if (box/f"{i}.a").exists(): time.sleep(.2); print((box/f"{i}.a").read_text(encoding="utf-8")); sys.exit()
    time.sleep(.5)
sys.exit("the user did not answer")
