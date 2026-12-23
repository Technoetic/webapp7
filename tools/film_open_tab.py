#!/usr/bin/env python3
"""Film the example app while a new version is deployed: docs/art/open-tab.en.gif and open-tab.ko.gif.

    python tools/film_open_tab.py    makes both files again

Only for the maintainer. It needs Node.js, Pillow, the font Malgun Gothic (Windows) and the Aside browser, already open.
A copy of examples/starter runs with its own server. The program types and clicks, enlarges the page, and sends the
"visibilitychange" event of somebody who comes back to the tab. It writes nothing into the page except the note.
"""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from urllib.request import urlopen

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT = "C:/Windows/Fonts/malgun.ttf"
TYPED = "The new cable is here. I will plug it in after"
CAPTIONS = {
    "en": ["Someone is typing in version 1.0.0.", "Version 1.1.0 goes live. The tab stays as it is.",
           "The next screen comes from the new version.", "Back at the ticket, the text is still there."],
    "ko": ["1.0.0 판에서 글을 쓰는 중입니다.", "1.1.0 판을 배포했습니다. 열린 탭은 그대로입니다.",
           "다음 화면부터 새 판입니다.", "돌아와 보면 쓰던 글이 그대로 있습니다."],
}
# What the app has to show in the four frames: version, is the new one announced, note.
EXPECTED = [["Version 1.0.0", False, TYPED], ["Version 1.0.0", True, TYPED],
            ["Version 1.1.0", False, None], ["Version 1.1.0", False, TYPED]]
WIDTH, HEIGHT, BAR = 760, 750, 76

PROGRAM = r"""
const { app, deploy, typed, width, height } = SETTINGS;
const tab = await openTab('about:blank');
const until = (test, value) => tab.waitForFunction(test, value, { polling: 100, timeout: 10000 });
const screen = title => until(title => document.querySelector('h1')?.textContent === title, title);
const film = async (...marked) => {
  const facts = await tab.evaluate(marked => {
    document.documentElement.style.zoom = 1.7;
    const footer = document.querySelector('footer');
    const box = name => {
      const range = document.createRange();
      range.selectNode(name === 'version' ? footer.firstChild : document.querySelector(name));
      return range.getBoundingClientRect().toJSON();
    };
    return { boxes: marked.map(box), seen: [footer.firstChild.textContent.trim(),
      document.querySelector('#update').textContent !== '', document.querySelector('textarea')?.value ?? null] };
  }, marked);
  console.log('FRAME ' + JSON.stringify({ ...facts, image: (await tab.screenshot({})).toString('base64') }));
};
try {
  await tab.setViewportSize({ width, height });
  await tab.emulateMedia({ colorScheme: 'light' });
  await tab.goto(app + '/tickets/T-1');
  await screen('Printer on floor 2 is offline');
  await tab.click('textarea');
  await tab.keyboard.press('Control+A');
  await tab.keyboard.type(typed);
  await film('textarea', 'version');

  await fetch(deploy); // answers when the new version runs
  await tab.evaluate(() => { document.dispatchEvent(new Event('visibilitychange')); });
  await until(() => document.querySelector('#update').textContent !== '');
  await film('footer');

  await tab.click('a[href="/summary"]');
  await until(() => document.querySelector('footer')?.textContent.includes('1.1.0'));
  await screen('Summary');
  await film('version');

  await tab.click('nav a[href="/"]');
  await screen('Tickets');
  await tab.click('a[href="/tickets/T-1"]');
  await screen('Printer on floor 2 is offline');
  await film('textarea', 'version');
} finally {
  await closeTab(tab);
}
"""


def film(folder: Path) -> list[dict]:
    """Run the app and the browser. The browser asks the small second server for the deployment."""
    shutil.copytree(ROOT / "examples/starter", folder, ignore=shutil.ignore_patterns("dist"))
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    running = []

    def deploy(version: str) -> None:
        (folder / "package.json").write_text(json.dumps({"type": "module", "version": version}), "utf-8")
        subprocess.run(["node", "build.mjs"], cwd=folder, check=True)
        stop()
        running.append(subprocess.Popen(["node", "server.mjs"], cwd=folder, env={**os.environ, "PORT": str(port)}))
        for _ in range(100):
            try:
                return urlopen(f"http://127.0.0.1:{port}/version.json", timeout=2).close()
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("The app does not answer.")

    def stop() -> None:
        while running:
            running[-1].kill()
            running.pop().wait()

    class Control(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            deploy("1.1.0")
            self.send_response(204)
            self.end_headers()

    with HTTPServer(("127.0.0.1", 0), Control) as control:
        threading.Thread(target=control.serve_forever, daemon=True).start()
        settings = {"app": f"http://127.0.0.1:{port}", "deploy": f"http://127.0.0.1:{control.server_port}",
                    "typed": TYPED, "width": WIDTH, "height": HEIGHT}
        try:
            deploy("1.0.0")
            done = subprocess.run([shutil.which("aside") or "aside", "repl", PROGRAM.replace("SETTINGS", json.dumps(settings))],
                                  capture_output=True, text=True, encoding="utf-8", timeout=115)
        finally:
            control.shutdown()
            stop()
    frames = [json.loads(line[6:]) for line in done.stdout.splitlines() if line.startswith("FRAME ")]
    seen = [frame["seen"] for frame in frames]
    if seen != EXPECTED or any(box["bottom"] > HEIGHT for frame in frames for box in frame["boxes"]):
        raise SystemExit(f"The app did not show what the captions say: {seen}\n{done.stderr}")
    return frames


def compose(frame: dict, caption: str, number: int) -> Image.Image:
    picture = Image.new("RGB", (WIDTH, HEIGHT + BAR), "#1f2328")
    picture.paste(Image.open(io.BytesIO(base64.b64decode(frame["image"]))), (0, 0))
    draw = ImageDraw.Draw(picture)
    for box in frame["boxes"]:
        edges = (box["left"] - 8, box["top"] - 5, box["right"] + 8, box["bottom"] + 5)
        draw.rounded_rectangle(edges, 8, outline="#d1242f", width=5)
    draw.text((24, HEIGHT + BAR // 2), caption, "white", ImageFont.truetype(FONT, 28), anchor="lm")
    draw.text((WIDTH - 24, HEIGHT + BAR // 2), f"{number}/4", "#d1d9e0", ImageFont.truetype(FONT, 22), anchor="rm")
    draw.rectangle((0, 0, WIDTH - 1, HEIGHT + BAR - 1), outline="#8c959f", width=2)
    return picture.quantize(48, dither=Image.Dither.NONE)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        frames = film(Path(folder) / "app")
    for language, captions in CAPTIONS.items():
        first, *others = [compose(frame, caption, number) for number, (frame, caption) in enumerate(zip(frames, captions), 1)]
        target = ROOT / f"docs/art/open-tab.{language}.gif"
        first.save(target, save_all=True, append_images=others, duration=3000, loop=0)
        print(target.relative_to(ROOT).as_posix(), target.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
