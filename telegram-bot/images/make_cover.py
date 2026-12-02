from pathlib import Path

from PIL import Image

SRC = Path(
    r"C:\Users\Acer\.cache\opencode\browser-exports\8dc080848a7e3975aeba91508f8fc41ff4ff9ccfa5cea817a16abd38237330cf"
    r"\0450a306-70f6-45fa-a865-cf9699dcb461\0\screenshot.jpeg"
)
OUT = Path(r"C:\Users\Acer\work\portfolio\telegram-bot\images")

im = Image.open(SRC)
print("source:", im.size)
target = im.crop((0, 0, min(1200, im.width), min(748, im.height)))
if target.size != (1200, 748):
    target = target.resize((1200, 748), Image.LANCZOS)
target.save(OUT / "00-oblozhka.jpg", quality=92)
print("saved:", target.size)
