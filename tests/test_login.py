"""Login flow against a fake digi.ro server."""
import pytest
from aiohttp import web

from custom_components.digi_romania import api



LOGIN_FORM = '<form method="post" id="form-signin"><input name="signin-input-password"></form>'
NEWSLETTER = '<div class="invisible-captcha" id="c1"></div><textarea name="g-recaptcha-response"></textarea>'
ERROR = '<ul><li class="form-error-list-item">{}</li></ul>'
ACCOUNT = '<div class="my-account-item"><p><strong>Cod client: </strong>12345678</p></div>'


TWOFA_PAGE = """
<form id="form-my-account-2fa-send"><input type="hidden" id="form-my-account-2fa-send-phone" name="form-my-account-2fa-send-phone" value="07xx123">
<button type="submit" data-action="myAccount2FASend">Trimite</button></form>
<script type="text/template" id="my-account-2fa-send-cfg">
{"myAccount2FASend":{"relUrl":"\\/api-post-2fa-send-code","method":"POST","params":{"action":"myAccount2FASend","phone":null},
"paramsCfg":{"phone":{"jQuery":{"selector":"#form-my-account-2fa-send-phone","next":{"method":"val","args":[]}}}}}}
</script>
""" + NEWSLETTER

VERIFY_HTML = """
<form id="form-my-account-2fa-verify"><input type="text" id="form-my-account-2fa-verify-code" name="form-my-account-2fa-verify-code">
<input type="hidden" id="form-phone-number-confirm" name="form-phone-number-confirm" value="07xx123">
<button type="submit" name="form-my-account-2fa-btn" data-action="myAccount2FAVerify">Verifică</button></form>
<script type="text/template" id="my-account-2fa-verify-cfg">
{"myAccount2FAVerify":{"relUrl":"\\/api-post-2fa-validate-code","method":"POST","params":{"action":"myAccount2FAVerify","code":null,"phone":null},
"paramsCfg":{"code":{"jQuery":{"selector":"#form-my-account-2fa-verify-code","next":{"method":"val","args":[]}}},
"phone":{"jQuery":{"selector":"#form-phone-number-confirm","next":{"method":"val","args":[]}}}}}}
</script>
"""


def make_app(error_text="Eroare generală autentificare", twofa=False):
    seen = {}

    async def login(request):
        if request.method == "POST":
            form = await request.post()
            seen["form"] = dict(form)
            seen["origin"] = request.headers.get("Origin")
            if form.get("signin-input-password") == "good":
                if twofa:
                    resp = web.HTTPFound("/auth/2fa?redirectTo=/my-account")
                    resp.set_cookie("pre", "1")
                    raise resp
                resp = web.HTTPFound("/my-account")
                resp.set_cookie("sess", "1")
                raise resp
            return web.Response(text=ERROR.format(error_text) + LOGIN_FORM + NEWSLETTER, content_type="text/html")
        if request.cookies.get("sess"):
            raise web.HTTPFound("/my-account")
        return web.Response(text=LOGIN_FORM + NEWSLETTER, content_type="text/html")

    async def account(request):
        if not request.cookies.get("sess"):
            raise web.HTTPFound("/auth/login")
        return web.Response(text=ACCOUNT + NEWSLETTER, content_type="text/html")

    async def twofa_page(request):
        return web.Response(text=TWOFA_PAGE, content_type="text/html")

    async def twofa_send(request):
        seen["send"] = dict(await request.post())
        return web.Response(text=VERIFY_HTML, content_type="text/html")

    async def twofa_verify(request):
        form = await request.post()
        seen["verify"] = dict(form)
        if form.get("code") != "123456" or form.get("phone") != "07xx123":
            return web.json_response({"success": False, "message": ["Cod invalid"]})
        resp = web.json_response({"success": True, "message": "/my-account"})
        resp.set_cookie("sess", "1")
        return resp

    app = web.Application()
    app.router.add_get("/auth/2fa", twofa_page)
    app.router.add_post("/api-post-2fa-send-code", twofa_send)
    app.router.add_post("/api-post-2fa-validate-code", twofa_verify)
    app.router.add_route("*", "/auth/login", login)
    app.router.add_get("/my-account", account)
    app.router.add_get("/my-account/account-details", account)
    return app, seen


@pytest.fixture
async def server(socket_enabled, aiohttp_server, monkeypatch):
    async def start(**kw):
        app, seen = make_app(**kw)
        srv = await aiohttp_server(app)
        monkeypatch.setattr(api, "BASE_URL", str(srv.make_url("")).rstrip("/"))
        # the fake server runs on 127.0.0.1; aiohttp ignores cookies for IPs unless unsafe
        real_jar = api.aiohttp.CookieJar
        monkeypatch.setattr(api.aiohttp, "CookieJar", lambda **kw: real_jar(unsafe=True, **kw))
        return seen
    return start


async def test_login_ok(server):
    seen = await server()
    client = api.DigiClient("a@b.ro", "good")
    try:
        await client.async_login()
    finally:
        await client.async_close()
    assert client.account_id == "12345678"
    assert seen["form"]["signin-input-email"] == "a@b.ro"
    assert seen["origin"]


async def test_login_general_error_is_rejected_not_wrong_password(server):
    await server()
    client = api.DigiClient("a@b.ro", "bad")
    with pytest.raises(api.DigiLoginRejected, match="Eroare generală"):
        await client.async_login()
    await client.async_close()


async def test_login_wrong_password(server):
    await server(error_text="Parola introdusă este incorectă")
    client = api.DigiClient("a@b.ro", "bad")
    with pytest.raises(api.DigiAuthError):
        await client.async_login()
    await client.async_close()


async def test_login_with_two_step_code(server):
    seen = await server(twofa=True)
    client = api.DigiClient("a@b.ro", "good")
    try:
        with pytest.raises(api.DigiTwoFactorRequired) as exc:
            await client.async_login()
        assert exc.value.options == []
        await client.async_twofa_send(None)
        assert seen["send"] == {"action": "myAccount2FASend", "phone": "07xx123"}
        with pytest.raises(api.DigiAuthError, match="Cod invalid"):
            await client.async_twofa_verify("000000")
        await client.async_twofa_verify("123456")
        assert seen["verify"] == {"action": "myAccount2FAVerify", "code": "123456", "phone": "07xx123"}
        assert client.account_id == "12345678"
        cookies = client.export_cookies()
        assert cookies.get("sess") == "1"
    finally:
        await client.async_close()

    # A new client with the saved cookies is logged in without a code.
    again = api.DigiClient("a@b.ro", "good", cookies)
    try:
        await again.async_login()
    finally:
        await again.async_close()
