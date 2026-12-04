import importlib

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_edu_policy_api_module_gone():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("app.api.edu_policy")


def test_edu_policy_route_404():
    with TestClient(app) as client:
        r = client.get("/api/edu-policy")
        assert r.status_code == 404