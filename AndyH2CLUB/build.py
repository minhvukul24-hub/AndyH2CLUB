"""Đóng gói AndyH2CLUB.exe kèm FFmpeg và biểu tượng. Chạy trên Windows."""
import shutil, sys, os
from PIL import Image, ImageDraw
import PyInstaller.__main__

ffmpeg = shutil.which("ffmpeg")
if not ffmpeg: sys.exit("Chưa có ffmpeg.exe. Hãy chép vào thư mục này.")

logo = next((n for n in ("logo.jpg", "logo.jpeg", "logo.png") if os.path.exists(n)), None)
if logo:
    img = Image.open(logo).convert("RGBA")
    img = img.crop(img.convert("L").point(lambda v: 255 if v > 60 else 0).getbbox())
    side = max(img.size)
    square = Image.new("RGBA", (side, side), "black")
    square.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    img = square.resize((256, 256))
else:
    img = Image.new("RGBA", (256, 256))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, 255, 255), 56, fill="#17121f")
    for i, h in enumerate((70, 130, 180, 110, 60)):
        x = 38 + i * 39
        d.rounded_rectangle((x, 128 - h // 2, x + 24, 128 + h // 2), 12, fill="#ffb547")
img.save("icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])

args = ["andyh2club.py", "--name=AndyH2CLUB", "--onedir", "--windowed", "--noconfirm",
        "--icon=icon.ico", f"--add-data=icon.ico{os.pathsep}."]
args += [f"--add-binary={os.path.realpath(ffmpeg)}{os.pathsep}."]
if logo: args.append(f"--add-data={logo}{os.pathsep}.")
args += [f"--collect-all={m}" for m in ("customtkinter", "yt_dlp", "tkinterdnd2")]
args += [f"--exclude-module={m}" for m in ("librosa", "scipy", "numba", "llvmlite", "sklearn", "matplotlib")]
args += ["--recursive-copy-metadata=gdown", "--collect-all=gdown"]
PyInstaller.__main__.run(args)
print("\nXong: dist\\AndyH2CLUB\\AndyH2CLUB.exe")
