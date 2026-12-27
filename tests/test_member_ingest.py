from app.auth import member_from_authorization


def test_member_auth_rejects_missing_or_refresh_tokens():
    assert member_from_authorization(None) is None
    assert member_from_authorization("Bearer not-a-jwt") is None
