from pathlib import Path

from PIL import Image

COVER = Path(
    r"C:\Users\Acer\.cache\opencode\browser-exports\8dc080848a7e3975aeba91508f8fc41ff4ff9ccfa5cea817a16abd38237330cf"
    r"\d768d50b-8bf1-49a8-8f91-1816d0003407\0\screenshot.jpeg"
)
OUT = Path(r"C:\Users\Acer\work\portfolio\parser-demo\images")

im = Image.open(COVER)
print("cover source:", im.size)
cropped = im.crop((0, 0, im.width, int(im.height * 0.891)))
width = 1200
height = round(cropped.height * width / cropped.width)
cropped = cropped.resize((width, height), Image.LANCZOS)
cropped.save(OUT / "00-oblozhka.jpg", quality=92)
print("cover saved:", cropped.size)

report = Image.open(OUT / "01-otchet.jpg")
print("report source:", report.size)
report = report.crop((0, 0, min(1200, report.width), report.height))
report.save(OUT / "01-otchet.jpg", quality=92)
print("report saved:", report.size)
