"""Enlace temporal de la defensa y QR local, sin enviar la URL a otro servicio."""

import re
import subprocess
import time
import urllib.request
import webbrowser
from pathlib import Path

COMPOSE = ["docker", "compose", "-f", "compose.yaml", "-f", "infra/defensa.yaml"]
CARPETA = Path("ctx")


def crear_qr(url):
    # ReportLab y Pillow ya están instalados en la API.
    generar = """
from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
from PIL import Image
import sys
qr = QRCode(None, QRErrorCorrectLevel.M)
qr.addData(sys.argv[1])
qr.make()
n = qr.getModuleCount()
img = Image.new('RGB', (n+8, n+8), 'white')
for y in range(n):
    for x in range(n):
        if qr.isDark(y,x):
            img.putpixel((x+4,y+4), (16,40,59))
img.resize(((n+8)*16,)*2, Image.Resampling.NEAREST).save(sys.stdout.buffer, 'PNG')
"""
    datos = subprocess.check_output(
        [*COMPOSE, "exec", "-T", "api", "python", "-c", generar, url]
    )
    if not datos.startswith(b"\x89PNG"):
        raise RuntimeError("No se pudo generar el QR de defensa")
    CARPETA.mkdir(exist_ok=True)
    (CARPETA / "SIRA-QR.png").write_bytes(datos)
    archivo = CARPETA / "SIRA-defensa.html"
    archivo.write_text(
        f"""<!doctype html>
<html lang="es"><meta charset="utf-8"><title>SIRA · Simulación</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{{background:#10283b;color:white;text-align:center;font:1.2rem system-ui;margin:0}}
main{{margin:auto;padding:4vh 5vw;max-width:960px}}
b,a{{color:#65e7d0;overflow-wrap:anywhere}} h1{{font-size:clamp(1.5rem,4vw,3rem);margin:1vh}}
img{{display:block;width:min(52vh,80vw);margin:2vh auto;border-radius:12px;image-rendering:pixelated}}
p{{margin:1vh auto 2vh}} a{{font-size:clamp(.85rem,2vw,1.3rem)}}
</style>
<main><b>SIRA &nbsp; / &nbsp; SIMULACIÓN EN HUANCAYO</b>
<h1>Envía un reporte de prueba</h1>
<p>Escanea el código y usa datos ficticios. Este ejercicio no moviliza ayuda.</p>
<img alt="QR del formulario de SIRA" src="SIRA-QR.png">
<a href="{url}">{url}</a></main></html>""",
        encoding="utf8",
    )
    return archivo


def publicar(abrir=True):
    subprocess.run([*COMPOSE, "up", "-d", "enlace"], check=True)
    inicio = subprocess.check_output(
        [*COMPOSE, "ps", "-q", "enlace"], text=True
    ).strip()
    if not inicio:
        raise RuntimeError("El túnel no inició. Consulta los registros de enlace.")
    desde = subprocess.check_output(
        ["docker", "inspect", "--format", "{{.State.StartedAt}}", inicio], text=True
    ).strip()
    for _ in range(45):
        log = subprocess.check_output(
            [*COMPOSE, "logs", "--since", desde, "enlace"], stderr=subprocess.STDOUT
        ).decode(errors="replace")
        urls = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", log)
        if urls and "Registered tunnel connection" in log:
            url = urls[-1] + "/reportar"
            print("Formulario temporal de simulación", url, flush=True)
            archivo = crear_qr(url)
            print(
                "Cierra el enlace con Cerrar enlace.cmd. SIRA quedará disponible en local."
            )
            if abrir:
                webbrowser.open(archivo.resolve().as_uri())
            for _ in range(8):
                try:
                    with urllib.request.urlopen(url, timeout=5) as respuesta:
                        if respuesta.status == 200:
                            print("Formulario accesible por HTTPS.")
                            return
                except OSError:
                    time.sleep(3)
            raise RuntimeError(
                "La URL aún no responde desde esta red. Comprueba el enlace desde el celular."
            )
        time.sleep(2)
    raise RuntimeError(
        "No se estableció el túnel. El panel y el formulario locales siguen disponibles."
    )


def cerrar():
    subprocess.run([*COMPOSE, "stop", "enlace", "publico"], check=True)
