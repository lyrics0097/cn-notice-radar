# Security & Compliance Policy

## Intended Use

`cn-notice-radar` is strictly designed for **lawful, read-only monitoring of publicly accessible web announcements, RSS/Atom feeds, and publicly shared articles**.

- It does **not** include, endorse, or support anti-bot bypasses, CAPTCHA solving, credential stuffing, session hijacking, or unauthorized scraping behind login walls.
- Users are solely responsible for complying with target websites' `robots.txt`, Terms of Service, and applicable local laws, as well as configuring polite polling intervals.

## Credential Hygiene

- Never commit real SMTP passwords, webhook tokens, or private URLs into YAML configuration files or version control.
- Always pass sensitive values via environment variables (e.g., `RADAR_SMTP_PASSWORD`, `RADAR_WEBHOOK_URL`).

## Maintenance Policy (Released As-Is)

This repository is released **as-is** under the MIT License for community reference and self-hosted customization. Security patches or active triage are not guaranteed; please audit the code before deploying in production environments.
