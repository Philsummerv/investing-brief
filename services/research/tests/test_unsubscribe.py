from research.deliver.render import one_click_unsubscribe_url, unsubscribe_page_url, unsubscribe_token

USER = "00000000-0000-0000-0000-000000000001"
SECRET = "test-secret"
# base64url(user_id) + "." + hex(HMAC_SHA256(secret, user_id)); HMAC cross-checked with `openssl dgst -sha256 -hmac`.
EXPECTED = (
    "MDAwMDAwMDAtMDAwMC0wMDAwLTAwMDAtMDAwMDAwMDAwMDAx"
    ".bb8fd0ba641ef7617fdc34a35fe89e3d16f2c51ebb41dac76999879f84aa9968"
)


def test_token_matches_contract_vector() -> None:
    assert unsubscribe_token(USER, SECRET) == EXPECTED


def test_token_changes_with_secret() -> None:
    assert unsubscribe_token(USER, "other-secret") != EXPECTED


def test_footer_link_is_confirmation_page() -> None:
    assert unsubscribe_page_url("https://app.example.com/", USER, SECRET) == (
        f"https://app.example.com/unsubscribe?token={EXPECTED}"
    )


def test_list_unsubscribe_target_is_api_route() -> None:
    assert one_click_unsubscribe_url("https://app.example.com", USER, SECRET) == (
        f"https://app.example.com/api/unsubscribe?token={EXPECTED}"
    )
