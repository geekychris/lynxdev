import re
import shutil

import check_links

_GAMES_URL = "https://github.com/geekychris/lynx_games"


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


def test_readme_games_table_links_walkthroughs():
    readme = (check_links.ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## The games and the arcade", 1)[1].split("**The arcade**", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| <img ")]
    assert len(rows) == 10

    dirs = []
    for row in rows:
        game = re.search(re.escape(_GAMES_URL) + r"/tree/main/(\w+)\)", row)
        assert game, row
        name = game.group(1)
        assert f"[walkthrough]({_GAMES_URL}/blob/main/{name}/WALKTHROUGH.md)" in row, row
        dirs.append(name)

    games = check_links.ROOT / "games"
    checked_out = {m.parent.name for m in games.glob("*/Makefile")}
    if checked_out:
        assert set(dirs) == checked_out
        for name in dirs:
            assert (games / name / "WALKTHROUGH.md").is_file(), name
