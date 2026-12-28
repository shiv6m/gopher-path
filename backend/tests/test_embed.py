import json

import httpx

from gopher_path.db.embed import MODEL, embedding_text, openai_embed, to_vector_literal


def test_embedding_text_puts_code_and_title_first():
    c = {"code": "CSCI 4041", "title": "Algorithms and Data Structures",
         "description": "  Rigorous analysis of algorithms. "}
    assert embedding_text(c) == "CSCI 4041: Algorithms and Data Structures\nRigorous analysis of algorithms."


def test_embedding_text_without_description():
    assert embedding_text({"code": "MUS 1001", "title": "Lessons", "description": None}) == "MUS 1001: Lessons"


def test_to_vector_literal():
    assert to_vector_literal([0.5, -1, 2.25]) == "[0.5,-1.0,2.25]"


def test_openai_embed_returns_vectors_in_input_order(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"data": [
            {"index": 1, "embedding": [0.2]},
            {"index": 0, "embedding": [0.1]},
        ]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert openai_embed(["a", "b"], client=client) == [[0.1], [0.2]]
    assert seen["auth"] == "Bearer sk-test"
    assert seen["body"] == {"model": MODEL, "input": ["a", "b"]}
