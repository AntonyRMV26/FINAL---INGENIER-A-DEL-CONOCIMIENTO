"""Prepara copias de entrega locales con una selección explícita de archivos."""

from pathlib import Path
import zipfile
import os

raiz = Path(__file__).resolve().parents[1]
os.chdir(raiz)
destino = Path("docs/entrega")
destino.mkdir(parents=True, exist_ok=True)


def paquete(nombre, fuentes):
    salida = destino / nombre
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for origen, ruta in fuentes:
            assert origen.is_file() and not origen.is_symlink(), origen
            assert not set(origen.parts) & {
                ".env",
                "artefactos",
                "datos",
                "productos_entrenamiento",
                "node_modules",
                "ctx",
                "cls",
            }
            z.write(origen, ruta)
    with zipfile.ZipFile(salida) as z:
        assert z.testzip() is None
        assert len(set(z.namelist())) == len(z.namelist())
        print(nombre, len(z.namelist()), "archivos verificados")


# Los materiales académicos solo se empaquetan si existen en esta copia.
if (destino / "main.tex").is_file():
    paquete(
        "SIRA-Overleaf.zip",
        [(destino / n, n) for n in ("main.tex", "panel.png", "api.png")],
    )
    paquete(
        "SIRA-defensa.zip",
        [
            (destino / n, n)
            for n in (
                "defensa.tex",
                "movil.png",
                "panel.png",
                "turno.png",
                "api.png",
                "guion.md",
            )
        ],
    )

archivos = [
    Path(n)
    for n in (
        ".dockerignore",
        ".gitignore",
        ".gitattributes",
        "Dockerfile",
        "compose.yaml",
        "README.md",
        "Iniciar SIRA.cmd",
        "Enlace de defensa.cmd",
    )
]
for g in (
    "api/*.py",
    "api/esquema.sql",
    "api/requirements.txt",
    "infra/*.py",
    "infra/*.yaml",
    "infra/rol.sh",
    "web/*.json",
    "web/*.ts",
    "web/index.html",
    "web/src/*.ts*",
    "web/src/*.css",
    "tests/test*.py",
    "evaluacion/piloto.py",
    "evaluacion/escenarios.json",
    "evaluacion/resultados.json",
    "evaluacion/plantilla_revision.csv",
    "evaluacion/README.md",
    "modulos/*/inferencia.py",
    "modulos/*/prueba.py",
    "modulos/*/metricas.json",
    "modulos/*/manifest.json",
    "modulos/*/requirements*.txt",
    "modulos/*/README.md",
    "modulos/*/entrenamiento.ipynb",
    "modulos/*/ejemplos/*.json",
    "modulos/texto/evaluar_audio.py",
    "modulos/imagen/ejemplos/patron.png",
    "modulos/imagen/ejemplos/danada.jpg",
    "modulos/serie_temporal/Resultados_SIRA_serie_temporal.pdf",
):
    archivos.extend(sorted(raiz.glob(g)))
archivos = [p.relative_to(raiz) if p.is_absolute() else p for p in archivos]
paquete("SIRA-proyecto.zip", [(x, x.as_posix()) for x in archivos])
