"""Prepare local dependencies and an isolated PostgreSQL cluster on Windows."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

from .paths import DATABASE, MODELS, ROOT, VAR, VISION

DB_PORT = 55440
TORCH = ("torch==2.11.0", "torchvision==0.26.0")
NEEDED_MODELS = (
    "corrosion/ostrava_unetpp_resnet50.safetensors",
    "oil/clipseg/model.safetensors",
    "oil/spill_leak_nano.safetensors",
    "crack/crack_yolov8n.pt",
    "gauge/meter_det_model/model.pdmodel",
    "gauge/meter_det_model/model.pdiparams",
    "gauge/meter_seg_model/model.pdmodel",
    "gauge/meter_seg_model/model.pdiparams",
)


def command(*args, **kwargs):
    return subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def environment(name, requirements, torch_index=None):
    directory = ROOT / name
    python = directory / "Scripts" / "python.exe"
    if not python.is_file():
        command(sys.executable, "-m", "venv", directory)
    payload = b"\x00".join(path.read_bytes() for path in requirements) + repr((TORCH, torch_index)).encode()
    digest = hashlib.sha256(payload).hexdigest()
    stamp = directory / "requirements.sha256"
    if stamp.is_file() and stamp.read_text(encoding="ascii") == digest:
        return python
    if torch_index:
        command(python, "-m", "pip", "install", *TORCH, "--index-url", f"https://download.pytorch.org/whl/{torch_index}")
    command(python, "-m", "pip", "install", *(arg for path in requirements for arg in ("-r", path)))
    stamp.write_text(digest, encoding="ascii")
    return python


def postgres_bin(data):
    override = os.environ.get("PUMP_PG_BIN")
    pg_versions = [data.joinpath("PG_VERSION").read_text().strip()] if data.joinpath("PG_VERSION").exists() else ["18", "17"]
    installed = Path(os.environ["ProgramFiles"]) / "PostgreSQL"
    candidates = [Path(override)] if override else [installed / version / "bin" for version in pg_versions]
    for path in candidates:
        if (path / "pg_ctl.exe").is_file() and (path / "psql.exe").is_file():
            return path
    raise RuntimeError("Установите PostgreSQL 17/18 или задайте PUMP_PG_BIN с путём к каталогу bin.")


def config():
    path = VAR / "config.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    password = secrets.token_hex(32)
    value = {
        "db_password": password,
        "database": f"host=127.0.0.1 port={DB_PORT} dbname=pump_mobile user=pump_mobile password={password}",
        "sensor_key": secrets.token_urlsafe(32),
        "demo_epoch": time.time(),
    }
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2), encoding="utf-8")
    temp.replace(path)
    return value


def prepare_database(python, settings):
    data = VAR / "postgres"
    pg = postgres_bin(data)
    password = settings["db_password"]
    env = dict(os.environ, PGPASSWORD=password, PGUSER="pump_mobile", PGHOST="127.0.0.1", PGPORT=str(DB_PORT), PGCLIENTENCODING="UTF8")
    if not (data / "PG_VERSION").is_file():
        temp = VAR / "init-password.tmp"
        try:
            temp.write_text(password, encoding="ascii")
            command(pg / "initdb.exe", "-D", data, "-U", "pump_mobile", "--pwfile", temp, "-A", "scram-sha-256", "-E", "UTF8")
        finally:
            temp.unlink(missing_ok=True)
    if subprocess.run([pg / "pg_ctl.exe", "-D", data, "status"], capture_output=True).returncode:
        command(pg / "pg_ctl.exe", "-D", data, "-l", VAR / "postgres.log", "-w",
                "-o", f"-p {DB_PORT} -h 127.0.0.1", "start")
    if not (VAR / "schema.ready").exists():
        exists = command(pg / "psql.exe", "-d", "postgres", "-Atc",
                         "SELECT 1 FROM pg_database WHERE datname='pump_mobile'", env=env, capture_output=True)
        if not exists.stdout.strip():
            command(pg / "createdb.exe", "pump_mobile", env=env)
        for script in ("01_migrate.sql", "mobile_demo.sql"):
            command(pg / "psql.exe", "-v", "ON_ERROR_STOP=1", "-d", "pump_mobile", "-f", DATABASE / script, env=env)
        command(python, "-m", "pumpinspect.seed_demo", cwd=ROOT, env=env)
        (VAR / "schema.ready").touch()


def run_stand(args):
    if os.name != "nt" or sys.version_info[:2] != (3, 11):
        raise RuntimeError("Для стенда нужен Windows и Python 3.11 x64. Деморежим запускается обычным Python.")
    if args.lan:
        from ipaddress import IPv4Address

        try:
            IPv4Address(args.lan)
        except ValueError as exc:
            raise RuntimeError("Для --lan укажите IPv4-адрес этого компьютера.") from exc
    if not args.no_vision:
        missing = [name for name in NEEDED_MODELS if not (MODELS / name).is_file() or (MODELS / name).stat().st_size < 200]
        if missing:
            raise RuntimeError("Добавьте веса по инструкции docs/models.md:\n" + "\n".join(missing))

    import msvcrt

    VAR.mkdir(parents=True, exist_ok=True)
    with (VAR / "stand.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("Стенд уже работает в этом каталоге данных.") from exc
        requirements = [ROOT / "requirements.txt"]
        if not args.no_vision:
            requirements.append(VISION / "requirements.txt")
        index = None if args.no_vision else ("cu128" if args.device == "cuda" else "cpu")
        name = f".venv-{args.device}" if index else ".venv-core"
        python = environment(name, requirements, index)
        settings = config()
        prepare_database(python, settings)
        env = dict(os.environ, PUMP_DEVICE=args.device, PUMP_PORT=str(args.port),
                   PUMP_VISION="0" if args.no_vision else "1", PUMP_LAN_IP=args.lan or "",
                   PUMP_OPEN_BROWSER="1" if args.open else "0")
        if index:
            env["PUMP_GAUGE_PYTHON"] = str(environment(".venv-gauge", [VISION / "gauge/requirements.txt"]))
        if index == "cu128":
            command(python, "-c", "import torch; print(torch.cuda.get_device_name()); torch.ones(1, device='cuda')")
        try:
            command(python, "-m", "pumpinspect.backend", cwd=ROOT, env=env)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"Сервер завершился с кодом {exc.returncode}.") from exc
