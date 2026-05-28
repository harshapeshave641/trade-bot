import logging
import os
import requests

logger = logging.getLogger(__name__)

def send_alert(message: str):
    """
    Sends notifications to standard outputs and triggers external webhooks if configured.
    """
    # Always log alert locally
    logger.warning(f"🔔 ALERT TRIGGERED: {message}")
    
    # Optional Slack Webhook
    slack_webhook = os.getenv("SLACK_WEBHOOK_URL")
    if slack_webhook:
        try:
            logger.info("Forwarding alert to Slack...")
            requests.post(slack_webhook, json={"text": message}, timeout=5)
        except Exception as e:
            logger.error(f"Failed to send Slack alert: {e}")
            
    # Optional Telegram Alert
    telegram_bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if telegram_bot_token and telegram_chat_id:
        try:
            logger.info("Forwarding alert to Telegram...")
            url = f"https://api.telegram.org/bot{telegram_bot_token}/sendMessage"
            requests.post(url, json={"chat_id": telegram_chat_id, "text": message}, timeout=5)
        except Exception as e:
            logger.error(f"Failed to send Telegram alert: {e}")
