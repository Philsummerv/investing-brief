from chat.email_inbound import (
    looks_automated,
    parse_inbound,
    reply_subject,
    strip_quoted_reply,
    threading_headers,
)


def test_strips_gmail_style_quote():
    body = (
        "What does the 8-K for AAPL mean?\n"
        "\n"
        "On Tue, Sep 16, 2026 at 7:00 AM Investing Brief <brief@example.com> wrote:\n"
        "> Your brief for Tue, Sep 16\n"
        "> AAPL filed an 8-K\n"
    )
    assert strip_quoted_reply(body) == "What does the 8-K for AAPL mean?"


def test_strips_wrapped_on_wrote_line():
    body = (
        "Thanks, and what is an ex-dividend date?\r\n\r\n"
        "On Tue, Sep 16, 2026 at 7:00 AM Investing Brief <brief@example.com>\r\n"
        "wrote:\r\n"
        "\r\n"
        "Earlier content\r\n"
    )
    assert strip_quoted_reply(body) == "Thanks, and what is an ex-dividend date?"


def test_drops_inline_quoted_lines_but_keeps_interleaved_text():
    body = "> Is NVDA a buy?\nI meant: why did it move?\n> older\nAlso what is P/E?"
    assert strip_quoted_reply(body) == "I meant: why did it move?\nAlso what is P/E?"


def test_strips_outlook_header_block_and_signature():
    body = (
        "Explain the CPI item please.\n\n"
        "Sent from my iPhone\n\n"
        "From: Investing Brief <brief@example.com>\n"
        "Sent: Tuesday, September 16, 2026 7:00 AM\n"
        "Subject: Your brief\n"
        "Quoted body\n"
    )
    assert strip_quoted_reply(body) == "Explain the CPI item please."

    signed = "Question here\n-- \nJane Doe\nSomewhere"
    assert strip_quoted_reply(signed) == "Question here"


def test_does_not_cut_on_ordinary_from_line():
    body = "From: what I read, rates went up.\nWhy does that matter?"
    assert strip_quoted_reply(body) == body


def test_parse_generic_payload_with_headers_list():
    payload = {
        "type": "email.received",
        "data": {
            "from": "Jane Investor <Investor@Example.com>",
            "subject": "Your brief for Tue, Sep 16",
            "text": "Why did AAPL move?\n\nOn Tue wrote:\n> quoted",
            "headers": [
                {"name": "Message-ID", "value": "<abc@mail.example.com>"},
                {"name": "References", "value": "<brief-1@example.com>"},
            ],
        },
    }
    msg = parse_inbound(payload)
    assert msg.sender == "investor@example.com"
    assert msg.text == "Why did AAPL move?"
    assert msg.message_id == "<abc@mail.example.com>"
    assert threading_headers(msg) == {
        "In-Reply-To": "<abc@mail.example.com>",
        "References": "<brief-1@example.com> <abc@mail.example.com>",
    }


def test_parse_html_only_payload_and_object_sender():
    msg = parse_inbound(
        {
            "from": {"email": "a@b.com", "name": "A"},
            "subject": "Q",
            "html": "<p>What is a bond?</p><blockquote>old</blockquote>",
        }
    )
    assert msg.sender == "a@b.com"
    assert msg.text == "What is a bond?"
    assert threading_headers(msg) == {}


def test_reply_subject():
    assert reply_subject("Your brief") == "Re: Your brief"
    assert reply_subject("RE: Your brief") == "RE: Your brief"
    assert reply_subject("") == "Re: Your Investing Brief question"


def test_looks_automated():
    own = {"brief@example.com"}
    human = parse_inbound({"from": "x@y.com", "subject": "hi", "text": "hello"})
    assert not looks_automated(human, own)
    assert looks_automated(parse_inbound({"from": "MAILER-DAEMON@y.com", "subject": "x", "text": "t"}), own)
    assert looks_automated(parse_inbound({"from": "brief@example.com", "subject": "x", "text": "t"}), own)
    assert looks_automated(
        parse_inbound({"from": "x@y.com", "subject": "Out of Office: back Monday", "text": "t"}), own
    )
    auto = parse_inbound(
        {"from": "x@y.com", "subject": "x", "text": "t", "headers": {"Auto-Submitted": "auto-replied"}}
    )
    assert looks_automated(auto, own)
