"""Decodificación acotada y revisión de voz con el mismo BETO del trabajador."""

import io
import subprocess
import tempfile
import wave
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import HTTPException

from .core import MOD, NOMBRES
from .reglas import calcular, textos_de
from .revisiones import exige, normalizar, tarea

DECODIFICADORES = BoundedSemaphore(2)


def normalizar_audio(archivo):
    if not archivo:
        return None
    import imageio_ffmpeg

    limite = 12 * 1024**2
    datos = archivo.file.read(limite + 1)
    exige(len(datos) <= limite, "El audio supera 12 MiB", 413)
    if datos.startswith(b"RIFF") and datos[8:12] == b"WAVE":
        formato = "wav"
    elif datos.startswith(bytes.fromhex("1a45dfa3")):
        formato = "matroska"
    elif datos[4:8] == b"ftyp":
        formato = "mov"
    elif datos.startswith(b"OggS"):
        formato = "ogg"
    elif datos.startswith(b"ID3") or (
        len(datos) >= 2 and datos[0] == 255 and datos[1] & 224 == 224
    ):
        formato = "mp3"
    else:
        raise HTTPException(422, "Elige un archivo WAV, WebM, M4A, OGG o MP3 válido")
    exige(
        DECODIFICADORES.acquire(timeout=3),
        "Vuelve a enviar el audio en unos segundos",
        503,
    )
    try:
        with tempfile.TemporaryDirectory() as carpeta:
            origen = Path(carpeta) / "entrada"
            origen.write_bytes(datos)
            # El formato se fija por firma, sin listas de reproducción ni red.
            cmd = [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-protocol_whitelist",
                "file",
                "-threads",
                "1",
                "-f",
                formato,
                "-i",
                str(origen),
                "-map",
                "0:a:0",
                "-vn",
                "-t",
                "60.2",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "s16le",
                "pipe:1",
            ]
            pcm = subprocess.run(
                cmd,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=12,
            ).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise HTTPException(
            422, "No se pudo leer el audio. Graba otra nota o prueba con WAV."
        )
    finally:
        DECODIFICADORES.release()
    exige(pcm, "El archivo no contiene audio", 422)
    exige(len(pcm) <= 60 * 32000, "El audio debe durar hasta 60 segundos", 413)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes(pcm)
    return buf.getvalue()


def conflictos(f):
    por_codigo = {}
    for x in textos_de(f):
        for n in x.get("necesidades", []):
            por_codigo.setdefault(n["codigo"], set()).add(n["intencion"])
    return any(
        "SOLICITA" in v and v & {"NIEGA", "RECIBIDA"} for v in por_codigo.values()
    )


@lru_cache(maxsize=1)
def modelo_texto():
    from modulos.texto.inferencia import cargar_modelo

    return cargar_modelo(MOD / "texto/artefactos")


def revisar_voz(f, r, autor):
    from modulos.audio.src.contrato_audio import crear_revision_humana
    from modulos.texto.inferencia import predecir

    normalizar(f)
    exige(
        f.get("audio") and f["situacion"] not in ("CERRADO", "DESCARTADO"),
        "Se necesita una ficha activa con audio",
    )
    exige(r.transcripcion, "Escribe la transcripción escuchada", 422)
    a = f["modelos"]["audio"]
    exige("SIN_VOZ" not in a["avisos"], "No se detectó voz en esta grabación")
    revision = a.get("revision_texto", 1) + 1
    entrada = crear_revision_humana(a["entrada_id"], f["id"], r.transcripcion, revision)
    analisis = predecir(modelo_texto(), entrada)
    exige(
        analisis["estado"] != "ERROR", "No se pudo actualizar el análisis de texto", 503
    )
    a.update(
        revision_texto=revision,
        analisis=analisis,
        correccion={"texto": r.transcripcion, "autor": autor, "motivo": r.motivo},
    )
    # La salida original de Whisper y los movimientos humanos son inmutables.
    detectadas = {
        n["codigo"]
        for x in textos_de(f)
        for n in x.get("necesidades", [])
        if n["intencion"] == "SOLICITA"
    }
    propias = [n for n in f["necesidades"] if n["origen"] == f["id"]]
    for n in propias:
        if n["codigo"] not in detectadas and not n.get("manual"):
            if n["estado"] == "DETECTADA":
                f["necesidades"].remove(n)
            elif n["estado"] != "DESCARTADA":
                tarea(
                    f,
                    "R05",
                    "Contrastar la transcripción con las necesidades ya revisadas",
                )
    for k in sorted(detectadas):
        if not any(n["codigo"] == k for n in propias):
            f["necesidades"].append(
                {
                    "codigo": k,
                    "clave": k,
                    "nombre": NOMBRES[k],
                    "origen": f["id"],
                    "estado": "DETECTADA",
                    "atendido": 0,
                }
            )
        elif any(
            n["codigo"] == k and n["estado"] in ("DESCARTADA", "ATENDIDA")
            for n in propias
        ):
            tarea(f, "R07", "Revisar la solicitud de la transcripción corregida")
    for t in f["tareas"]:
        if t["regla"] == "VOZ" and t["origen"] == f["id"] and not t["resuelta"]:
            t.update(resuelta=True, estado="RESUELTA", por=autor)
    if conflictos(f):
        tarea(f, "R05", "Contrastar el mensaje escrito con la voz")
    if any(x.get("peligro_mencionado") for x in textos_de(f)):
        tarea(f, "R01", "Revisar de inmediato la mención de peligro")
    if (
        "SHELTER" in detectadas
        and (f["modelos"]["imagen"].get("resultado") or {}).get("severidad") == "SEVERO"
    ):
        tarea(f, "R02", "Verificar el daño y la solicitud de alojamiento")
    if analisis["estado"] != "OK":
        tarea(f, "R09", "Verificar el análisis de la transcripción")
    calcular(f)
