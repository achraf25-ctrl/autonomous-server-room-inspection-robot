"""Run a synthetic QoS 1 delivery check on an isolated loopback broker."""
import asyncio
import json
import os
from pathlib import Path
import platform
from statistics import median
import sys
import time

from amqtt.broker import Broker
import paho.mqtt.client as mqtt

PORT = 18887


def deliver():
    os.environ.update(MQTT_BROKER_HOST="127.0.0.1", MQTT_BROKER_PORT=str(PORT))
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src/inspection_bot_dashboard"))
    import app

    app.start_mqtt_listener()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect("127.0.0.1", PORT)
    client.loop_start()
    browser = app.app.test_client()
    delays = []
    try:
        time.sleep(2)
        for trial in range(10):
            payload = json.dumps(dict(rack_id="rack_1_1", critical=True,
                                      anomaly_type="red_led", confidence=.8, trial=trial))
            start = time.perf_counter()
            receipt = client.publish("inspection/alerts", payload, qos=1)
            receipt.wait_for_publish(4)
            while time.perf_counter() - start < 5:
                alerts = browser.get("/api/alerts").get_json()
                if alerts and alerts[0]["trial"] == trial:
                    break
                time.sleep(.001)
            else:
                raise TimeoutError(f"Missing trial {trial}")
            delays.append(round(1000 * (time.perf_counter() - start), 3))
        assert browser.get("/api/health_score").get_json()["health_score"] == 85
        print(json.dumps(dict(platform=platform.system(), python=platform.python_version(),
                              latency_ms=delays, median_ms=median(delays)), indent=2))
    finally:
        client.disconnect()
        client.loop_stop()


async def main():
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{PORT}"}},
        "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}},
    })
    await broker.start()
    try:
        child = await asyncio.create_subprocess_exec(sys.executable, __file__, "--sender")
        if await child.wait():
            raise RuntimeError("Delivery test failed")
    finally:
        await broker.shutdown()


if __name__ == "__main__":
    if "--sender" in sys.argv:
        deliver()
    else:
        asyncio.run(main())
