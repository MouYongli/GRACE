"""The vocabulary-maintenance call (plan 5.2, "Vocabulary: a stable core plus local extension";
plan 5.6, "Vocabulary maintenance"; T032). Off in the main configuration.

The writer extends the history-local vocabulary inline: an unmapped predicate becomes a new local
predicate with the writer's exclusivity (`validate.LocalVocabulary.add`). With this call switched
on (`WriterConfig.vocabulary_maintenance`), a candidate predicate is first shown to an LLM call
that may propose an alias, a new predicate or a split; the program validates the proposal and
commits it as one new vocabulary version. When nothing is committed, the item falls back to the
behaviour without the call.

**Triggers** (both configurable):

- `unmapped`: a claim item that passed every other check names a predicate with no mapping in the
  vocabulary in force (no predicate, no alias, also after lowerCamelCase normalisation).
- `type_failures: n` ("keeps failing type checks"): every predicate's object kind (`entity` or
  the literal datatype) is fixed by its first accepted use in the history. An item on the
  predicate with another object kind, or an item on it dropped as `bad_object` (no canonical
  literal), is a type failure. When the n-th failure since the predicate's last call is an item
  that otherwise passes, the call is made for it; the counter restarts after every call on the
  predicate. Without a call a kind mismatch is accepted, as without this module.

**Budget.** At most one call per message (plan 5.6, "at most one vocabulary proposal per
message"), and optionally at most `max_calls` per history. A trigger beyond the budget is counted
(`vocabulary_trigger_skipped`) and falls back.

**What the call sees.** The vocabulary in force (names, single or multi, use counts in the
history, aliases, splits, and the description of each predicate the call added), the allowed
proposal kinds, the trigger, and the candidate in its context: the item (subject, predicate as
written, object and object type, the writer's exclusivity), its quote, the message and its
speaker; for a type trigger also the established kind and a few accepted and failing uses of the
predicate. Everything comes from the current history prefix; no gold data, no views.

**Proposals** (`resources/schemas/llm/maintain-vocabulary.json`; one per call):

- `alias` (unmapped trigger only): the candidate becomes an alias of an existing predicate
  `target`; the item is written under the target.
- `new`: a new predicate `name` with its exclusivity and a description; under the unmapped
  trigger a name other than the candidate's also makes the candidate an alias of it. Under the
  type trigger the item is written under the new predicate and the old one stays as it is.
- `split`: an existing `predicate` (under the type trigger: the failing one) is split into 2 to
  `max_split_parts` new predicates `into` (each with exclusivity and description); the item is
  written under the part `use`; an unmapped candidate that is not a part becomes an alias of
  `use`. The split predicate stays defined and readable (`Vocabulary.splits`).
- `none`: no change.

**Program validation** (`check_proposal`): names are normalised to lowerCamelCase
(`validate.predicate_name`); nothing is redefined (a new name, a part or an alias must not
resolve in the vocabulary in force); an alias target must resolve; a predicate is split at most
once; `use` must be one of the parts; the kind must be in `allowed` and fit the trigger. A
rejected proposal, an output that is no proposal (`invalid_output`) and a failed call change
nothing.

**Records.** Each call is one record (`Maintainer.records`, drained per unit into the unit's
update record under `vocabulary_maintenance`, and kept in the writer state): trigger, candidate,
call status, proposal, outcome (`committed`, `none`, `rejected`, `invalid_output`, `failed`) and
reason, the predicate the item was written under, the vocabulary versions before and after, the
call IDs and their tokens. Calls go through `grace.llm.client.ChatClient` with call type
`vocabulary` (ledger category W, the trigger of the unit), so they are in the cost ledger.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from grace.context.api import Message
from grace.context.memory.graph.vocabulary import VocabularyError
from grace.context.pipeline.update.patch import PatchClaim
from grace.context.pipeline.update.validate import LocalVocabulary, predicate_name
from grace.llm.client import ChatClient, LLMCallFailed
from grace.llm.prompts import Prompt, load_pinned
from grace.llm.records import CallContext
from grace.llm.structured import SCHEMAS_DIR, load_schema
from grace.llm.structured import parse as parse_json

KINDS = ("alias", "new", "split", "none")
TRIGGERS = ("unmapped", "type_failures")
OUTCOMES = ("committed", "none", "rejected", "invalid_output", "failed")


# ---------------------------------------------------------------------------------------------
# Configuration


@dataclass(frozen=True)
class MaintenanceConfig:
    """`vocabulary_maintenance` of the writer config (module docstring)."""

    prompt: str = "maintain-vocabulary"
    schema: str = "maintain-vocabulary"
    unmapped: bool = True                  # trigger 1
    type_failures: int = 2                 # trigger 2: n-th type failure since the last call; 0 off
    allowed: tuple[str, ...] = ("alias", "new", "split")
    max_split_parts: int = 3
    max_calls: int | None = None           # per history; None = only the per-message limit
    max_predicates: int = 80               # vocabulary lines shown
    examples: int = 3                      # accepted and failing uses shown for a type trigger
    message_chars: int | None = 1000
    structured_output: str = "json_schema"
    decoding: Mapping[str, Any] = field(default_factory=lambda: {"temperature": 0.0,
                                                                 "max_tokens": 512})

    def __post_init__(self) -> None:
        object.__setattr__(self, "allowed", tuple(self.allowed))
        if unknown := sorted(set(self.allowed) - set(KINDS[:3])):
            raise ValueError(f"vocabulary_maintenance.allowed: unknown kinds {unknown}")
        if self.type_failures < 0:
            raise ValueError("vocabulary_maintenance.type_failures must be >= 0")
        if self.max_split_parts < 2:
            raise ValueError("vocabulary_maintenance.max_split_parts must be >= 2")
        if self.max_calls is not None and self.max_calls < 0:
            raise ValueError("vocabulary_maintenance.max_calls must be >= 0 or null")
        if self.structured_output not in ("json_schema", "none"):
            raise ValueError("vocabulary_maintenance.structured_output must be json_schema or "
                             "none")

    @classmethod
    def from_record(cls, raw: Mapping[str, Any]) -> MaintenanceConfig:
        if not isinstance(raw, Mapping):
            raise ValueError("vocabulary_maintenance must be a mapping or null")
        if unknown := sorted(set(raw) - set(cls.__dataclass_fields__)):
            raise ValueError(f"vocabulary_maintenance: unknown keys {unknown}")
        return cls(**dict(raw))


# ---------------------------------------------------------------------------------------------
# Proposals


@dataclass(frozen=True)
class Proposal:
    """One parsed proposal, before the program checks it against the vocabulary."""

    kind: str
    reason: str = ""
    target: str | None = None                       # alias
    name: str | None = None                         # new
    exclusive: bool | None = None                   # new
    description: str | None = None                  # new
    predicate: str | None = None                    # split
    into: tuple[Mapping[str, Any], ...] = ()        # split: {name, exclusive, description}
    use: str | None = None                          # split

    def to_record(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind, "reason": self.reason}
        if self.kind == "alias":
            out["target"] = self.target
        elif self.kind == "new":
            out.update(name=self.name, exclusive=self.exclusive, description=self.description)
        elif self.kind == "split":
            out.update(predicate=self.predicate, into=[dict(p) for p in self.into], use=self.use)
        return out


_REQUIRED = {"alias": ("target",), "new": ("name", "exclusive"),
             "split": ("predicate", "into", "use"), "none": ()}


def parse_proposal(text: str | None, validator) -> tuple[Proposal | None, str | None]:
    """(proposal, None) or (None, error). The schema check plus the fields each kind needs; the
    LLM client uses the error as `validate`, so a call record is `ok` exactly when a proposal
    came out of it."""
    parsed = parse_json(text, validator)
    if not parsed.ok:
        return None, parsed.error
    v = parsed.value
    kind = v["kind"]
    missing = [k for k in _REQUIRED[kind] if v.get(k) is None]
    if missing:
        return None, f"{kind} proposal without {', '.join(missing)}"
    return Proposal(kind=kind, reason=v.get("reason") or "", target=v.get("target"),
                    name=v.get("name"), exclusive=v.get("exclusive"),
                    description=v.get("description"), predicate=v.get("predicate"),
                    into=tuple(v.get("into") or ()), use=v.get("use")), None


@dataclass(frozen=True)
class Change:
    """A validated proposal: what to commit and the predicate the item is written under."""

    use: str | None                                  # None for `none`
    predicates: tuple[Mapping[str, Any], ...] = ()   # {name, exclusive, description}
    aliases: Mapping[str, str] = field(default_factory=dict)
    splits: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not (self.predicates or self.aliases or self.splits)


def check_proposal(proposal: Proposal, trigger: str, candidate: str | None,
                   predicate: str | None, vocabulary: LocalVocabulary,
                   config: MaintenanceConfig) -> tuple[Change | None, str | None]:
    """Program validation of a proposal (module docstring). `candidate` is the normalised name of
    an unmapped predicate, `predicate` the failing predicate of a type trigger. Returns
    (change, None) or (None, reason)."""
    if proposal.kind == "none":
        return Change(None), None
    if proposal.kind not in config.allowed:
        return None, "kind_not_allowed"

    def new_name(raw: str | None) -> tuple[str | None, str | None]:
        name = predicate_name(raw or "")
        if name is None:
            return None, "bad_name"
        if vocabulary.resolve(name) is not None:
            return None, "name_taken"
        return name, None

    if proposal.kind == "alias":
        if trigger != "unmapped" or candidate is None:
            return None, "alias_of_defined_predicate"
        target = vocabulary.resolve(proposal.target or "")
        if target is None:
            return None, "unknown_target"
        return Change(target, aliases={candidate: target}), None

    if proposal.kind == "new":
        name, error = new_name(proposal.name)
        if error:
            return None, error
        spec = {"name": name, "exclusive": bool(proposal.exclusive),
                "description": (proposal.description or "").strip()}
        aliases = ({candidate: name} if trigger == "unmapped" and candidate is not None
                   and candidate != name else {})
        return Change(name, (spec,), aliases), None

    # split
    split = vocabulary.resolve(proposal.predicate or "")
    if split is None:
        return None, "unknown_predicate"
    if trigger == "type_failures" and split != predicate:
        return None, "split_of_other_predicate"
    if split in vocabulary.current.splits:
        return None, "already_split"
    if not 2 <= len(proposal.into) <= config.max_split_parts:
        return None, "split_size"
    parts: list[dict] = []
    for part in proposal.into:
        name, error = new_name(part.get("name"))
        if error:
            return None, error
        if name in {p["name"] for p in parts}:
            return None, "duplicate_parts"
        parts.append({"name": name, "exclusive": bool(part.get("exclusive")),
                      "description": (part.get("description") or "").strip()})
    use = predicate_name(proposal.use or "")
    if use not in {p["name"] for p in parts}:
        return None, "use_not_a_part"
    aliases = ({candidate: use} if trigger == "unmapped" and candidate is not None
               and candidate not in {p["name"] for p in parts} else {})
    return Change(use, tuple(parts), aliases, {split: tuple(p["name"] for p in parts)}), None


# ---------------------------------------------------------------------------------------------
# Rendering


def _kind(item: PatchClaim) -> str:
    return item.object_type


def _example(item: PatchClaim, predicate: str | None = None) -> str:
    return (f"{item.subject} | {predicate or item.predicate} | {item.object} "
            f"({item.object_type})")


def _clip(text: str, limit: int | None) -> str:
    return text if limit is None or len(text) <= limit else text[:limit] + " [...]"


def vocabulary_lines(vocabulary: LocalVocabulary, limit: int,
                     must: Sequence[str] = ()) -> str:
    """One line per predicate of the vocabulary in force, the most used first."""
    current = vocabulary.current
    uses = vocabulary.uses
    descriptions = vocabulary.descriptions()
    aliases: dict[str, list[str]] = {}
    for alias, target in current.aliases.items():
        aliases.setdefault(target, []).append(alias)
    names = sorted(current.predicates, key=lambda p: (-uses[p], p))[:limit]
    names += [p for p in must if p in current.predicates and p not in names]
    lines = []
    for p in names:
        line = (f"- {p}: {'single' if current.predicates[p].exclusive else 'multi'}, "
                f"{uses[p]} uses")
        if aliases.get(p):
            line += "; also: " + ", ".join(sorted(aliases[p]))
        if p in current.splits:
            line += "; split into " + ", ".join(current.splits[p])
        if descriptions.get(p):
            line += f" -- {descriptions[p]}"
        lines.append(line)
    return "\n".join(lines) or "(none)"


# ---------------------------------------------------------------------------------------------
# The call


class Maintainer:
    """The vocabulary-maintenance call of one history (module docstring).

    `validate.resolve_patch` calls `unmapped`, `check_type`, `note_bad_object` and `accepted`;
    the updater calls `begin` before each unit and `drain` after it."""

    def __init__(self, config: MaintenanceConfig, client: ChatClient, prompt: Prompt,
                 validator, schema: Mapping[str, Any] | None, history_id: str, *,
                 dates: Mapping[str, str | None] | None = None):
        if config.structured_output == "json_schema" and schema is None:
            raise ValueError("json_schema structured output needs the schema")
        self.config = config
        self.client = client
        self.prompt = prompt
        self.validator = validator
        self.schema = schema
        self.history_id = history_id
        self.dates = dict(dates or {})
        self.kinds: dict[str, str] = {}              # predicate -> established object kind
        self.failures: Counter = Counter()           # predicate -> failures since its last call
        self.examples: dict[str, list[str]] = {}     # accepted uses shown for a type trigger
        self.bad_examples: dict[str, list[str]] = {}
        self.called: set[int] = set()                # message versions that had their call
        self.calls: list[dict] = []                  # every call record of the history
        self._unit: list[dict] = []
        self._trigger, self._read_id = "write", None

    # -- unit life cycle -------------------------------------------------------------------

    def begin(self, trigger: str, read_id: str | None) -> None:
        self._trigger = trigger
        self._read_id = read_id if trigger == "read" else None

    def drain(self) -> list[dict]:
        out, self._unit = self._unit, []
        return out

    # -- hooks of resolve_patch ------------------------------------------------------------

    def accepted(self, predicate: str, item: PatchClaim) -> None:
        self.kinds.setdefault(predicate, _kind(item))
        shown = self.examples.setdefault(predicate, [])
        if len(shown) < self.config.examples:
            shown.append(_example(item, predicate))

    def note_bad_object(self, predicate: str | None, item: PatchClaim, message: Message) -> None:
        if predicate is not None and self.config.type_failures:
            self._failure(predicate, item)

    def unmapped(self, item: PatchClaim, message: Message, vocabulary: LocalVocabulary,
                 notes: Counter) -> str | None:
        """The predicate to write an unmapped item under, or None (fall back to the policy)."""
        candidate = predicate_name(item.predicate)
        if not self.config.unmapped or candidate is None:
            return None
        if not self._budget(message, notes):
            return None
        return self._call("unmapped", item, message, vocabulary, notes, candidate=candidate)

    def check_type(self, predicate: str, item: PatchClaim, message: Message,
                   vocabulary: LocalVocabulary, notes: Counter) -> str:
        """The predicate to write a mapped item under: `predicate`, or the predicate a call
        committed for it after repeated type failures."""
        expected = self.kinds.get(predicate)
        if not self.config.type_failures or expected is None or expected == _kind(item):
            return predicate
        self._failure(predicate, item)
        notes["type_failure"] += 1
        if self.failures[predicate] < self.config.type_failures:
            return predicate
        if not self._budget(message, notes):
            return predicate
        used = self._call("type_failures", item, message, vocabulary, notes,
                          predicate=predicate)
        self.failures[predicate] = 0
        return used or predicate

    # -- internals -------------------------------------------------------------------------

    def _failure(self, predicate: str, item: PatchClaim) -> None:
        self.failures[predicate] += 1
        shown = self.bad_examples.setdefault(predicate, [])
        shown.append(_example(item, predicate))
        del shown[:-self.config.examples]

    def _budget(self, message: Message, notes: Counter) -> bool:
        if message.version in self.called or (self.config.max_calls is not None
                                              and len(self.calls) >= self.config.max_calls):
            notes["vocabulary_trigger_skipped"] += 1
            return False
        return True

    def _date(self, message: Message) -> str | None:
        stamp = message.timestamp or self.dates.get(message.segment_id or "")
        return stamp[:10] if stamp else None

    def render(self, trigger: str, item: PatchClaim, message: Message,
               vocabulary: LocalVocabulary, *, candidate: str | None = None,
               predicate: str | None = None) -> list[dict[str, str]]:
        who = message.speaker or message.role
        date = self._date(message)
        context = [f"Claim: {_example(item, candidate or predicate)}",
                   f"Writer's exclusivity: {'single' if item.exclusive else 'multi'}"]
        if item.quote:
            context.append(f'Quote: "{item.quote}"')
        context.append(f"Message ({who}" + (f", {date}" if date else "") + "): "
                       + _clip(message.text, self.config.message_chars))
        if trigger == "unmapped":
            head = (f'unmapped: the writer used the predicate "{item.predicate}" (normalised: '
                    f"{candidate}), which is not in the vocabulary.")
        else:
            accepted = self.examples.get(predicate, [])
            failing = self.bad_examples.get(predicate, [])
            head = (f"type_failures: the predicate {predicate} keeps failing its type check. "
                    f"Its object type is {self.kinds.get(predicate)} (fixed by its first use); "
                    f"{len(failing)} recent uses had another object type or an invalid value.")
            context = (["Accepted uses:", *(f"  {e}" for e in accepted or ["(none)"]),
                        "Failing uses:", *(f"  {e}" for e in failing or ["(none)"])]
                       + context)
        must = [predicate] if predicate else []
        return self.prompt.render(
            vocabulary=vocabulary_lines(vocabulary, self.config.max_predicates, must),
            allowed=", ".join([*self.config.allowed, "none"]),
            trigger=head, candidate="\n".join(context))

    def _decoding(self) -> dict[str, Any]:
        out = dict(self.config.decoding)
        if self.config.structured_output == "json_schema":
            out["response_format"] = {"type": "json_schema",
                                      "json_schema": {"name": "vocabulary_proposal",
                                                      "schema": dict(self.schema)}}
        return out

    def _call(self, trigger: str, item: PatchClaim, message: Message,
              vocabulary: LocalVocabulary, notes: Counter, *, candidate: str | None = None,
              predicate: str | None = None) -> str | None:
        self.called.add(message.version)
        notes["vocabulary_call"] += 1
        before = vocabulary.version
        record: dict[str, Any] = {
            "history_id": self.history_id, "version": message.version,
            "message_id": message.message_id, "trigger": trigger,
            "candidate": {"predicate": item.predicate, "normalised": candidate,
                          "subject": item.subject, "object": item.object,
                          "object_type": item.object_type, "exclusive": bool(item.exclusive)},
        }
        if trigger == "type_failures":
            record["type"] = {"predicate": predicate, "expected": self.kinds.get(predicate),
                              "failures": self.failures[predicate]}
        context = CallContext(call_type="vocabulary", trigger=self._trigger,
                              history_id=self.history_id, read_id=self._read_id,
                              version=message.version)
        messages = self.render(trigger, item, message, vocabulary, candidate=candidate,
                               predicate=predicate)
        try:
            result = self.client.chat(
                messages, context, prompt_sha256=self.prompt.sha256, decoding=self._decoding(),
                validate=lambda text: parse_proposal(text, self.validator)[1])
            records, text = result.records, result.text
        except LLMCallFailed as exc:
            records, text = exc.records, None
            record.update(status="failed", error=str(exc))
        record.update(call_ids=[r.call_id for r in records],
                      call_statuses=[r.status for r in records],
                      input_tokens=sum(r.input_tokens for r in records),
                      output_tokens=sum(r.output_tokens for r in records))
        used = None
        if record.get("status") == "failed":
            record.update(proposal=None, outcome="failed", reason=None)
        else:
            proposal, error = parse_proposal(text, self.validator)
            if proposal is None:
                record.update(status="invalid_output", error=error, raw_output=text,
                              proposal=None, outcome="invalid_output", reason=None)
            else:
                record.update(status="ok", proposal=proposal.to_record())
                change, reason = check_proposal(proposal, trigger, candidate, predicate,
                                                vocabulary, self.config)
                if change is None:
                    record.update(outcome="rejected", reason=reason)
                elif change.empty:
                    record.update(outcome="none", reason=None)
                else:
                    try:
                        vocabulary.commit(message.version, change.predicates, change.aliases,
                                          change.splits)
                    except VocabularyError as exc:   # a redefinition check_proposal missed
                        record.update(outcome="rejected", reason=f"commit_refused: {exc}")
                    else:
                        used = change.use
                        record.update(outcome="committed", reason=None)
        record.update(used=used, vocabulary_before=before, vocabulary_after=vocabulary.version)
        notes[f"vocabulary_{record['outcome']}"] += 1
        self.calls.append(record)
        self._unit.append(record)
        return used

    # -- save and restore ------------------------------------------------------------------

    def to_record(self) -> dict[str, Any]:
        return {"calls": list(self.calls), "kinds": dict(sorted(self.kinds.items())),
                "failures": dict(sorted((k, v) for k, v in self.failures.items() if v)),
                "examples": dict(sorted(self.examples.items())),
                "bad_examples": dict(sorted(self.bad_examples.items())),
                "called_versions": sorted(self.called)}

    def restore(self, record: Mapping[str, Any] | None) -> None:
        record = record or {}
        self.calls = [dict(c) for c in record.get("calls", ())]
        self.kinds = dict(record.get("kinds", {}))
        self.failures = Counter(record.get("failures", {}))
        self.examples = {k: list(v) for k, v in record.get("examples", {}).items()}
        self.bad_examples = {k: list(v) for k, v in record.get("bad_examples", {}).items()}
        self.called = set(record.get("called_versions", ()))


def build_maintainer(config: MaintenanceConfig, client: ChatClient, history_id: str, *,
                     registry: Path, prompts_root: Path, schemas_root: Path = SCHEMAS_DIR,
                     seed: int | None = None,
                     dates: Mapping[str, str | None] | None = None) -> Maintainer:
    """The maintainer with the pinned prompt and schema of `config`; the run's seed (the
    writer's decoding seed) goes into its decoding."""
    prompt = load_pinned(config.prompt, registry, root=prompts_root)
    schema_path = Path(schemas_root) / f"{config.schema}.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    if seed is not None:
        config = replace(config, decoding={**config.decoding, "seed": seed})
    return Maintainer(config, client, prompt, load_schema(config.schema, schemas_root), schema,
                      history_id, dates=dates)
