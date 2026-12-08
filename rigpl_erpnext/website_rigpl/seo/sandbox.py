"""
Evaluates one Jinja source of a Schema Template, SEO Rule or SEO Settings. The environment is not Frappe's: it has no
`frappe` object and no loader, and it cannot change the lists and dicts that it gets.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any, Optional
from urllib.parse import quote

from frappe.utils import get_url, strip_html_tags
from jinja2 import StrictUndefined, Undefined, nodes
from jinja2.sandbox import ImmutableSandboxedEnvironment


def evaluate(source: str, variables: dict) -> Any:
    """One `{{ x }}`, or bare `x`, gives the value of `x`. Any other source gives a string."""
    source = (source or "").strip()
    if not source:
        return None

    is_expression, compiled = compile_source(source)
    if not is_expression:
        return compiled.render(variables).strip()

    result = compiled(variables)
    if isinstance(result, Undefined):
        result._fail_with_undefined_error()
    # filters such as `map` return an iterator
    return list(result) if hasattr(result, "__next__") else result


def check_syntax(source: str) -> None:
    source = (source or "").strip()
    if source:
        compile_source(source)


def render_text(source: str, variables: dict) -> str:
    """A source that is always text, such as a meta tag template. Plain text stays as it is."""
    source = (source or "").strip()
    return compile_text(source).render(variables).strip() if source else ""


def check_template(source: str) -> None:
    source = (source or "").strip()
    if source:
        compile_text(source)


@lru_cache(maxsize=1024)
def compile_text(source: str):
    return ENVIRONMENT.from_string(source)


@lru_cache(maxsize=1024)
def compile_source(source: str) -> tuple:
    expression = get_expression(source)
    if expression is None:
        return False, ENVIRONMENT.from_string(source)
    return True, ENVIRONMENT.compile_expression(expression, undefined_to_none=False)


def get_expression(source: str) -> Optional[str]:
    """The expression of a source that is only one expression, else None."""
    if "{{" not in source and "{%" not in source:
        return source

    body = ENVIRONMENT.parse(source).body
    if len(body) != 1 or not isinstance(body[0], nodes.Output):
        return None
    parts = body[0].nodes
    if len(parts) != 1 or isinstance(parts[0], nodes.TemplateData):
        return None
    if not (source.startswith("{{") and source.endswith("}}")):
        return None

    inner = source[2:-2]
    if inner.startswith("-"):
        inner = inner[1:]
    if inner.endswith("-"):
        inner = inner[:-1]
    return inner


def plain_text(value) -> str:
    return " ".join(strip_html_tags(str(value or "")).split())


def fit_phrases(phrases: list, room: int) -> str:
    """The first phrases that fit in `room` characters as a comma list. No phrase is cut."""
    text = ""
    for phrase in phrases:
        longer = "{}, {}".format(text, phrase) if text else phrase
        if len(longer) > room:
            break
        text = longer
    return text


def abs_url(value) -> str:
    """An absolute, URL-encoded address. An empty value stays empty."""
    url = str(value or "").strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = get_url("/" + url.lstrip("/"))
    return quote(url, safe=":/?&=#%")


def make_environment() -> ImmutableSandboxedEnvironment:
    environment = ImmutableSandboxedEnvironment(undefined=StrictUndefined)
    environment.globals.clear()
    environment.filters.update(plain_text=plain_text, abs_url=abs_url, fit_phrases=fit_phrases)
    return environment


ENVIRONMENT = make_environment()
