"""The ASOP sign-in, its HTTP calls, the token store and log redaction (D2).

No network: ``request_json`` gets a stand-in opener, and the device-code
helpers a stand-in request that answers as ASOP's routes do
(``apps/api/src/server/routes/desktop.ts``).
"""

import email.message
import io
import json
import logging
import urllib.error

import pytest

from src.utils import asop_link
from src.utils.asop_link import (
    AsopError,
    AsopSignedOut,
    TokenStore,
    link_page_url,
    poll_link,
    redact,
    request_json,
    sign_out,
    start_link,
)

pytestmark = pytest.mark.unit

TOKEN = "asopd_" + "A1b2-C3_d4" * 4


class _Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _opener(status=200, body=None, error=None, seen=None, headers=None):
    def open_(req, timeout):
        if seen is not None:
            seen.append(req)
        if error is not None:
            raise error
        payload = json.dumps(body if body is not None else {"success": True, "data": {}}).encode()
        if status >= 400:
            raise urllib.error.HTTPError(
                req.full_url, status, "x", email.message.Message() if headers is None
                else _headers(headers), io.BytesIO(payload))
        answer = _Answer(payload)
        answer.headers = _headers(headers or {})
        return answer

    return open_


def _headers(values):
    """Response headers as urllib gives them (case-insensitive lookups)."""
    msg = email.message.Message()
    for k, v in values.items():
        msg[k] = v
    return msg


class TestRedaction:
    def test_tokens_and_device_codes_are_masked(self):
        text = f"Bearer {TOKEN} and asopdc_xyz-123 here"
        out = redact(text)
        assert TOKEN not in out and "asopdc_xyz" not in out
        assert "asopd_[hidden]" in out and "asopdc_[hidden]" in out

    def test_every_log_record_is_masked(self, caplog):
        asop_link.install_log_redaction()
        asop_link.install_log_redaction()  # twice is once
        with caplog.at_level(logging.INFO):
            logging.getLogger("anything").info("sent %s", TOKEN)
            logging.getLogger("anything").info("plain %s", "text")
        assert TOKEN not in caplog.text
        assert "asopd_[hidden]" in caplog.text and "plain text" in caplog.text

    def test_errors_never_carry_a_token(self):
        assert TOKEN not in str(AsopError(500, f"bad {TOKEN}"))


class TestRequest:
    def test_sends_the_bearer_and_json_and_returns_data(self):
        seen = []
        data = request_json(
            "PUT",
            "/blueprints",
            token=TOKEN,
            body={"a": 1},
            opener=_opener(body={"success": True, "data": {"applied": 2}}, seen=seen),
        )
        assert data == {"applied": 2}
        req = seen[0]
        assert req.full_url == "https://asop.f919.org/api/desktop/blueprints"
        assert req.get_method() == "PUT"
        assert req.get_header("Authorization") == f"Bearer {TOKEN}"
        assert json.loads(req.data) == {"a": 1}

    def test_extra_headers_are_sent_but_never_replace_the_apps_own(self):
        seen = []
        request_json(
            "POST",
            "/guilds/1/jobs/2/take",
            token=TOKEN,
            body={},
            headers={"Idempotency-Key": "abcd-1234-efgh", "Authorization": "Bearer other"},
            opener=_opener(seen=seen),
        )
        req = seen[0]
        assert req.get_header("Idempotency-key") == "abcd-1234-efgh"
        assert req.get_header("Authorization") == f"Bearer {TOKEN}"

    def test_401_is_signed_out_with_asops_message(self):
        with pytest.raises(AsopSignedOut) as e:
            request_json(
                "GET",
                "/alerts",
                token=TOKEN,
                opener=_opener(
                    401, {"success": False, "error": "This device is no longer signed in"}
                ),
            )
        assert e.value.status == 401 and "no longer signed in" in str(e.value)

    def test_other_errors_keep_their_status(self):
        with pytest.raises(AsopError) as e:
            request_json(
                "POST", "/device/token", body={}, opener=_opener(428, {"error": "pending"})
            )
        assert e.value.status == 428 and not isinstance(e.value, AsopSignedOut)

    def test_offline_is_status_0(self):
        with pytest.raises(AsopError) as e:
            request_json("GET", "/me", opener=_opener(error=urllib.error.URLError("down")))
        assert e.value.status == 0

    def test_the_user_agent_names_the_app_and_its_version_only(self):
        from src.utils import edition
        seen = []
        request_json("GET", "/me", token=TOKEN, opener=_opener(seen=seen))
        assert seen[0].get_header("User-agent") == f"ASOPOverlay/{edition.get_edition_version()}"
        assert asop_link.USER_AGENT.startswith(edition.USER_AGENT_PRODUCT + "/")

    def test_a_refusal_carries_and_logs_asops_ref(self, caplog):
        with caplog.at_level(logging.INFO, logger="src.utils.asop_link"):
            with pytest.raises(AsopError) as e:
                request_json(
                    "POST", "/guilds/1/jobs/2/take", token=TOKEN, body={},
                    opener=_opener(409, {"success": False, "error": "Full", "code": "job_full"},
                                   headers={"x-request-id": "AB12CD"}),
                )
        assert e.value.ref == "AB12CD" and e.value.code == "job_full"
        assert "POST /guilds/1/jobs/2/take answered 409 (job_full), Ref AB12CD" in caplog.text
        assert all(r.levelno < logging.WARNING for r in caplog.records)

    def test_a_401_carries_the_ref_too(self):
        with pytest.raises(AsopSignedOut) as e:
            request_json("GET", "/me", token=TOKEN,
                         opener=_opener(401, {"error": "no"}, headers={"X-Request-Id": "ZZ99"}))
        assert e.value.ref == "ZZ99"

    def test_a_failed_200_answer_carries_the_ref(self):
        with pytest.raises(AsopError) as e:
            request_json("GET", "/me", opener=_opener(body={"success": False, "error": "no"},
                                                     headers={"X-Request-Id": "OK123"}))
        assert e.value.ref == "OK123"

    @pytest.mark.parametrize("value", ["", "has space", "x" * 41, "a;b"])
    def test_an_odd_ref_is_left_out(self, value):
        with pytest.raises(AsopError) as e:
            request_json("GET", "/me", opener=_opener(500, {}, headers={"X-Request-Id": value}))
        assert e.value.ref == ""

    def test_no_ref_when_asop_sent_none_or_was_not_reached(self, caplog):
        with caplog.at_level(logging.INFO, logger="src.utils.asop_link"):
            with pytest.raises(AsopError) as e:
                request_json("GET", "/loot/recent?days=7", opener=_opener(500, {}))
        assert e.value.ref == ""
        assert "GET /loot/recent answered 500" in caplog.text and "Ref" not in caplog.text
        with pytest.raises(AsopError) as e:
            request_json("GET", "/me", opener=_opener(error=urllib.error.URLError("down")))
        assert e.value.ref == ""

    def test_a_failed_answer_raises(self):
        with pytest.raises(AsopError):
            request_json("GET", "/me", opener=_opener(body={"success": False, "error": "no"}))


def _asop(answers):
    """A stand-in request: each call takes the next answer (data, or an exception)."""
    calls = []

    def request(method, path, token=None, body=None):
        calls.append((method, path, token, body))
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    request.calls = calls
    return request


class TestDeviceCode:
    def test_start_asks_with_the_label_and_clamps_the_interval(self):
        req = _asop(
            [
                {
                    "deviceCode": "asopdc_x",
                    "userCode": "ABCD-EFGH",
                    "interval": 99,
                    "expiresIn": 600,
                    "verifyUrl": "https://evil.example/link",
                }
            ]
        )
        code = start_link("Smart Citizen", "3.1.0", request=req)
        assert req.calls[0][:2] == ("POST", "/device/start")
        assert req.calls[0][3] == {"label": "Smart Citizen", "appVersion": "3.1.0"}
        assert code["interval"] == asop_link.MAX_POLL_INTERVAL_S and code["userCode"] == "ABCD-EFGH"
        assert "verifyUrl" not in code  # the page address is built here

    def test_the_page_is_always_asops(self):
        url = link_page_url("ABCD-EFGH")
        assert url == "https://asop.f919.org/dashboard/link?code=ABCD-EFGH"
        assert link_page_url("A&B").endswith("code=A%26B")

    def test_no_code_raises(self):
        with pytest.raises(AsopError):
            start_link("x", "1", request=_asop([{"userCode": 5}]))

    @pytest.mark.parametrize(
        "status,outcome",
        [
            (428, asop_link.LINK_PENDING),
            (403, asop_link.LINK_DENIED),
            (410, asop_link.LINK_EXPIRED),
        ],
    )
    def test_poll_outcomes(self, status, outcome):
        got, _ = poll_link("asopdc_x", request=_asop([AsopError(status, "m")]))
        assert got == outcome

    def test_poll_ok_hands_back_the_account(self):
        got, account = poll_link(
            "asopdc_x",
            request=_asop(
                [{"token": TOKEN, "deviceId": "d1", "discordId": "42", "username": "Ryan"}]
            ),
        )
        assert got == asop_link.LINK_OK
        assert account == {"token": TOKEN, "deviceId": "d1", "discordId": "42", "username": "Ryan"}

    def test_poll_ok_keeps_the_scopes_asop_gave(self):
        got, account = poll_link(
            "asopdc_x",
            request=_asop([{"token": TOKEN, "scopes": ["events:read", "events:write", 7]}]),
        )
        assert got == asop_link.LINK_OK
        assert account["scopes"] == ["events:read", "events:write"]

    def test_poll_offline_raises_for_the_worker_to_retry(self):
        with pytest.raises(AsopError):
            poll_link("asopdc_x", request=_asop([AsopError(0, "down")]))

    def test_poll_refuses_a_token_of_the_wrong_shape(self):
        with pytest.raises(AsopError):
            poll_link("asopdc_x", request=_asop([{"token": "session-cookie"}]))

    def test_sign_out_tolerates_a_token_already_gone(self):
        req = _asop([AsopSignedOut(401, "gone")])
        sign_out(TOKEN, request=req)
        assert req.calls[0][:3] == ("POST", "/sign-out", TOKEN)


def _fake_dpapi():
    return (lambda b: b"enc:" + b[::-1]), (
        lambda b: b[4:][::-1] if b.startswith(b"enc:") else 1 / 0
    )


ACCOUNT = {"token": TOKEN, "deviceId": "d1", "discordId": "42", "username": "Ryan"}


class TestTokenStore:
    def test_round_trip_is_encrypted_on_disk(self, tmp_path):
        path = tmp_path / "asop" / asop_link.TOKEN_FILE
        assert TokenStore(path, *_fake_dpapi()).save(ACCOUNT) is True
        assert TOKEN.encode() not in path.read_bytes()
        assert TokenStore(path, *_fake_dpapi()).load() == ACCOUNT

    def test_a_blob_it_cant_read_is_signed_out(self, tmp_path, caplog):
        path = tmp_path / asop_link.TOKEN_FILE
        path.write_bytes(b"made on another PC")
        with caplog.at_level(logging.WARNING):
            assert TokenStore(path, *_fake_dpapi()).load() is None
        assert "sign in again" in caplog.text

    def test_without_dpapi_it_lasts_the_session_only(self, tmp_path, monkeypatch):
        monkeypatch.setattr(asop_link, "_dpapi", lambda: (None, None))
        path = tmp_path / asop_link.TOKEN_FILE
        store = TokenStore(path)
        assert store.save(ACCOUNT) is False
        assert store.load() == ACCOUNT and not path.exists()

    def test_clear_forgets_it(self, tmp_path):
        path = tmp_path / asop_link.TOKEN_FILE
        store = TokenStore(path, *_fake_dpapi())
        store.save(ACCOUNT)
        store.clear()
        assert not path.exists() and store.load() is None
        store.clear()  # nothing there is fine

    def test_a_saved_blob_without_a_token_is_refused(self, tmp_path):
        path = tmp_path / asop_link.TOKEN_FILE
        TokenStore(path, *_fake_dpapi()).save({"token": "nope"})
        assert TokenStore(path, *_fake_dpapi()).load() is None
