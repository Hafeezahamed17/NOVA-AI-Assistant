"""Provide lightweight import shims for optional app dependencies in unit tests."""

import importlib.util
import sys
from types import ModuleType


if importlib.util.find_spec("dotenv") is None:
    dotenv_stub = ModuleType("dotenv")
    dotenv_stub.load_dotenv = lambda: None
    sys.modules["dotenv"] = dotenv_stub

try:
    google_genai_available = importlib.util.find_spec("google.genai") is not None
except ModuleNotFoundError:
    google_genai_available = False

if not google_genai_available:
    google_stub = sys.modules.get("google") or ModuleType("google")
    google_stub.__path__ = []
    genai_stub = ModuleType("google.genai")
    errors_stub = ModuleType("google.genai.errors")
    types_stub = ModuleType("google.genai.types")

    class APIError(Exception):
        """Test stand-in for the Google GenAI SDK error base class."""

    class SDKType:
        """Small stand-in that records SDK type constructor arguments."""

        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class Part(SDKType):
        @classmethod
        def from_text(cls, text):
            return cls(text=text)

        @classmethod
        def from_function_response(cls, name, response):
            return cls(function_response={"name": name, "response": response})

    class Client:
        def __init__(self, **kwargs):
            raise RuntimeError("Tests must replace the Gemini client with a fake.")

    errors_stub.APIError = APIError
    for name in (
        "Content",
        "FunctionDeclaration",
        "GenerateContentConfig",
        "HttpOptions",
        "HttpRetryOptions",
        "Tool",
    ):
        setattr(types_stub, name, type(name, (SDKType,), {}))
    types_stub.Part = Part
    genai_stub.Client = Client
    genai_stub.errors = errors_stub
    genai_stub.types = types_stub
    google_stub.genai = genai_stub
    sys.modules["google"] = google_stub
    sys.modules["google.genai"] = genai_stub
    sys.modules["google.genai.errors"] = errors_stub
    sys.modules["google.genai.types"] = types_stub
