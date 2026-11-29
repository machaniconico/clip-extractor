"""Static checks for the Windows launch and shortcut wiring."""

from pathlib import Path


ROOT = Path(__file__).parent.parent


def test_default_batch_forwards_launcher_arguments():
    source = (ROOT / "Clip Extractor.bat").read_text(encoding="cp932")

    assert "%PYTHON_CMD% launcher.py %*" in source


def test_default_batch_updates_ytdlp_before_launch():
    source = (ROOT / "Clip Extractor.bat").read_text(encoding="cp932")
    lines = source.splitlines()
    upgrade_lines = [
        index
        for index, line in enumerate(lines)
        if "pip install --upgrade" in line and '"yt-dlp[default]"' in line
    ]

    assert upgrade_lines
    assert any(
        lines.index(":found_python") < index < lines.index("%PYTHON_CMD% launcher.py %*")
        for index in upgrade_lines
    )


def test_combined_batch_requests_obs_launch():
    source = (ROOT / "Clip Extractor with OBS.bat").read_text(encoding="ascii")

    assert 'call "%~dp0Clip Extractor.bat" --with-obs' in source


def test_setup_creates_only_the_default_desktop_shortcut():
    source = (ROOT / "setup.bat").read_text(encoding="cp932")

    assert source.count("$ws.CreateShortcut(") == 1
    assert "Clip Extractor.lnk" in source
    assert "Clip Extractor + OBS.lnk" not in source
    assert ".Arguments = '--with-obs'" not in source


def test_setup_updates_ytdlp_after_installing_requirements():
    source = (ROOT / "setup.bat").read_text(encoding="cp932")
    upgrade_command = 'pip install --upgrade "yt-dlp[default]"'

    assert upgrade_command in source
    assert source.index(upgrade_command) > source.index("pip install -r requirements.txt")


def _unescaped_parens_in_block_echoes(source: str) -> list[str]:
    # cmd は ( ... ) ブロックを丸ごと先に解釈する。ブロック内の echo に
    # エスケープしていない ")" があるとそこでブロックが閉じ、構文エラーで
    # バッチ全体が落ちる(どの分岐を通るかに関係なく)。
    import re

    offenders = []
    depth = 0
    for number, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("::") or stripped.lower().startswith("rem "):
            continue
        is_echo = re.match(r"(?i)echo[ .]", stripped) is not None
        unescaped = re.sub(r"\^[()]", "", stripped)
        # 管理者コンソール(UAC 昇格)ではブロック内の全角かっこや、日本語入りの
        # 引用符を cmd が読み違え、"/ was unexpected at this time." で落ちた。
        risky_in_block = re.search(r'[\uff08\uff09]|"[^"]*[^\x00-\x7f][^"]*"', stripped)
        if depth > 0 and risky_in_block:
            offenders.append(f"{number}: {stripped}")
            continue
        if is_echo:
            if depth > 0 and ("(" in unescaped or ")" in unescaped):
                offenders.append(f"{number}: {stripped}")
            continue
        unquoted = re.sub(r'"[^"]*"', "", unescaped)
        depth = max(0, depth + unquoted.count("(") - unquoted.count(")"))
    return offenders


def test_block_echoes_escape_parentheses_in_all_batches():
    for path in sorted(ROOT.glob("*.bat")):
        source = path.read_text(encoding="cp932")
        assert _unescaped_parens_in_block_echoes(source) == [], path.name


def test_paren_checker_flags_the_setup_regression():
    broken = 'if exist x (\r\n    echo a\r\n) else (\r\n    echo see (https://example.com) now\r\n)\r\n'
    assert _unescaped_parens_in_block_echoes(broken) == [
        "4: echo see (https://example.com) now"
    ]


def test_paren_checker_flags_fullwidth_and_japanese_quotes_in_blocks():
    broken = (
        'if errorlevel 1 (\r\n'
        '    echo 失敗しました\uff08あとで再実行\uff09\r\n'
        '    choice /c NY /n /m "導入しますか？ (推奨) / Y"\r\n'
        ')\r\n'
    )
    assert [line.split(":")[0] for line in _unescaped_parens_in_block_echoes(broken)] == ["2", "3"]


def test_batches_have_no_utf8_bom():
    # BOM 付きだと既定のコードページ(932)で 1 行目の @echo off が壊れる。
    for path in sorted(ROOT.glob("*.bat")):
        assert not path.read_bytes().startswith(b"\xef\xbb\xbf"), path.name


def test_setup_detects_claude_without_running_it():
    source = (ROOT / "setup.bat").read_text(encoding="cp932")
    assert "where claude >nul 2>&1" in source
    assert "claude --version" not in source


def test_batches_are_shift_jis_without_utf8_codepage_switch():
    # chcp 65001 + UTF-8 の日本語バッチは、goto や外部コマンドの後に cmd が
    # 読み取り位置を行の途中へずらし、"/ was unexpected" 等で落ちる。
    # 日本の Windows 既定の CP932 で保存し、コードページは切り替えない。
    for path in sorted(ROOT.glob("*.bat")):
        data = path.read_bytes()
        data.decode("cp932")
        assert b"chcp 65001" not in data, path.name
