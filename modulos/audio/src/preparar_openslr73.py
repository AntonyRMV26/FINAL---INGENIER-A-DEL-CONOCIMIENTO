from __future__ import annotations

import argparse
import csv
import hashlib
import io
import os
import re
import shutil
import stat
import tempfile
import urllib.request
import unicodedata
import wave
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Callable, Mapping


BASE_URL = "https://www.openslr.org/resources/73/"
CORPUS_URL = "https://www.openslr.org/73/"
LICENSE_NAME = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
ATTRIBUTION = (
    "OpenSLR 73 (Crowdsourced high-quality Peruvian Spanish speech); "
    "Guevara-Rukoz et al., LREC 2020; "
    f"{CORPUS_URL}"
)
SPLIT_SEED = 42
SPLIT_RATIOS = {"train": 0.8, "val": 0.1, "test": 0.1}
INDEX_SPECS = {
    "female": ("line_index_female.tsv", 2529, "pef"),
    "male": ("line_index_male.tsv", 2918, "pem"),
}
ARCHIVE_NAMES = {
    "female": "es_pe_female.zip",
    "male": "es_pe_male.zip",
}
ID_PATTERN = re.compile(r"^(pef|pem)_([0-9]{5})_([0-9]{11})$")
MANIFEST_COLUMNS = (
    "id",
    "texto",
    "genero",
    "ruta",
    "hablante",
    "particion",
    "duracion_s",
    "fuente",
    "atribucion",
    "licencia",
)

Downloader = Callable[[str, Path], None]


class IndexValidationError(ValueError):
    """Raised when an OpenSLR index does not match the expected TSV schema."""


class ArchiveValidationError(ValueError):
    """Raised when an OpenSLR ZIP does not map safely to an index."""


def download_to_path(url: str, destination: Path) -> None:
    """Download one URL to a caller-provided temporary path."""
    with urllib.request.urlopen(url, timeout=60) as response:
        with destination.open("wb") as output:
            shutil.copyfileobj(response, output)


def parse_index(
    content: bytes,
    gender: str,
    expected_count: int,
) -> list[dict[str, str]]:
    if gender not in INDEX_SPECS:
        raise ValueError(f"Género desconocido: {gender}")

    try:
        decoded = content.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise IndexValidationError(
            f"El índice {gender} no está codificado en UTF-8."
        ) from error

    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    reader = csv.reader(io.StringIO(decoded, newline=""), delimiter="\t", quoting=csv.QUOTE_NONE)
    expected_prefix = INDEX_SPECS[gender][2]
    for line_number, row in enumerate(reader, start=1):
        if len(row) != 2:
            raise IndexValidationError(
                f"Índice {gender}, línea {line_number}: se esperaban 2 columnas TSV."
            )
        sample_id, transcript = row
        if not sample_id or not transcript.strip():
            raise IndexValidationError(
                f"Índice {gender}, línea {line_number}: ID y transcripción son obligatorios."
            )
        if sample_id in seen:
            raise IndexValidationError(
                f"Índice {gender}: ID duplicado {sample_id!r}."
            )
        seen.add(sample_id)
        match = ID_PATTERN.fullmatch(sample_id)
        if match is None:
            raise IndexValidationError(
                f"Índice {gender}, línea {line_number}: ID con formato inválido {sample_id!r}."
            )
        if match.group(1) != expected_prefix:
            raise IndexValidationError(
                f"Índice {gender}, línea {line_number}: el prefijo de {sample_id!r} "
                f"no corresponde a {gender}."
            )
        rows.append(
            {
                "id": sample_id,
                "texto": transcript,
                "genero": gender,
            }
        )

    if len(rows) != expected_count:
        raise IndexValidationError(
            f"Índice {gender}: se esperaban {expected_count} filas y se encontraron {len(rows)}."
        )
    return rows


def _validate_global_ids(indexes: Mapping[str, list[dict[str, str]]]) -> None:
    seen: set[str] = set()
    for gender, rows in indexes.items():
        for row in rows:
            sample_id = row["id"]
            if sample_id in seen:
                raise IndexValidationError(
                    f"ID duplicado entre índices: {sample_id!r} (incluye {gender})."
                )
            seen.add(sample_id)


def _validate_member_name(name: str) -> PurePosixPath:
    if not name or "\x00" in name or "\\" in name:
        raise ArchiveValidationError(f"Ruta de miembro insegura: {name!r}.")
    posix_path = PurePosixPath(name)
    windows_path = PureWindowsPath(name)
    if (
        posix_path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or any(part in ("", ".", "..") for part in posix_path.parts)
        or any(":" in part or part.endswith((" ", ".")) for part in posix_path.parts)
    ):
        raise ArchiveValidationError(f"Ruta de miembro insegura: {name!r}.")
    return posix_path


def validate_archive(
    archive_path: Path,
    gender: str,
    indexed_ids: set[str],
) -> tuple[dict[str, str], str]:
    if gender not in INDEX_SPECS:
        raise ValueError(f"Género desconocido: {gender}")

    members_by_name: set[str] = set()
    wav_by_id: dict[str, str] = {}
    licenses: list[str] = []
    expected_prefix = INDEX_SPECS[gender][2]
    try:
        with zipfile.ZipFile(archive_path) as archive:
            for info in archive.infolist():
                member_path = _validate_member_name(info.filename)
                if info.filename in members_by_name:
                    raise ArchiveValidationError(
                        f"Miembro ZIP duplicado: {info.filename!r}."
                    )
                members_by_name.add(info.filename)

                unix_mode = (info.external_attr >> 16) & 0xFFFF
                file_type = stat.S_IFMT(unix_mode)
                if stat.S_ISLNK(unix_mode) or file_type not in (
                    0,
                    stat.S_IFREG,
                    stat.S_IFDIR,
                ):
                    raise ArchiveValidationError(
                        f"Tipo de miembro ZIP no permitido: {info.filename!r}."
                    )
                if info.is_dir():
                    continue
                if member_path.name.casefold() == "license":
                    licenses.append(info.filename)
                if member_path.suffix.casefold() != ".wav":
                    continue

                sample_id = member_path.stem
                match = ID_PATTERN.fullmatch(sample_id)
                if match is None or match.group(1) != expected_prefix:
                    raise ArchiveValidationError(
                        f"WAV con ID o género inválido en {info.filename!r}."
                    )
                if sample_id in wav_by_id:
                    raise ArchiveValidationError(
                        f"ID de WAV duplicado en el ZIP: {sample_id!r}."
                    )
                wav_by_id[sample_id] = info.filename
    except zipfile.BadZipFile as error:
        raise ArchiveValidationError(f"ZIP inválido: {archive_path.name}.") from error

    missing = indexed_ids - wav_by_id.keys()
    extra = wav_by_id.keys() - indexed_ids
    if missing or extra:
        raise ArchiveValidationError(
            f"El ZIP {archive_path.name} no coincide con su índice: "
            f"faltan WAV para {len(missing)} ID(s), sobran {len(extra)}."
        )
    if len(licenses) != 1:
        raise ArchiveValidationError(
            f"El ZIP {archive_path.name} debe contener exactamente un archivo LICENSE."
        )
    return wav_by_id, licenses[0]


def _temporary_path(directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    descriptor, path = tempfile.mkstemp(
        prefix=f"{name}.",
        suffix=".part",
        dir=directory,
    )
    os.close(descriptor)
    return Path(path)


def _download_temporary(
    url: str,
    directory: Path,
    name: str,
    downloader: Downloader,
) -> Path:
    temporary_path = _temporary_path(directory, name)
    try:
        downloader(url, temporary_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise
    return temporary_path


def _atomic_publish(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    os.replace(source, destination)


def _speaker_key(sample_id: str) -> str:
    match = ID_PATTERN.fullmatch(sample_id)
    assert match is not None
    return f"{match.group(1)}_{match.group(2)}"


def _normalized_transcript(transcript: str) -> str:
    """Normalize case, accents, punctuation, and spacing for prompt-family grouping."""
    decomposed = unicodedata.normalize("NFKD", transcript).casefold()
    unaccented = "".join(
        character
        for character in decomposed
        if not unicodedata.category(character).startswith("M")
    )
    tokens = re.findall(r"[^\W_]+", unaccented, flags=re.UNICODE)
    normalized = " ".join(tokens)
    if not normalized:
        raise ValueError("Una transcripción no contiene texto normalizable.")
    return normalized


def _connected_components(
    indexes: Mapping[str, list[dict[str, str]]],
) -> list[list[dict[str, str]]]:
    parent: dict[tuple[str, str], tuple[str, str]] = {}

    def find(node: tuple[str, str]) -> tuple[str, str]:
        parent.setdefault(node, node)
        if parent[node] != node:
            parent[node] = find(parent[node])
        return parent[node]

    def union(first: tuple[str, str], second: tuple[str, str]) -> None:
        first_root = find(first)
        second_root = find(second)
        if first_root != second_root:
            parent[second_root] = first_root

    all_rows = [
        row for gender in ("female", "male") for row in indexes[gender]
    ]
    for row in all_rows:
        speaker_node = ("speaker", _speaker_key(row["id"]))
        transcript_node = ("transcript", _normalized_transcript(row["texto"]))
        union(speaker_node, transcript_node)

    components: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in all_rows:
        root = find(("speaker", _speaker_key(row["id"])))
        components.setdefault(root, []).append(row)
    return list(components.values())


def _split_assignments(
    indexes: Mapping[str, list[dict[str, str]]],
) -> dict[str, str]:
    components = _connected_components(indexes)
    if len(components) < len(SPLIT_RATIOS):
        raise ValueError(
            "No es posible crear train/val/test sin separar hablantes ni "
            "transcripciones normalizadas: hay menos de tres grupos independientes."
        )

    totals = {
        gender: sum(row["genero"] == gender for rows in components for row in rows)
        for gender in ("female", "male")
    }
    component_order = sorted(
        components,
        key=lambda rows: (
            -len(rows),
            hashlib.sha256(
                "\n".join(sorted(row["id"] for row in rows)).encode("utf-8")
            ).digest(),
        ),
    )
    counts = {
        split: {"female": 0, "male": 0}
        for split in SPLIT_RATIOS
    }
    assignments: dict[str, str] = {}

    for component_index, rows in enumerate(component_order):
        component_counts = {
            gender: sum(row["genero"] == gender for row in rows)
            for gender in ("female", "male")
        }
        if component_index < len(SPLIT_RATIOS):
            split = ("train", "val", "test")[component_index]
        else:
            def projected_error(candidate: str) -> float:
                error = 0.0
                for gender in ("female", "male"):
                    if not totals[gender]:
                        continue
                    projected = counts[candidate][gender] + component_counts[gender]
                    target = totals[gender] * SPLIT_RATIOS[candidate]
                    error += ((projected - target) / totals[gender]) ** 2
                return error

            split = min(SPLIT_RATIOS, key=projected_error)

        for row in rows:
            assignments[row["id"]] = split
            counts[split][row["genero"]] += 1
    return assignments


def _validate_split_disjointness(
    indexes: Mapping[str, list[dict[str, str]]],
    split_by_id: Mapping[str, str],
) -> None:
    speaker_splits: dict[str, set[str]] = {}
    transcript_splits: dict[str, set[str]] = {}
    for gender in ("female", "male"):
        for row in indexes[gender]:
            split = split_by_id.get(row["id"])
            if split not in SPLIT_RATIOS:
                raise ValueError(f"El ID {row['id']} no tiene una partición válida.")
            speaker_splits.setdefault(_speaker_key(row["id"]), set()).add(split)
            transcript_splits.setdefault(
                _normalized_transcript(row["texto"]), set()
            ).add(split)

    if any(len(splits) != 1 for splits in speaker_splits.values()):
        raise ValueError("Hay hablantes distribuidos en más de una partición.")
    if any(len(splits) != 1 for splits in transcript_splits.values()):
        raise ValueError(
            "Hay transcripciones normalizadas distribuidas en más de una partición."
        )


def _anonymize_speaker(speaker: str) -> str:
    digest = hashlib.sha256(
        f"{SPLIT_SEED}:speaker-id:{speaker}".encode("utf-8")
    ).hexdigest()
    return f"speaker_{digest[:16]}"


def _write_member(
    archive: zipfile.ZipFile,
    member_name: str,
    destination: Path,
) -> None:
    member_path = _validate_member_name(member_name)
    target = destination.joinpath(*member_path.parts)
    current = destination
    for component in (None, *member_path.parts[:-1]):
        if component is not None:
            current = current / component
        if current.is_symlink():
            raise ArchiveValidationError(
                f"No se extrae a través de un enlace simbólico: {current}."
            )
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise ArchiveValidationError(
            f"No se sobrescribe un enlace simbólico: {target}."
        )
    temporary_path = _temporary_path(target.parent, target.name)
    try:
        with archive.open(member_name) as source, temporary_path.open("wb") as output:
            shutil.copyfileobj(source, output)
        if target.exists():
            if not target.is_file() or not _files_match(target, temporary_path):
                raise FileExistsError(
                    f"No se sobrescribe un archivo existente distinto: {target}"
                )
            return
        os.replace(temporary_path, target)
    finally:
        temporary_path.unlink(missing_ok=True)


def _files_match(first: Path, second: Path) -> bool:
    if first.stat().st_size != second.stat().st_size:
        return False
    with first.open("rb") as left, second.open("rb") as right:
        while True:
            left_chunk = left.read(1024 * 1024)
            right_chunk = right.read(1024 * 1024)
            if left_chunk != right_chunk:
                return False
            if not left_chunk:
                return True


def _duration_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as audio:
        sample_rate = audio.getframerate()
        if sample_rate <= 0:
            raise ValueError(f"Frecuencia de muestreo inválida en {path}.")
        return audio.getnframes() / sample_rate


def _build_manifest(
    audio_root: Path,
    indexes: Mapping[str, list[dict[str, str]]],
    wav_members: Mapping[str, Mapping[str, str]],
    license_members: Mapping[str, str],
    archive_paths: Mapping[str, Path],
    split_by_id: Mapping[str, str],
) -> Path:
    manifest_path = audio_root / "manifests" / "slr73_manifest.csv"
    temporary_path = _temporary_path(manifest_path.parent, manifest_path.name)
    try:
        with temporary_path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=MANIFEST_COLUMNS)
            writer.writeheader()
            for gender in ("female", "male"):
                destination = (
                    audio_root
                    / "data"
                    / "slr73"
                    / "extraido"
                    / Path(ARCHIVE_NAMES[gender]).stem
                )
                with zipfile.ZipFile(archive_paths[gender]) as archive:
                    for row in indexes[gender]:
                        member_name = wav_members[gender][row["id"]]
                        relative_path = PurePosixPath(member_name)
                        wav_path = destination.joinpath(*relative_path.parts)
                        raw_speaker = _speaker_key(row["id"])
                        writer.writerow(
                            {
                                "id": row["id"],
                                "texto": row["texto"],
                                "genero": gender,
                                "ruta": wav_path.relative_to(audio_root).as_posix(),
                                "hablante": _anonymize_speaker(raw_speaker),
                                "particion": split_by_id[row["id"]],
                                "duracion_s": format(_duration_seconds(wav_path), ".10g"),
                                "fuente": "OpenSLR 73",
                                "atribucion": ATTRIBUTION,
                                "licencia": LICENSE_NAME,
                            }
                        )
                    _write_member(
                        archive,
                        license_members[gender],
                        destination,
                    )
        os.replace(temporary_path, manifest_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return manifest_path


def prepare(
    audio_root: Path,
    *,
    download_audio: bool = False,
    base_url: str = BASE_URL,
    downloader: Downloader | None = None,
    expected_counts: Mapping[str, int] | None = None,
) -> Path | None:
    """Validate the two indexes; fetch, verify, extract audio only when requested."""
    fetch = downloader or download_to_path
    counts = expected_counts or {
        gender: spec[1] for gender, spec in INDEX_SPECS.items()
    }
    slr_root = audio_root / "data" / "slr73"
    download_dir = slr_root / "descargas"
    download_dir.mkdir(parents=True, exist_ok=True)

    temporary_paths: list[Path] = []
    try:
        index_temporary: dict[str, Path] = {}
        indexes: dict[str, list[dict[str, str]]] = {}
        for gender, (filename, default_count, _) in INDEX_SPECS.items():
            temporary_path = _download_temporary(
                base_url + filename,
                download_dir,
                filename,
                fetch,
            )
            temporary_paths.append(temporary_path)
            index_temporary[gender] = temporary_path
            indexes[gender] = parse_index(
                temporary_path.read_bytes(),
                gender,
                counts.get(gender, default_count),
            )
        _validate_global_ids(indexes)
        split_by_id = _split_assignments(indexes) if download_audio else {}
        if download_audio:
            _validate_split_disjointness(indexes, split_by_id)

        for gender, (filename, _, _) in INDEX_SPECS.items():
            _atomic_publish(
                index_temporary[gender],
                download_dir / filename,
            )
            temporary_paths.remove(index_temporary[gender])

        if not download_audio:
            return None

        archive_temporary: dict[str, Path] = {}
        indexed_ids = {
            gender: {row["id"] for row in indexes[gender]}
            for gender in INDEX_SPECS
        }
        for gender, filename in ARCHIVE_NAMES.items():
            temporary_path = _download_temporary(
                base_url + filename,
                download_dir,
                filename,
                fetch,
            )
            temporary_paths.append(temporary_path)
            archive_temporary[gender] = temporary_path

        wav_members: dict[str, dict[str, str]] = {}
        license_members: dict[str, str] = {}
        for gender, temporary_path in archive_temporary.items():
            wav_members[gender], license_members[gender] = validate_archive(
                temporary_path,
                gender,
                indexed_ids[gender],
            )

        archive_paths: dict[str, Path] = {}
        for gender, filename in ARCHIVE_NAMES.items():
            temporary_path = archive_temporary[gender]
            final_path = download_dir / filename
            _atomic_publish(temporary_path, final_path)
            temporary_paths.remove(temporary_path)
            archive_paths[gender] = final_path

        for gender, archive_path in archive_paths.items():
            destination = (
                slr_root / "extraido" / Path(ARCHIVE_NAMES[gender]).stem
            )
            with zipfile.ZipFile(archive_path) as archive:
                for member_name in wav_members[gender].values():
                    _write_member(archive, member_name, destination)
                _write_member(
                    archive,
                    license_members[gender],
                    destination,
                )

        return _build_manifest(
            audio_root,
            indexes,
            wav_members,
            license_members,
            archive_paths,
            split_by_id,
        )
    finally:
        for temporary_path in temporary_paths:
            temporary_path.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Valida primero los índices de OpenSLR 73. Los ZIP de audio "
            "solo se descargan con --download-audio."
        )
    )
    parser.add_argument(
        "--download-audio",
        action="store_true",
        help="descarga, verifica y extrae los ZIP de audio y genera el manifiesto",
    )
    parser.add_argument(
        "--audio-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="directorio raíz de audio (por defecto, el directorio audio del proyecto)",
    )
    parser.add_argument("--base-url", default=BASE_URL)
    arguments = parser.parse_args()

    manifest_path = prepare(
        arguments.audio_root,
        download_audio=arguments.download_audio,
        base_url=arguments.base_url,
    )
    if manifest_path is None:
        print("Índices OpenSLR 73 validados. No se descargaron archivos de audio.")
    else:
        print(f"Audio verificado y manifiesto creado: {manifest_path}")


if __name__ == "__main__":
    main()
