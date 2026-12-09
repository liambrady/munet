# -*- coding: utf-8 eval: (blacken-mode 1) -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test CLI host selection diagnostics."""

import io
from contextlib import ExitStack
from unittest.mock import patch

import pytest

from munet import cli


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("count", "% No host[s] specified\n"),
        ("count zzzz", "% Unknown host[s]: zzzz\n"),
        ("count zzzz r2", "% Unknown host[s]: zzzz\n"),
        ("count r2 zzzz", "% Unknown host[s]: zzzz\n"),
        ("count /absent.*/", "% No host[s] matched: /absent.*/\n"),
        ("count * r1", "% Unexpected host[s] selected: r1\n"),
        ("count . r1", "% Unexpected host[s] selected: r1\n"),
        ("count r", "% Unknown host[s]: r\n"),
        (
            "count rr1",
            "% Unknown host[s]: rr1\n"
            "% Did you mean host 'r1' instead of 'rr1'?\n",
        ),
        (
            "count r2 rr1",
            "% Unknown host[s]: rr1\n"
            "% Did you mean host 'r1' instead of 'rr1'?\n",
        ),
        ("ssh-count r2", "% Host[s] not eligible for 'ssh-count': r2\n"),
        ("ssh-count r1 r2", "% Host[s] not eligible for 'ssh-count': r2\n"),
        (
            "ssh-count rr1",
            "% Unknown host[s]: rr1\n"
            "% Did you mean host 'r1' instead of 'rr1'?\n",
        ),
        ("ssh-count rr2", "% Unknown host[s]: rr2\n"),
        ("window-echo text", "% No host[s] matched: text\n"),
    ],
)
async def test_window_errors(unet, line, expected):
    stdout = io.StringIO()
    assert await cli.doline(unet, line, stdout)
    assert stdout.getvalue() == expected


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
@pytest.mark.parametrize(
    ("line", "selected", "command"),
    [
        ("count r1 r2", ["r1", "r2"], None),
        ("count /r[12]/", ["r1", "r2"], None),
        ("count /r1/ r2", ["r1", "r2"], None),
        ("count /absent.*/ r2", ["r2"], None),
        ("ssh-count *", ["r1"], "echo count"),
        ("count .", ["."], None),
        ("window-echo r1 rr2", ["r1"], "echo rr2"),
        ("capture nte0", ["."], "echo nte0"),
    ],
)
async def test_window_execution_unchanged(unet, line, selected, command):
    if command is None:
        command = unet.cli_in_window_cmds["count"][2]
    stdout = io.StringIO()
    # Only replace the external terminal launcher, not CLI parsing or substitution.
    with ExitStack() as stack:
        launches = {
            name: stack.enter_context(patch.object(host, "run_in_window"))
            for name, host in {**unet.hosts, ".": unet}.items()
        }
        assert await cli.doline(unet, line, stdout)
        assert stdout.getvalue() == ""
        for name, launch in launches.items():
            if name in selected:
                launch.assert_called_once_with(command)
            else:
                launch.assert_not_called()


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            "rr1 r2 sh echo hello",
            "% Unknown command: rr1 r2 sh echo hello\n"
            "% Did you mean host 'r1' instead of 'rr1'?\n",
        ),
        (
            "r2 rr1 sh echo hello",
            "% Unknown command: rr1 sh echo hello\n"
            "% Did you mean host 'r1' instead of 'rr1'?\n",
        ),
        ("zzzz sh echo hello", "% Unknown command: zzzz sh echo hello\n"),
    ],
)
async def test_inline_errors(unet, line, expected):
    default = unet.cli_run_cmds.pop("")
    try:
        stdout = io.StringIO()
        assert await cli.doline(unet, line, stdout)
        assert stdout.getvalue() == expected
    finally:
        unet.cli_run_cmds[""] = default


@pytest.mark.parametrize("unet", [True, False], indirect=["unet"])
async def test_inline_execution_unchanged(unet):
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
