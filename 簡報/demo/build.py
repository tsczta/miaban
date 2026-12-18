import sys, json, re, subprocess, wave, shutil, sys
from pathlib import Path
FF = r"C:\Users\kaihu\AppData\Local\Temp\claude\ffvenv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe"
SRC = r"C:\Users\kaihu\OneDrive\Videos\螢幕錄製內容\螢幕錄製 2026-12-18 170151.mp4"
W = Path(r"C:\Users\kaihu\AppData\Local\Temp\claude\demo"); WAV = W / "wav"; SEG = W / "seg"; SEG.mkdir(exist_ok=True)
OUT = Path(__file__).parent
REUSE = "--reuse" in sys.argv
PAD = 0.6
INTRO, OUTRO = 3.5, 5.0
OV = W / "ov"
CROPS = {"cat": "crop=1290:726:1264:800", "full": "crop=2098:1180:456:250", "img": "crop=1900:1069:640:190"}
def run(*a): subprocess.run(a, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
scenes = json.load(open(OUT / "scenes.json", encoding="utf8"))
t = INTRO; srt = []; segs = []; ass_ev = []
def clauses(text):
    parts = [p for p in re.findall(r"[^，。：；？、]+[，。：；？、]?", text) if p.strip()]
    out = []
    for p in parts:
        if out and len(out[-1]) + len(p) <= 20: out[-1] += p
        else: out.append(p)
    return [c.strip("，。：；？、 ") for c in out]
def ts(x):
    h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
for sc in scenes:
    w = wave.open(str(WAV / f"{sc['id']}.wav")); nar = w.getnframes() / w.getframerate()
    a, b = sc["src"]; L = b - a
    D = nar + PAD
    D = max(D, L / sc.get("maxspeed", 99))
    speed = max(L / D, 1.0)
    shown = L / speed                         # 畫面實際長度（速度 ≥1 時 = D；來源太短就停格補到 D）
    vf = f"{CROPS[sc['crop']]},scale=1920:1080:flags=lanczos,setpts=PTS/{speed:.4f},fps=30,tpad=stop_mode=clone:stop_duration={max(D-shown,0):.3f}"
    seg = SEG / f"{sc['id']}.mp4"
    if REUSE and seg.exists():
        pass
    else:
      run(FF, "-y", "-ss", str(a), "-t", str(L), "-i", SRC, "-i", str(WAV / f"{sc['id']}.wav"),
        "-loop", "1", "-framerate", "30", "-i", str(OV / f"tag_{sc['id']}.png"),
        "-filter_complex", f"[0:v]{vf}[v0];[2:v]format=rgba,fade=t=in:st=0.5:d=0.4:alpha=1[tg];[v0][tg]overlay=0:0:format=auto,fade=t=in:st=0:d=0.25[v];[0:a]atempo={speed:.4f},volume=11dB,aresample=48000[fx];[1:a]adelay=300|300,aresample=48000[nar];[fx][nar]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95,apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{D:.3f}", "-c:v", "libx264", "-crf", "20", "-preset", "fast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ac", "2", str(seg))
    segs.append(seg)
    cl = clauses(sc["text"]); total = sum(len(c) for c in cl); cur = t + 0.3
    for c in cl:
        d = nar * len(c) / total
        srt.append((cur, cur + d, c)); ass_ev.append((cur, cur + d, c, {"cat": "Top", "img": "Right"}.get(sc["crop"], "Bottom"))); cur += d
    print(sc["id"], f"speed {speed:.2f}x  dur {D:.1f}s", flush=True)
    t += D
(OUT / "字幕.srt").write_text("\n".join(f"{i}\n{ts(s)} --> {ts(e)}\n{c}\n" for i, (s, e, c) in enumerate(srt, 1)), encoding="utf8")
def card(name, dur):
    out = SEG / f"{name}.mp4"
    run(FF, "-y", "-loop", "1", "-framerate", "30", "-t", str(dur), "-i", str(OV / f"{name}.png"),
        "-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=48000:cl=stereo",
        "-vf", f"fade=t=in:st=0:d=0.5,fade=t=out:st={dur-0.5}:d=0.5,format=yuv420p", "-c:v", "libx264", "-crf", "20", "-preset", "fast",
        "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-shortest", str(out))
    return out
intro_seg = card("intro", INTRO); outro_seg = card("outro", OUTRO)
segs = [intro_seg] + segs + [outro_seg]; t += OUTRO
lst = W / "list.txt"; lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in segs), encoding="utf8")
raw = W / "concat.mp4"; run(FF, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(raw))
shutil.copy(OUT / "字幕.srt", W / "sub.srt"); shutil.copy(r"C:\Windows\Fonts\msjh.ttc", W / "msjh.ttc")
def at(x):
    return f"{int(x//3600)}:{int(x%3600//60):02d}:{x%60:05.2f}"
hdr = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Bottom,Microsoft JhengHei,50,&H00FFFFFF,&H00FFFFFF,&H00201010,&H00000000,1,0,0,0,100,100,0,0,1,4,0,2,60,60,50,1
Style: Right,Microsoft JhengHei,50,&H00FFFFFF,&H00FFFFFF,&H00201010,&H00000000,1,0,0,0,100,100,0,0,1,4,0,6,60,60,50,1
Style: Top,Microsoft JhengHei,50,&H00FFFFFF,&H00FFFFFF,&H00201010,&H00000000,1,0,0,0,100,100,0,0,1,4,0,8,60,60,50,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
(W / "sub.ass").write_text(hdr + "\n".join(f"Dialogue: 0,{at(s)},{at(e)},{st},,0,0,0,,{c}" for s, e, c, st in ass_ev), encoding="utf8")
final = W / "final.mp4"
style = "FontName=Microsoft JhengHei,FontSize=40,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00201010,BorderStyle=1,Outline=3,Shadow=0,MarginV=36,Alignment=2"
subprocess.run([FF, "-y", "-i", "concat.mp4", "-loop", "1", "-framerate", "30", "-i", str(OV / "bar.png"),
                "-filter_complex", f"[0:v][1:v]overlay=x='-w+W*(t-{INTRO})/({t-INTRO-OUTRO})':y=H-10:enable='between(t,{INTRO},{t-OUTRO})':shortest=1,ass=sub.ass:fontsdir=.[v]",
                "-map", "[v]", "-map", "0:a",
                "-c:v", "libx264", "-crf", "20", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "copy", str(final)],
               cwd=W, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
print("total", f"{t:.1f}s ->", final)

try:
    shutil.copy(final, OUT / "喵伴_demo_新版.mp4"); print("已存到 喵伴_demo_新版.mp4")
except OSError:
    shutil.copy(final, OUT / "喵伴_demo_v3.mp4"); print("新版檔案被占用，已另存為 喵伴_demo_v3.mp4")
