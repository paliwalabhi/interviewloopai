"""scripts/fetch_pyodide_packages.mjs fetches the listed Pyodide packages and checks each one
against the hash in pyodide-lock.json. These tests fetch from a local folder, never the network.
"""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "fetch_pyodide_packages.mjs"
node = shutil.which("node")

pytestmark = pytest.mark.skipif(node is None, reason="Node is required to run the script")

WHEEL = b"the duckdb wheel"
DEP = b"a package duckdb needs"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _setup(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    source = tmp_path / "release"
    source.mkdir()
    (source / "duckdb-1.0-py3-none-any.whl").write_bytes(WHEEL)
    (source / "dep-2.0-py3-none-any.whl").write_bytes(DEP)
    lock = tmp_path / "pyodide-lock.json"
    lock.write_text(
        json.dumps(
            {
                "info": {"python": "3.14.2"},
                "packages": {
                    "duckdb": {
                        "file_name": "duckdb-1.0-py3-none-any.whl",
                        "sha256": _sha(WHEEL),
                        "depends": ["dep"],
                    },
                    "dep": {
                        "file_name": "dep-2.0-py3-none-any.whl",
                        "sha256": _sha(DEP),
                        "depends": [],
                    },
                    "other": {
                        "file_name": "other-1.0-py3-none-any.whl",
                        "sha256": _sha(b"not wanted"),
                        "depends": [],
                    },
                },
            }
        )
    )
    listed = tmp_path / "packages.json"
    listed.write_text(json.dumps(["duckdb"]))
    return source, lock, listed, tmp_path / "out"


def _fetch(source: Path, lock: Path, listed: Path, out: Path) -> subprocess.CompletedProcess[str]:
    assert node is not None
    return subprocess.run(  # noqa: S603
        [
            node,
            str(SCRIPT),
            "--from",
            str(source),
            "--lock",
            str(lock),
            "--list",
            str(listed),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_each_listed_package_and_what_it_needs_is_fetched_and_checked(tmp_path: Path) -> None:
    done = _fetch(*_setup(tmp_path))
    assert done.returncode == 0, done.stderr
    out = tmp_path / "out"
    assert sorted(p.name for p in out.iterdir()) == [
        "dep-2.0-py3-none-any.whl",
        "duckdb-1.0-py3-none-any.whl",
    ]
    assert (out / "duckdb-1.0-py3-none-any.whl").read_bytes() == WHEEL
    assert "duckdb-1.0-py3-none-any.whl: sha256 matches pyodide-lock.json" in done.stdout
    assert "dep-2.0-py3-none-any.whl: sha256 matches pyodide-lock.json" in done.stdout


def test_a_package_already_fetched_is_checked_and_kept(tmp_path: Path) -> None:
    source, lock, listed, out = _setup(tmp_path)
    assert _fetch(source, lock, listed, out).returncode == 0
    (source / "duckdb-1.0-py3-none-any.whl").unlink()
    done = _fetch(source, lock, listed, out)
    assert done.returncode == 0, done.stderr
    assert "duckdb-1.0-py3-none-any.whl: already fetched, sha256 matches" in done.stdout


def test_a_file_whose_hash_does_not_match_stops_the_install(tmp_path: Path) -> None:
    source, lock, listed, out = _setup(tmp_path)
    (source / "duckdb-1.0-py3-none-any.whl").write_bytes(WHEEL + b"!")
    done = _fetch(source, lock, listed, out)
    assert done.returncode == 1
    assert "duckdb-1.0-py3-none-any.whl: sha256 does not match pyodide-lock.json" in done.stderr
    assert not (out / "duckdb-1.0-py3-none-any.whl").exists()


def test_a_listed_package_missing_from_the_lock_stops_the_install(tmp_path: Path) -> None:
    source, lock, listed, out = _setup(tmp_path)
    listed.write_text(json.dumps(["duckdb", "nope"]))
    done = _fetch(source, lock, listed, out)
    assert done.returncode == 1
    assert "nope: not in pyodide-lock.json" in done.stderr
