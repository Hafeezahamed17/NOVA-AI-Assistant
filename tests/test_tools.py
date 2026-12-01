import sys
from types import ModuleType

import pytest

from agent.tools import calculate, execute_tool


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("(18 * 4) / 3", 24),
        ("2 ** 3 + 1", 9),
        ("-5 + 8", 3),
        ("10 % 3", 1),
    ],
)
def test_calculate_supports_basic_arithmetic(expression, expected):
    assert calculate(expression) == expected


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "__import__('os').system('echo unsafe')",
        "2 ** 99",
        "1 / 0",
    ],
)
def test_calculate_rejects_invalid_or_unsafe_expressions(expression):
    with pytest.raises((ValueError, ArithmeticError)):
        calculate(expression)


def test_execute_tool_rejects_unknown_tool():
    with pytest.raises(ValueError, match="does not have that tool"):
        execute_tool("run_shell", {})


def test_search_web_returns_only_http_sources(monkeypatch):
    fake_ddgs = ModuleType("ddgs")

    class FakeDDGS:
        def __init__(self, timeout):
            assert timeout == 10

        def text(self, query, max_results):
            assert query == "Python Gemini API"
            assert max_results == 5
            return [
                {
                    "title": "API docs",
                    "href": "https://example.org/docs",
                    "body": "Official documentation",
                },
                {"title": "Unsafe", "href": "javascript:alert(1)", "body": "Skip"},
            ]

    fake_ddgs.DDGS = FakeDDGS
    monkeypatch.setitem(sys.modules, "ddgs", fake_ddgs)

    assert execute_tool("search_web", {"query": "Python Gemini API"}) == [
        {
            "title": "API docs",
            "url": "https://example.org/docs",
            "snippet": "Official documentation",
        }
    ]


def test_search_web_reports_backend_failure_safely(monkeypatch):
    fake_ddgs = ModuleType("ddgs")

    class BrokenDDGS:
        def __init__(self, timeout):
            pass

        def text(self, query, max_results):
            raise RuntimeError("private backend detail")

    fake_ddgs.DDGS = BrokenDDGS
    monkeypatch.setitem(sys.modules, "ddgs", fake_ddgs)

    with pytest.raises(ValueError, match="temporarily unavailable") as error:
        execute_tool("search_web", {"query": "latest news"})
    assert "private backend detail" not in str(error.value)
