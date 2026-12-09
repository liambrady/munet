# -*- coding: utf-8 eval: (blacken-mode 1) -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test CLI diagnostics without launching commands or windows."""

import io
from types import SimpleNamespace
from unittest.mock import AsyncMock
from unittest.mock import Mock

import pytest

from munet import cli


@pytest.fixture
def cli_unet():
    hosts = {
        name: SimpleNamespace(
            config={"kind": kind}, mgmt_ip=None, mgmt_ip6=None, run_in_window=Mock()
        )
        for name, kind in (
            ("node1", "router"),
            ("node2", "switch"),
            ("switch1", "switch"),
            ("shii", "switch"),
        )
    }
    unet = SimpleNamespace(
        hosts=hosts,
        cli_in_window_cmds={},
        cli_run_cmds={},
        config_dirname="/tmp",
        rundir="/tmp",
        run_in_window=Mock(),
    )
    cli.add_cli_in_window_cmd(unet, "term", "", "", "bash", False, [])
    cli.add_cli_in_window_cmd(unet, "router-term", "", "", "bash", False, ["router"])
    cli.add_cli_in_window_cmd(unet, "window-echo", "", "", "echo {}", False, [])
    cli.add_cli_in_window_cmd(unet, "pcap", "", "", "tshark -i {0}", True, [])
    cli.add_cli_run_cmd(unet, "sh", "", "", "bash -c '{}'", False, [])
    cli.add_cli_run_cmd(unet, "shi", "", "", "bash -c '{}'", False, [])
    return unet


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("term", "% No hosts specified for 'term'\n"),
        ("term zzzz", "% Unknown host[s]: zzzz\n"),
        ("term zzzz node2", "% Unknown host[s]: zzzz\n"),
        ("term node2 zzzz", "% Unknown host[s]: zzzz\n"),
        ("term /absent.*/", "% No hosts matched for 'term': /absent.*/\n"),
        ("router-term node2", "% Host[s] not eligible for 'router-term': node2\n"),
        (
            "router-term node1 node2",
            "% Host[s] not eligible for 'router-term': node2\n",
        ),
        ("term * node1", "% Invalid host selection: node1\n"),
        ("window-echo text", "% No hosts matched for 'window-echo': text\n"),
        ("term nde1", "% Unknown host[s]: nde1\n"
         "% Did you mean host 'node1' instead of 'nde1'?\n"),
        ("term node2 nde1", "% Unknown host[s]: nde1\n"
         "% Did you mean host 'node1' instead of 'nde1'?\n"),
        ("term node", "% Unknown host[s]: node\n"),
        ("router-term node", "% Unknown host[s]: node\n"
         "% Did you mean host 'node1' instead of 'node'?\n"),
        ("router-term switch", "% Unknown host[s]: switch\n"),
    ],
)
async def test_window_errors(cli_unet, line, expected):
    stdout = io.StringIO()
    assert await cli.doline(cli_unet, line, stdout)
    assert stdout.getvalue() == expected
    cli_unet.run_in_window.assert_not_called()
    for host in cli_unet.hosts.values():
        host.run_in_window.assert_not_called()


@pytest.mark.parametrize(
    ("line", "selected", "command"),
    [
        ("term node1 node2", ["node1", "node2"], "bash"),
        ("term /node.*/", ["node1", "node2"], "bash"),
        ("router-term *", ["node1"], "bash"),
        ("term .", ["."], "bash"),
        ("window-echo node1 nde2", ["node1"], "echo nde2"),
        ("pcap nte0", ["."], "tshark -i nte0"),
    ],
)
async def test_window_execution_unchanged(cli_unet, line, selected, command):
    stdout = io.StringIO()
    assert await cli.doline(cli_unet, line, stdout)
    assert stdout.getvalue() == ""
    for name, host in {**cli_unet.hosts, ".": cli_unet}.items():
        if name in selected:
            host.run_in_window.assert_called_once_with(command)
        else:
            host.run_in_window.assert_not_called()


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("nde1 node2 sh echo hello", "% Unknown command: nde1 node2 sh echo hello\n"
         "% Did you mean host 'node1' instead of 'nde1'?\n"),
        ("node2 nde1 sh echo hello", "% Unknown command: nde1 sh echo hello\n"
         "% Did you mean host 'node1' instead of 'nde1'?\n"),
        ("node sh echo hello", "% Unknown command: node sh echo hello\n"),
        ("zzzz sh echo hello", "% Unknown command: zzzz sh echo hello\n"),
    ],
)
async def test_inline_errors(cli_unet, monkeypatch, line, expected):
    run = AsyncMock()
    monkeypatch.setattr(cli, "run_command", run)
    stdout = io.StringIO()
    assert await cli.doline(cli_unet, line, stdout)
    assert stdout.getvalue() == expected
    run.assert_not_awaited()


@pytest.mark.parametrize(
    ("line", "default", "user_input"),
    [
        ("node1 shi echo hello", False, "echo hello"),
        ("node1 sh echo nde1", False, "echo nde1"),
        ("nde1 node2 sh echo hello", True, "nde1 node2 sh echo hello"),
        ("node1 nde2", True, "nde2 "),
    ],
)
async def test_inline_execution_unchanged(cli_unet, monkeypatch, line, default, user_input):
    if default:
        cli.add_cli_run_cmd(cli_unet, "", "", "", "echo {}", False, [])
    run = AsyncMock()
    monkeypatch.setattr(cli, "run_command", run)
    stdout = io.StringIO()
    assert await cli.doline(cli_unet, line, stdout)
    assert stdout.getvalue() == ""
    run.assert_awaited_once()
    assert run.call_args.args[2] == user_input
