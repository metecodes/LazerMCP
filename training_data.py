"""Consented drawings kept for training our own model. Off unless the user opted in.

Nothing is stored for guests, API keys, organization/dealer accounts, minors (the consent
asks for 18+), or anyone who has not accepted CONSENT_VERSION. Every row carries where the
design came from; a row whose author is not known stays "unknown" and is not exported by
default, because a chat client's provider may restrict training on what it wrote.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

from studio_store import now_iso, read_json, write_json

# Change this when the consent text changes: older answers then stop counting.
CONSENT_VERSION = "2026-12-25-taslak"
TABLE = "lasermcp_training_examples"
STORE = "training_examples.json"
MAX_SVG_CHARS = 400_000
REDACTED = "[gizli]"
SAMPLE_TEXT = "LASER"

# Set by the code that knows who drew the design; unset means "unknown".
_origin: ContextVar[dict[str, Any] | None] = ContextVar("lasermcp_training_origin", default=None)


@contextmanager
def origin(source: str, prompt: str = "", *, request: str = "", plan: dict[str, Any] | None = None,
           thickness: Any = None, skip: bool = False) -> Iterator[None]:
    token = _origin.set({"source": source, "prompt": prompt, "request": request, "plan": plan,
                         "thickness": thickness, "skip": skip})
    try:
        yield
    finally:
        _origin.reset(token)


# --- consent -----------------------------------------------------------------------------


def eligible(user: dict[str, Any] | None) -> bool:
    """Only personal accounts: organization keys and dealer/school accounts never take part."""
    from supabase_auth import account_model_of

    return bool(user and user.get("id")) and account_model_of(user) == "user"


def consent_state(user: dict[str, Any] | None) -> dict[str, Any]:
    row = (user or {}).get("training_consent")
    row = row if isinstance(row, dict) else {}
    granted = bool(row.get("granted") is True and row.get("adult") is True and row.get("version") == CONSENT_VERSION)
    return {"granted": granted and eligible(user), "eligible": eligible(user), "version": CONSENT_VERSION,
            "at": row.get("at") if granted else None}


def set_consent(user: dict[str, Any], granted: bool, *, adult: bool = False) -> dict[str, Any]:
    """Save the answer on the account. Withdrawing also deletes everything already kept."""
    from supabase_auth import _persist_user

    if granted and not eligible(user):
        raise ValueError("Bu hesap türü eğitim iznine kapalı.")
    if granted and not adult:
        raise ValueError("İzin vermek için 18 yaşından büyük olduğunu onayla.")
    saved = {**user, "training_consent": {"granted": bool(granted), "adult": bool(adult and granted),
                                          "version": CONSENT_VERSION, "at": now_iso()}}
    _persist_user(saved)
    if not granted:
        delete_for(str(user.get("id") or ""))
    return consent_state(saved)


# --- personal data -----------------------------------------------------------------------

_W = r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]+"
_PERSONAL = [
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    re.compile(r"(?:https?://|www\.)\S+", re.I),
    re.compile(r"\bTR\d{2}(?:\s?\d){22}\b", re.I),
    re.compile(r"(?<!\d)(?:\+?90[\s.-]?)?\(?0?5\d{2}\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}(?!\d)"),
    re.compile(r"\+\d{1,3}[\s.-]?(?:\d[\s.-]?){7,12}"),
    re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)"),
    # Schools, streets and people introduced by a cue word.
    re.compile(rf"(?:{_W}\s+){{1,5}}(?:[İIiı]lkokulu|Ortaokulu|Lisesi|Okulu|Koleji|Üniversitesi|Anaokulu|School|College|University)\w*"),
    re.compile(rf"(?:{_W}\s+){{1,3}}(?:Mahallesi|Mah\.|Caddesi|Cad\.|Soka[kğ]ı?|Sok\.|Bulvarı)(?:\s*No\s*[:.]?\s*\d+)?"),
    re.compile(rf"\b{_W}(?:\s+{_W})?\s+(?:Bey|Hanım|Öğretmen|Hoca)\b"),
    re.compile(rf"(?:(?<=\badım )|(?<=\bismim )|(?<=\bname is )){_W}(?:\s+{_W})?"),
]
_TEXT_KEYS = {"text", "value", "content", "label", "caption", "title"}
_TEXT_PARENTS = {"markings", "marks", "surface_texts", "items", "engraving_composition", "labels", "texts", "engraving"}
_WORDS = {"text", "path", "icon", "line", "image", "engrave", "cut", "label", "logo", "graphic"}


def redact(text: Any) -> str:
    out = str(text or "")
    for pattern in _PERSONAL:
        out = pattern.sub(REDACTED, out)
    return out


def _engraved(node: Any, inside: bool = False) -> set[str]:
    """Texts the user wanted on the part. They are the likeliest place for a person's name."""
    found: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            here = inside or key in _TEXT_PARENTS or str(node.get("type") or "") == "marking"
            if isinstance(value, str):
                if key == "text" or (here and key in _TEXT_KEYS):
                    word = value.strip()
                    if any(ch.isalpha() for ch in word) and word.lower() not in _WORDS:
                        found.add(word)
            else:
                found |= _engraved(value, here)
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, str) and inside and any(ch.isalpha() for ch in item) and item.strip().lower() not in _WORDS:
                found.add(item.strip())
            else:
                found |= _engraved(item, inside)
    return found


def _swap(node: Any, words: list[str]) -> Any:
    if isinstance(node, dict):
        return {key: _swap(value, words) for key, value in node.items()}
    if isinstance(node, list):
        return [_swap(value, words) for value in node]
    if isinstance(node, str):
        for word in words:
            node = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", SAMPLE_TEXT, node, flags=re.I)
        return redact(node)
    return node


def clean(prompt: str, request: str, plan: dict[str, Any], extra_texts: Any = None) -> tuple[str, str, dict[str, Any], bool]:
    """(prompt, request, plan, has_text) with contact details removed and engraved words replaced."""
    words = sorted(_engraved(plan) | _engraved({"surface_texts": extra_texts or []}), key=len, reverse=True)
    return _swap(prompt, words), _swap(request, words), _swap(copy.deepcopy(plan), words), bool(words)


def _clean_svg(svg: str) -> str:
    """Drawing only. Text elements cannot be judged, so such a file is not kept at all."""
    if not svg or len(svg) > MAX_SVG_CHARS or re.search(r"<(?:\w+:)?(?:text|image)\b", svg, re.I):
        return ""
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S)
    return re.sub(r"<((?:\w+:)?(?:title|desc|metadata))\b[^>]*?(?:/>|>.*?</\1\s*>)", "", svg, flags=re.S | re.I)


# --- storage -----------------------------------------------------------------------------


def _remote() -> bool:
    from persist.env import uses_supabase_app_db

    return uses_supabase_app_db()


def owner_hash(user_id: str) -> str:
    return hashlib.sha256(("training:" + str(user_id)).encode("utf-8")).hexdigest()


def _insert(row: dict[str, Any]) -> None:
    if _remote():
        from persist.supabase_rest import rest

        rest(TABLE, method="POST", body=row, prefer="return=minimal")
        return
    kept = read_json(STORE, [])
    write_json(STORE, [*(kept if isinstance(kept, list) else []), row])


def delete_for(user_id: str) -> None:
    if not user_id:
        return
    owner = owner_hash(user_id)
    if _remote():
        from persist.supabase_rest import rest

        rest(TABLE, method="DELETE", params={"owner_hash": f"eq.{owner}"})
        return
    kept = read_json(STORE, [])
    write_json(STORE, [r for r in kept if isinstance(r, dict) and r.get("owner_hash") != owner])


def all_rows() -> list[dict[str, Any]]:
    if _remote():
        from persist.supabase_rest import rows

        return rows(TABLE, order="created_at.asc,id.asc")
    kept = read_json(STORE, [])
    return kept if isinstance(kept, list) else []


def consenting_owners() -> set[str]:
    from supabase_auth import _users

    return {owner_hash(str(user["id"])) for user in _users() if consent_state(user)["granted"]}


def _svg_of(file_id: str) -> str:
    from boxes_adapter import OUTPUT_DIR

    name = str(file_id or "")
    if not name.endswith(".svg") or "/" in name or "\\" in name:
        return ""
    path = OUTPUT_DIR / name
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def record(result: dict[str, Any], principal: dict[str, Any] | None) -> bool:
    """Keep one finished design if its owner consented. Never raises: saving must not break drawing."""
    try:
        if not principal or principal.get("provider") != "google":
            return False
        came = _origin.get()
        # Paths that do not say who drew the design (photo traces, templates) are not kept.
        if came is None or came.get("skip") or str(result.get("final_status") or "") not in {"PROTOTYPE READY", "PRODUCTION READY"}:
            return False
        from supabase_auth import user_by_id

        user = user_by_id(str(principal.get("id") or ""))
        if not consent_state(user)["granted"]:
            return False
        params = result.get("parameters") if isinstance(result.get("parameters"), dict) else {}
        prompt = str(came.get("prompt") or params.get("what_you_see") or "")[:4000]
        plan = came.get("plan") if isinstance(came.get("plan"), dict) else {}
        parts = plan.get("primitives") or result.get("primitives")
        plan = {"primitives": parts if isinstance(parts, list) else [],
                "parameters": plan.get("parameters") if isinstance(plan.get("parameters"), dict) else {},
                "summary": str(plan.get("summary") or "")[:240]}
        texts = params.get("surface_texts")
        prompt, request, plan, has_text = clean(prompt, str(came.get("request") or "")[:8000], plan, texts)
        # Letters are drawn as paths, so a drawing with engraved words is kept as a recipe only.
        svg = "" if has_text else _clean_svg(_svg_of(str(result.get("file_id") or "")))
        if not plan["primitives"] and not svg:
            return False
        try:
            thickness = float(came.get("thickness") or params.get("thickness") or 3.0)
        except (TypeError, ValueError):
            thickness = 3.0
        _insert({
            "id": str(uuid.uuid4()), "created_at": now_iso(), "owner_hash": owner_hash(str(user["id"])),
            "consent_version": CONSENT_VERSION, "source": str(came.get("source") or "unknown")[:120],
            "prompt": prompt, "request": request, "thickness": thickness, "plan": plan, "svg": svg or None,
            "final_status": str(result.get("final_status")), "production": result.get("final_status") == "PRODUCTION READY",
        })
        return True
    except Exception as exc:
        try:
            from telemetry import emit

            emit("warn", "training_record_failed", type(exc).__name__)
        except Exception:
            pass
        return False


# --- export ------------------------------------------------------------------------------

_OWN = ("planner", "upload", "lasermcp-tuned", "local:")


def own_source(source: str) -> bool:
    """True when every author of the design is the user, our planner or our own model."""
    names = [n for n in str(source or "unknown").split("+") if n]
    return bool(names) and all(n.startswith(_OWN) for n in names)


def quality_label(row: dict[str, Any]) -> tuple[str, list[str]]:
    """good = passes the same faithfulness filter as collected examples; upload = drawing without a recipe."""
    from tools.train import quality_problems

    prims = (row.get("plan") or {}).get("primitives") or []
    if not prims:
        return "upload", []
    if not str(row.get("prompt") or "").strip():
        return "rejected", ["no request text"]
    from ai_cache import match_maker, simple_box_request

    if simple_box_request(str(row["prompt"])) or match_maker(str(row["prompt"])):
        return "rejected", ["drawn by a template or the box engine already"]
    problems = quality_problems(str(row["prompt"]), prims)
    return ("rejected", problems) if problems else ("good", [])


def to_example(row: dict[str, Any]) -> dict[str, Any]:
    """One line of tools/train.py's examples.jsonl."""
    from tools.train import answer_json, studio_request, user_text

    request = str(row.get("request") or "") or studio_request(str(row["prompt"]))
    return {"prompt_id": "user-" + str(row["id"]), "prompt": row["prompt"], "thickness": float(row.get("thickness") or 3.0),
            "teacher": row.get("source"), "kind": "draft", "user": user_text(request, row.get("thickness") or 3.0),
            "assistant": answer_json(row["plan"]), "parts": len(row["plan"]["primitives"])}


def dumps(row: dict[str, Any]) -> str:
    return json.dumps(row, ensure_ascii=False)
