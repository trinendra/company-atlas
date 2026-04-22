from fastapi.testclient import TestClient

from company_atlas_embedder.encoder import FakeEncoder
from company_atlas_embedder.main import create_app
from company_atlas_embedder.settings import EmbedderSettings


def test_embed_returns_vectors_of_expected_dim():
    enc = FakeEncoder(dim=32)
    app = create_app(settings=EmbedderSettings(embedder_dim=32), encoder=enc)
    client = TestClient(app)
    r = client.post("/embed", json={"texts": ["foo", "bar"]})
    assert r.status_code == 200
    body = r.json()
    assert body["dim"] == 32
    assert len(body["vectors"]) == 2
    assert len(body["vectors"][0]) == 32


def test_healthz():
    app = create_app(settings=EmbedderSettings(), encoder=FakeEncoder())
    assert TestClient(app).get("/healthz").status_code == 200


def test_rejects_too_large_batch():
    s = EmbedderSettings(embedder_max_texts_per_request=2)
    app = create_app(settings=s, encoder=FakeEncoder(dim=16))
    r = TestClient(app).post("/embed", json={"texts": ["a", "b", "c"]})
    assert r.status_code == 413


def test_coerces_numeric_json_to_strings():
    """API may send JSON numbers; Pydantic must not 422 on list[float] vs list[str]."""
    app = create_app(settings=EmbedderSettings(embedder_dim=16), encoder=FakeEncoder(dim=16))
    r = TestClient(app).post("/embed", json={"texts": [1, 2.5]})
    assert r.status_code == 200
    body = r.json()
    assert len(body["vectors"]) == 2


def test_rejects_empty_texts_array():
    app = create_app(settings=EmbedderSettings(embedder_dim=16), encoder=FakeEncoder(dim=16))
    r = TestClient(app).post("/embed", json={"texts": []})
    assert r.status_code == 422
