"""Record the demo video: drives Edge (headless, DevTools protocol) through the real app and encodes an MP4.

python scripts/record_demo.py <base_url> <email> <password> <out.mp4>
"""
import base64, json, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.request

import websocket

BASE, EMAIL, PW, OUT = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3], sys.argv[4]
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
FPS = 8
frames = pathlib.Path(tempfile.mkdtemp(prefix="rk_frames_"))
prof = tempfile.mkdtemp(prefix="rk_prof_")
proc = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--remote-debugging-port=9333",
                         f"--user-data-dir={prof}", "--window-size=1440,900", "--force-device-scale-factor=1", "about:blank"])
for _ in range(50):
    try:
        tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json"))
        page = next(t for t in tabs if t["type"] == "page")
        break
    except Exception:
        time.sleep(0.3)
ws = websocket.create_connection(page["webSocketDebuggerUrl"], max_size=None)
mid = 0


def cdp(method, **params):
    global mid
    mid += 1
    ws.send(json.dumps({"id": mid, "method": method, "params": params}))
    while True:
        m = json.loads(ws.recv())
        if m.get("id") == mid:
            return m.get("result", {})


def js(expr):
    return cdp("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True).get("result", {}).get("value")


n = 0


def film(seconds, each=None):
    """Capture frames at FPS for `seconds`, calling each() before every frame."""
    global n
    for _ in range(int(seconds * FPS)):
        t = time.time()
        if each:
            each()
        data = cdp("Page.captureScreenshot", format="jpeg", quality=75)["data"]
        (frames / f"f_{n:05d}.jpg").write_bytes(base64.b64decode(data))
        n += 1
        time.sleep(max(0, 1 / FPS - (time.time() - t)))


def go(url, wait=2.0):
    cdp("Page.navigate", url=url)
    time.sleep(wait)


cdp("Page.enable")
cdp("Emulation.setDeviceMetricsOverride", width=1440, height=900, deviceScaleFactor=1, mobile=False)

# 1. Landing hero with the pixel field
go(BASE + "/", 0.3)
film(6)
# 2. Scroll through the landing page
height = js("document.documentElement.scrollHeight")
film(min(14, height / 90 / FPS), each=lambda: js("window.scrollBy(0, 90)"))
# 3. The live matcher: type an invoice number
js("document.getElementById('inv').scrollIntoView({block:'center'})")
film(1)
for text in ["N", "NP", "NP-", "NP-1", "NP-11", "NP-118", "NP-1182"]:
    js(f"(()=>{{const i=document.getElementById('inv'); i.value={json.dumps(text)}; i.dispatchEvent(new Event('input'));}})()")
    film(0.3)
film(2.5)
# 4. Sign in with email
go(BASE + "/login?next=/app%3Fdemo%3D1", 2.5)
film(1.5)
js(f"document.getElementById('email').value={json.dumps(EMAIL)}")
film(0.6)
js(f"document.getElementById('password').value={json.dumps(PW)}")
film(0.8)
js("document.getElementById('submit').click()")
# 5. The live run on the dashboard (auto-starts with ?demo=1)
film(4)
deadline = time.time() + 75
while time.time() < deadline and not js("!document.getElementById('results').hidden"):
    film(1)
film(3)
# 6. Results: KPIs, briefing, table, vendor queue, approve
for _ in range(4):
    film(1.6, each=lambda: js("window.scrollBy(0, 70)"))
film(2)
js("document.getElementById('vendors-title').scrollIntoView({block:'start'})")
film(3)
js("document.querySelector('.lang button[data-l=\"en\"]')?.click()")
film(6)
js("document.getElementById('approveV')?.click()")
film(3)
js("document.getElementById('audit-title').scrollIntoView({block:'center'})")
film(4)

ws.close()
proc.terminate()
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(frames / "f_%05d.jpg"),
                "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-movflags", "+faststart", OUT], check=True)
shutil.rmtree(frames, ignore_errors=True)
shutil.rmtree(prof, ignore_errors=True)
print(OUT, n, "frames", round(n / FPS, 1), "s")
