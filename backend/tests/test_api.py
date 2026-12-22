"""Tests API Sumptus."""
import os
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient

# DB de test isolée AVANT import de l'app
_tmp = tempfile.mkdtemp()
os.environ["DB_PATH"] = os.path.join(_tmp, "test.db")
os.environ["UPDATE_CHECK"] = "0"  # pas d'accès réseau pendant les tests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(app) as c:
        # reset DB entre tests
        from app import db
        for table in ("expense_shares", "expenses", "members", "accounts", "categories"):
            with db.get_conn() as conn:
                conn.execute(f"DELETE FROM {table}")
                conn.commit()
        yield c


def _add_member(c, name):
    r = c.post("/api/members", json={"name": name, "color": "#111111"})
    assert r.status_code == 200, r.text
    return r.json()


def _add_cat(c, name="Courses"):
    r = c.post("/api/categories", json={"name": name, "icon": "🛒", "color": "#fff"})
    assert r.status_code == 200, r.text
    return r.json()


def _add_exp(c, date, amount, cat_id, member_id):
    r = c.post("/api/expenses", json={
        "date": date, "label": "Test", "amount": amount,
        "category_id": cat_id["id"], "paid_by": member_id["id"], "split_mode": "equal"})
    assert r.status_code == 200, r.text
    return r.json()


def test_members_crud(client):
    m = _add_member(client, "Fred")
    assert m["name"] == "Fred"
    assert client.post("/api/members", json={"name": "Fred"}).status_code == 409
    assert len(client.get("/api/members").json()) == 1
    # édition
    r = client.put(f"/api/members/{m['id']}", json={"name": "Frédéric", "color": "#ff0000"})
    assert r.status_code == 200
    assert r.json()["name"] == "Frédéric"
    assert r.json()["color"] == "#ff0000"
    assert client.put("/api/members/999", json={"name": "X"}).status_code == 404
    r = client.delete(f"/api/members/{m['id']}")
    assert r.status_code == 200
    assert client.get("/api/members").json() == []


def test_member_delete_blocked_with_expenses(client):
    m = _add_member(client, "Fred")
    c = _add_cat(client)
    r = client.post("/api/expenses", json={
        "date": "2026-08-01", "label": "Courses", "amount": 50.0,
        "category_id": c["id"], "paid_by": m["id"],
    })
    assert r.status_code == 200, r.text
    assert client.delete(f"/api/members/{m['id']}").status_code == 409


def test_expense_equal_split(client):
    f = _add_member(client, "Fred")
    s = _add_member(client, "Sophie")
    c = _add_cat(client)
    r = client.post("/api/expenses", json={
        "date": "2026-08-01", "label": "Courses", "amount": 50.0,
        "category_id": c["id"], "paid_by": f["id"],
    })
    assert r.status_code == 200, r.text
    e = r.json()
    assert e["split_mode"] == "equal"
    assert len(e["shares"]) == 2
    assert all(abs(s["amount"] - 25.0) < 0.01 for s in e["shares"])


def test_expense_custom_split(client):
    f = _add_member(client, "Fred")
    s = _add_member(client, "Sophie")
    r = client.post("/api/expenses", json={
        "date": "2026-08-02", "label": "Resto", "amount": 40.0,
        "paid_by": f["id"], "split_mode": "custom",
        "shares": [{"member_id": f["id"], "amount": 30.0},
                   {"member_id": s["id"], "amount": 10.0}],
    })
    assert r.status_code == 200, r.text
    e = r.json()
    assert {s["member_id"]: s["amount"] for s in e["shares"]} == {f["id"]: 30.0, s["id"]: 10.0}


def test_custom_split_total_mismatch(client):
    f = _add_member(client, "Fred")
    s = _add_member(client, "Sophie")
    r = client.post("/api/expenses", json={
        "date": "2026-08-02", "label": "Resto", "amount": 40.0,
        "paid_by": f["id"], "split_mode": "custom",
        "shares": [{"member_id": f["id"], "amount": 20.0},
                   {"member_id": s["id"], "amount": 10.0}],
    })
    assert r.status_code == 422


def test_balance_and_debts(client):
    f = _add_member(client, "Fred")
    s = _add_member(client, "Sophie")
    # Fred paie 100 (split 50/50) → Sophie lui doit 50
    r = client.post("/api/expenses", json={
        "date": "2026-08-01", "label": "Courses", "amount": 100.0, "paid_by": f["id"],
    })
    assert r.status_code == 200
    b = client.get("/api/balance").json()
    by_id = {m["member_id"]: m for m in b["members"]}
    assert by_id[f["id"]]["balance"] == 50.0
    assert by_id[s["id"]]["balance"] == -50.0
    assert b["debts"] == [{"from_id": s["id"], "from_name": "Sophie",
                           "to_id": f["id"], "to_name": "Fred", "amount": 50.0}]


def test_balance_custom_split(client):
    f = _add_member(client, "Fred")
    s = _add_member(client, "Sophie")
    # Fred paie 100, Sophie devait 100 (split 100% Sophie) → Fred a avancé 100
    client.post("/api/expenses", json={
        "date": "2026-08-01", "label": "Billet", "amount": 100.0, "paid_by": f["id"],
        "split_mode": "custom", "shares": [{"member_id": s["id"], "amount": 100.0}],
    })
    b = client.get("/api/balance").json()
    by_id = {m["member_id"]: m for m in b["members"]}
    assert by_id[f["id"]]["balance"] == 100.0
    assert by_id[s["id"]]["balance"] == -100.0


def test_stats(client):
    f = _add_member(client, "Fred")
    c = _add_cat(client, "Courses")
    for day, amount in [("2026-08-05", 50.0), ("2026-08-12", 30.0), ("2026-07-20", 100.0)]:
        client.post("/api/expenses", json={
            "date": day, "label": "X", "amount": amount,
            "category_id": c["id"], "paid_by": f["id"],
        })
    st = client.get("/api/stats").json()
    assert st["totals"]["total"] == 180.0
    assert st["totals"]["count"] == 3
    assert st["by_category"][0]["total"] == 180.0
    assert len(st["by_month"]) == 2

    d = client.get("/api/stats?month=2026-08").json()["detail"]
    assert d["total"] == 80.0
    assert d["by_category"][0]["total"] == 80.0
    assert d["by_member"][0]["total"] == 80.0


def test_filter_month(client):
    f = _add_member(client, "Fred")
    client.post("/api/expenses", json={"date": "2026-08-01", "label": "A", "amount": 10.0, "paid_by": f["id"]})
    client.post("/api/expenses", json={"date": "2026-07-01", "label": "B", "amount": 20.0, "paid_by": f["id"]})
    assert len(client.get("/api/expenses?month=2026-08").json()) == 1
    assert len(client.get("/api/expenses?month=2026-07").json()) == 1
    assert client.get("/api/expenses?month=2026-13").status_code == 422


def test_stats_by_category_month(client):
    """Ventilation catégorie × mois (graphique « évolution d'une catégorie »)."""
    f = _add_member(client, "Fred")
    c1 = _add_cat(client, "Courses")
    c2 = _add_cat(client, "Resto")
    for day, amount, cat in [("2026-08-05", 50.0, c1), ("2026-08-12", 30.0, c1),
                             ("2026-07-20", 100.0, c1), ("2026-08-02", 20.0, c2)]:
        _add_exp(client, day, amount, cat, f)

    st = client.get("/api/stats").json()
    rows = {(r["cid"], r["month"]): r for r in st["by_category_month"]}
    assert rows[(c1["id"], "2026-08")]["total"] == 80.0
    assert rows[(c1["id"], "2026-08")]["n"] == 2
    assert rows[(c1["id"], "2026-07")]["total"] == 100.0
    assert rows[(c2["id"], "2026-08")]["total"] == 20.0
    # la somme par catégorie doit égaler le total de by_category
    for cat in st["by_category"]:
        total = sum(r["total"] for r in st["by_category_month"] if r["cid"] == cat["id"])
        assert abs(total - cat["total"]) < 0.01


def test_delete_expense(client):
    f = _add_member(client, "Fred")
    e = client.post("/api/expenses", json={
        "date": "2026-08-01", "label": "A", "amount": 10.0, "paid_by": f["id"],
    }).json()
    assert client.delete(f"/api/expenses/{e['id']}").status_code == 200
    assert client.get("/api/expenses").json() == []


def test_accounts(client):
    f = _add_member(client, "Fred")
    r = client.post("/api/accounts", json={"name": "Compte joint", "type": "joint"})
    assert r.status_code == 200
    r = client.post("/api/accounts", json={"name": "Compte perso Fred", "owner_id": f["id"], "type": "perso"})
    assert r.status_code == 200
    accs = client.get("/api/accounts").json()
    assert len(accs) == 2
    assert client.post("/api/accounts", json={"name": "Compte joint"}).status_code == 409
    # édition
    aid = accs[0]["id"]
    r = client.put(f"/api/accounts/{aid}", json={"name": "Compte commun", "owner_id": None, "type": "joint"})
    assert r.status_code == 200
    assert r.json()["name"] == "Compte commun"
    assert client.put("/api/accounts/999", json={"name": "X"}).status_code == 404


def test_categories_edit(client):
    c = _add_cat(client, "Courses")
    r = client.put(f"/api/categories/{c['id']}", json={"name": "Alimentation", "icon": "🍎", "color": "#123456"})
    assert r.status_code == 200
    assert r.json()["name"] == "Alimentation"
    assert r.json()["icon"] == "🍎"
    assert client.put("/api/categories/999", json={"name": "X"}).status_code == 404


def test_settings_default_equal(client):
    s = client.get("/api/settings").json()
    assert s["default_split_mode"] == "equal"
    assert s["default_shares"] == []


def test_settings_custom(client):
    f = _add_member(client, "Fred")
    s = _add_member(client, "Sophie")
    r = client.put("/api/settings", json={
        "default_split_mode": "custom",
        "default_shares": [{"member_id": f["id"], "percent": 60.0},
                           {"member_id": s["id"], "percent": 40.0}],
    })
    assert r.status_code == 200, r.text
    got = client.get("/api/settings").json()
    assert got["default_split_mode"] == "custom"
    assert {x["member_id"]: x["percent"] for x in got["default_shares"]} == {f["id"]: 60.0, s["id"]: 40.0}


def test_settings_custom_bad_total(client):
    f = _add_member(client, "Fred")
    s = _add_member(client, "Sophie")
    r = client.put("/api/settings", json={
        "default_split_mode": "custom",
        "default_shares": [{"member_id": f["id"], "percent": 50.0},
                           {"member_id": s["id"], "percent": 30.0}],
    })
    assert r.status_code == 422


def test_settings_custom_without_shares(client):
    r = client.put("/api/settings", json={"default_split_mode": "custom"})
    assert r.status_code == 422


def test_stats_analytics(client):
    f = _add_member(client, "Fred")
    c1 = _add_cat(client, "Courses")
    c2 = _add_cat(client, "Resto")
    _add_exp(client, "2025-01-05", 100.0, c1, f)
    _add_exp(client, "2025-02-10", 50.0, c2, f)
    _add_exp(client, "2026-03-15", 200.0, c1, f)
    a = client.get("/api/stats/analytics").json()
    assert [y["year"] for y in a["by_year"]] == ["2025", "2026"]
    assert {y["year"]: y["total"] for y in a["by_year"]} == {"2025": 150.0, "2026": 200.0}
    # catégorie x année : 3 lignes (Courses 2025, Resto 2025, Courses 2026)
    cy = {(r["year"], r["name"]): r["total"] for r in a["by_category_year"]}
    assert cy == {("2025", "Courses"): 100.0, ("2025", "Resto"): 50.0, ("2026", "Courses"): 200.0}
    # par catégorie global : Courses 300, Resto 50
    assert {c["name"]: c["total"] for c in a["by_category"]} == {"Courses": 300.0, "Resto": 50.0}
    # mensuel
    assert {m["month"]: m["total"] for m in a["by_month"]} == {
        "2025-01": 100.0, "2025-02": 50.0, "2026-03": 200.0}


def test_expense_description(client):
    f = _add_member(client, "Fred")
    c = _add_cat(client, "Courses")
    r = client.post("/api/expenses", json={
        "date": "2026-08-01", "label": "Amazon", "description": "café nespresso",
        "amount": 30.0, "category_id": c["id"], "paid_by": f["id"], "split_mode": "equal"})
    assert r.status_code == 200, r.text
    assert r.json()["description"] == "café nespresso"
    eid = r.json()["id"]
    # sans description -> ""
    r2 = client.post("/api/expenses", json={
        "date": "2026-08-02", "label": "Boulangerie", "amount": 2.0,
        "category_id": c["id"], "paid_by": f["id"], "split_mode": "equal"})
    assert r2.status_code == 200, r2.text
    assert r2.json()["description"] == ""
    # PUT modifie la description
    r3 = client.put(f"/api/expenses/{eid}", json={
        "date": "2026-08-01", "label": "Amazon", "description": "piles cr2032",
        "amount": 30.0, "category_id": c["id"], "paid_by": f["id"], "split_mode": "equal"})
    assert r3.status_code == 200, r3.text
    assert r3.json()["description"] == "piles cr2032"


def test_expense_update(client):
    f = _add_member(client, "Fred")
    s = _add_member(client, "Sophie")
    c1 = _add_cat(client, "Courses")
    c2 = _add_cat(client, "Resto")
    e = _add_exp(client, "2026-08-01", 50.0, c1, f)
    # equal -> custom avec nouvelles valeurs
    r = client.put(f"/api/expenses/{e['id']}", json={
        "date": "2026-08-02", "label": "Kebab", "amount": 30.0,
        "category_id": c2["id"], "paid_by": s["id"], "split_mode": "custom",
        "shares": [{"member_id": f["id"], "amount": 20.0}, {"member_id": s["id"], "amount": 10.0}],
    })
    assert r.status_code == 200, r.text
    up = r.json()
    assert up["date"] == "2026-08-02"
    assert up["label"] == "Kebab"
    assert up["amount"] == 30.0
    assert up["category_name"] == "Resto"
    assert up["paid_by_name"] == "Sophie"
    assert up["split_mode"] == "custom"
    assert {sh["member_id"]: sh["amount"] for sh in up["shares"]} == {f["id"]: 20.0, s["id"]: 10.0}
    # custom -> equal (parts recalculées)
    r = client.put(f"/api/expenses/{e['id']}", json={
        "date": "2026-08-02", "label": "Kebab", "amount": 40.0,
        "category_id": c2["id"], "paid_by": s["id"], "split_mode": "equal"})
    assert r.status_code == 200, r.text
    assert r.json()["split_mode"] == "equal"
    assert all(abs(sh["amount"] - 20.0) < 0.01 for sh in r.json()["shares"])
    # 404
    r = client.put("/api/expenses/999", json={
        "date": "2026-08-02", "label": "X", "amount": 1.0,
        "paid_by": f["id"], "split_mode": "equal"})
    assert r.status_code == 404
    # parts invalides -> 422, données inchangées
    r = client.put(f"/api/expenses/{e['id']}", json={
        "date": "2026-08-02", "label": "X", "amount": 40.0,
        "paid_by": s["id"], "split_mode": "custom",
        "shares": [{"member_id": f["id"], "amount": 5.0}]})
    assert r.status_code == 422
    still = [x for x in client.get("/api/expenses").json() if x["id"] == e["id"]][0]
    assert still["label"] == "Kebab" and still["amount"] == 40.0
    assert still["split_mode"] == "equal"


def test_settings_dashboard_panels(client):
    s = client.get("/api/settings").json()
    assert s["dashboard_panels"] == ["balance", "categories", "months", "labels"]
    r = client.put("/api/settings", json={
        "default_split_mode": "equal", "dashboard_panels": ["labels", "balance"]})
    assert r.status_code == 200, r.text
    assert client.get("/api/settings").json()["dashboard_panels"] == ["labels", "balance"]
    # panneau inconnu -> 422
    r = client.put("/api/settings", json={
        "default_split_mode": "equal", "dashboard_panels": ["bogus"]})
    assert r.status_code == 422
    # doublon -> 422
    r = client.put("/api/settings", json={
        "default_split_mode": "equal", "dashboard_panels": ["balance", "balance"]})
    assert r.status_code == 422


def test_label_categories(client):
    c = _add_cat(client, "Courses")
    # vide au départ
    assert client.get("/api/label-categories").json() == {"mapping": {}}
    # PUT puis GET
    r = client.put("/api/label-categories", json={"mapping": {"Boulangerie": c["id"], "Kebab": c["id"]}})
    assert r.status_code == 200, r.text
    assert client.get("/api/label-categories").json()["mapping"] == {"Boulangerie": c["id"], "Kebab": c["id"]}
    # remplacement complet (PUT écrase)
    r = client.put("/api/label-categories", json={"mapping": {"Boulangerie": c["id"]}})
    assert r.json()["mapping"] == {"Boulangerie": c["id"]}
    # libellés vides/espaces ignorés, espaces autour nettoyés
    r = client.put("/api/label-categories", json={"mapping": {"   ": c["id"], "  Ok  ": c["id"]}})
    assert r.json()["mapping"] == {"Ok": c["id"]}
    # un PUT /settings (répartition) ne touche pas aux liaisons
    f = _add_member(client, "Fred")
    client.put("/api/settings", json={"default_split_mode": "equal"})
    assert client.get("/api/label-categories").json()["mapping"] == {"Ok": c["id"]}
    # persistance après édition d'une dépense
    _add_exp(client, "2026-08-01", 10.0, c, f)
    assert client.get("/api/label-categories").json()["mapping"] == {"Ok": c["id"]}


def test_stats_labels(client):
    f = _add_member(client, "Fred")
    c = _add_cat(client, "Courses")
    for date, label, amount in [
        ("2025-01-10", "Boulangerie", 10.0),
        ("2025-02-10", "Boulangerie", 5.0),
        ("2025-03-10", "Kebab", 20.0),
        ("2026-01-15", "Boulangerie", 15.0),
    ]:
        r = client.post("/api/expenses", json={
            "date": date, "label": label, "amount": amount,
            "category_id": c["id"], "paid_by": f["id"], "split_mode": "equal"})
        assert r.status_code == 200, r.text
    labels = client.get("/api/stats/labels").json()
    # trié par total décroissant : Boulangerie 30, Kebab 20
    assert [l["label"] for l in labels] == ["Boulangerie", "Kebab"]
    b = labels[0]
    assert b["total"] == 30.0
    assert b["count"] == 3
    assert b["years"] == {"2025": 15.0, "2026": 15.0}
    k = labels[1]
    assert k["total"] == 20.0
    assert k["years"] == {"2025": 20.0}


def test_health_and_version(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "ok"
    assert j["app"] == "sumptus"
    assert j["version"]
    assert client.get("/api/version").json()["version"] == j["version"]


def test_seed_demo(client):
    from app import db as _db
    from app.seed import seed_demo

    with _db.get_conn() as conn:
        res = seed_demo(conn)
        conn.commit()
    assert res["seeded"] is True
    assert res["members"] == 2
    assert res["expenses"] > 300
    assert res["label_links"] >= 30

    # jamais deux fois : une base déjà remplie est laissée intacte
    with _db.get_conn() as conn:
        res2 = seed_demo(conn)
    assert res2["seeded"] is False

    # cohérence globale : payé ≈ dû, liaisons servies par l'API
    b = client.get("/api/balance").json()
    assert len(b["members"]) == 2
    total_paid = sum(m["paid"] for m in b["members"])
    total_owed = sum(m["owed"] for m in b["members"])
    assert abs(total_paid - total_owed) < 5.0
    assert len(client.get("/api/label-categories").json()["mapping"]) >= 30
    st = client.get("/api/stats").json()
    assert st["totals"]["count"] == res["expenses"]


def test_export_import_roundtrip(client):
    f = _add_member(client, "Fred")
    s = _add_member(client, "Sophie")
    c = _add_cat(client, "Courses")
    client.post("/api/expenses", json={
        "date": "2026-08-01", "label": "Courses", "amount": 50.0,
        "category_id": c["id"], "paid_by": f["id"]})
    client.put("/api/label-categories", json={"mapping": {"Courses": c["id"]}})

    export = client.get("/api/export").json()
    assert export["app"] == "sumptus"
    assert len(export["members"]) == 2
    assert len(export["expenses"]) == 1
    assert export["expenses"][0]["shares"]

    # l'import REMPLACE tout : un intrus ajouté entre-temps disparaît
    client.post("/api/members", json={"name": "Intrus"})
    r = client.post("/api/import", json=export)
    assert r.status_code == 200, r.text
    assert r.json()["members"] == 2
    names = [m["name"] for m in client.get("/api/members").json()]
    assert names == ["Fred", "Sophie"]
    assert client.get("/api/stats").json()["totals"]["count"] == 1
    assert client.get("/api/label-categories").json()["mapping"] == {"Courses": c["id"]}

    # export CSV (séparateur « ; », en-têtes français)
    csv_resp = client.get("/api/export/csv")
    assert csv_resp.status_code == 200
    assert "Date;Libellé" in csv_resp.text
    assert "Courses" in csv_resp.text

    # sauvegarde sans membres -> 422, données intactes
    assert client.post("/api/import", json={"members": []}).status_code == 422

    # payeur inconnu -> 422 + rollback complet (les données restent)
    bad = {k: v for k, v in export.items()}
    bad["expenses"] = [dict(export["expenses"][0], paid_by=999)]
    assert client.post("/api/import", json=bad).status_code == 422
    assert client.get("/api/stats").json()["totals"]["count"] == 1
    assert len(client.get("/api/members").json()) == 2

