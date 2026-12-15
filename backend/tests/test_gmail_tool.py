import base64

from backend.app.tools.gmail import parse_gmail_message


def _encoded_body(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def test_parse_gmail_message_decodes_headers_and_plain_text() -> None:
    email = parse_gmail_message(
        {
            "id": "abc123",
            "internalDate": "1700000000000",
            "labelIds": ["INBOX", "CATEGORY_PERSONAL"],
            "snippet": "Preview text",
            "payload": {
                "mimeType": "multipart/alternative",
                "headers": [
                    {"name": "From", "value": "Sender <sender@example.com>"},
                    {"name": "Subject", "value": "Project update"},
                ],
                "parts": [
                    {
                        "mimeType": "text/plain",
                        "body": {"data": _encoded_body("First line\nSecond line")},
                    },
                    {
                        "mimeType": "text/html",
                        "body": {"data": _encoded_body("<p>HTML fallback</p>")},
                    },
                ],
            },
        }
    )

    assert email.message_id == "abc123"
    assert email.sender == "Sender <sender@example.com>"
    assert email.subject == "Project update"
    assert email.label_ids == ["INBOX", "CATEGORY_PERSONAL"]
    assert email.body == "First line\nSecond line"


def test_parse_gmail_message_strips_html_when_plain_text_is_missing() -> None:
    email = parse_gmail_message(
        {
            "id": "html123",
            "payload": {
                "mimeType": "text/html",
                "body": {
                    "data": _encoded_body(
                        "<p>Visible <b>text</b></p><script>hidden()</script>"
                    )
                },
            },
        }
    )

    assert email.body == "Visible text"
