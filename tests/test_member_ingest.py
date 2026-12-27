from app.api.routes import _token_configured
from app.auth import member_from_authorization


def test_member_auth_rejects_missing_or_refresh_tokens():
    assert member_from_authorization(None) is None
    assert member_from_authorization("Bearer not-a-jwt") is None


def test_optional_service_tokens_are_off_until_set():
    assert _token_configured("") is False
    assert _token_configured("change-me") is False
    assert _token_configured("a-real-secret") is True
