"""Check the same-origin HTTPS service without printing session credentials."""

import argparse
from http.cookiejar import CookieJar
import json
import os
import ssl
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPSHandler, HTTPCookieProcessor, build_opener


def verify(base, certificate, password):
    context = ssl.create_default_context(cafile=certificate)

    def client():
        return build_opener(HTTPSHandler(context=context), HTTPCookieProcessor(CookieJar()))

    def request(session, path, *, expected=200, method="GET", data=None, headers=None):
        body = json.dumps(data).encode() if data is not None else None
        incoming = {"Accept": "application/json", **(headers or {})}
        if body:
            incoming["Content-Type"] = "application/json"
        try:
            response = session.open(Request(base + path, data=body, method=method, headers=incoming), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            assert response.status == expected, f"{method} {path} returned {response.status}, expected {expected}"
            return response.read(), response.headers

    def login(email, *, verify_csrf=False):
        session = client()
        csrf, headers = request(session, "/api/auth/csrf/")
        assert "Secure" in headers["Set-Cookie"] and "HttpOnly" in headers["Set-Cookie"]
        origin = {"Origin": base}
        credentials = {"email": email, "password": password}
        if verify_csrf:
            request(session, "/api/auth/token/", method="POST", data=credentials, headers=origin, expected=403)
        response, headers = request(session, "/api/auth/token/", method="POST", data=credentials,
                                    headers={**origin, "X-CSRFToken": json.loads(csrf)["csrfToken"]})
        cookie = next(value for value in headers.get_all("Set-Cookie") if value.startswith("skillnest_refresh="))
        assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=Lax" in cookie
        return session, {"Authorization": "Bearer " + json.loads(response)["access"]}

    anonymous = client()
    index, headers = request(anonymous, "/")
    assert b'<div id="root">' in index
    csp = headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "object-src 'none'" in csp and "'unsafe-inline'" not in csp
    assert "includeSubDomains" not in headers["Strict-Transport-Security"]
    assert "preload" not in headers["Strict-Transport-Security"]
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert request(anonymous, "/api/health/")[0] == b'{"status":"ok"}'
    assert json.loads(request(anonymous, "/api/ready/")[0]) == {"status": "ready"}
    style, headers = request(anonymous, "/static/admin/css/base.css")
    assert style.startswith(b"/*") and headers["Content-Type"].startswith("text/css")
    company = json.loads(request(anonymous, "/api/companies/smoke-studio/")[0])
    assert company["logo"].startswith(base + "/media/")
    image, headers = request(anonymous, urlsplit(company["logo"]).path)
    assert image.startswith(b"\x89PNG") and headers["Content-Type"] == "image/png"

    member, member_token = login("member@example.test", verify_csrf=True)
    applications = json.loads(request(member, "/api/applications/mine/", headers=member_token)[0])
    resume = f"/api/applications/{applications['results'][0]['id']}/resume/"
    pdf, headers = request(member, resume, headers=member_token)
    assert pdf.startswith(b"%PDF-") and "no-store" in headers["Cache-Control"]
    assert headers["Content-Disposition"].startswith("attachment")
    request(anonymous, resume, expected=401)
    request(anonymous, "/private_resumes/applications/resume.pdf", expected=404)

    owner, owner_token = login("owner@example.test")
    assert request(owner, resume, headers=owner_token)[0] == pdf
    staff, staff_token = login("staff@example.test")
    request(staff, resume, headers=staff_token, expected=404)
    audit = json.loads(request(staff, "/api/admin/audit/", headers=staff_token)[0])
    assert any(row["reason"] == "Disposable deployment smoke fixture" for row in audit["results"])
    assert json.loads(request(member, "/api/notifications/", headers=member_token)[0])["count"] >= 1
    assert json.loads(request(member, "/api/projects/contracts/", headers=member_token)[0])["count"] >= 1
    print("HTTPS, secure cookies, CSP, static assets, public media, private authorization and persisted history verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("certificate")
    arguments = parser.parse_args()
    verify(arguments.base.rstrip("/"), arguments.certificate, os.environ["SKILLNEST_SMOKE_PASSWORD"])
