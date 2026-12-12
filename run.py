"""Local entry point for the static demo and the PostgreSQL inspection stand."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import webbrowser

from pumpinspect.paths import WEB
from pumpinspect.static import DEMO_FILES, StaticHandler, static_path


class DemoHandler(StaticHandler):
    def do_GET(self):
        path = static_path(self.path)
        if path == "/api/health":
            payload = b'{"ok":true,"stand":false}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            return self.wfile.write(payload)
        if path in DEMO_FILES:
            return super().do_GET()
        self.send_error(404)

    def do_HEAD(self):
        if static_path(self.path) in DEMO_FILES:
            return super().do_HEAD()
        self.send_error(404)


def demo(args):
    handler = partial(DemoHandler, directory=WEB)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"PumpInspect · {url}", flush=True)
        if args.open:
            webbrowser.open(url)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description="PumpInspect")
    commands = parser.add_subparsers(dest="command")
    preview = commands.add_parser("demo", help="static 3D demo, no dependencies")
    preview.add_argument("--port", type=int, default=8769)
    preview.add_argument("--open", action="store_true", help="open in a browser")
    stand = commands.add_parser("stand", help="inspection stand with PostgreSQL (Windows)")
    stand.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    stand.add_argument("--port", type=int, default=8769)
    stand.add_argument("--lan", metavar="IP", help="enable HTTPS on 8443 for this LAN address")
    stand.add_argument("--no-vision", action="store_true", help="enable QR, passports and journal only")
    stand.add_argument("--open", action="store_true", help="open in a browser")
    args = parser.parse_args()
    try:
        if args.command == "stand":
            from pumpinspect.bootstrap import run_stand

            run_stand(args)
        else:
            demo(args if args.command else preview.parse_args([]))
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError) as error:
        parser.exit(1, f"PumpInspect — {error}\n")


if __name__ == "__main__":
    main()
