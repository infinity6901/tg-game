"""Small side process that calls the ticker. It exits as soon as the app does."""
import os
import signal
import sys
import threading
import time
import urllib.request


def watch_parent():
    sys.stdin.buffer.read()  # returns only when the app closes the pipe or dies
    os._exit(0)


def main():
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    threading.Thread(target=watch_parent, daemon=True).start()
    minutes = int(sys.argv[1])
    url = f"http://127.0.0.1:{sys.argv[2]}/internal/tick"
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    time.sleep(15)  # let the server start listening
    while True:
        try:
            req = urllib.request.Request(url, data=b"", headers={"X-Tick-Secret": os.environ["TICK_SECRET"]})
            with direct.open(req, timeout=120) as r:
                print("[timer] tick:", r.read().decode(), flush=True)
        except Exception as e:
            print("[timer] tick failed:", type(e).__name__, flush=True)
        time.sleep(minutes * 60)


if __name__ == "__main__":
    main()
