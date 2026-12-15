"""Record the real local Flask UI with synthetic HTTP alerts, without MQTT."""
import os
from pathlib import Path
import sys
import threading
from time import perf_counter

from PIL import Image
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parent / "src/inspection_bot_dashboard"))
from app import app


def capture():
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    out = Path("docs/demo")
    out.mkdir(exist_ok=True, parents=True)
    frames = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("https://**", lambda route: route.abort())
            url = f"http://127.0.0.1:{server.server_port}"
            page.goto(url)
            import cv2
            import numpy as np
            video = cv2.VideoWriter(str(out / "dashboard.webm"),
                                    cv2.VideoWriter_fourcc(*"VP80"), 2, (960, 600))
            assert video.isOpened()
            for i, expected in enumerate([100, 95, 80, 65]):
                if i:
                    response = page.request.post(url + "/api/simulate_alert", data={
                        "rack_id": f"rack_{i}_{i}", "critical": i > 1,
                        "anomaly_type": "red_led" if i == 1 else "open_rack_door",
                        "confidence": .88,
                    })
                    assert response.ok
                page.wait_for_function(
                    f"document.querySelector('#health-score-value').textContent.trim() === '{expected}'",
                    timeout=10000)
                assert page.locator(".rack-cell").count() == 12
                path = out / f"dashboard-{i}.png"
                page.screenshot(path=str(path))
                for _ in range(16):
                    start_frame = perf_counter()
                    buffer = np.frombuffer(page.screenshot(), np.uint8)
                    video.write(cv2.resize(cv2.imdecode(buffer, 1), (960, 600)))
                    page.wait_for_timeout(max(0, 500 - (perf_counter()-start_frame)*1000))
                frames.append(Image.open(path).resize((864, 540)))
            video.release()
            start = perf_counter()
            report = page.request.post(url + "/api/generate_report").json()
            print("PDF response seconds", perf_counter()-start)
            pdf = page.request.get(url + "/reports/" + report["filename"]).body()
            assert pdf.startswith(b"%PDF") and report["health_score"] == 65
            page.set_viewport_size({"width": 390, "height": 844})
            page.screenshot(path=str(out / "mobile.png"), full_page=True)
            assert not errors, errors
            browser.close()
        frames[0].save(out / "dashboard.gif", save_all=True, append_images=frames[1:],
                       duration=2500, loop=0)
    finally:
        server.shutdown()


if __name__ == "__main__":
    capture()
