import pytest

from chat.keywords import Keyword, classify_keyword, handle_sms_keyword
from chat.policy import SMS_FOOTER
from tests.conftest import PHONE, USER_ID


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("STOP", Keyword.STOP),
        ("stop", Keyword.STOP),
        ("  Stop. ", Keyword.STOP),
        ("STOPALL", Keyword.STOP),
        ("unsubscribe", Keyword.STOP),
        ("Cancel", Keyword.STOP),
        ("END", Keyword.STOP),
        ("quit!", Keyword.STOP),
        ("START", Keyword.START),
        ("unstop", Keyword.START),
        ("HELP", Keyword.HELP),
        ("help?", Keyword.HELP),
        ("stop sending me NVDA news", None),
        ("should I sell?", None),
        ("", None),
    ],
)
def test_classify_keyword(text, expected):
    assert classify_keyword(text) is expected


def test_stop_opts_out_and_records_consent(storage, settings):
    result = handle_sms_keyword(storage, settings, PHONE, "STOP")
    assert result is not None and result.keyword is Keyword.STOP
    assert "unsubscribed" in result.reply and "START" in result.reply
    assert storage.profiles[USER_ID].sms_opted_out is True
    [consent] = storage.consents
    assert consent["type"] == "sms_opt_out" and consent["user_id"] == USER_ID
    assert consent["channel_address"] == PHONE
    assert '"STOP"' in consent["consent_text"]


def test_stop_applies_to_unverified_phone(storage, settings):
    storage.profiles[USER_ID].phone_verified = False
    handle_sms_keyword(storage, settings, PHONE, "cancel")
    assert storage.profiles[USER_ID].sms_opted_out is True


def test_start_opts_back_in(storage, settings):
    storage.profiles[USER_ID].sms_opted_out = True
    result = handle_sms_keyword(storage, settings, PHONE, "START")
    assert result is not None and result.reply.endswith(SMS_FOOTER)
    assert storage.profiles[USER_ID].sms_opted_out is False
    assert storage.consents[-1]["type"] == "sms_opt_in"
    assert storage.consents[-1]["channel_address"] == PHONE


def test_help_has_contact_info_and_no_state_change(storage, settings):
    result = handle_sms_keyword(storage, settings, PHONE, "HELP")
    assert result is not None
    assert "help@example.com" in result.reply
    assert "https://app.example.com/settings" in result.reply
    assert "STOP" in result.reply
    assert storage.consents == []


def test_stop_from_unknown_number_records_number_level_opt_out(storage, settings):
    result = handle_sms_keyword(storage, settings, "+19999999999", "STOP")
    assert result is not None and "unsubscribed" in result.reply
    [consent] = storage.consents  # SMS-001: CONTRACTS C14
    assert consent["type"] == "sms_opt_out" and consent["user_id"] is None
    assert consent["channel_address"] == "+19999999999"
    assert storage.profiles[USER_ID].sms_opted_out is False  # no one else's profile is touched


def test_non_keyword_returns_none(storage, settings):
    assert handle_sms_keyword(storage, settings, PHONE, "What happened to AAPL?") is None
