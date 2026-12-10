"""End-to-end API tests on the demo artifacts.

Run from backend/:  pytest -q
"""
import os
import time

os.environ["DATABASE_URL"] = "sqlite:///./test_cardioxai.db"
os.environ.setdefault("MODEL_DIR", "../artifacts/demo-v1")
os.environ["SHAP_NSAMPLES"] = "120"
os.environ["LIME_SAMPLES"] = "400"
os.environ["DICE_SAMPLE_SIZE"] = "400"
if os.path.exists("test_cardioxai.db"):
    os.remove("test_cardioxai.db")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.model_service import model_service  # noqa: E402

PATIENT = dict(stroke=0, diabetes=2, kidney=0, copd=0, depression=0, arthritis=0, asthma=0, bmi=30.1, smoking=1,
               heavy_alcohol=0, physical_activity=1, general_health=4, physical_health_days=5, mental_health_days=0,
               difficulty_walking=0, health_coverage=1, cost_barrier=0, sex=1, age_group=11, education=2, income=4,
               race_ethnicity=1)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        for _ in range(120):
            if model_service.ready or model_service.error:
                break
            time.sleep(0.5)
        assert model_service.ready, model_service.error
        yield c


def login(c, email="admin@cardioxai.local", pw="ChangeMe-123"):
    r = c.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_health_and_schema(client):
    assert client.get("/api/health").json()["model_ready"]
    groups = client.get("/api/model/schema").json()["groups"]
    assert sum(len(g["features"]) for g in groups) == 22
    info = client.get("/api/model/info").json()
    assert info["metrics"]["attention_stack"]["auroc"] > 0.5


def test_auth_required(client):
    assert client.post("/api/predictions", json={"answers": PATIENT, "consent": True}).status_code == 401
    assert client.post("/api/auth/login", data={"username": "x@y.z", "password": "bad"}).status_code == 401


def test_validation(client):
    h = login(client)
    bad = dict(PATIENT, bmi=120)
    assert client.post("/api/predictions", json={"answers": bad, "consent": True}, headers=h).status_code == 422
    assert client.post("/api/predictions", json={"answers": PATIENT, "consent": False}, headers=h).status_code == 422


def test_full_flow(client):
    h = login(client)
    # admin creates a doctor
    r = client.post("/api/admin/doctors", headers=h, json={"name": "Dr Test", "email": "dr.test@example.org",
                                                           "hospital": "GGH", "password": "doctor-pass-1"})
    assert r.status_code == 201, r.text
    hd = login(client, "dr.test@example.org", "doctor-pass-1")
    assert client.get("/api/admin/stats", headers=hd).status_code == 403

    r = client.post("/api/predictions", json={"answers": PATIENT, "consent": True}, headers=hd)
    assert r.status_code == 201, r.text
    p = r.json()
    assert 0 < p["risk"] < 1 and p["band"] in ("low", "moderate", "high")
    assert abs(sum(w["weight"] for w in p["attention"]["weights"]) - 1) < 1e-4
    assert {"confidence", "interval_low", "interval_high"} <= set(p["uncertainty"])

    # background explanations finish (TestClient runs background tasks before returning)
    q = client.get(f"/api/predictions/{p['id']}", headers=hd).json()
    assert q["explanation_status"] == "done", q["explanation_status"]
    assert q["counterfactual_status"] == "done"
    assert len(q["explanation"]["factors"]) >= 5
    assert 0 <= q["explanation"]["reliability"]["score"] <= 1
    for s in q["counterfactuals"]["sets"]:
        for cf in s["counterfactuals"]:
            for ch in cf["changes"]:
                assert ch["feature"] not in ("age_group", "sex", "race_ethnicity", "income", "education", "diabetes")

    for lang in ("en", "te", "or"):
        t = client.get(f"/api/predictions/{p['id']}/patient-text?lang={lang}", headers=hd)
        assert t.status_code == 200 and len(t.json()["text"]) > 40

    fb = client.put(f"/api/predictions/{p['id']}/feedback", headers=hd,
                    json={"trust": 4, "usefulness": 5, "factors_agree": "yes", "diagnosis": "cvd", "comment": "ok"})
    assert fb.status_code == 200, fb.text

    pdf = client.get(f"/api/predictions/{p['id']}/report.pdf", headers=hd)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    lst = client.get("/api/predictions", headers=hd).json()
    assert lst["total"] == 1 and lst["items"][0]["has_feedback"]

    st = client.get("/api/admin/stats", headers=h).json()
    assert st["predictions"] >= 1 and st["feedback"]["mean_trust"] == 4
    assert st["validation"]["n"] == 1
    csv = client.get("/api/admin/export.csv", headers=h)
    assert csv.status_code == 200 and "prediction_id" in csv.text


def test_other_doctor_cannot_see(client):
    h = login(client)
    client.post("/api/admin/doctors", headers=h, json={"name": "Dr Two", "email": "dr.two@example.org",
                                                       "password": "doctor-pass-2"})
    h2 = login(client, "dr.two@example.org", "doctor-pass-2")
    assert client.get("/api/predictions/1", headers=h2).status_code == 404


def test_forgot_password_flow(client):
    admin = login(client)
    r = client.post("/api/admin/doctors", headers=admin, json={
        "name": "Dr Reset", "email": "reset@example.com", "hospital": "GGU", "role": "doctor", "password": "OldPass-123"})
    assert r.status_code == 201, r.text
    # same answer for known and unknown e-mails
    a = client.post("/api/auth/forgot", json={"email": "reset@example.com"}).json()
    b = client.post("/api/auth/forgot", json={"email": "nobody@example.com"}).json()
    assert a == b
    client.post("/api/auth/forgot", json={"email": "reset@example.com"})  # duplicate is ignored
    reqs = client.get("/api/admin/reset-requests", headers=admin).json()
    mine = [q for q in reqs if q["email"] == "reset@example.com"]
    assert len(mine) == 1
    r = client.post(f"/api/admin/reset-requests/{mine[0]['id']}/temp-password", headers=admin, json={"password": "TempPass-456"})
    assert r.status_code == 200
    doc = login(client, "reset@example.com", "TempPass-456")
    assert client.get("/api/auth/me", headers=doc).json()["must_change_password"] is True
    r = client.post("/api/auth/change-password", headers=doc, json={"current_password": "wrong", "new_password": "NewPass-789"})
    assert r.status_code == 400
    r = client.post("/api/auth/change-password", headers=doc, json={"current_password": "TempPass-456", "new_password": "NewPass-789"})
    assert r.status_code == 200 and r.json()["user"]["must_change_password"] is False
    assert client.get("/api/auth/me", headers=doc).status_code == 401  # old session ended
    new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=new).status_code == 200
    assert client.post("/api/auth/login", data={"username": "reset@example.com", "password": "TempPass-456"}).status_code == 401
    login(client, "reset@example.com", "NewPass-789")


def test_login_rate_limit(client):
    for _ in range(5):
        assert client.post("/api/auth/login", data={"username": "limit@example.com", "password": "bad"}).status_code == 401
    r = client.post("/api/auth/login", data={"username": "limit@example.com", "password": "bad"})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_filters_and_delete(client):
    h = login(client)
    ids = [client.post("/api/predictions", headers=h, json={"answers": PATIENT, "consent": True}).json()["id"] for _ in range(2)]
    one = client.get(f"/api/predictions?q=%23{ids[0]}", headers=h).json()
    assert one["total"] == 1 and one["items"][0]["id"] == ids[0]
    band = one["items"][0]["band"]
    assert all(i["band"] == band for i in client.get(f"/api/predictions?band={band}", headers=h).json()["items"])
    assert client.get("/api/predictions?diagnosis=unknown", headers=h).json()["total"] >= 2
    # a doctor cannot delete someone else's assessment
    client.post("/api/admin/doctors", headers=h, json={"name": "Dr Other", "email": "other@example.com", "password": "OtherPass-1"})
    other = login(client, "other@example.com", "OtherPass-1")
    assert client.delete(f"/api/predictions/{ids[0]}", headers=other).status_code == 404
    assert client.delete(f"/api/predictions/{ids[0]}", headers=h).status_code == 204
    assert client.get(f"/api/predictions/{ids[0]}", headers=h).status_code == 404
    assert client.post("/api/predictions/delete", headers=h, json={"ids": [ids[1], 999999]}).json()["deleted"] == [ids[1]]
