"""Every text of the interface and every server message must be translated."""
import ast
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app

APP = Path(__file__).resolve().parents[1] / "app"
STATIC = APP / "static"
UPDATE_SCRIPT = APP.parents[1] / "scripts" / "update.sh"
LANGUAGES = sorted(p.stem for p in (STATIC / "lang").glob("*.js"))
STRING = r'"(?:[^"\\]|\\.)*"'


def translations(code):
    source = (STATIC / "lang" / f"{code}.js").read_text(encoding="utf-8")
    pairs = re.findall(rf"({STRING}):\s*({STRING})", source)
    keys = [json.loads(k) for k, _ in pairs]
    assert len(keys) == len(set(keys)), "duplicate key"
    return {json.loads(k): json.loads(v) for k, v in pairs}


class PageTexts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.texts, self.skip = set(), 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.skip or tag == "script" or attrs.get("translate") == "no":
            self.skip += tag not in ("input", "img", "br", "link", "meta")
            return
        self.texts |= {attrs[a] for a in ("title", "placeholder", "aria-label") if attrs.get(a)}

    def handle_endtag(self, tag):
        self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip:
            self.texts.add(data.strip())


def page_texts():
    parser = PageTexts()
    parser.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    # texts without any word stay as they are (icons, "%"), like the product name
    return {t for t in parser.texts if re.search(r"[A-Za-zÀ-ÿ]{2}", t)} - {"Sumptus"}


def script_texts():
    texts = set()
    for path in STATIC.glob("*.js"):
        if path.name == "i18n.js":
            continue
        source = path.read_text(encoding="utf-8")
        texts |= {json.loads(s) for s in re.findall(rf"\bt\(({STRING})", source)}
        for one, many in re.findall(rf"\btn\([^\"]*?({STRING}), ({STRING})", source):
            texts |= {json.loads(one), json.loads(many)}
    return texts


def server_texts():
    """Messages of HTTPException / ValueError; f-string values become {…}."""
    texts = set()
    for name in ("routes/api.py", "auth.py", "recurring.py", "updates.py"):
        for node in ast.walk(ast.parse((APP / name).read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("HTTPException", "ValueError")):
                continue
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    texts.add(arg.value)
                elif isinstance(arg, ast.JoinedStr):
                    texts.add("server:" + "".join(
                        v.value if isinstance(v, ast.Constant) else "{}" for v in arg.values))
    texts |= set(re.findall(r'self\.error = "([^"]+)"', (APP / "updates.py").read_text(encoding="utf-8")))
    for message in re.findall(r'\bfail "([^"]+)"', UPDATE_SCRIPT.read_text(encoding="utf-8")):
        model = re.sub(r"\$[A-Z]+", "{}", message)
        texts.add(message if model == message else "server:" + model)
    return texts - {"response too large", "unexpected release tag"}  # never shown


@pytest.mark.parametrize("code", LANGUAGES)
def test_everything_is_translated(code):
    known = translations(code)
    models = {re.sub(r"\{\w+\}", "{}", k) if k.startswith("server:") else k for k in known}
    missing = (page_texts() | script_texts() | server_texts()) - models
    assert not missing


@pytest.mark.parametrize("code", LANGUAGES)
def test_translations_keep_their_values(code):
    for source, text in translations(code).items():
        assert text.strip(), source
        assert sorted(re.findall(r"\{\w+\}", source)) == sorted(re.findall(r"\{\w+\}", text)), source


@pytest.mark.parametrize("code", LANGUAGES)
def test_language_is_loaded_and_offered(code):
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    assert f"/static/lang/{code}.js" in page
    assert f'<option value="{code}">' in page


def test_csv_export_language(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "csv.db"))
    db.init_db()
    client = TestClient(app)
    for code in LANGUAGES:
        header = client.get(f"/api/export/csv?lang={code}").text.lstrip("\ufeff").splitlines()[0]
        texts = translations(code)
        assert header.startswith(";".join(texts[k] for k in ("Date", "Libellé", "Description", "Montant (€)", "Catégorie")))
    assert "Date;Libellé" in client.get("/api/export/csv?lang=xx").text
