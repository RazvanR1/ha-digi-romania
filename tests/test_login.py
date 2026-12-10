"""Login flow against a fake digi.ro server."""
import pytest
from aiohttp import web

from custom_components.digi_romania import api



LOGIN_FORM = '<form method="post" id="form-signin"><input name="signin-input-password"></form>'
NEWSLETTER = '<div class="invisible-captcha" id="c1"></div><textarea name="g-recaptcha-response"></textarea>'
ERROR = '<ul><li class="form-error-list-item">{}</li></ul>'
ACCOUNT = '<div class="my-account-item"><p><strong>Cod client: </strong>12345678</p></div>'


def make_app(error_text="Eroare generală autentificare"):
    seen = {}

    async def login(request):
        if request.method == "POST":
            form = await request.post()
            seen["form"] = dict(form)
            seen["origin"] = request.headers.get("Origin")
            if form.get("signin-input-password") == "good":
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

    app = web.Application()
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
