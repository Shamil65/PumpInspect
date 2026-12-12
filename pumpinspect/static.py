"""Publish only the named browser resources of each mode."""

from http.server import SimpleHTTPRequestHandler
from urllib.parse import unquote, urlsplit


DEMO_FILES = {
    "/", "/index.html", "/viewer.html", "/examples.html",
    "/dashboard.css", "/dashboard.js", "/scene.css", "/scene.js",
    "/scenarios.js", "/corrosion.js", "/examples.js",
    "/assets/mark.svg", "/assets/water-pump.glb",
    *(f"/assets/qr-AMS-PS-00{i}.png" for i in range(1, 5)),
    *(f"/vendor/three/{name}" for name in (
        "BufferGeometryUtils.js", "GLTFLoader.js", "LICENSE.txt", "OrbitControls.js",
        "RoomEnvironment.js", "three.core.js", "three.module.js",
    )),
}

STAND_FILES = DEMO_FILES | {
    "/mobile.css", "/mobile.js", "/field.js", "/stand.css",
    "/camera-view.css", "/camera-view.js", "/trends.js", "/alerts.js",
}


def static_path(url):
    return unquote(urlsplit(url).path)


class StaticHandler(SimpleHTTPRequestHandler):
    def list_directory(self, path):
        self.send_error(404)
        return None
