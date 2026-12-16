from __future__ import annotations

import sys
import csv
import io
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path

MODULE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_ROOT / "src"))

from preparar_openslr73 import (
    ArchiveValidationError,
    IndexValidationError,
    _normalized_transcript,
    parse_index,
    prepare,
    validate_archive,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _wav_bytes() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8_000)
        audio.writeframes(b"\x00\x00" * 8_000)
    return output.getvalue()


def _zip_bytes(wav_members: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("LICENSE", b"CC BY-SA 4.0")
        archive.writestr("line_index.tsv", b"index bundled with archive")
        for member_name, content in wav_members.items():
            archive.writestr(member_name, content)
    return output.getvalue()


def _index_bytes(sample_id: str, transcript: str = "Texto de prueba") -> bytes:
    return f"{sample_id}\t{transcript}\n".encode("utf-8")


class PrepararOpenSLR73Tests(unittest.TestCase):
    def test_index_count_mismatch_is_rejected(self) -> None:
        with self.assertRaisesRegex(IndexValidationError, "se esperaban 2 filas"):
            parse_index(
                _index_bytes("pef_00001_00000000001"),
                "female",
                expected_count=2,
            )

    def test_duplicate_index_ids_are_rejected(self) -> None:
        content = (
            _index_bytes("pef_00001_00000000001")
            + _index_bytes("pef_00001_00000000001", "Texto repetido")
        )
        with self.assertRaisesRegex(IndexValidationError, "ID duplicado"):
            parse_index(content, "female", expected_count=2)

    def test_archive_missing_an_indexed_id_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(
            dir=PROJECT_ROOT / "audio" / "tests"
        ) as temporary_directory:
            archive_path = Path(temporary_directory) / "female.zip"
            archive_path.write_bytes(_zip_bytes({}))
            with self.assertRaisesRegex(ArchiveValidationError, "faltan WAV"):
                validate_archive(
                    archive_path,
                    "female",
                    {"pef_00001_00000000001"},
                )

    def test_unsafe_archive_member_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(
            dir=PROJECT_ROOT / "audio" / "tests"
        ) as temporary_directory:
            archive_path = Path(temporary_directory) / "female.zip"
            archive_path.write_bytes(
                _zip_bytes(
                    {
                        "../pef_00001_00000000001.wav": _wav_bytes(),
                        "pef_00001_00000000001.wav": _wav_bytes(),
                    }
                )
            )
            with self.assertRaisesRegex(ArchiveValidationError, "insegura"):
                validate_archive(
                    archive_path,
                    "female",
                    {"pef_00001_00000000001"},
                )

    def test_preflight_does_not_download_archives_without_flag(self) -> None:
        downloads: list[str] = []
        index_contents = {
            "line_index_female.tsv": _index_bytes("pef_00001_00000000001"),
            "line_index_male.tsv": _index_bytes("pem_00002_00000000002"),
        }

        def fake_downloader(url: str, destination: Path) -> None:
            downloads.append(url)
            destination.write_bytes(index_contents[Path(url).name])

        with tempfile.TemporaryDirectory(
            dir=PROJECT_ROOT / "audio" / "tests"
        ) as temporary_directory:
            result = prepare(
                Path(temporary_directory),
                downloader=fake_downloader,
                expected_counts={"female": 1, "male": 1},
            )

        self.assertIsNone(result)
        self.assertEqual(
            downloads,
            [
                "https://www.openslr.org/resources/73/line_index_female.tsv",
                "https://www.openslr.org/resources/73/line_index_male.tsv",
            ],
        )

    def test_bad_index_stops_before_any_archive_download(self) -> None:
        downloads: list[str] = []

        def fake_downloader(url: str, destination: Path) -> None:
            downloads.append(url)
            filename = Path(url).name
            destination.write_bytes(
                _index_bytes(
                    "pef_00001_00000000001"
                    if filename == "line_index_female.tsv"
                    else "pem_00002_00000000002"
                )
            )

        with tempfile.TemporaryDirectory(
            dir=PROJECT_ROOT / "audio" / "tests"
        ) as temporary_directory:
            with self.assertRaises(IndexValidationError):
                prepare(
                    Path(temporary_directory),
                    download_audio=True,
                    downloader=fake_downloader,
                    expected_counts={"female": 1, "male": 2},
                )

        self.assertEqual(len(downloads), 2)
        self.assertTrue(all("line_index_" in url for url in downloads))

    def test_explicit_audio_download_extracts_verified_files_and_manifest(self) -> None:
        downloads: list[str] = []
        index_contents = {
            "line_index_female.tsv": b"".join(
                [
                    _index_bytes("pef_00001_00000000001", "Texto femenino A"),
                    _index_bytes("pef_00003_00000000003", "Otra frase"),
                ]
            ),
            "line_index_male.tsv": _index_bytes(
                "pem_00002_00000000002", "Texto masculino"
            ),
        }
        archive_contents = {
            "es_pe_female.zip": _zip_bytes(
                {
                    "pef_00001_00000000001.wav": _wav_bytes(),
                    "pef_00003_00000000003.wav": _wav_bytes(),
                }
            ),
            "es_pe_male.zip": _zip_bytes(
                {"pem_00002_00000000002.wav": _wav_bytes()}
            ),
        }

        def fake_downloader(url: str, destination: Path) -> None:
            downloads.append(url)
            filename = Path(url).name
            content = (
                index_contents[filename]
                if filename in index_contents
                else archive_contents[filename]
            )
            destination.write_bytes(content)

        with tempfile.TemporaryDirectory(
            dir=PROJECT_ROOT / "audio" / "tests"
        ) as temporary_directory:
            audio_root = Path(temporary_directory)
            manifest = prepare(
                audio_root,
                download_audio=True,
                downloader=fake_downloader,
                expected_counts={"female": 2, "male": 1},
            )

            self.assertIsNotNone(manifest)
            assert manifest is not None
            self.assertTrue(manifest.is_file())
            self.assertTrue(
                (
                    audio_root
                    / "data"
                    / "slr73"
                    / "extraido"
                    / "es_pe_female"
                    / "pef_00001_00000000001.wav"
                ).is_file()
            )
            manifest_rows = manifest.read_text(encoding="utf-8").splitlines()

        self.assertEqual(len(downloads), 4)
        self.assertTrue(any("es_pe_female.zip" in url for url in downloads))
        self.assertIn("speaker_", manifest_rows[1])
        self.assertIn("CC BY-SA 4.0", manifest_rows[1])
        self.assertIn("OpenSLR 73", manifest_rows[1])

    def test_repeated_normalized_transcript_stays_in_one_manifest_split(self) -> None:
        downloads: list[str] = []
        female_ids = [
            "pef_00001_00000000001",
            "pef_00002_00000000002",
            "pef_00003_00000000003",
            "pef_00004_00000000004",
        ]
        male_id = "pem_00005_00000000005"
        index_contents = {
            "line_index_female.tsv": b"".join(
                [
                    _index_bytes(female_ids[0], "¡Hola, Perú!"),
                    _index_bytes(female_ids[1], "hola peru"),
                    _index_bytes(female_ids[2], "Una frase diferente."),
                    _index_bytes(female_ids[3], "Otro guion."),
                ]
            ),
            "line_index_male.tsv": _index_bytes(male_id, "Texto de prueba"),
        }
        archive_contents = {
            "es_pe_female.zip": _zip_bytes(
                {f"{sample_id}.wav": _wav_bytes() for sample_id in female_ids}
            ),
            "es_pe_male.zip": _zip_bytes({f"{male_id}.wav": _wav_bytes()}),
        }

        def fake_downloader(url: str, destination: Path) -> None:
            downloads.append(url)
            filename = Path(url).name
            content = (
                index_contents[filename]
                if filename in index_contents
                else archive_contents[filename]
            )
            destination.write_bytes(content)

        with tempfile.TemporaryDirectory(
            dir=PROJECT_ROOT / "audio" / "tests"
        ) as temporary_directory:
            manifest = prepare(
                Path(temporary_directory),
                download_audio=True,
                downloader=fake_downloader,
                expected_counts={"female": 4, "male": 1},
            )

            assert manifest is not None
            with manifest.open(encoding="utf-8", newline="") as source:
                manifest_rows = list(csv.DictReader(source))

        partitions = {row["id"]: row["particion"] for row in manifest_rows}
        self.assertEqual(partitions[female_ids[0]], partitions[female_ids[1]])
        transcript_splits: dict[str, set[str]] = {}
        speaker_splits: dict[str, set[str]] = {}
        for row in manifest_rows:
            transcript_splits.setdefault(
                _normalized_transcript(row["texto"]), set()
            ).add(row["particion"])
            speaker = row["id"].rsplit("_", 1)[0]
            speaker_splits.setdefault(speaker, set()).add(row["particion"])
        self.assertTrue(all(len(splits) == 1 for splits in transcript_splits.values()))
        self.assertTrue(all(len(splits) == 1 for splits in speaker_splits.values()))
        self.assertEqual(len(downloads), 4)


if __name__ == "__main__":
    unittest.main()
