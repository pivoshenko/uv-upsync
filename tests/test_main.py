"""Module that contains tests for the module that contains the CLI entry point."""

from __future__ import annotations

import json
import typing
import subprocess

import httpx
import pytest

from click.testing import CliRunner
from packaging.version import Version

from uv_upsync import __main__ as upsync


if typing.TYPE_CHECKING:
    import pathlib

    from pytest_mock import MockerFixture


PYPROJECT = """\
[project]
name = "fixture"
version = "0.1.0"
dependencies = [
    # keep this comment
    "alpha >= 1.0.0 ; python_version >= '3.8'",
    "widget>=1.0.0",
    "gadget>=1.0.0",
]
"""

VERSIONS = {
    "alpha": [Version("1.0.0"), Version("2.0.0")],
    "widget": [Version("1.0.0"), Version("2.0.0")],
    "gadget": [Version("1.0.0")],
}

RESOLVER_ERROR = "Because gadget==1.0.0 depends on widget<2 and you require widget>=2.0.0, ..."


@pytest.fixture(autouse=True)
def lock_calls(mocker: MockerFixture) -> list[list[str]]:
    """Fake `uv lock`: it fails whenever the project asks for widget 2, like gadget's cap."""
    calls: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: typing.Any) -> subprocess.CompletedProcess[str]:  # noqa: ANN401
        calls.append(command)
        if "widget>=2.0.0" in (kwargs["cwd"] / "pyproject.toml").read_text():
            raise subprocess.CalledProcessError(1, command, output="", stderr=RESOLVER_ERROR)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    mocker.patch("subprocess.run", side_effect=fake_run)
    return calls


@pytest.fixture
def project(tmp_path: pathlib.Path) -> pathlib.Path:
    (tmp_path / "pyproject.toml").write_text(PYPROJECT)
    return tmp_path


@pytest.fixture
def versions(mocker: MockerFixture) -> None:
    mocker.patch("uv_upsync.pypi.PyPIClient.fetch_many", return_value=VERSIONS)


def _invoke(project: pathlib.Path, *args: str) -> typing.Any:  # noqa: ANN401
    return CliRunner().invoke(upsync.cli, ["--project", str(project), "--color", "never", *args])


# == Package Index ==


@pytest.mark.parametrize("args", [(), ("--check",)])
def test_unreachable_index_is_an_error(
    mocker: MockerFixture,
    capsys: pytest.CaptureFixture[str],
    project: pathlib.Path,
    args: tuple[str, ...],
) -> None:
    mocker.patch("httpx.Client.get", side_effect=httpx.ConnectError("connection refused"))
    mocker.patch("sys.argv", ["uv-upsync", "--project", str(project), "--color", "never", *args])

    with pytest.raises(SystemExit) as exc_info:
        upsync.main()

    assert exc_info.value.code == upsync.ERROR_EXIT_CODE
    stderr = capsys.readouterr().err
    assert "error: Failed to fetch versions for " in stderr
    assert "connection refused" in stderr
    assert (project / "pyproject.toml").read_text() == PYPROJECT


# == Preview ==


@pytest.mark.usefixtures("versions")
def test_check_ignores_upgrades_that_do_not_lock(
    project: pathlib.Path, lock_calls: list[list[str]]
) -> None:
    (project / "pyproject.toml").write_text(PYPROJECT.replace("alpha >= 1.0.0", "alpha >= 2.0.0"))
    before = (project / "pyproject.toml").read_bytes()

    result = _invoke(project, "--check")

    assert result.exit_code == 0
    assert "Held back widget v1.0.0 -> v2.0.0 (conflicts with gadget)" in result.stderr
    assert "can be upgraded" not in result.stderr
    assert (project / "pyproject.toml").read_bytes() == before
    assert lock_calls
    assert all("--dry-run" in command for command in lock_calls)


@pytest.mark.usefixtures("versions")
def test_check_counts_only_upgrades_that_lock(
    project: pathlib.Path, lock_calls: list[list[str]]
) -> None:
    result = _invoke(project, "--check")

    assert result.exit_code == 1
    assert result.stdout.splitlines()[1:] == [
        "Would update alpha v1.0.0 -> v2.0.0",
        "Would update 1 dependency in pyproject.toml",
    ]
    assert "warning: Held back widget v1.0.0 -> v2.0.0 (conflicts with gadget)" in result.stderr
    assert "warning: 1 dependency can be upgraded" in result.stderr
    assert (project / "pyproject.toml").read_text() == PYPROJECT
    assert all("--dry-run" in command for command in lock_calls)


@pytest.mark.usefixtures("versions")
def test_dry_run_locks_without_writing(project: pathlib.Path, lock_calls: list[list[str]]) -> None:
    result = _invoke(project, "--dry-run")

    assert result.exit_code == 0
    assert result.stdout.splitlines()[1:] == [
        "Would update alpha v1.0.0 -> v2.0.0",
        "Would update 1 dependency in pyproject.toml",
    ]
    assert "Updated" not in result.stdout
    assert "Locked" not in result.stdout
    assert "warning: Held back widget v1.0.0 -> v2.0.0 (conflicts with gadget)" in result.stderr
    assert "warning: Dry run enabled, no changes were written to pyproject.toml" in result.stderr
    assert (project / "pyproject.toml").read_text() == PYPROJECT
    assert lock_calls
    assert all("--dry-run" in command for command in lock_calls)


@pytest.mark.usefixtures("versions")
def test_check_json_reports_held_back(project: pathlib.Path) -> None:
    result = _invoke(project, "--check", "--format", "json")

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert [entry["name"] for entry in payload["updated"]] == ["alpha"]
    assert [entry["name"] for entry in payload["held_back"]] == ["widget"]
    assert (project / "pyproject.toml").read_text() == PYPROJECT


@pytest.mark.usefixtures("versions")
def test_strict_check_fails_and_restores(project: pathlib.Path) -> None:
    result = _invoke(project, "--check", "--strict")

    assert result.exit_code == upsync.ERROR_EXIT_CODE
    assert "error: Failed to lock the dependencies" in result.stderr
    assert (project / "pyproject.toml").read_text() == PYPROJECT


@pytest.mark.usefixtures("versions")
@pytest.mark.parametrize(("flag", "exit_code"), [("--check", 1), ("--dry-run", 0)])
def test_no_lock_preview_counts_every_candidate(
    project: pathlib.Path, lock_calls: list[list[str]], flag: str, exit_code: int
) -> None:
    result = _invoke(project, "--no-lock", flag)

    assert result.exit_code == exit_code
    assert "Would update alpha v1.0.0 -> v2.0.0" in result.stdout
    assert "Would update widget v1.0.0 -> v2.0.0" in result.stdout
    assert "Would update 2 dependencies in pyproject.toml" in result.stdout
    assert lock_calls == []
    assert (project / "pyproject.toml").read_text() == PYPROJECT


@pytest.mark.usefixtures("versions")
def test_real_run_writes_and_holds_back(project: pathlib.Path, lock_calls: list[list[str]]) -> None:
    result = _invoke(project)

    assert result.exit_code == 0
    assert "Updated alpha v1.0.0 -> v2.0.0" in result.stdout
    assert "Updated 1 dependency in pyproject.toml" in result.stdout
    assert "Locked dependencies" in result.stdout
    assert "Would update" not in result.stdout
    assert "warning: Held back widget v1.0.0 -> v2.0.0 (conflicts with gadget)" in result.stderr
    assert (project / "pyproject.toml").read_text() == PYPROJECT.replace(
        "alpha >= 1.0.0", "alpha >= 2.0.0"
    )
    assert not any("--dry-run" in command for command in lock_calls)


# == Verbose Skips ==


@pytest.mark.usefixtures("versions")
@pytest.mark.parametrize(
    ("specifier", "args", "expected"),
    [
        (
            "alpha >= 1.0.0 ; python_version >= '3.8'",
            ("--exclude", "alpha"),
            "Skipping alpha >= 1.0.0 ; python_version >= '3.8' (excluded)",
        ),
        (
            "not a valid !! specifier",
            (),
            "Skipping 'not a valid !! specifier' (not a valid specifier)",
        ),
    ],
)
def test_verbose_skip_is_logged_once(
    project: pathlib.Path, specifier: str, args: tuple[str, ...], expected: str
) -> None:
    (project / "pyproject.toml").write_text(
        PYPROJECT.replace("alpha >= 1.0.0 ; python_version >= '3.8'", specifier)
    )

    result = _invoke(project, "--dry-run", "-v", *args)

    assert result.exit_code == 0
    assert result.stdout.splitlines().count(expected) == 1
