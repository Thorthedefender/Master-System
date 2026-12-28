"""PR37-029: scoped principal context for authenticated native project calls.

The binding is created from an operator-provisioned grant, never from request
metadata. Nested calls may narrow the action set, not replace identity or
widen permissions. This is a cooperative Python boundary, not a sandbox.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID,uuid4
import re

_ACTIVE = ContextVar("msc_project_principal", default=None)
_OPAQUE=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z")


@dataclass(frozen=True, slots=True)
class PrincipalContext:
    project: str
    principal: str
    actions: frozenset
    correlation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not _OPAQUE.fullmatch(value)
               for value in (self.project,self.principal)):
            raise PermissionError("project_scope_denied")
        if (type(self.actions) is not frozenset or not self.actions or
                any(type(action) is not str or not _OPAQUE.fullmatch(action) for action in self.actions)):
            raise PermissionError("project_scope_denied")
        try:
            parsed=UUID(self.correlation_id)
            if type(self.correlation_id) is not str or str(parsed)!=self.correlation_id or parsed.version!=4:
                raise ValueError()
        except (TypeError,ValueError,AttributeError):
            raise PermissionError("project_scope_denied") from None

    def receipt(self):
        return {"schema":"MSC-PROJECT-PRINCIPAL-1.0","project":self.project,
                "principal":self.principal,"correlation_id":self.correlation_id,
                "authentication":"configured_project_token_grant",
                "grants_authority":False}


def current_principal(action=None):
    context = _ACTIVE.get()
    if context is None or (action is not None and action not in context.actions):
        raise PermissionError("project_scope_denied")
    return context


@contextmanager
def bind_authorized_scope(scope, action):
    """Internal caller must supply a freshly authenticated Scope."""
    # The trusted caller supplies an authenticated scope object; reject
    # mutable or incomplete action metadata rather than widening a binding.
    if type(scope.actions) is not frozenset or type(action) is not str or action not in scope.actions:
        raise PermissionError("project_scope_denied")
    scope.require(action)
    parent = _ACTIVE.get()
    if parent is not None:
        if (scope.project != parent.project or scope.principal != parent.principal
                or not scope.actions <= parent.actions or action not in parent.actions):
            raise PermissionError("project_context_replacement_denied")
        context = PrincipalContext(parent.project,parent.principal,scope.actions,
                                   parent.correlation_id)
    else:
        context = PrincipalContext(scope.project,scope.principal,scope.actions,str(uuid4()))
    token = _ACTIVE.set(context)
    try:
        yield context
    finally:
        _ACTIVE.reset(token)


@contextmanager
def delegated_action(action):
    """Explicit same-principal narrowing; cannot cross a thread or grant."""
    parent = current_principal(action)
    token = _ACTIVE.set(PrincipalContext(parent.project,parent.principal,
                                         frozenset({action}),parent.correlation_id))
    try:
        yield current_principal(action)
    finally:
        _ACTIVE.reset(token)
