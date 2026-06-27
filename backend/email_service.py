"""Transactional email via Resend."""
import os
import asyncio
import logging

import resend

logger = logging.getLogger("stacklight.email")

RESEND_API_KEY = os.environ.get("RESEND_API_KEY")
SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "onboarding@resend.dev")

if RESEND_API_KEY:
    resend.api_key = RESEND_API_KEY


async def send_email(to: str, subject: str, html: str):
    """Send an HTML email. Non-blocking (Resend SDK is sync)."""
    if not RESEND_API_KEY:
        logger.warning("RESEND_API_KEY not configured; skipping email to %s", to)
        return None
    params = {"from": SENDER_EMAIL, "to": [to], "subject": subject, "html": html}
    try:
        result = await asyncio.to_thread(resend.Emails.send, params)
        logger.info("Sent email to %s (id=%s)", to, (result or {}).get("id"))
        return result
    except Exception as e:  # noqa: BLE001
        logger.error("Resend send failed for %s: %s", to, e)
        return None


def reset_email_html(name: str, link: str) -> str:
    return f"""
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f8fafc;padding:32px 0;font-family:Arial,Helvetica,sans-serif;">
  <tr><td align="center">
    <table width="520" cellpadding="0" cellspacing="0" style="background:#ffffff;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;">
      <tr><td style="background:#0f172a;padding:20px 28px;">
        <span style="color:#ffffff;font-size:18px;font-weight:700;letter-spacing:-0.3px;">Stacklight</span>
      </td></tr>
      <tr><td style="padding:32px 28px;">
        <h1 style="margin:0 0 12px;font-size:20px;color:#0f172a;">Reset your password</h1>
        <p style="margin:0 0 8px;font-size:14px;line-height:22px;color:#475569;">Hi {name},</p>
        <p style="margin:0 0 20px;font-size:14px;line-height:22px;color:#475569;">
          We received a request to reset your Stacklight password. Click the button below to choose a new one.
          This link expires in <strong>1 hour</strong>.
        </p>
        <table cellpadding="0" cellspacing="0"><tr><td style="border-radius:6px;background:#2563eb;">
          <a href="{link}" style="display:inline-block;padding:12px 24px;color:#ffffff;font-size:14px;font-weight:600;text-decoration:none;">Reset password</a>
        </td></tr></table>
        <p style="margin:24px 0 0;font-size:12px;line-height:20px;color:#94a3b8;">
          If you didn't request this, you can safely ignore this email — your password will not change.
        </p>
        <p style="margin:16px 0 0;font-size:12px;line-height:18px;color:#cbd5e1;word-break:break-all;">{link}</p>
      </td></tr>
      <tr><td style="background:#f1f5f9;padding:16px 28px;border-top:1px solid #e2e8f0;">
        <span style="font-size:11px;color:#94a3b8;">Stacklight · AI Governance Evidence Platform</span>
      </td></tr>
    </table>
  </td></tr>
</table>
"""
