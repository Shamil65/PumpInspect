"""HTTP entry point for the local inspection stand."""

from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
import io
import json
import logging
import os
import re
import secrets
import threading
from urllib.parse import parse_qs, unquote, urlparse
import webbrowser

from PIL import Image, ImageOps, UnidentifiedImageError
import psycopg
import zxingcpp

from . import demo_trends, field_auth, pump_passports
from .paths import OUTPUT, VAR, WEB
from .static import STAND_FILES, StaticHandler
from .store import Store
from .vision.runtime import Vision

LOG = logging.getLogger(__name__)
ROUTES = {"/login", "/worker", "/brigadir", "/admin"}
RESULT = re.compile(r"/results/([0-9a-f]{16})/((?:(?:rust|oil|crack)-)?overlay\.jpg|frame\.jpg|(?:rust|oil|crack)\.png)")
Image.MAX_IMAGE_PIXELS = 24_000_000


class Handler(StaticHandler):
    def __init__(self, *args, store, vision, lan=False, **kwargs):
        self.store = store
        self.vision = vision
        self.lan = lan
        super().__init__(*args, directory=WEB, **kwargs)

    def send(self, value, ctype="application/json; charset=utf-8", status=200):
        if not isinstance(value, bytes):
            value = json.dumps(value, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        if getattr(self, "session_cookie", None):
            self.send_header("Set-Cookie", self.session_cookie)
            self.session_cookie = None
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(value)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(value)

    def error(self, message, status):
        return self.send({"error": message}, status=status)

    def redirect(self, path):
        self.send_response(303)
        self.send_header("Location", path)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_html(self, path):
        return self.send(path.read_bytes(), "text/html; charset=utf-8")

    def require(self, roles=field_auth.ROLES):
        with self.store.connect() as conn:
            return field_auth.require(conn, self, roles)

    def do_GET(self):
        self.dispatch(self.get)

    def do_HEAD(self):
        self.dispatch(self.get)

    def do_POST(self):
        self.dispatch(self.post)

    def dispatch(self, callback):
        try:
            url = urlparse(self.path)
            callback(unquote(url.path), parse_qs(url.query))
        except field_auth.Rejected as error:
            self.error(str(error), error.status)
        except psycopg.errors.UniqueViolation:
            self.error("Запись с таким ключом уже существует", 409)
        except (ValueError, KeyError, UnidentifiedImageError, Image.DecompressionBombError) as error:
            self.error(str(error), 400)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except Exception:
            LOG.exception("Request processing failed")
            self.error("Ошибка обработки. Подробности в журнале сервера.", 500)

    def get(self, path, query):
        if path == "/api/health":
            return self.send({"ok": True, "stand": True, "vision": self.vision.enabled, "models": self.vision.health()})
        if path in ROUTES or path in ("/mobile.html", "/ar.html"):
            with self.store.connect() as conn:
                user = field_auth.identity(conn, self)
            if path == "/login":
                return self.redirect("/" + user["role"]) if user else self.send_html(WEB / "field.html")
            if not user:
                return self.redirect("/login")
            if path in ROUTES:
                return self.send_html(WEB / "field.html") if path == "/" + user["role"] else self.redirect("/" + user["role"])
            if user["role"] == "brigadir":
                return self.redirect("/brigadir")
            return self.send_html(WEB / "mobile.html")
        if path == "/phone" and self.lan and self.client_address[0] == "127.0.0.1":
            return self.send_html(VAR / "phone.html")
        if path == "/pumpinspect-ca.cer" and self.lan and self.client_address[0] == "127.0.0.1":
            return self.send((VAR / "pumpinspect-ca.cer").read_bytes(), "application/x-x509-ca-cert")
        if path.startswith("/api/field/"):
            value = field_auth.dispatch(self.store.connect, self, path, query)
            return self.send(value, "image/jpeg") if isinstance(value, bytes) else self.send(value)
        if path.startswith(("/api/", "/results/")):
            self.require()
            return self.get_data(path, query)
        if path in STAND_FILES:
            if self.command == "HEAD":
                return super().do_HEAD()
            return super().do_GET()
        return self.error("Страница не найдена", 404)

    def get_data(self, path, query):
        tag = query.get("tag", [""])[0]
        demo = query.get("demo") == ["1"]
        if path == "/api/equipment":
            return self.send(self.store.equipment())
        if path == "/api/passport":
            passport = self.store.passport(tag)
            return self.send(passport) if passport else self.error("Насос не найден", 404)
        if path == "/api/telemetry":
            telemetry = self.store.telemetry(tag, demo)
            return self.send(telemetry) if telemetry else self.error("Нет показаний для насоса", 404)
        if path == "/api/trends":
            return self.send(demo_trends.history(self.store.connect, tag, demo))
        if path == "/api/history":
            return self.send(self.store.history(tag))
        if path.startswith("/api/jobs/"):
            job = self.vision.jobs.get(path.rsplit("/", 1)[-1])
            return self.send(job.copy()) if job else self.error("Кадр не найден", 404)
        if path.startswith("/api/document/"):
            document = self.store.document(int(path.rsplit("/", 1)[-1]))
            if document:
                return self.send(bytes(document["content"]), document["mime_type"])
        match = RESULT.fullmatch(path)
        if match:
            file = OUTPUT / match[1] / match[2]
            if file.is_file():
                return self.send(file.read_bytes(), "image/png" if file.suffix == ".png" else "image/jpeg")
        return self.error("Запись не найдена", 404)

    def post(self, path, query):
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= 12_000_000:
            return self.error("Требуется кадр или данные размером до 12 МБ", 413)
        body = self.rfile.read(size)
        if path.startswith("/api/field/"):
            return self.send(field_auth.dispatch(self.store.connect, self, path, query, body))
        if path == "/api/measurements":
            if not secrets.compare_digest(self.headers.get("X-Sensor-Key", ""), self.store.settings["sensor_key"]):
                return self.error("Нужен отдельный ключ датчиков", 403)
            row = self.store.save_measurement(json.loads(body))
            return self.send(row, status=201) if row else self.error("Насос не найден", 404)

        self.require(("worker", "admin"))
        if path == "/api/qr":
            return self.scan_qr(image_from(body))
        if path not in ("/api/ar-frame", "/api/analyze"):
            return self.error("Страница не найдена", 404)
        if not self.vision.enabled:
            return self.error("Стенд запущен без моделей. Снимки можно сохранить в журнале.", 503)
        if path == "/api/ar-frame":
            return self.preview(query.get("mode", [""])[0], body)
        tag = query.get("tag", [""])[0]
        if not self.store.passport(tag):
            return self.error("Сначала выберите насос", 400)
        if not self.vision.ready():
            return self.error("Модели ещё загружаются. Статус доступен в /api/health.", 503)
        mode = "quality" if query.get("quality") == ["1"] else "fast256"
        job = self.vision.submit(image_from(body), tag, mode, self.headers.get("X-Captured-At"),
                                 query.get("cracks") != ["0"])
        return self.send({"id": job}, status=202) if job else self.error("Предыдущий кадр ещё обрабатывается", 429)

    def preview(self, mode, body):
        if mode == "body":
            from .vision.body_preview import preview_body
            return preview_body(self, body)
        if mode == "gauge":
            from .vision.gauge_preview import preview_gauge
            return preview_gauge(self, body)
        from .vision.ar_preview import preview
        return preview(self, body, self.vision.workers)

    def scan_qr(self, image):
        image.thumbnail((2400, 2400))
        for code in zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.QRCode):
            raw = code.text.strip()
            tag = raw.removeprefix("KIBER102:")
            if raw.startswith(("https://", "http://")):
                tag = parse_qs(urlparse(raw).query).get("asset", [""])[0]
            if re.fullmatch(r"AMS-PS-00[1-4]", tag) and self.store.passport(tag):
                return self.send({"tag": tag, "raw": raw})
        return self.error("QR насоса не распознан. Поднесите камеру ближе и уберите блики.", 422)


def image_from(body):
    with Image.open(io.BytesIO(body)) as image:
        if image.width * image.height > Image.MAX_IMAGE_PIXELS:
            raise ValueError("Слишком большой кадр")
        return ImageOps.exif_transpose(image).convert("RGB")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from .paths import LOCAL

    os.environ.setdefault("PUMP_ASSETS", str(LOCAL))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    store = Store()
    pump_passports.install(store.connect)
    field_auth.setup(store.connect, OUTPUT, VAR / "initial-admin.txt")
    lan = os.environ.get("PUMP_LAN_IP")
    port = int(os.environ.get("PUMP_PORT", "8769"))
    vision = Vision(os.environ.get("PUMP_VISION", "1") == "1", store)
    handler = partial(Handler, store=store, vision=vision, lan=bool(lan))
    with ExitStack() as stack:
        http = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
        port = http.server_port
        if lan:
            from .lan import configure_tls
            tls = configure_tls(lan, port)
            https = stack.enter_context(ThreadingHTTPServer((lan, 8443), handler))
            https.socket = tls.wrap_socket(https.socket, server_side=True)
            threading.Thread(target=https.serve_forever, daemon=True).start()
            stack.callback(https.shutdown)
        vision.start()
        stack.callback(vision.close)
        if vision.enabled:
            from .vision.gauge_preview import close
            stack.callback(close)
        url = f"http://127.0.0.1:{port}/"
        print(f"PumpInspect · {url}\nКабинет · {url}login", flush=True)
        if lan:
            print(f"Подключение телефона · {url}phone", flush=True)
        if (VAR / "initial-admin.txt").exists():
            print(f"Первый вход admin · пароль в {VAR / 'initial-admin.txt'}", flush=True)
        if os.environ.get("PUMP_OPEN_BROWSER") == "1":
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
