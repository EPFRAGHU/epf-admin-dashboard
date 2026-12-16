"""GET /api/years/{key}/wages/{month_idx}/not-entered/pdf -- on-roll employees with no
saved wages for one month. Exited members (DOE before the month) and not-yet-joined
members (DOJ after the month) must be left out."""


def _setup(consultant):
    res = consultant.post("/api/establishments", json={
        "coverage_date": "01-03-2026", "code": "NEPDF001", "name": "NEPDF001 Co"
    })
    assert res.status_code == 200, res.text
    consultant.set_establishment(res.json()["establishment"]["id"])
    consultant.post("/api/years", json={"year_from": "2026", "year_to": "2027"})
    for mid, name, extra in [
        ("NEPDF01", "Entered Emp", {}),
        ("NEPDF02", "Pending Emp", {"doj": "01-03-2026"}),
        ("NEPDF03", "Exited Emp", {"doj": "01-03-2026", "doe": "15-03-2026", "reason_leaving": "Superannuation"}),
        ("NEPDF04", "Exit In Month Emp", {"doe": "20-04-2026", "reason_leaving": "Resigned"}),
        ("NEPDF05", "Future Joiner", {"doj": "01-06-2026"}),
    ]:
        r = consultant.post("/api/employees", json={"member_id": mid, "name": name, **extra})
        assert r.status_code == 200, r.text
    # month_idx 1 = Apr 2026 (Mar..Feb layout)
    r = consultant.post("/api/years/2026-27/wages/bulk_month", json={
        "month_idx": 1, "employees": [{"member_id": "NEPDF01", "gross_wage": 15000, "epf_wage": 15000, "ncp_days": 0}]
    })
    assert r.status_code == 200, r.text


def test_not_entered_pdf_lists_only_pending_on_roll(consultant_a, monkeypatch):
    _setup(consultant_a)
    import pdf_engine
    captured = {}
    real = pdf_engine.generate_not_entered_wages_pdf

    def spy(est, members, filepath, month_label):
        captured["names"] = [m.name for m in members]
        captured["label"] = month_label
        return real(est, members, filepath, month_label)

    monkeypatch.setattr(pdf_engine, "generate_not_entered_wages_pdf", spy)
    res = consultant_a.get("/api/years/2026-27/wages/1/not-entered/pdf")
    assert res.status_code == 200, res.text
    assert res.content.startswith(b"%PDF")
    assert captured["label"] == "Apr-2026"
    # Exit-month leaver is still on roll for April; the March leaver and June joiner are not.
    assert sorted(captured["names"]) == ["Exit In Month Emp", "Pending Emp"]


def test_not_entered_pdf_invalid_month(consultant_a):
    _setup(consultant_a)
    assert consultant_a.get("/api/years/2026-27/wages/12/not-entered/pdf").status_code == 400
