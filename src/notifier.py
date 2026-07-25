from __future__ import annotations

import smtplib
from email.message import EmailMessage

from config import Config
from models import CatListing


class EmailNotifier:
    def __init__(self, config: Config, dry_run: bool = False):
        self.config = config
        self.dry_run = dry_run

    def _validate(self) -> None:
        missing = [
            name
            for name, value in (
                ("SMTP_HOST", self.config.smtp_host),
                ("SMTP_USERNAME", self.config.smtp_username),
                ("SMTP_PASSWORD", self.config.smtp_password),
                ("EMAIL_FROM", self.config.email_from),
                ("EMAIL_TO", self.config.email_to),
            )
            if not value
        ]
        if missing:
            raise ValueError(f"Missing email settings: {', '.join(missing)}")

    def send(self, cats: list[CatListing]) -> None:
        if not cats:
            return
        lines = ["New SPCA Roussillon kitten listing(s):", ""]
        for cat in cats:
            details = " · ".join(
                value
                for value in (cat.age_text, cat.gender, cat.location)
                if value is not None
            )
            lines.extend((cat.name, details, cat.url, ""))
        body = "\n".join(lines)

        if self.dry_run:
            print(body)
            return

        self._validate()
        message = EmailMessage()
        message["Subject"] = (
            f"New kitten at SPCA Roussillon: {cats[0].name}"
            if len(cats) == 1
            else f"{len(cats)} new kittens at SPCA Roussillon"
        )
        message["From"] = self.config.email_from
        message["To"] = self.config.email_to
        message.set_content(body)

        with smtplib.SMTP(
            self.config.smtp_host, self.config.smtp_port, timeout=30
        ) as smtp:
            smtp.starttls()
            smtp.login(self.config.smtp_username, self.config.smtp_password)
            smtp.send_message(message)
