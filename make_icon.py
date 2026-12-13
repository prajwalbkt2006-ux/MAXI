from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = 256
image = Image.new("RGBA", (SIZE, SIZE))
pixels = image.load()
for y in range(SIZE):
    for x in range(SIZE):
        t = (x + y) / (2 * SIZE)
        pixels[x, y] = (int(53 + 55 * t), int(217 - 132 * t), int(255 - 10 * t), 255)

mask = Image.new("L", (SIZE, SIZE), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, SIZE - 1, SIZE - 1), radius=56, fill=255)
image.putalpha(mask)

try:
    font = ImageFont.truetype("arialbd.ttf", 170)
except OSError:
    font = ImageFont.load_default(size=170)
ImageDraw.Draw(image).text((SIZE / 2, SIZE / 2), "M", fill="white", font=font, anchor="mm")

out = Path(__file__).parent / "maxi.ico"
image.save(out, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("Saved", out)