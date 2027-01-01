"""Junta as cenas: /trabalho/cenas/N/{final.mp4,narracao.wav,falas.json} -> video.mp4 + video.vtt."""
import json
import subprocess
import sys
from pathlib import Path

T = Path("/trabalho")
W, H, FPS = {"l": (854, 480, 15), "m": (1280, 720, 30), "h": (1920, 1080, 60)}[sys.argv[1]]


def rodar(*c):
    r = subprocess.run(c, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-1500:])
    return r.stdout


def duracao(p):
    return float(rodar("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)))


def hora(s, sep):
    ms = round(s * 1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}{sep}{ms%1000:03}"


t, legendas, lista = 0.0, [], []
for d in sorted((p for p in (T / "cenas").iterdir() if p.is_dir()), key=lambda p: int(p.name)):
    v, a = d / "final.mp4", d / "narracao.wav"
    alvo = round(max(duracao(v), duracao(a)) + 0.3, 3)
    parte = f"/tmp/{d.name}.mp4"
    rodar("ffmpeg", "-v", "error", "-y", "-i", str(v), "-i", str(a), "-filter_complex",
          f"[0:v]scale={W}:{H},fps={FPS},tpad=stop_mode=clone:stop_duration={alvo},format=yuv420p[v];"
          f"[1:a]aresample=48000,apad[a]", "-map", "[v]", "-map", "[a]", "-t", str(alvo),
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-b:a", "160k", "-ac", "2", parte)
    lista.append(f"file '{parte}'")
    for f in json.loads((d / "falas.json").read_text()):
        legendas.append((t + f["inicio"], t + f["fim"], f["texto"]))
    t += duracao(parte)
Path("/tmp/lista.txt").write_text("\n".join(lista))
for ext, sep, cab in (("srt", ",", ""), ("vtt", ".", "WEBVTT\n\n")):
    (T / f"video.{ext}").write_text(cab + "\n".join(
        f"{i}\n{hora(a, sep)} --> {hora(b, sep)}\n{x}\n" for i, (a, b, x) in enumerate(legendas, 1)))
rodar("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "/tmp/lista.txt", "-i", str(T / "video.srt"),
      "-map", "0:v", "-map", "0:a", "-map", "1", "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000",
      "-c:a", "aac", "-b:a", "160k", "-c:s", "mov_text", "-metadata:s:s:0", "language=por",
      "-movflags", "+faststart", str(T / "video.mp4"))
print(json.dumps({"duracao": round(duracao(T / "video.mp4"), 2)}))
