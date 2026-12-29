"""Real HTTP and Chromium checks. Never uses an existing instance."""

import os
import shutil
import tempfile
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server


def workflow(browser, base, m, width, pilot=False):
    errors = []

    def login(u):
        page = browser.new_page(viewport={"width": width, "height": 820})
        page.set_default_timeout(3500)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base)
        layout(page)
        page.keyboard.press("Tab")
        expect(page.locator(".brand")).to_be_focused()
        page.keyboard.press("Tab")
        expect(page.locator("[name=user]")).to_be_focused()
        page.select_option("[name=user]", u)
        page.fill("[name=password]", m.credentials[u])
        page.keyboard.press("Enter")
        expect(page.locator("header")).to_contain_text(u)
        layout(page)
        return page

    def layout(p):
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), p.url
        assert p.evaluate(
            """[...document.querySelectorAll('input:not([type=hidden]),select,textarea')].every(e=>e.labels.length>0)"""
        ), p.url

    def click(p, name):
        p.get_by_role("button", name=name, exact=True).click()

    def tab(p, name):
        p.get_by_role("link", name=name, exact=True).click()
        layout(p)

    def fill(p, **fields):
        for k, v in fields.items():
            p.locator(f'[name="{k}"]').fill(str(v))

    admin = login("Admin")
    owner = login("Owner")
    vendor = login("Orchid")
    rival = login("Nimbus")
    ev = login("Asha")
    if pilot:
        for u in ("Sparkline", "Clearview", "Dev"):
            page = login(u)
            if u == "Dev":
                assert page.request.get(base + "/t/T-DEMO-001").status == 403
            else:
                page.goto(base + "/t/T-DEMO-001")
                assert page.locator("summary").count() == (2 if u == "Sparkline" else 1)
        assert not owner.locator('form[action="/demo"]').count()
        token = owner.locator("[name=csrf]").first.input_value()
        assert owner.request.post(base + "/demo", form={"csrf": token}).status == 403
        cookie = next(c for c in owner.context.cookies() if c["name"] == "__Host-bial")
        assert (
            cookie["secure"] and cookie["httpOnly"] and cookie["sameSite"] == "Strict"
        )
        owner.goto(base + "/t/T-DEMO-001")
        expect(owner.get_by_text("Vendors submitted").locator("..")).to_contain_text(
            "3"
        )
    if not pilot or hasattr(m, "pdf"):
        admin.get_by_text("Create tender", exact=False).first.click()
        layout(admin)
        fill(
            admin,
            title=f"Fictional terminal {width}",
            scope="Provide guarantee",
            end="2099-01-01T12:00",
            docs="Bid form\nSecurity",
        )
        admin.check("[value=Asha]")
        admin.check("[name=test]")
        click(admin, "Save draft")
        click(admin, "Publish & lock rules")
        expect(admin.get_by_text("Locked rubric")).to_be_visible()
        assert admin.locator("[name=scope],[name=criteria],[name=price]").count() == 0
        url = admin.url
        vendor.goto(url)
        layout(vendor)

        def upload(revision):
            vendor.set_input_files(
                "[name=d0]",
                {
                    "name": f"v{revision}.pdf",
                    "mimeType": "application/pdf",
                    "buffer": m.pdf(
                        "Orchid", "Form", f"Total: INR {123450 + revision}"
                    ),
                },
            )
            fill(vendor, p0=123450 + revision)
            if revision == 1:
                click(vendor, "Seal & submit")
                expect(
                    vendor.get_by_role("alert").filter(
                        has_text="mandatory file for Security"
                    )
                ).to_be_visible()
            vendor.set_input_files(
                "[name=d1]",
                {
                    "name": "manual.txt",
                    "mimeType": "text/plain",
                    "buffer": b"Bank guarantee issued for fictional case",
                },
            )
            click(vendor, "Seal & submit")
            expect(
                vendor.get_by_text("Submission sealed.", exact=False)
            ).to_be_visible()

        upload(1)
        upload(2)
        receipts = vendor.locator("summary").all_text_contents()
        assert len(receipts) == 2 and receipts[0] != receipts[1]
        href = vendor.locator('a[href^="/file/"]').nth(2).get_attribute("href")
        assert vendor.request.get(base + href).body().startswith(b"%PDF")
        for p in [rival, admin, owner, ev]:
            p.goto(url)
            assert p.request.get(base + href).status == 403
            assert p.request.get(url.split("?")[0] + "?tab=bids").status == 403
            assert "/file/" not in p.content() and "123,452" not in p.content()
            if p != rival:
                expect(
                    p.get_by_text("Vendors submitted").locator("..")
                ).to_contain_text("1")
        click(owner, "Close early · TEST")
        ev.reload()
        tab(ev, "Document review")
        click(ev, "Extract PDFs")
        expect(ev.get_by_text("LATEST · V2")).to_be_visible()
        expect(ev.locator("article").first).to_contain_text("v2.pdf")
        expect(ev.locator("article").first).to_contain_text("Page 1")
        expect(ev.locator("article").first).to_contain_text("123,452")
        expect(ev.get_by_text("manual review required", exact=False)).to_be_visible()
        ev.select_option("[name=doc0]", "Correct")
        ev.select_option("[name=doc1]", "Manual")
        ev.select_option("[name=check0]", "Pass")
        fill(
            ev,
            source0="Form p1",
            source1="manual.txt line 1 guarantee",
            reason="Fictional adjustment",
            p0=123453,
        )
        click(ev, "Save review")
        expect(
            ev.get_by_text("entered ₹123,452 · reviewed ₹123,453", exact=False)
        ).to_be_visible()
        vendor.reload()
        assert vendor.locator("summary").all_text_contents() == receipts
        assert "123,453" not in vendor.content()
        assert rival.request.get(base + href).status == 403
        assert ev.request.get(base + href).status == 200

    if pilot:
        owner.goto(base + "/t/T-DEMO-001")
    else:
        owner.goto(base)
        owner.locator('form[action="/demo"] button').click()
    demo_url = owner.url
    click(owner, "Close early · TEST")
    ev.goto(demo_url)
    tab(ev, "Document review")
    for v, price in [
        ("Sparkline", 31000000),
        ("Clearview", 36000000),
        ("Nimbus", 34500000),
    ]:
        box = ev.locator("#" + v)
        click(box, "Extract PDFs")
        layout(ev)
        articles = box.locator("article")
        if v == "Sparkline":
            expect(articles.nth(2)).to_contain_text("Placeholder letter")
            expect(articles.nth(2)).to_contain_text("Missing security evidence")
        if v == "Nimbus":
            expect(box).to_contain_text("Conflicting prices")
            for i, (file, amount) in enumerate(
                [("Bid-form", "33,000,000"), ("Pricing-schedule", "34,500,000")]
            ):
                for text in [f"Nimbus-{file}.pdf", "Page 1", amount]:
                    expect(articles.nth(i)).to_contain_text(text)
            tab(ev, "Scorecard")
            expect(ev.get_by_text("Nimbus · pending review")).to_be_visible()
            expect(ev.locator("main")).to_contain_text("93.00")
            expect(ev.locator("main")).to_contain_text("36,000,000 ÷ 36,000,000")
            assert not ev.get_by_role("button", name="Sign off").count()
            tab(ev, "Document review")
        for i, choice in enumerate(
            [
                "Correct" if v == "Nimbus" else "Confirm",
                "Confirm",
                "Reject" if v == "Sparkline" else "Confirm",
            ]
        ):
            box.locator(f"[name=doc{i}]").select_option(choice)
        box.locator("[name=check0]").select_option(
            "Fail" if v == "Sparkline" else "Pass"
        )
        fill(
            box,
            p0=price,
            source0="Form p1",
            source1="Schedule p1",
            source2="p1 placeholder" if v == "Sparkline" else "p1 guarantee",
            reason="Schedule governs after review",
        )
        click(box, "Save review")
        if v != "Sparkline":
            fill(box, r1=4, r2=4, source="Form p1 shifts and scrubbers")
            click(box, "Save ratings")
    tab(ev, "Scorecard")
    text = ev.inner_text("main")
    assert "Recommended · Clearview" in text and text.index("91.33") < text.index(
        "83.00"
    )
    assert "34,500,000 ÷ 36,000,000" in text and "Sparkline · Ineligible" in text
    admin.goto(demo_url)
    tab(admin, "Scorecard")
    assert not admin.locator("[name=vendor]").count()
    fill(ev, reason="Team recommends Clearview")
    click(ev, "Sign off")
    admin.reload()
    admin.select_option("[name=vendor]", "Clearview")
    fill(admin, reason="Highest verified total")
    click(admin, "Record final decision")
    tab(admin, "Audit trail")
    for text in [
        "Highest verified total",
        "Team recommends Clearview",
        "33000000",
        "34500000",
        "Schedule governs after review",
    ]:
        expect(admin.locator("main")).to_contain_text(text)
    assert not errors, errors
    print("Passed Chromium workflow", width)


def run():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        os.environ.update(BIAL_MODE="local", BIAL_DATA=folder)
        import app as m

        with make_server("127.0.0.1", 0, m.app, threaded=True) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            try:
                workflow(
                    browser,
                    f"http://127.0.0.1:{server.server_port}",
                    m,
                    int(os.getenv("VIEWPORT", "1366")),
                )
            finally:
                browser.close()
                server.shutdown()


if __name__ == "__main__":
    run()
