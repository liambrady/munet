# -*- coding: utf-8 eval: (blacken-mode 1) -*-
# SPDX-License-Identifier: GPL-2.0-or-later
#
# December 9 2026, Liam Brady <lbrady@labn.net>
#
# Copyright 2026, LabN Consulting, L.L.C.
#
"""Test CLI host selection diagnostics."""

import io

import pytest

from munet import cli
from munet.exceptions import MunetInvalidRegexError


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
@pytest.mark.parametrize(
    "line",
    [
        "count",
        "count zzzz",
        "count zzzz r2",
        "count r2 zzzz",
        "count /absent.*/",
        "count /[abc/",
        "count /[abc/ r1",
        "count r1 /[abc/",
        "count * r1",
        "count . r1",
        "count r",
        "count rr1",
        "count r2 rr1",
        "ssh-count r2",
        "ssh-count r1 r2",
        "ssh-count rr1",
        "ssh-count rr2",
        "window-echo text",
    ],
)
async def test_window_errors(unet, line):
    stdout = io.StringIO()
    assert await cli.doline(unet, line, stdout)
    # All CLI errors here begin with %
    assert "%" in stdout.getvalue()


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
@pytest.mark.parametrize(
    "line",
    [

        "rr1 r2 sh echo hello",
        "r2 rr1 sh echo hello",
        "zzzz sh echo hello",
    ],
)
async def test_inline_errors(unet, line):
    default = unet.cli_run_cmds.pop("")
    try:
        stdout = io.StringIO()
        assert await cli.doline(unet, line, stdout)
        # All CLI errors begin with %
        assert "%" in stdout.getvalue()
    finally:
        unet.cli_run_cmds[""] = default


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
async def test_inline_execution(unet):
    stdout = io.StringIO()
    assert await cli.doline(unet, "r1 sh echo rr2", stdout)
    assert stdout.getvalue().strip() == "rr2"

    stdout = io.StringIO()
    assert await cli.doline(unet, "r1 rr2", stdout)
    assert stdout.getvalue().strip() == "name:r1 echo:rr2"


def test_ambiguous_host_suggestion():
    stdout = io.StringIO()
    cli.suggest_host(stdout, "node", {"node1", "node2"})
    assert stdout.getvalue() == ""


def test_unique_host_suggestion():
    stdout = io.StringIO()
    cli.suggest_host(stdout, "nde1", {"node1", "node2"})
    assert "node1" in stdout.getvalue()


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
@pytest.mark.parametrize(
    ("line", "selected"),
    [
        ("@sshserver", ["r1"]),
        ("@sshserver @remotessh", ["r1", "r3"]),
        ("@sshserver r2 /r3/", ["r1", "r2", "r3"]),
        ("@sshserver r1", ["r1", "r1"]),
        ("@sshserver /r1/", ["r1", "r1"]),
        ("@z_kind r2", ["r2"]),
        ("@z_kind", []),
    ],
)
async def test_kind_selection(unet, line, selected):
    stdout = io.StringIO()
    assert await cli.doline(unet, f"{line} sh echo selected", stdout)
    output = stdout.getvalue()
    if selected:
        assert output.count("selected") == len(selected)
        assert [
            line.split(": ", 1)[1].split()[0]
            for line in output.splitlines()
            if line.startswith("------ Host: ")
        ] == selected
    else:
        assert "%" in output
        assert "selected" not in output


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
@pytest.mark.parametrize(
    "line",
    [
        "@nonexistent sh echo executed",
        "r1 @nonexistent sh echo executed",
        "@nonexistent",
        "@z_kind",
        "/absent.*/",
        "count @nonexistent",
        "count @z_kind",
        "ssh-count @remotessh",
        "window-echo @z_kind text",
        "@z_kind toplevel-ip link show",
    ],
)
async def test_kind_selection_errors(unet, line):
    stdout = io.StringIO()
    assert await cli.doline(unet, line, stdout)
    assert "%" in stdout.getvalue()


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
async def test_kind_selector_in_command_arguments(unet):
    stdout = io.StringIO()
    assert await cli.doline(unet, "r1 sh echo @nonexistent", stdout)
    assert stdout.getvalue().strip() == "@nonexistent"


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
@pytest.mark.parametrize(
    ("selectors", "kinds", "selected"),
    [
        ("@sshserver r2 /r3/", [], ["r1", "r2", "r3"]),
        ("@sshserver r1", [], ["r1", "r1"]),
        ("@sshserver @remotessh", ["sshserver"], ["r1"]),
        ("@remotessh", ["sshserver"], []),
    ],
)
async def test_window_kind_selection(unet, selectors, kinds, selected):
    hosts, remainder, explicit = cli.win_cmd_host_split(
        unet, selectors, kinds, False
    )
    assert hosts == selected
    assert not remainder
    assert explicit


def test_invalid_host_regex():
    with pytest.raises(MunetInvalidRegexError):
        cli.get_host_regex("/[abc/")


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
@pytest.mark.parametrize("selectors", ["/[abc/", "/[abc/ r1", "r1 /[abc/"])
async def test_invalid_regex_selection(unet, selectors):
    stdout = io.StringIO()
    assert await cli.doline(unet, f"{selectors} sh echo executed", stdout)
    output = stdout.getvalue()
    assert "%" in output
    assert "executed" not in output.splitlines()

    with pytest.raises(MunetInvalidRegexError):
        cli.win_cmd_host_split(unet, selectors, [], False)


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
async def test_invalid_regex_in_command_arguments(unet):
    stdout = io.StringIO()
    assert await cli.doline(unet, "r1 sh echo /[abc/", stdout)
    assert stdout.getvalue().strip() == "/[abc/"
