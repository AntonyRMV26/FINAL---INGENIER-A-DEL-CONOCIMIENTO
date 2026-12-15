"""Arranque local desde Windows y Docker Compose. Solo requiere la biblioteca estándar."""

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
WEB = "http://127.0.0.1:" + str(int(os.getenv("SIRA_PUERTO", "8000")))
os.chdir(RAIZ)
if os.name == "nt":
    binario = Path(os.environ["LOCALAPPDATA"]) / "Programs/DockerDesktop/resources/bin"
    os.environ["PATH"] = str(binario) + os.pathsep + os.environ["PATH"]


def docker(*args):
    subprocess.run(["docker", *args], check=True)


def configurar():
    p = RAIZ / ".env"
    if not p.exists():
        with p.open("x", encoding="utf8") as h:
            for clave in [
                "POSTGRES_PASSWORD",
                "DB_ADMIN_PASSWORD",
                "SIRA_SECRET",
                "SIRA_CLAVE",
            ]:
                h.write(
                    clave
                    + "="
                    + secrets.token_urlsafe(12 if clave == "SIRA_CLAVE" else 32)
                    + "\n"
                )
    return dict(
        l.split("=", 1)
        for l in p.read_text("utf8").splitlines()
        if "=" in l and not l.startswith("#")
    )


def restaurar(nombre):
    base = RAIZ / "modulos" / nombre
    m = json.loads((base / "manifest.json").read_bytes())
    paquete = m["paquete"]
    destino = base / "artefactos"
    archivos = set(m["archivos"])
    if any(Path(n).name != n or n in (".", "..") for n in archivos):
        raise ValueError("Nombre de archivo incompatible")

    def huella(p):
        with p.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()

    recibo = RAIZ / ".sira" / (nombre + ".json")
    anterior = json.loads(recibo.read_bytes()) if recibo.exists() else {}
    if anterior.get("zip") == paquete["sha256"] and all(
        (destino / n).is_file() and huella(destino / n) == anterior.get(n)
        for n in archivos
    ):
        return
    with tempfile.TemporaryDirectory() as td:
        local = base / paquete["nombre"]
        if not local.exists():
            print("Descargando y verificando", nombre, flush=True)
            local = Path(td) / "paquete.zip"
            urllib.request.urlretrieve(paquete["url"], local)
        if huella(local) != paquete["sha256"]:
            raise ValueError("Fallo de integridad en " + nombre)
        firma = {"zip": paquete["sha256"]}
        with zipfile.ZipFile(local) as z:
            if set(z.namelist()) != archivos:
                raise ValueError("El ZIP difiere del manifiesto en " + nombre)
            for n in archivos:
                with z.open(n) as archivo:
                    firma[n] = hashlib.file_digest(archivo, "sha256").hexdigest()
                if (destino / n).exists() and huella(destino / n) != firma[n]:
                    raise ValueError(
                        "Conserva una copia y revisa la versión de " + str(destino / n)
                    )
            for n in archivos:
                if not (destino / n).exists():
                    z.extract(n, destino)
        recibo.parent.mkdir(exist_ok=True)
        recibo.write_text(json.dumps(firma), encoding="utf8")


def peticion(url, datos=None):
    data = json.dumps(datos).encode() if datos is not None else None
    req = urllib.request.Request(
        WEB + "/api/v1/" + url, data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=4) as response:
        return json.load(response)


def iniciar(abrir=True, compilar=False):
    cfg = configurar()
    if not shutil.which("docker"):
        raise RuntimeError("Instala Docker Desktop con WSL 2")
    if subprocess.run(
        ["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ).returncode:
        docker("desktop", "start", "--timeout", "120")
    for nombre in ["serie_temporal", "imagen", "texto"]:
        restaurar(nombre)
    docker("compose", "up", "-d", *(["--build"] if compilar else []))
    for _ in range(75):
        try:
            if peticion("salud")["worker"]:
                break
        except OSError:
            pass
        time.sleep(2)
    else:
        raise RuntimeError("Revisa los servicios con docker compose logs --tail 25")
    print("SIRA disponible en", WEB)
    if abrir:
        token = peticion("acceso", {"clave": cfg["SIRA_CLAVE"]})["codigo"]
        webbrowser.open(WEB + "/#acceso=" + token)


if __name__ == "__main__":
    if "--detener" in sys.argv:
        docker("compose", "stop")
    else:
        iniciar("--sin-navegador" not in sys.argv, "--compilar" in sys.argv)
        if "--defensa" in sys.argv:
            print(
                "Se publicará una URL temporal de Internet. Usa únicamente datos de simulación."
            )
            if (
                input(
                    "Escribe PUBLICAR para activar el túnel, o Enter para cancelar: "
                ).strip()
                == "PUBLICAR"
            ):
                print(
                    "Para cerrar el enlace usa Ctrl+C. La aplicación local seguirá funcionando."
                )
                docker(
                    "compose",
                    "-f",
                    "compose.yaml",
                    "-f",
                    "infra/defensa.yaml",
                    "run",
                    "--rm",
                    "--no-deps",
                    "enlace",
                )
