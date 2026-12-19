"""Every new MCP tool and dbg_/disasm_ session command is documented in docs/mcp.md (or its own doc),
and the new docs exist and are linked from CLAUDE.md."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SRC = ROOT / "tools" / "lynxdev" / "src" / "lynxdev"
MCP = (ROOT / "docs" / "mcp.md").read_text()
ALL_DOCS = MCP + "".join((ROOT / "docs" / f).read_text() for f in ("DEBUGGER.md", "DISASSEMBLER.md", "WALKTHROUGHS.md"))


def test_new_mcp_tools_are_documented():
    src = (SRC / "mcp_server.py").read_text()
    tools = re.findall(r"@server.tool\(\)\ndef ((?:dbg|disasm|walkthrough)_\w+)\(", src)
    assert len(tools) >= 20
    assert [t for t in tools if t not in MCP] == []


def test_new_session_commands_are_documented():
    src = (SRC / "session.py").read_text()
    cmds = set(re.findall(r'"((?:dbg|disasm)_\w+)": \(', src))
    assert len(cmds) >= 20
    assert [c for c in cmds if c not in ALL_DOCS] == []


def test_docs_exist_and_are_linked():
    claude = (ROOT / "CLAUDE.md").read_text()
    for d in ("DEBUGGER.md", "DISASSEMBLER.md", "WALKTHROUGHS.md"):
        assert (ROOT / "docs" / d).is_file() and d in claude
