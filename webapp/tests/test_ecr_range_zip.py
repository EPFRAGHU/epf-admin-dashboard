"""GET /api/reports/ecr/range -- ECR text files for several financial years in one ZIP,
one folder per year, 12 monthly files each in March->February order."""
import io
import zipfile

from webapp.database import SubscriptionFee

MONTH_ORDER = ["MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC", "JAN", "FEB"]


def _setup(consultant, superadmin, code):
    res = consultant.post("/api/establishments", json={
        "coverage_date": "01-04-2025", "code": code, "name": f"{code} Co"
    })
    assert res.status_code == 200, res.text
    est_id = res.json()["establishment"]["id"]
    consultant.set_establishment(est_id)
    consultant.post("/api/employees", json={"member_id": f"{code}1", "name": "Range Emp", "uan": "100000000901"})
    # Years/wages seeded via superadmin: this test is about the ZIP, not the year-order gate.
    superadmin.set_establishment(est_id)
    for yf, yt, key in (("2025", "2026", "2025-26"), ("2026", "2027", "2026-27")):
        assert superadmin.post("/api/years", json={"year_from": yf, "year_to": yt}).status_code == 200
        res = superadmin.post(f"/api/years/{key}/wages/bulk_month", json={
            "month_idx": 0, "employees": [{"member_id": f"{code}1", "gross_wage": 15000, "epf_wage": 15000, "ncp_days": 0}]
        })
        assert res.status_code == 200, res.text
    return est_id


def test_ecr_range_zip_has_one_folder_per_year_in_month_order(consultant_a, superadmin_session, test_db):
    est_id = _setup(consultant_a, superadmin_session, "ECRRNG01")
    for f in test_db.query(SubscriptionFee).filter(SubscriptionFee.establishment_id == est_id).all():
        f.is_paid = True
        f.payment_status = "paid"
    test_db.commit()

    res = consultant_a.get("/api/reports/ecr/range?from_year=2025-26&to_year=2026-27")
    assert res.status_code == 200, res.text
    assert res.headers["content-type"] == "application/zip"

    names = zipfile.ZipFile(io.BytesIO(res.content)).namelist()
    for key in ("2025-26", "2026-27"):
        files = sorted(n for n in names if n.startswith(f"{key}/"))
        assert len(files) == 12, files
        assert [f.split("_")[-2] for f in files] == MONTH_ORDER
    assert len(names) == 24

    # A narrower range includes only that year's folder.
    res = consultant_a.get("/api/reports/ecr/range?from_year=2026-27&to_year=2026-27")
    names = zipfile.ZipFile(io.BytesIO(res.content)).namelist()
    assert len(names) == 12 and all(n.startswith("2026-27/") for n in names)


def test_ecr_range_zip_blocks_on_unpaid_fee(consultant_a, superadmin_session):
    _setup(consultant_a, superadmin_session, "ECRRNG02")
    res = consultant_a.get("/api/reports/ecr/range?from_year=2025-26&to_year=2026-27")
    assert res.status_code == 402
    assert {r["financial_year"] for r in res.json()["detail"]["unpaid_months"]} == {"2025-26", "2026-27"}


def test_ecr_range_zip_no_years_in_range(consultant_a, superadmin_session):
    _setup(consultant_a, superadmin_session, "ECRRNG03")
    res = consultant_a.get("/api/reports/ecr/range?from_year=1997-98&to_year=2014-15")
    assert res.status_code == 404
