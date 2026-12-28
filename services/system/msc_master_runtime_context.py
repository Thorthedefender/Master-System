"""Immutable execution metadata for the existing Master cognitive lane.

The deployed cognitive stores are legacy shared stores, not tenant-isolated.
Do not invent a principal, project grant, or authenticated identity for them.
This context carries explicit legacy scope, not authority. Scoped operations
must use their existing native authorization contracts until native isolation
is implemented. Request bodies cannot supply or replace this metadata.
"""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import asdict, dataclass
from functools import wraps
from inspect import iscoroutinefunction, isgeneratorfunction, isasyncgenfunction
from uuid import UUID, uuid4

SCHEMA = "MSC-MASTER-RUNTIME-CONTEXT-1.0"
POLICY_REVISION = "legacy-candidate-only-context-v1"
COMPONENT_REVISION = "master-cognitive-context-v1"
PROJECT = "legacy-shared"
PRINCIPAL = "unattributed-local"
_OPERATIONS = frozenset({"cycle", "feedback"})


@dataclass(frozen=True, slots=True)
class RuntimeContext:
    run_id: str
    operation: str
    project: str = PROJECT
    principal: str = PRINCIPAL
    policy_revision: str = POLICY_REVISION
    component_revision: str = COMPONENT_REVISION
    schema: str = SCHEMA

    def __post_init__(self):
        self.validate()

    @classmethod
    def create(cls, operation: str):
        return cls(str(uuid4()), operation)

    def validate(self, operation: str | None = None):
        if type(self.run_id) is not str:
            raise ValueError("invalid_runtime_run_id")
        try:
            parsed = UUID(self.run_id)
        except (ValueError, AttributeError) as exc:
            raise ValueError("invalid_runtime_run_id") from exc
        if parsed.version != 4 or str(parsed) != self.run_id:
            raise ValueError("invalid_runtime_run_id")
        if type(self.operation) is not str or self.operation not in _OPERATIONS or (operation is not None and self.operation != operation):
            raise ValueError("invalid_runtime_operation")
        scope=(self.project,self.principal,self.policy_revision,self.component_revision,self.schema)
        if any(type(value) is not str for value in scope) or scope != (
            PROJECT, PRINCIPAL, POLICY_REVISION, COMPONENT_REVISION, SCHEMA
        ):
            raise ValueError("unsupported_runtime_context_scope_or_revision")
        return self

    def receipt(self):
        self.validate()
        return {**asdict(self), "grants_authority": False, "project_isolation_verified": False,
                "principal_authenticated": False, "revision_kind": "context_contract"}


def validate_recorded_receipt(value) -> bool:
    """Check complete recorded metadata; never install it as execution context.

    Recorded receipts describe the legacy lane only. They are not credentials,
    cannot be used to reauthorize a run, and missing fields are not defaulted.
    """
    fixed={"grants_authority":False,"project_isolation_verified":False,
           "principal_authenticated":False,"revision_kind":"context_contract"}
    keys={"run_id","operation","project","principal","policy_revision",
          "component_revision","schema"}
    if type(value) is not dict or set(value)!=keys|set(fixed):
        raise ValueError("invalid_runtime_receipt_shape")
    if any(type(value[k]) is not type(expected) or value[k]!=expected for k,expected in fixed.items()):
        raise ValueError("runtime_receipt_authority_not_supported")
    RuntimeContext(**{k:value[k] for k in keys})
    return True


_ACTIVE: ContextVar[RuntimeContext | None] = ContextVar("msc_master_runtime_context", default=None)


def current_context() -> RuntimeContext:
    context = _ACTIVE.get()
    if context is None:
        raise ValueError("runtime_context_missing")
    return context.validate()


def reject_body_context(body):
    if not isinstance(body, dict):
        raise ValueError("request_body_must_be_object")
    if "runtime_context" in body:
        raise ValueError("runtime_context_is_server_generated")


def contextual(operation: str):
    """Bind once per operation; nested coordinator/engine calls inherit it."""
    if operation not in _OPERATIONS:
        raise ValueError("invalid_runtime_operation")

    def decorate(fn):
        # This binding is explicitly synchronous; deferred function bodies
        # cannot run after the ContextVar token has already been reset.
        if iscoroutinefunction(fn) or isgeneratorfunction(fn) or isasyncgenfunction(fn):
            raise ValueError("deferred_runtime_context_not_supported")
        @wraps(fn)
        def bound(*args, runtime_context=None, **kwargs):
            parent = _ACTIVE.get()
            if runtime_context is not None:
                if type(runtime_context) is not RuntimeContext:
                    raise ValueError("invalid_runtime_context")
                runtime_context.validate(operation)
            if parent is not None:
                parent.validate(operation)
                if runtime_context is not None and runtime_context != parent:
                    raise ValueError("runtime_context_replacement_denied")
                return fn(*args, **kwargs)
            context = runtime_context or RuntimeContext.create(operation)
            token = _ACTIVE.set(context)
            try:
                return fn(*args, **kwargs)
            finally:
                _ACTIVE.reset(token)
        return bound
    return decorate
