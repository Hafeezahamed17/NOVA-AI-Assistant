"""Small, explicitly allow-listed tools available to the agent."""

import ast
import logging
import math
import operator
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger("nova.tools")


TOOL_DEFINITIONS = [
    {
        "type": "function",
        "name": "calculate",
        "description": (
            "Evaluate a basic arithmetic expression when an exact calculation "
            "is useful. Supports numbers, parentheses, +, -, *, /, //, %, and **."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "A basic arithmetic expression, such as (18 * 4) / 3.",
                }
            },
            "required": ["expression"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "search_web",
        "description": (
            "Search the web for current, recent, or external facts. Returns "
            "result titles, snippets, and source links."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "A short, focused web search query.",
                }
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


_BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPERATORS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_MAX_RESULT = 1e100


def _evaluate(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        result = node.value
    elif isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
        left = _evaluate(node.left)
        right = _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 12:
            raise ValueError("Exponent magnitude must be 12 or less.")
        result = _BINARY_OPERATORS[type(node.op)](left, right)
    elif isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
        result = _UNARY_OPERATORS[type(node.op)](_evaluate(node.operand))
    else:
        raise ValueError("Only basic arithmetic is supported.")

    if not math.isfinite(result) or abs(result) > _MAX_RESULT:
        raise ValueError("The result is outside the supported range.")
    return result


def calculate(expression: str) -> int | float:
    """Safely evaluate basic arithmetic without executing Python code."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("Provide a non-empty arithmetic expression.")
    if len(expression) > 200:
        raise ValueError("The expression is too long.")

    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("The expression is not valid arithmetic.") from exc
    if sum(1 for _ in ast.walk(tree)) > 50:
        raise ValueError("The expression is too complex.")

    result = _evaluate(tree.body)
    return int(result) if isinstance(result, float) and result.is_integer() else result


def search_web(query: str) -> list[dict[str, str]]:
    """Search for a few web results and retain only safe source URLs."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Provide a non-empty search query.")
    if len(query) > 300:
        raise ValueError("The search query is too long.")

    try:
        from ddgs import DDGS
    except ImportError as exc:
        raise ValueError(
            "Web search is not installed. Install the packages in requirements.txt."
        ) from exc

    try:
        raw_results = DDGS(timeout=10).text(query.strip(), max_results=5)
    except Exception as exc:
        logger.warning("Web search failed (%s).", type(exc).__name__)
        raise ValueError("Web search is temporarily unavailable. Please try again.") from exc

    results: list[dict[str, str]] = []
    for item in raw_results:
        url = str(item.get("href", item.get("url", ""))).strip()
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue
        results.append(
            {
                "title": str(item.get("title", "Untitled result")).strip()[:300],
                "url": url,
                "snippet": str(item.get("body", item.get("snippet", ""))).strip()[:1_000],
            }
        )
    return results


def execute_tool(name: str, arguments: dict[str, Any]) -> Any:
    """Dispatch only known tools; never execute model-generated code."""
    if name == "calculate":
        if set(arguments) != {"expression"}:
            raise ValueError("The calculator requires exactly one expression.")
        return calculate(arguments["expression"])
    if name == "search_web":
        if set(arguments) != {"query"}:
            raise ValueError("Web search requires exactly one query.")
        return search_web(arguments["query"])
    raise ValueError("NOVA does not have that tool.")
