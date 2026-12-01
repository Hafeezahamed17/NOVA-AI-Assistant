from types import SimpleNamespace

import pytest

from agent import brain


class FakeModels:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def generate_content(self, **kwargs):
        self.requests.append(kwargs)
        result = next(self.responses)
        if isinstance(result, Exception):
            raise result
        return result


class FakeClient:
    def __init__(self, responses):
        self.models = FakeModels(responses)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def response(text="", parts=None):
    content = brain.types.Content(role="model", parts=parts or [])
    candidate = SimpleNamespace(content=content)
    return SimpleNamespace(text=text, candidates=[candidate])


def function_call(name, args):
    call = SimpleNamespace(name=name, args=args)
    return SimpleNamespace(function_call=call, text=None)


def install_fake_client(monkeypatch, responses):
    fake_client = FakeClient(responses)
    client_options = {}

    def make_client(**kwargs):
        client_options.update(kwargs)
        return fake_client

    monkeypatch.setattr(brain.genai, "Client", make_client)
    fake_client.client_options = client_options
    return fake_client


def test_answer_question_returns_direct_answer_with_history(monkeypatch):
    fake = install_fake_client(monkeypatch, [response("A clear answer.")])

    answer, tools_used, sources = brain.answer_question(
        "What is EC2?",
        [
            {"role": "user", "content": "What is AWS?"},
            {"role": "assistant", "content": "AWS is a cloud platform."},
        ],
    )

    assert answer == "A clear answer."
    assert tools_used == []
    assert sources == []
    contents = fake.models.requests[0]["contents"]
    assert contents[0].role == "user"
    assert contents[0].parts[0].text == "What is AWS?"
    assert contents[1].role == "model"
    assert contents[1].parts[0].text == "AWS is a cloud platform."
    assert contents[-1].parts[0].text == "What is EC2?"
    assert len(fake.models.requests) == 1
    assert fake.models.requests[0]["model"] == brain.GEMINI_MODEL
    declared_tools = fake.models.requests[0]["config"].tools[0].function_declarations
    assert {tool.name for tool in declared_tools} == {"calculate", "search_web"}
    assert fake.client_options["api_key"] == brain.GEMINI_API_KEY
    assert fake.client_options["http_options"].timeout == 30_000
    assert fake.client_options["http_options"].retry_options.attempts == 1


def test_simple_greeting_is_sent_once_and_returns_once(monkeypatch):
    fake = install_fake_client(monkeypatch, [response("Hi! How can I help?")])

    answer, tools_used, sources = brain.answer_question("hii", [])

    assert answer == "Hi! How can I help?"
    assert tools_used == []
    assert sources == []
    request_contents = fake.models.requests[0]["contents"]
    user_texts = [part.text for content in request_contents for part in content.parts]
    assert user_texts == ["hii"]
    assert len(fake.models.requests) == 1


def test_normal_knowledge_question_needs_only_one_model_request(monkeypatch):
    fake = install_fake_client(
        monkeypatch,
        [response("Apple has not announced an iPhone 18 at this time.")],
    )

    answer, tools_used, sources = brain.answer_question(
        "I want to know about the iPhone 18.", []
    )

    assert "iPhone 18" in answer
    assert tools_used == []
    assert sources == []
    assert len(fake.models.requests) == 1


def test_simple_arithmetic_question_can_return_without_a_tool(monkeypatch):
    fake = install_fake_client(monkeypatch, [response("2 + 2 = 4.")])

    answer, tools_used, sources = brain.answer_question("What is 2 + 2?", [])

    assert answer == "2 + 2 = 4."
    assert tools_used == []
    assert sources == []
    assert len(fake.models.requests) == 1


def test_answer_question_uses_calculator_tool_and_sends_result_back(monkeypatch):
    fake = install_fake_client(
        monkeypatch,
        [response(parts=[function_call("calculate", {"expression": "25 * 16"})]), response("400.")],
    )

    activity = []
    answer, tools_used, sources = brain.answer_question(
        "What is 25 times 16?", [], on_tool_start=activity.append
    )

    assert answer == "400."
    assert tools_used == ["calculate"]
    assert activity == ["calculate"]
    assert sources == []
    assert len(fake.models.requests) == 2
    second_turn = fake.models.requests[1]["contents"]
    assert second_turn[-2].role == "model"
    tool_reply = second_turn[-1]
    assert tool_reply.role == "user"
    function_response = tool_reply.parts[0].function_response
    assert function_response["name"] == "calculate"
    assert function_response["response"] == {"ok": True, "result": 400}


def test_answer_question_uses_web_search_and_returns_sources(monkeypatch):
    source = {"title": "Official docs", "url": "https://example.org", "snippet": "Docs"}
    monkeypatch.setattr(brain, "execute_tool", lambda name, args: [source])
    fake = install_fake_client(
        monkeypatch,
        [response(parts=[function_call("search_web", {"query": "current API docs"})]), response("See the docs.")],
    )

    answer, tools_used, sources = brain.answer_question("Current API docs?", [])

    assert answer == "See the docs."
    assert tools_used == ["search_web"]
    assert sources == [source]
    assert fake.models.requests[1]["contents"][-1].parts[0].function_response[
        "response"
    ] == {"ok": True, "result": [source]}


def test_weather_question_routes_to_web_search(monkeypatch):
    source = {
        "title": "Puducherry weather",
        "url": "https://example.org/weather",
        "snippet": "Current conditions",
    }
    monkeypatch.setattr(brain, "execute_tool", lambda name, args: [source])
    fake = install_fake_client(
        monkeypatch,
        [
            response(parts=[function_call("search_web", {"query": "weather Pondicherry"})]),
            response("Here are the current conditions."),
        ],
    )

    answer, tools_used, sources = brain.answer_question(
        "What is the weather in Pondicherry?", []
    )

    assert answer == "Here are the current conditions."
    assert tools_used == ["search_web"]
    assert sources == [source]
    assert fake.models.requests[1]["contents"][-1].role == "user"


def test_answer_question_does_not_execute_unknown_generated_functions(monkeypatch):
    fake = install_fake_client(
        monkeypatch,
        [response(parts=[function_call("run_shell", {"command": "unsafe"})]), response("I cannot run that.")],
    )

    answer, tools_used, _ = brain.answer_question("Run a command", [])

    assert answer == "I cannot run that."
    assert tools_used == ["run_shell"]
    result = fake.models.requests[1]["contents"][-1].parts[0].function_response[
        "response"
    ]
    assert result["ok"] is False
    assert "does not have that tool" in result["error"]


def test_repeated_and_unanswered_history_is_normalized(monkeypatch):
    fake = install_fake_client(monkeypatch, [response("Hi again!")])
    history = [
        {"role": "user", "content": "hii"},
        {"role": "user", "content": "hii"},
        {"role": "assistant", "content": "Hi there!"},
        {"role": "user", "content": "I want to know about the iPhone 18."},
        {"role": "user", "content": "hii"},
    ]

    brain.answer_question("hii", history)

    contents = fake.models.requests[0]["contents"]
    assert [content.role for content in contents] == ["user", "model", "user"]
    texts = [part.text for content in contents for part in content.parts]
    assert texts == ["hii", "Hi there!", "hii"]


@pytest.mark.parametrize(
    ("code", "status", "details", "expected"),
    [
        (400, "INVALID_ARGUMENT", {"error": {"message": "API key not valid."}}, "rejected the API key"),
        (429, "RESOURCE_EXHAUSTED", {"error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded"}}, "quota is exhausted"),
        (429, "RESOURCE_EXHAUSTED", {"error": {"status": "RESOURCE_EXHAUSTED", "message": "Rate limit exceeded"}}, "rate limiting"),
        (404, "NOT_FOUND", {"error": {"message": "Model not found"}}, "model 'gemini-3.5-flash-lite' is unavailable"),
    ],
)
def test_answer_question_maps_gemini_api_errors_safely(
    monkeypatch, code, status, details, expected
):
    class FakeAPIError(brain.errors.APIError):
        def __init__(self):
            self.code = code
            self.status = status
            self.details = details

    install_fake_client(monkeypatch, [FakeAPIError()])

    with pytest.raises(brain.NovaError, match=expected):
        brain.answer_question("Hi", [])


def test_answer_question_maps_timeout_and_network_errors(monkeypatch):
    class APITimeoutError(Exception):
        pass

    install_fake_client(monkeypatch, [APITimeoutError("private timeout details")])
    with pytest.raises(brain.NovaError, match="30 seconds") as timeout:
        brain.answer_question("Hi", [])
    assert "private timeout details" not in str(timeout.value)

    class APIConnectionError(Exception):
        pass

    install_fake_client(monkeypatch, [APIConnectionError("private network details")])
    with pytest.raises(brain.NovaError, match="could not connect") as network:
        brain.answer_question("Hi", [])
    assert "private network details" not in str(network.value)


def test_api_rejection_logs_diagnostic_safely_and_next_request_recovers(
    monkeypatch, caplog
):
    secret = "test-gemini-key-do-not-log"
    monkeypatch.setattr(brain, "GEMINI_API_KEY", secret)

    class FakeAPIError(brain.errors.APIError):
        def __init__(self):
            self.code = 400
            self.status = "INVALID_ARGUMENT"
            self.message = f"Invalid function response near api_key={secret}"
            self.details = {"error": {"message": "Malformed function response"}}

    rejected = FakeClient([FakeAPIError()])
    recovered = FakeClient([response("Hello, happy to help.")])
    clients = iter([rejected, recovered])
    monkeypatch.setattr(brain.genai, "Client", lambda **kwargs: next(clients))

    with pytest.raises(
        brain.NovaError,
        match=r"Gemini request failed \(HTTP 400 \(INVALID_ARGUMENT\)\): Invalid function response",
    ) as error:
        brain.answer_question("I want to know about the iPhone 18.", [])

    assert "FakeAPIError" in caplog.text
    assert "http_status=400" in caplog.text
    assert "error_type=INVALID_ARGUMENT" in caplog.text
    assert "INVALID_ARGUMENT" in caplog.text
    assert "Invalid function response" in caplog.text
    assert secret not in caplog.text
    assert secret not in str(error.value)

    answer, tools_used, sources = brain.answer_question("hii", [])
    assert answer == "Hello, happy to help."
    assert tools_used == []
    assert sources == []
    assert len(recovered.models.requests) == 1
