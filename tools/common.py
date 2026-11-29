"""Gedeelde hulpfuncties voor de vertaalpijplijn."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
PROMPTS_DIR = ROOT / "prompts"
LOGS_DIR = ROOT / "logs"


def load_env() -> None:
    """Lees .env in de projectroot (KEY=VALUE), zonder dotenv-afhankelijkheid."""
    import os

    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


def load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_book(bookdir: str | Path) -> tuple[Path, dict]:
    bookdir = Path(bookdir).resolve()
    book = load_yaml(bookdir / "book.yaml")
    book.setdefault("slug", bookdir.name)
    return bookdir, book


def load_models() -> dict:
    return load_yaml(CONFIG_DIR / "models.yaml")


def stage_max_tokens(cfg: dict, stage: str) -> int:
    value = cfg.get("max_tokens", 12000)
    if isinstance(value, dict):
        return int(value.get(stage, 12000))
    return int(value)


def load_pricing() -> dict:
    return json.loads((CONFIG_DIR / "pricing.json").read_text(encoding="utf-8"))


def ensure_dirs(bookdir: Path) -> None:
    for name in ("source", "glossary", "work", "qa", "output"):
        (bookdir / name).mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


TAG_RE = re.compile(r"<[^>]+>")
WORD_RE = re.compile(r"[\wÀ-ÖØ-öø-ÿ]+(?:['’\-][\wÀ-ÖØ-öø-ÿ]+)*", re.UNICODE)


def strip_tags(text: str) -> str:
    return TAG_RE.sub(" ", text)


def word_count(text: str) -> int:
    return len(WORD_RE.findall(strip_tags(text)))


def normalize_space(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\u202f", " ")
    text = re.sub(r"[ \t\r\n]+", " ", text)
    return text.strip()


def inline_balance_ok(text: str) -> bool:
    for tag in ("i", "b", "sup", "sc"):
        if len(re.findall(rf"<{tag}(?:\s[^>]*)?>", text)) != len(re.findall(rf"</{tag}>", text)):
            return False
    # geen andere tags toegestaan
    for tag in re.findall(r"</?([a-zA-Z][\w:-]*)", text):
        if tag.lower() not in {"i", "b", "sup", "sc"}:
            return False
    return True


def log_api(record: dict) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    with (LOGS_DIR / "api.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def total_spent_usd() -> float:
    path = LOGS_DIR / "api.jsonl"
    if not path.exists():
        return 0.0
    total = 0.0
    for line in path.open(encoding="utf-8"):
        try:
            total += json.loads(line).get("cost_usd", 0.0) or 0.0
        except json.JSONDecodeError:
            continue
    return round(total, 4)


def cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    pricing = load_pricing()["models"].get(model)
    if not pricing:
        return 0.0
    return round(prompt_tokens * pricing["in"] + completion_tokens * pricing["out"], 6)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
