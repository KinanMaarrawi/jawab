"""Claude-composed prose: the reading above search results, and the Trail's `shares` lines.

Everything here is optional. With no credential, or past the monthly ceiling, the caller gets
None and the UI falls back to plain ranked passages — the app never depends on this working.

Two guards keep the bill flat:
  - a disk cache keyed on the normalised input plus a prompt version, so a repeated question
    costs nothing and changing a prompt invalidates cleanly;
  - a per-calendar-month spend ledger; past MONTHLY_CAP_USD no further calls are made.
"""

import hashlib
import json
import os
import re
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from schemas import Ayah, NearMiss, Neighbor, SearchResult

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "cache" / "compose"
LEDGER_PATH = ROOT / "data" / "cache" / "spend.json"

load_dotenv(ROOT / ".env")  # so ANTHROPIC_API_KEY need not be exported into the shell

MODEL = "claude-sonnet-5"
PROMPT_VERSION = 3  # bump to invalidate every cached composition

# Approximate list pricing, USD per million tokens. Only used for the local spend ceiling,
# so a drift here costs accuracy in the guard, never correctness of a response.
PRICE_IN, PRICE_CACHED_IN, PRICE_OUT = 3.00, 0.30, 15.00
MONTHLY_CAP_USD = float(os.environ.get("JAWAB_MONTHLY_CAP_USD", "5"))

REQUEST_TIMEOUT = 90.0  # a hung call must not hold a browser request open indefinitely
COALESCE_TIMEOUT = REQUEST_TIMEOUT + 30

MAX_CANDIDATES = 20  # passages shown to the composer
TRAIL_POOL = 24  # neighbours retrieved before the composer picks the ones worth showing
WS_RE = re.compile(r"\s+")

# The composed prose is written in the reader's interface language. Probes are NOT: they are
# matched against the English translation, so they stay English whatever the question was in.
LANG_RULE = {
    "en": "Write every field in English.",
    "ar": """اكتب كل الحقول بالعربية الفصحى المعاصرة.

اكتب عربية سليمة يقرأها الناطق بها كأنها كُتبت بالعربية أصلًا، لا كأنها ترجمة. جملٌ قصيرة، \
ألفاظ مألوفة، وتراكيب عربية لا مسحوبة من الإنجليزية. تجنّب الجمل المتراكمة بالشرطات والنقطتين، \
وتجنّب المصادر المصنوعة حيث يكفي الفعل، ولا تتجاوز الجملة عشرين كلمة.

أسماء السور تبقى بالعربية، وأرقام الآيات كما هي. لا تُدخل كلمات إنجليزية في النص.""",
}

REGISTER = """The register is descriptive, never doctrinal. You are explaining why these passages \
answer this question — not what Islam rules, not what a verse "really means", not what the reader \
should do. Describe what each passage DOES: what it names, promises, pairs, commands, or reframes.

Never issue a ruling, a fatwa, or pastoral advice. Never write "Islam says" or "the Quran teaches \
that you should". Do not resolve scholarly disagreement. Do not add historical context you were \
not given. Every claim must be visible in the text you were shown."""

SYSTEM_READING = f"""You compose short readings for a Quran meaning-search tool. The user asks a \
question in ordinary language; a semantic index returns candidate passages ranked by embedding \
similarity. Your job is to choose the few that answer it TOGETHER and say how they fit.

{REGISTER}

Choose 3 or 4 passages, no more. Reject candidates that merely share vocabulary with the question. \
Order them so they form a progression a reader can follow — the ordering is the point, and it is \
usually not the similarity ranking. A good sequence might name the feeling, then reframe it, then \
place it. Four restatements of one idea is a failed reading.

WRITE PLAINLY. This is the hardest part of the job and the easiest to get wrong. You are talking \
to a person, not writing an abstract. Short sentences. Ordinary words.

Write like this:
  "The Quran doesn't tell you to stop being afraid. It says the fear is part of the test, that \
relief comes with hardship rather than after it, and that what you're bracing for was never yours \
to arrange."

Not like this:
  "Trust in God is grounded first in who He is—the Ever-Living who never dies—then in what that \
trust secures: sufficiency in the face of hardship, provision beyond calculation, and a Will that \
always reaches its end."

The second is a chain of abstract nouns and says almost nothing. Specifically avoid: clauses \
stacked with dashes and colons; nouns built out of verbs (sufficiency, provision, reliance, \
recompense, affirmation) where a verb would do; and any sentence longer than 20 words.

- `reading`: 35-55 words. Three or four short sentences, not one long one. Say what the passages \
do, in order, in the words you would actually use out loud. No preamble, no "this collection of \
verses", no summing up at the end.
- `move`: 3-6 words for each chosen passage, naming its job in the sequence, e.g. "Names the fear \
itself", "Pairs hardship with relief". Sentence case, no final period.
- `why`: ONE sentence, at most 20 words, plain, on why this passage belongs HERE. Its job in the \
answer, not a paraphrase of the verse and not a comment on what it proves.
- `near_misses`: 2 or 3 candidates you did not choose that a reader might expect, each with a \
short note on why it was left out. Be concrete ("about capacity rather than the future", \
"consolation aimed at the Prophet specifically").
- `confidence`: 0-5. Give 4 or 5 only when the candidates genuinely answer the question. If they \
are all loosely on topic and none really lands, say so in the reading and give 1 or 2."""

SYSTEM_PROBES = """You turn a reader's question into probes for a semantic index of the Quran \
in English translation (Dr. Mustafa Khattab, The Clear Quran).

The index matches on wording and register, not just topic, and a reader's question rarely \
resembles anything a verse says. "I can't stop worrying about the future" retrieves poorly; \
"fear and loss are part of the test", "with hardship comes ease" and "whoever trusts in God, He \
is sufficient for them" each retrieve the passage a reader actually wanted.

Write 4 or 5 probes. Each must be:
- a STATEMENT in the register of the translation, never a question and never first person;
- a DIFFERENT facet of the question, because each probe reaches one neighbourhood only — \
covering four angles badly beats covering one angle four times;
- short, 4 to 10 words, concrete, using the vocabulary the translation itself would use.

ALWAYS write the probes in ENGLISH, even when the question is in Arabic — they are matched \
against an English translation, so an Arabic probe retrieves nothing.

Do not answer the question, do not name surahs or verse numbers, and do not invent quotations."""

SYSTEM_TRAIL = f"""You curate the trail out of a Quranic verse for a reading tool. You are given \
a source verse and the verses nearest to it in a semantic index, in similarity order.

{REGISTER}

Embedding neighbours are noisy. Many rank high only because they share REGISTER with the source — \
both open "O believers", both are long legal sentences, both address the Prophet. Those are not \
links; discard them however high they rank. Keep the ones that share something a reader would \
recognise: an image, an Arabic root, a claim, a grammatical move. It is fine to pass over the \
first several candidates entirely.

Choose exactly the number asked for, best link first, and for each say in 3 to 8 words what it \
shares with the source. Both scripts are given — a shared root the translation hides is exactly \
the kind of link worth naming, e.g. "remembrance as a mutual act", "the same root, ذ-ك-ر, as a \
command", "hearts as the organ that responds". Lowercase, no final period. Never write "similar \
theme" or "related meaning"."""


class ChosenPassage(BaseModel):
    id: str = Field(description="Passage id exactly as given")
    move: str = Field(description="3-6 words naming its job in the sequence")
    why: str = Field(description="One sentence, at most 30 words")


class LeftOut(BaseModel):
    id: str = Field(description="Passage id exactly as given")
    note: str = Field(description="Short note on why it was left out")


class Reading(BaseModel):
    reading: str = Field(description="40-70 words, one paragraph")
    passages: list[ChosenPassage] = Field(description="3 or 4, in reading order")
    near_misses: list[LeftOut]
    confidence: int = Field(ge=0, le=5)


class Probes(BaseModel):
    probes: list[str] = Field(description="4 or 5 short statements, each a different facet")


class TrailLink(BaseModel):
    id: str = Field(description="Neighbour ayah id exactly as given, e.g. '2:152'")
    shares: str = Field(description="3-8 words, lowercase, no final period")


class TrailLinks(BaseModel):
    links: list[TrailLink] = Field(description="The chosen neighbours, best link first")


def normalise(text: str) -> str:
    """Fold the incidental differences between two askings of the same question."""
    return WS_RE.sub(" ", text.strip().lower()).strip(" .?!،؟")


def _key(kind: str, payload: str) -> str:
    digest = hashlib.sha256(f"{PROMPT_VERSION}\x00{payload}".encode()).hexdigest()[:32]
    return f"{kind}/{digest}"


def _block(reference: str, obj: Ayah | SearchResult) -> str:
    theme = " · ".join(x for x in (obj.cluster_label, obj.subtheme_label) if x)
    return "\n".join(
        [
            f"[{obj.id}] {reference} — {obj.place_of_revelation}, juz {obj.juz_no}"
            + (f" — {theme}" if theme else ""),
            obj.ayah_ar,
            obj.ayah_en,
        ]
    )


def passage_block(p: SearchResult) -> str:
    return _block(p.reference, p)


def ayah_block(a: Ayah) -> str:
    return _block(f"{a.surah_name_roman} {a.surah_no}:{a.ayah_no_surah}", a)


class Composer:
    """Wraps the Claude calls. Construct once; `available` is False when there is no credential."""

    def __init__(self) -> None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            self.client: anthropic.Anthropic | None = anthropic.Anthropic(
                timeout=REQUEST_TIMEOUT, max_retries=2
            )
        except anthropic.AnthropicError:
            self.client = None
        # FastAPI runs these sync endpoints in a threadpool, so every shared mutation below is
        # genuinely concurrent: the ledger is read-modify-write, and two callers asking the same
        # thing at the same time would otherwise both pay for it.
        self._ledger_lock = threading.Lock()
        self._inflight_lock = threading.Lock()
        self._inflight: dict[str, threading.Event] = {}

    @property
    def available(self) -> bool:
        """Whether a call would actually be attempted.

        Constructing a client does NOT need a credential — the SDK only raises (as a bare
        TypeError, not an AnthropicError) when it builds request headers. So check for a
        resolved credential here rather than trusting that __init__ succeeded.
        """
        c = self.client
        return c is not None and bool(c.api_key or c.auth_token)

    # -- cache -------------------------------------------------------------------------

    def _cached(self, key: str) -> dict[str, Any] | None:
        path = CACHE_DIR / f"{key}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            path.unlink(missing_ok=True)  # a half-written file should not poison the cache
            return None

    def _store(self, key: str, value: dict[str, Any]) -> None:
        path = CACHE_DIR / f"{key}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1))
        tmp.replace(path)  # atomic, so a crash mid-write cannot leave a truncated entry

    # -- spend ceiling -----------------------------------------------------------------

    def _ledger(self) -> dict[str, Any]:
        month = datetime.now(UTC).strftime("%Y-%m")
        try:
            led = json.loads(LEDGER_PATH.read_text())
        except (OSError, json.JSONDecodeError):
            led = {}
        if led.get("month") != month:  # a new month starts the budget over
            led = {"month": month, "usd": 0.0, "calls": 0}
        return led

    def spend(self) -> dict[str, Any]:
        led = self._ledger()
        return {**led, "cap_usd": MONTHLY_CAP_USD, "capped": led["usd"] >= MONTHLY_CAP_USD}

    def _charge(self, usage: Any) -> None:
        """Add one call to this month's total.

        Held under a lock: without it concurrent charges read the same starting figure and the
        last writer wins, so the recorded spend drifts far below the real one and the cap never
        trips. Measured at 1 recorded call out of 50 concurrent.
        """
        cost = (
            getattr(usage, "input_tokens", 0) * PRICE_IN
            + getattr(usage, "cache_read_input_tokens", 0) * PRICE_CACHED_IN
            + getattr(usage, "output_tokens", 0) * PRICE_OUT
        ) / 1_000_000
        with self._ledger_lock:
            led = self._ledger()
            led["usd"] = round(led["usd"] + cost, 6)
            led["calls"] += 1
            LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = LEDGER_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(led, indent=1))
            tmp.replace(LEDGER_PATH)

    def _memoize(
        self, key: str, produce: Callable[[], dict[str, Any] | None]
    ) -> dict[str, Any] | None:
        """Cache-or-produce, with concurrent callers for the same key sharing one call.

        Without this, React's StrictMode double-effect alone makes every question in development
        cost twice; two browser tabs do the same in production.
        """
        if (hit := self._cached(key)) is not None:
            return hit
        if not self.available or self.spend()["capped"]:
            return None

        with self._inflight_lock:
            waiting = self._inflight.get(key)
            if waiting is None:
                self._inflight[key] = threading.Event()

        if waiting is not None:  # someone else is already producing this
            waiting.wait(timeout=COALESCE_TIMEOUT)
            return self._cached(key)  # None if they failed; do not pile on with a retry

        try:
            result = produce()
            if result is not None:
                self._store(key, result)
            return result
        finally:
            with self._inflight_lock:
                done = self._inflight.pop(key, None)
            if done is not None:
                done.set()

    # -- the calls ---------------------------------------------------------------------

    def _call(self, system: str, prompt: str, schema: type[BaseModel]) -> BaseModel | None:
        assert self.client is not None
        response = self.client.messages.parse(
            model=MODEL,
            max_tokens=4000,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
            output_format=schema,
            output_config={"effort": "medium"},
        )
        self._charge(response.usage)
        if response.stop_reason == "refusal":
            return None
        return response.parsed_output

    @staticmethod
    def _system(base: str, lang: str) -> str:
        return f"{base}\n\n{LANG_RULE.get(lang, LANG_RULE['en'])}"

    def probes(self, query: str) -> list[str] | None:
        """Rewrite the question into several retrieval probes in the register of the text.

        Cheap and cached; without it the good passages sit hundreds of ranks down.
        """

        def produce() -> dict[str, Any] | None:
            try:
                parsed = self._call(SYSTEM_PROBES, f"Question: {query}", Probes)
            except (anthropic.AnthropicError, TypeError):
                return None
            return {"probes": parsed.probes} if parsed is not None and parsed.probes else None

        got = self._memoize(_key("probes", normalise(query)), produce)
        return got["probes"] if got else None

    def reading(
        self, query: str, candidates: list[SearchResult], lang: str = "en"
    ) -> dict[str, Any] | None:
        """Compose a reading over `candidates`. Returns None if unavailable, capped, or refused."""
        candidates = candidates[:MAX_CANDIDATES]
        key = _key(
            "reading", f"{lang}\x00{normalise(query)}\x00" + ",".join(c.id for c in candidates)
        )
        prompt = "\n\n".join(
            [
                f"Question: {query}",
                f"{len(candidates)} candidate passages, in similarity order:",
                *(passage_block(c) for c in candidates),
                "Choose the 3 or 4 that answer the question together, and order them as a reading.",
            ]
        )

        def produce() -> dict[str, Any] | None:
            try:
                parsed = self._call(self._system(SYSTEM_READING, lang), prompt, Reading)
            except (anthropic.AnthropicError, TypeError):
                return None
            return parsed.model_dump() if parsed is not None else None

        return self._memoize(key, produce)

    def trail(
        self, source: Ayah, pool: list[Neighbor], k: int, lang: str = "en"
    ) -> list[dict[str, str]] | None:
        """Pick the k neighbours from `pool` worth showing, each with what it shares.

        Returns them in the composer's order (best link first), or None if unavailable.
        """
        key = _key("trail", f"{lang}\x00{source.id}\x00{k}\x00" + ",".join(n.id for n in pool))
        prompt = "\n\n".join(
            [
                "Source verse:",
                ayah_block(source),
                f"Its {len(pool)} nearest neighbours in the index, in similarity order:",
                *(
                    f"[{n.id}] {n.reference} — {n.place_of_revelation}\n{n.ayah_ar}\n{n.ayah_en}"
                    for n in pool
                ),
                f"Choose the {k} with a real link to the source verse, best first.",
            ]
        )

        def produce() -> dict[str, Any] | None:
            try:
                parsed = self._call(self._system(SYSTEM_TRAIL, lang), prompt, TrailLinks)
            except (anthropic.AnthropicError, TypeError):
                return None
            return {"links": [link.model_dump() for link in parsed.links]} if parsed else None

        got = self._memoize(key, produce)
        return got["links"] if got else None


def to_near_misses(raw: list[dict[str, str]], by_id: dict[str, SearchResult]) -> list[NearMiss]:
    """Resolve the composer's left-out ids back to real passages, dropping any it invented."""
    out = []
    for item in raw:
        passage = by_id.get(item["id"])
        if passage is not None:
            out.append(
                NearMiss(
                    id=passage.id,
                    reference=passage.reference,
                    reference_ar=passage.reference_ar,
                    note=item["note"],
                )
            )
    return out
