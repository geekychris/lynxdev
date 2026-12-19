import shutil

import check_links


def test_offline_links_resolve(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["check_links.py", "--offline"])
    rc = check_links.main()
    assert rc == 0, capsys.readouterr().out


def test_checker_flags_broken_link(tmp_path, monkeypatch, capsys):
    doc = tmp_path / "README.md"
    shutil.copy(check_links.ROOT / "README.md", tmp_path / "ok.md")
    doc.write_text("# Title\n\n[gone](missing.md) [bad](#no-such-heading) [fine](#title)\n")
    monkeypatch.setattr(check_links, "FILES", [doc])
    monkeypatch.setattr(check_links, "ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["check_links.py", "--offline"])
    assert check_links.main() != 0
    out = capsys.readouterr().out
    assert "missing.md" in out and "#no-such-heading" in out and "#title" not in out
