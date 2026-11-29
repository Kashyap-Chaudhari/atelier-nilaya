import re
import json
import datetime
import urllib.request
import urllib.error
from decimal import Decimal
from django.conf import settings
from django.utils import timezone
from .models import NotificationLog
from .emails import send_order_confirmation_email, get_base_site_url


def normalize_phone_number(raw_phone: str) -> str:
    """
    Normalizes phone number to strict E.164 digits without '+' (e.g. 919876543210).
    Strips spaces, dashes, parentheses, plus signs, and leading zeroes.
    If a 10-digit Indian number is provided, automatically prefixes country code 91.
    """
    if not raw_phone:
        return ''
    digits = re.sub(r'\D', '', str(raw_phone))
    if len(digits) == 10:
        return f"91{digits}"
    if len(digits) == 11 and digits.startswith('0'):
        return f"91{digits[1:]}"
    if len(digits) == 12 and digits.startswith('91'):
        return digits
    return digits


def call_meta_whatsapp_api(payload: dict) -> tuple[bool, dict, str]:
    """
    Direct HTTP POST to Meta WhatsApp Cloud API using standard library.
    Requires WHATSAPP_API_TOKEN and WHATSAPP_PHONE_NUMBER_ID in settings / env.
    Returns: (success: bool, response_dict: dict, error_str: str)
    """
    token = getattr(settings, 'WHATSAPP_API_TOKEN', '').strip()
    phone_number_id = getattr(settings, 'WHATSAPP_PHONE_NUMBER_ID', '').strip()
    api_version = getattr(settings, 'WHATSAPP_API_VERSION', 'v21.0')

    if not token or not phone_number_id:
        return False, {}, "WHATSAPP_API_TOKEN or WHATSAPP_PHONE_NUMBER_ID is not configured in settings/environment."

    endpoint = f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"
    data_bytes = json.dumps(payload).encode('utf-8')

    req = urllib.request.Request(
        endpoint,
        data=data_bytes,
        headers={
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
            'User-Agent': 'AtelierNilaya-Store/1.0'
        },
        method='POST'
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode('utf-8')
            res_json = json.loads(body) if body else {}
            return True, res_json, ""
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8') if e.fp else str(e)
        return False, {}, f"HTTP {e.code}: {err_body}"
    except Exception as e:
        return False, {}, str(e)


def send_order_confirmation_whatsapp(order, request=None, force: bool = False) -> bool:
    """
    Sends the official Meta Utility Template message with the GST invoice attached as document header.
    Body text strictly follows:
      Namaste {{1}},
      Thank you for choosing Atelier Nilaya. Your order is confirmed.
      *Order no:* {{2}}
      *Piece:* {{3}}
      *Amount paid:* ₹{{4}}
      *Estimated delivery:* {{5}}
      Your piece will be hand-checked, hallmarked and insured before it leaves Surat. We will message you here at every step.
      Your GST invoice is attached.
    Footer:
      Atelier Nilaya · Surat · Since 1954
    Buttons:
      1. Track order (URL dynamic suffix)
      2. Chat with us (Quick reply / WhatsApp URL)
    """
    recipient_phone = normalize_phone_number(order.customer_phone)
    if not recipient_phone:
        NotificationLog.objects.create(
            order=order,
            channel='whatsapp',
            template_name='order_confirmed_utility',
            recipient=order.customer_phone or 'UNKNOWN',
            status='failed',
            error_message="Customer phone number could not be converted to E.164 format (e.g. 919876543210)."
        )
        return False

    # Check consent unless forced
    if not order.opt_in_order_updates and not force:
        NotificationLog.objects.create(
            order=order,
            channel='whatsapp',
            template_name='order_confirmed_utility',
            recipient=recipient_phone,
            status='failed',
            error_message="Customer did not opt in to WhatsApp order updates during checkout."
        )
        return False

    site_url = get_base_site_url(request)
    first_name = (order.customer_name.split()[0] if order.customer_name else 'Patron').strip()
    # Sanitize variables: no line breaks, tabs, or consecutive spaces
    first_name = re.sub(r'[\r\n\t]+', ' ', first_name).strip()
    order_no = str(order.order_number).strip()

    # Summarize piece without line breaks
    items = list(order.items.all()) if (order.pk and hasattr(order, 'items')) else []
    if items:
        first_piece = items[0].product_name
        piece_str = f"{items[0].quantity}x {first_piece}"
        if len(items) > 1:
            piece_str += f" + {len(items) - 1} more"
    else:
        piece_str = "Sovereign Fine Jewellery Piece"
    piece_str = re.sub(r'[\r\n\t]+', ' ', piece_str)[:60].strip()

    amount_str = f"{order.total_amount:,.2f}"

    base_date = order.created_at if order.created_at else timezone.now()
    est_start = (base_date + datetime.timedelta(days=3)).strftime('%d %b')
    est_end = (base_date + datetime.timedelta(days=5)).strftime('%d %b %Y')
    delivery_str = f"{est_start} - {est_end}"

    invoice_pdf_url = f"{site_url}/orders/invoice/{order.order_number}/pdf/"
    invoice_filename = f"Atelier_Nilaya_Invoice_{order.order_number}.pdf"

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient_phone,
        "type": "template",
        "template": {
            "name": "order_confirmed_utility",
            "language": {
                "code": "en"
            },
            "components": [
                {
                    "type": "header",
                    "parameters": [
                        {
                            "type": "document",
                            "document": {
                                "link": invoice_pdf_url,
                                "filename": invoice_filename
                            }
                        }
                    ]
                },
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": first_name},
                        {"type": "text", "text": order_no},
                        {"type": "text", "text": piece_str},
                        {"type": "text", "text": amount_str},
                        {"type": "text", "text": delivery_str}
                    ]
                },
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [
                        {
                            "type": "text",
                            "text": order.order_number
                        }
                    ]
                }
            ]
        }
    }

    log_entry = NotificationLog.objects.create(
        order=order if order.pk else None,
        channel='whatsapp',
        template_name='order_confirmed_utility',
        recipient=recipient_phone,
        status='queued',
        message_payload=json.dumps(payload, indent=2)
    )

    success, res_data, err_text = call_meta_whatsapp_api(payload)
    if success:
        log_entry.status = 'sent'
        log_entry.provider_response = json.dumps(res_data)
        log_entry.sent_at = timezone.now()
        log_entry.save(update_fields=['status', 'provider_response', 'sent_at'])
        return True
    else:
        log_entry.status = 'failed'
        log_entry.error_message = err_text
        log_entry.provider_response = json.dumps(res_data) if res_data else ""
        log_entry.save(update_fields=['status', 'error_message', 'provider_response'])
        return False


def send_order_status_whatsapp(order, template_slug: str, extra_params: dict = None) -> bool:
    """
    Sends companion Utility templates for lifecycle events:
      - order_in_making: Karigar bench crafting initiated
      - order_shipped: White-glove armored courier dispatch with tracking folio
      - order_out_for_delivery: Final mile delivery alert
      - order_delivered: Hallmarked handover signature confirmation
      - order_refund_processed: Sovereign credit note / refund settlement
    """
    recipient_phone = normalize_phone_number(order.customer_phone)
    if not recipient_phone:
        return False

    if not order.opt_in_order_updates:
        return False

    first_name = (order.customer_name.split()[0] if order.customer_name else 'Patron').strip()
    order_no = str(order.order_number).strip()
    extra_params = extra_params or {}

    body_params = [
        {"type": "text", "text": first_name},
        {"type": "text", "text": order_no}
    ]

    if template_slug == 'order_in_making':
        karigar_stage = extra_params.get('karigar_stage', 'Bench Mounting & Kundan Setting')
        body_params.append({"type": "text", "text": karigar_stage})

    elif template_slug == 'order_shipped':
        courier_name = extra_params.get('courier_name', 'Sequel Armored Logistics')
        tracking_ref = extra_params.get('tracking_ref', getattr(order, 'bench_notes', 'NIL-ARM-01'))
        body_params.append({"type": "text", "text": courier_name})
        body_params.append({"type": "text", "text": tracking_ref})

    elif template_slug == 'order_out_for_delivery':
        est_time = extra_params.get('est_time', 'Today before 4:00 PM')
        body_params.append({"type": "text", "text": est_time})

    elif template_slug == 'order_delivered':
        deliv_date = timezone.now().strftime('%d %b %Y')
        body_params.append({"type": "text", "text": deliv_date})

    elif template_slug == 'order_refund_processed':
        refund_amount = extra_params.get('refund_amount', f"₹{order.total_amount:,.2f}")
        body_params.append({"type": "text", "text": refund_amount})

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient_phone,
        "type": "template",
        "template": {
            "name": template_slug,
            "language": {
                "code": "en"
            },
            "components": [
                {
                    "type": "body",
                    "parameters": body_params
                },
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [
                        {
                            "type": "text",
                            "text": order.order_number
                        }
                    ]
                }
            ]
        }
    }

    log_entry = NotificationLog.objects.create(
        order=order,
        channel='whatsapp',
        template_name=template_slug,
        recipient=recipient_phone,
        status='queued',
        message_payload=json.dumps(payload, indent=2)
    )

    success, res_data, err_text = call_meta_whatsapp_api(payload)
    if success:
        log_entry.status = 'sent'
        log_entry.provider_response = json.dumps(res_data)
        log_entry.sent_at = timezone.now()
        log_entry.save(update_fields=['status', 'provider_response', 'sent_at'])
        return True
    else:
        log_entry.status = 'failed'
        log_entry.error_message = err_text
        log_entry.provider_response = json.dumps(res_data) if res_data else ""
        log_entry.save(update_fields=['status', 'error_message', 'provider_response'])
        return False


def dispatch_order_confirmation(order, request=None, force: bool = False) -> dict:
    """
    Idempotent dual-channel confirmation dispatcher (Email + WhatsApp).
    Guaranteed:
      - ONLY sends once per order unless forced by administrator 'Resend'.
      - Sets order.confirmation_sent_at to guarantee repeated webhooks never send duplicate notifications.
      - Returns status summary dictionary.
    """
    if order.confirmation_sent_at and not force:
        return {
            'skipped': True,
            'reason': f"Confirmation already dispatched at {order.confirmation_sent_at.isoformat()}",
            'email': False,
            'whatsapp': False
        }

    # 1. Dispatch Email
    email_success = send_order_confirmation_email(order, request=request)

    # 2. Dispatch WhatsApp Cloud API Message
    whatsapp_success = send_order_confirmation_whatsapp(order, request=request, force=force)

    # 3. Mark idempotency lock
    order.confirmation_sent_at = timezone.now()
    order.save(update_fields=['confirmation_sent_at'])

    return {
        'skipped': False,
        'email': email_success,
        'whatsapp': whatsapp_success,
        'order_number': order.order_number
    }
