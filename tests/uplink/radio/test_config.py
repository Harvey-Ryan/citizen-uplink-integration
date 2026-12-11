"""Radio's address: from the environment or .env, never the repo."""

from src.uplink.radio import config as C


def test_the_environment_wins_over_env_files(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("UPLINK_RADIO_URL=https://file.example/radio\n", encoding="utf-8")
    env = {"UPLINK_RADIO_URL": "https://env.example/r/"}
    assert C.radio_url((tmp_path,), env) == "https://env.example/r/"


def test_env_files_are_read_in_order_with_comments_and_quotes(tmp_path):
    first, second = tmp_path / "a", tmp_path / "b"
    first.mkdir()
    second.mkdir()
    (second / ".env").write_text(
        "# Anty's routing\n\nOTHER=1\nUPLINK_RADIO_URL = \"https://media.example:8443/radio\"\n",
        encoding="utf-8",
    )
    assert C.radio_url((first, second), {}) == "https://media.example:8443/radio/"


def test_no_address_or_not_https_means_no_radio(tmp_path):
    assert C.radio_url((tmp_path,), {}) == ""
    assert C.radio_url((), {"UPLINK_RADIO_URL": "http://plain.example/"}) == ""
    assert C.radio_url((), {"UPLINK_RADIO_URL": "nonsense"}) == ""


def test_the_csp_names_only_the_radios_origin():
    page = "media-src {{RADIO_ORIGIN}}; connect-src 'self' {{RADIO_ORIGIN}}"
    url = "https://media.example:8443/radio/"
    assert C.csp_with_radio(page, url) == (
        "media-src https://media.example:8443; connect-src 'self' https://media.example:8443"
    )
    assert C.csp_with_radio(page, "") == "media-src ; connect-src 'self' "
