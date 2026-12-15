import base64
import binascii
from dataclasses import dataclass
from datetime import datetime, timezone
from email.header import decode_header, make_header
from html.parser import HTMLParser
from typing import Any

from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials


class GmailLabelNotFoundError(ValueError):
    pass


@dataclass(frozen=True)
class GmailEmail:
    message_id: str
    sender: str
    subject: str
    received_at: str
    label_ids: list[str]
    snippet: str
    body: str


class GmailService:
    def __init__(self, credentials: Credentials) -> None:
        self._service = build(
            "gmail",
            "v1",
            credentials=credentials,
            cache_discovery=False,
        )

    def list_labels(self) -> list[dict[str, str]]:
        response = (
            self._service.users()
            .labels()
            .list(userId="me")
            .execute()
        )
        labels = [
            {"id": label["id"], "name": label["name"]}
            for label in response.get("labels", [])
        ]
        return sorted(labels, key=lambda label: label["name"].casefold())

    def list_recent(self, limit: int, label: str | None = None) -> list[GmailEmail]:
        label_ids = None
        if label:
            match = next(
                (
                    item
                    for item in self.list_labels()
                    if item["id"] == label
                    or item["name"].casefold() == label.casefold()
                ),
                None,
            )
            if match is None:
                raise GmailLabelNotFoundError(f"Gmail label not found: {label}")
            label_ids = [match["id"]]

        query: dict[str, Any] = {
            "userId": "me",
            "q": "in:inbox",
            "maxResults": limit,
        }
        if label_ids:
            query["labelIds"] = label_ids
        response = self._service.users().messages().list(**query).execute()
        return [
            self.get_message(item["id"])
            for item in response.get("messages", [])
        ]

    def get_message(self, message_id: str) -> GmailEmail:
        response = (
            self._service.users()
            .messages()
            .get(userId="me", id=message_id, format="full")
            .execute()
        )
        return parse_gmail_message(response)


def parse_gmail_message(response: dict[str, Any]) -> GmailEmail:
    headers = {
        header["name"].casefold(): _decode_header(header["value"])
        for header in response.get("payload", {}).get("headers", [])
    }
    internal_date = response.get("internalDate")
    received_at = (
        datetime.fromtimestamp(int(internal_date) / 1000, timezone.utc).isoformat()
        if internal_date
        else headers.get("date", "")
    )
    return GmailEmail(
        message_id=response["id"],
        sender=headers.get("from", "Unknown sender"),
        subject=headers.get("subject", "(No subject)"),
        received_at=received_at,
        label_ids=response.get("labelIds", []),
        snippet=response.get("snippet", ""),
        body=_message_body(response.get("payload", {})),
    )


def _decode_header(value: str) -> str:
    return str(make_header(decode_header(value)))


def _message_body(payload: dict[str, Any]) -> str:
    plain_parts: list[str] = []
    html_parts: list[str] = []

    def visit(part: dict[str, Any]) -> None:
        if part.get("filename"):
            return
        mime_type = part.get("mimeType", "")
        data = part.get("body", {}).get("data")
        if data:
            try:
                decoded = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
                text = decoded.decode("utf-8", errors="replace")
            except (binascii.Error, ValueError) as error:
                raise ValueError("Gmail returned an invalid message body") from error
            if mime_type == "text/plain":
                plain_parts.append(text)
            elif mime_type == "text/html":
                html_parts.append(text)
        for child in part.get("parts", []):
            visit(child)

    visit(payload)
    if plain_parts:
        return "\n".join(plain_parts).strip()
    if html_parts:
        parser = _HTMLTextParser()
        parser.feed("\n".join(html_parts))
        lines = [
            " ".join(line.split())
            for line in "".join(parser.text).splitlines()
        ]
        return "\n".join(line for line in lines if line)
    return ""


class _HTMLTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self._ignored_tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._ignored_tags.append(tag)
        elif tag in {"br", "p", "div", "li"} and not self._ignored_tags:
            self.text.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._ignored_tags and tag == self._ignored_tags[-1]:
            self._ignored_tags.pop()

    def handle_data(self, data: str) -> None:
        if not self._ignored_tags:
            self.text.append(data)
