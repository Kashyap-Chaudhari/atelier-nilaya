from django.core.mail import EmailMultiAlternatives
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.contrib.auth.tokens import default_token_generator
from django.conf import settings
from django.utils import timezone
from .models import NotificationLog


def get_base_email_html(headline: str, body_content: str, cta_text: str = None, cta_url: str = None) -> str:
    """Returns an inline-styled, luxury HTML email body matching Atelier Nilaya aesthetic."""
    cta_block = ""
    if cta_text and cta_url:
        cta_block = f"""
        <table role="presentation" border="0" cellpadding="0" cellspacing="0" style="margin: 32px 0 24px;">
            <tr>
                <td align="center" style="border-radius: 6px; background-color: #d9b56b;">
                    <a href="{cta_url}" target="_blank" style="display: inline-block; padding: 14px 32px; font-family: 'Manrope', Arial, sans-serif; font-size: 13px; font-weight: 700; letter-spacing: 0.16em; text-transform: uppercase; color: #1c0b13; text-decoration: none; border-radius: 6px;">
                        {cta_text} &rarr;
                    </a>
                </td>
            </tr>
        </table>
        """

    return f"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{headline}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #0d0c0a; font-family: 'Manrope', Arial, sans-serif; color: #f8f5f0; -webkit-font-smoothing: antialiased;">
  <table role="presentation" border="0" cellpadding="0" cellspacing="0" width="100%" style="background-color: #0d0c0a; padding: 40px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" border="0" cellpadding="0" cellspacing="0" width="100%" style="max-width: 600px; background-color: #1c0b13; border: 1px solid rgba(217, 181, 107, 0.35); border-radius: 8px; overflow: hidden; box-shadow: 0 16px 40px rgba(0, 0, 0, 0.6);">
          <!-- Atelier Header Banner -->
          <tr>
            <td align="center" style="padding: 36px 32px 24px; border-bottom: 1px solid rgba(217, 181, 107, 0.2);">
              <span style="font-family: 'Manrope', Arial, sans-serif; font-size: 11px; letter-spacing: 0.28em; text-transform: uppercase; color: #d9b56b; font-weight: 700;">ATELIER NILAYA &bull; SURAT</span>
              <h1 style="margin: 12px 0 0; font-family: 'Cormorant Garamond', Georgia, serif; font-size: 26px; font-weight: 400; color: #f8f5f0; letter-spacing: 0.04em;">
                {headline}
              </h1>
            </td>
          </tr>
          
          <!-- Content Body -->
          <tr>
            <td style="padding: 36px 36px 28px; font-size: 15px; line-height: 1.7; color: rgba(248, 245, 240, 0.88);">
              {body_content}
              {cta_block}
            </td>
          </tr>
          
          <!-- Footer -->
          <tr>
            <td style="padding: 24px 36px 32px; background-color: #14070e; border-top: 1px solid rgba(217, 181, 107, 0.15); text-align: center; font-size: 12px; line-height: 1.6; color: rgba(248, 245, 240, 0.5);">
              <p style="margin: 0 0 6px; color: #d9b56b;">Atelier Nilaya Private Jewellery Vault &bull; Established 1954</p>
              <p style="margin: 0;">Ghod Dod Road, Surat, Gujarat 395007 &bull; Concierge: +91 98251 00000</p>
              <p style="margin: 8px 0 0; font-size: 11px;">If you did not initiate this request, please contact our confidential concierge immediately.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def send_verification_email(user, request=None) -> bool:
    """Generates verification link and dispatches verification email to patron."""
    try:
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        
        domain = request.get_host() if request else "127.0.0.1:8000"
        scheme = "https" if request and request.is_secure() else "http"
        verify_url = f"{scheme}://{domain}/verify-email/{uid}/{token}/"

        headline = "Verify Your Atelier Client Folio"
        salutation = f"Esteemed Patron {user.first_name or user.username},"
        body = f"""
        <p style="margin-top: 0;">{salutation}</p>
        <p>Thank you for initiating your private acquisition folio at Atelier Nilaya. To unlock seamless private checkout and secure delivery tracking for certified haute joaillerie, please verify your email address below.</p>
        <p style="font-size: 13px; color: #d9b56b; margin-top: 16px;">This verification link is confidential, single-use, and expires in 1 hour.</p>
        """

        html_content = get_base_email_html(headline, body, cta_text="Verify My Email", cta_url=verify_url)
        plain_text = f"""{headline}
{salutation}

Thank you for initiating your private folio at Atelier Nilaya.
Please visit the following link within 1 hour to verify your email and unlock boutique checkout:

{verify_url}

Atelier Nilaya Haute Joaillerie, Surat
"""
        msg = EmailMultiAlternatives(
            subject="Verify Your Email • Atelier Nilaya Haute Joaillerie",
            body=plain_text,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'Atelier Nilaya <concierge@ateliernilaya.com>'),
            to=[user.email]
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send(fail_silently=False)

        NotificationLog.objects.create(
            channel='email',
            template_name='email_verification',
            recipient=user.email,
            status='sent',
            message_payload=f"Verification link sent: {verify_url}",
            sent_at=timezone.now()
        )
        return True
    except Exception as e:
        NotificationLog.objects.create(
            channel='email',
            template_name='email_verification',
            recipient=user.email,
            status='failed',
            error_message=str(e)
        )
        return False


def send_password_reset_email(user, request=None) -> bool:
    """Sends confidential password reset link to customer."""
    try:
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)

        domain = request.get_host() if request else "127.0.0.1:8000"
        scheme = "https" if request and request.is_secure() else "http"
        reset_url = f"{scheme}://{domain}/reset/{uid}/{token}/"

        headline = "Confidential Password Reset"
        salutation = f"Hello {user.first_name or user.username},"
        body = f"""
        <p style="margin-top: 0;">{salutation}</p>
        <p>A request was received to reset the authentication password for your Atelier Nilaya account.</p>
        <p>Click the button below to establish a new password. For your protection, this secure link is valid for <strong>1 hour</strong> and can only be used once.</p>
        <p style="font-size: 13px; color: rgba(248, 245, 240, 0.65); margin-top: 16px;">If you did not request a password reset, you can safely disregard this message; your credentials remain secure.</p>
        """

        html_content = get_base_email_html(headline, body, cta_text="Set New Password", cta_url=reset_url)
        plain_text = f"""{headline}
{salutation}

A request was received to reset your Atelier Nilaya password.
Please visit the link below within 1 hour to set a new password:

{reset_url}

If you did not request this, please ignore this email.
Atelier Nilaya Haute Joaillerie
"""
        msg = EmailMultiAlternatives(
            subject="Confidential Password Reset • Atelier Nilaya",
            body=plain_text,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'Atelier Nilaya <concierge@ateliernilaya.com>'),
            to=[user.email]
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send(fail_silently=False)

        NotificationLog.objects.create(
            channel='email',
            template_name='password_reset',
            recipient=user.email,
            status='sent',
            message_payload=f"Password reset link sent: {reset_url}",
            sent_at=timezone.now()
        )
        return True
    except Exception as e:
        NotificationLog.objects.create(
            channel='email',
            template_name='password_reset',
            recipient=user.email,
            status='failed',
            error_message=str(e)
        )
        return False


def send_password_changed_notification(user) -> bool:
    """Dispatches a security notification stating password was changed."""
    try:
        headline = "Your Password Has Been Updated"
        salutation = f"Hello {user.first_name or user.username},"
        body = f"""
        <p style="margin-top: 0;">{salutation}</p>
        <p>This is a formal confirmation that the password for your Atelier Nilaya patron account was recently changed.</p>
        <p>All other active browsing sessions on any other devices have been securely terminated.</p>
        <p style="font-size: 13px; color: #d9b56b; margin-top: 18px;">If you did not authorize this change, please contact our confidential concierge desk immediately at <strong>+91 98251 00000</strong>.</p>
        """

        html_content = get_base_email_html(headline, body)
        plain_text = f"""{headline}
{salutation}

The password for your Atelier Nilaya account has been successfully updated. All other active sessions have been terminated.
If you did not authorize this, please reach our concierge desk immediately.

Atelier Nilaya Haute Joaillerie
"""
        msg = EmailMultiAlternatives(
            subject="Security Alert: Your Password Was Changed • Atelier Nilaya",
            body=plain_text,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'Atelier Nilaya <concierge@ateliernilaya.com>'),
            to=[user.email]
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send(fail_silently=False)

        NotificationLog.objects.create(
            channel='email',
            template_name='password_changed_alert',
            recipient=user.email,
            status='sent',
            message_payload="Password changed security notice sent.",
            sent_at=timezone.now()
        )
        return True
    except Exception as e:
        return False


def send_welcome_email(user) -> bool:
    """Sends celebratory welcome note after email verification."""
    try:
        headline = "Welcome to Atelier Nilaya"
        salutation = f"Welcome, {user.first_name or user.username},"
        body = f"""
        <p style="margin-top: 0;">{salutation}</p>
        <p>Your client folio has been authenticated. You now have full access to our curated private editions, benchmark bullion pricing, and bespoke heirloom acquisitions.</p>
        <p>Every piece is accompanied by a tamper-proof digital hallmark registry and white-glove insured transit across India.</p>
        """

        html_content = get_base_email_html(headline, body, cta_text="Explore Curated Editions", cta_url="http://127.0.0.1:8000/vault/")
        plain_text = f"""{headline}
{salutation}

Your client folio has been verified. You now have full access to private acquisitions at Atelier Nilaya.
Visit our vault: http://127.0.0.1:8000/vault/

Atelier Nilaya Haute Joaillerie, Surat
"""
        msg = EmailMultiAlternatives(
            subject="Welcome to Atelier Nilaya • Client Folio Activated",
            body=plain_text,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'Atelier Nilaya <concierge@ateliernilaya.com>'),
            to=[user.email]
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send(fail_silently=False)

        NotificationLog.objects.create(
            channel='email',
            template_name='welcome_folio',
            recipient=user.email,
            status='sent',
            message_payload="Welcome folio activated notice sent.",
            sent_at=timezone.now()
        )
        return True
    except Exception as e:
        return False


from decimal import Decimal
import datetime
from django.core.mail import EmailMultiAlternatives
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.contrib.auth.tokens import default_token_generator
from django.conf import settings
from django.utils import timezone
from .models import NotificationLog


def get_base_site_url(request=None) -> str:
    """Returns absolute base URL e.g. https://nilaya-store.vercel.app"""
    if request:
        scheme = "https" if request.is_secure() else "http"
        return f"{scheme}://{request.get_host()}".rstrip('/')
    return getattr(settings, 'SITE_PUBLIC_URL', 'https://nilaya-store.vercel.app').rstrip('/')


def render_order_confirmation_html(order, site_url: str = None) -> str:
    """
    Renders a 600px table-based, mobile-responsive luxury email.
    Headings in Georgia, text in Arial (no web fonts, no JS).
    Colors: Outer #1c0b13, Card #fbf7ee with 3px #d9b56b top border, Text #2b1a1f.
    """
    if not site_url:
        site_url = get_base_site_url()

    first_name = (order.customer_name.split()[0] if order.customer_name else 'Patron').strip()
    order_date_str = order.created_at.strftime('%d %B %Y') if order.created_at else timezone.now().strftime('%d %B %Y')

    # Estimated delivery: 3–5 business days
    base_date = order.created_at if order.created_at else timezone.now()
    est_delivery_start = (base_date + datetime.timedelta(days=3)).strftime('%d %b')
    est_delivery_end = (base_date + datetime.timedelta(days=5)).strftime('%d %b %Y')
    estimated_delivery_str = f"{est_delivery_start} – {est_delivery_end}"

    # Payment method & Reference
    captured_payment = None
    if order.pk and hasattr(order, 'payments'):
        captured_payment = order.payments.filter(status='captured').first()

    if captured_payment:
        pay_method = "Razorpay Online"
        pay_ref = captured_payment.razorpay_payment_id or captured_payment.razorpay_order_id or "VERIFIED-TXN"
    elif order.status in ['awaiting_transfer']:
        pay_method = "Bank Transfer (RTGS / NEFT)"
        pay_ref = "Awaiting Remittance"
    else:
        pay_method = "Instant Online Authenticated"
        pay_ref = f"REF-{order.order_number[-8:]}"

    track_url = f"{site_url}/orders/track/?order={order.order_number}"
    invoice_url = f"{site_url}/orders/invoice/{order.order_number}/pdf/"
    support_wa_number = getattr(settings, 'ATELIER_SUPPORT_WHATSAPP', '919825100000')
    support_wa_link = f"https://wa.me/{support_wa_number}?text=Namaste%20Atelier%20Nilaya,%20inquiring%20about%20Order%20{order.order_number}"
    gstin = getattr(settings, 'ATELIER_GSTIN', '24AAAAA0000A1Z5')
    business_addr = getattr(settings, 'ATELIER_BUSINESS_ADDRESS', 'Mughalisara, Surat, Gujarat 395003, India')

    # Render Items Rows
    items_html_parts = []
    items_qs = order.items.select_related('product').all() if (order.pk and hasattr(order, 'items')) else []
    for item in items_qs:
        prod = item.product
        # Absolute image URL
        raw_img = prod.image_url_fallback if prod else ''
        if raw_img.startswith('http://') or raw_img.startswith('https://'):
            img_url = raw_img
        else:
            img_url = f"{site_url}{raw_img}" if raw_img.startswith('/') else f"{site_url}/{raw_img}"

        # Purity / metal
        purity = getattr(prod, 'metal_purity', '') or item.metal.replace('_', ' ').title()
        weight_val = item.gold_weight_grams if item.gold_weight_grams > Decimal('0.000') else getattr(prod, 'gold_weight_grams', Decimal('12.500'))
        weight_str = f"{weight_val:.3f}g"
        huid = getattr(prod, 'huid_number', '') or "BIS Hallmarked"
        engraving_note = f"<div style='font-size:12px;color:#6b555d;margin-top:2px;'><em>Engraving: “{item.engraving_text}”</em></div>" if item.engraving_text else ""
        size_note = f" · Size: {item.size}" if item.size and item.size != 'Standard' else ""

        item_row = f"""
        <tr>
          <td style="padding: 16px 0; border-bottom: 1px solid #e7ddca; vertical-align: top;">
            <table role="presentation" border="0" cellpadding="0" cellspacing="0" width="100%">
              <tr>
                <td width="86" style="vertical-align: top; padding-right: 14px;">
                  <img src="{img_url}" alt="{item.product_name} in {purity}" width="76" height="95" style="display: block; width: 76px; height: 95px; object-fit: cover; border-radius: 4px; border: 1px solid #d9b56b; background-color: #1c0b13;" />
                </td>
                <td style="vertical-align: top; font-family: Arial, sans-serif;">
                  <div style="font-family: Georgia, serif; font-size: 16px; font-weight: bold; color: #1c0b13; line-height: 1.3;">
                    {item.product_name}
                  </div>
                  <div style="font-size: 12px; color: #6b555d; margin-top: 4px; line-height: 1.4;">
                    <strong>{purity}</strong> · {weight_str}{size_note}
                  </div>
                  <div style="font-size: 11px; color: #8c7247; margin-top: 3px; letter-spacing: 0.04em;">
                    BIS HUID: <strong>{huid}</strong>
                  </div>
                  {engraving_note}
                  <div style="font-size: 11px; color: #6b555d; margin-top: 4px;">
                    Qty: {item.quantity}
                  </div>
                </td>
                <td align="right" style="vertical-align: top; font-family: Georgia, serif; font-size: 16px; font-weight: bold; color: #1c0b13; white-space: nowrap; padding-left: 10px;">
                  ₹{item.total_price:,.2f}
                </td>
              </tr>
            </table>
          </td>
        </tr>
        """
        items_html_parts.append(item_row)

    items_rendered = "".join(items_html_parts)

    def _safe_decimal(val):
        if isinstance(val, Decimal):
            return val
        if isinstance(val, (int, float, str)):
            try:
                return Decimal(str(val))
            except Exception:
                return Decimal('0.00')
        return Decimal('0.00')

    # Optional discount row
    discount_val = _safe_decimal(getattr(order, 'discount_amount', 0))
    discount_row = ""
    if discount_val > Decimal('0.00'):
        discount_row = f"""
        <tr>
          <td style="padding: 4px 0; font-size: 13px; color: #155724;">Complimentary Privilege Discount:</td>
          <td align="right" style="padding: 4px 0; font-size: 13px; color: #155724; font-weight: bold;">-₹{discount_val:,.2f}</td>
        </tr>
        """

    gold_val = _safe_decimal(getattr(order, 'total_gold_value', 0))
    making_val = _safe_decimal(getattr(order, 'total_making_charge', 0))
    stone_val = _safe_decimal(getattr(order, 'total_stone_value', 0))
    gst_val = _safe_decimal(getattr(order, 'gst_amount', 0))
    total_val = _safe_decimal(getattr(order, 'total_amount', 0))

    # Price breakdown values
    shipping_val = _safe_decimal(getattr(order, 'shipping_amount', 0))
    shipping_str = "Complimentary Armored" if shipping_val <= Decimal('0.00') else f"₹{shipping_val:,.2f}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="X-UA-Compatible" content="IE=edge">
  <title>Your Atelier Nilaya order {order.order_number} is confirmed</title>
  <style type="text/css">
    /* Client-specific Resets */
    body, table, td, a {{ -webkit-text-size-adjust: 100%; -ms-text-size-adjust: 100%; }}
    table, td {{ mso-table-lspace: 0pt; mso-table-rspace: 0pt; }}
    img {{ -ms-interpolation-mode: bicubic; border: 0; outline: none; text-decoration: none; }}
    /* Responsive stacking buttons */
    @media only screen and (max-width: 600px) {{
      .card-table {{ width: 100% !important; max-width: 100% !important; }}
      .btn-container {{ display: block !important; width: 100% !important; }}
      .btn-cell {{ display: block !important; width: 100% !important; padding: 0 0 10px 0 !important; }}
      .btn-cell a {{ display: block !important; width: 100% !important; box-sizing: border-box !important; text-align: center !important; }}
      .fact-col {{ display: block !important; width: 100% !important; padding: 6px 0 !important; text-align: left !important; }}
    }}
  </style>
</head>
<body style="margin: 0; padding: 0; background-color: #1c0b13; font-family: Arial, sans-serif; color: #2b1a1f; -webkit-font-smoothing: antialiased;">

  <!-- Hidden Preheader: Exactly 85-100 chars, hidden from view -->
  <div style="display: none; font-size: 1px; color: #1c0b13; line-height: 1px; max-height: 0px; max-width: 0px; opacity: 0; overflow: hidden; mso-hide: all;">
    Your piece is now with our artisans in Surat.&#847; &zwnj;&nbsp;&#8199;&shy;&#847; &zwnj;&nbsp;&#8199;&shy;&#847; &zwnj;&nbsp;&#8199;&shy;&#847; &zwnj;&nbsp;&#8199;&shy;
  </div>

  <!-- Outer Maroon Container Table -->
  <table role="presentation" border="0" cellpadding="0" cellspacing="0" width="100%" style="background-color: #1c0b13; padding: 32px 12px;">
    <tr>
      <td align="center">

        <!-- Main Cream Card (600px max, 3px gold top border, 6px radius) -->
        <table role="presentation" class="card-table" border="0" cellpadding="0" cellspacing="0" width="100%" style="max-width: 600px; background-color: #fbf7ee; border-top: 3px solid #d9b56b; border-radius: 6px; overflow: hidden; box-shadow: 0 10px 30px rgba(0,0,0,0.45);">
          
          <!-- Atelier Header -->
          <tr>
            <td align="center" style="padding: 28px 24px 18px; border-bottom: 1px solid #e7ddca; background-color: #f6efe1;">
              <div style="font-family: Georgia, serif; font-size: 21px; font-weight: bold; letter-spacing: 0.28em; color: #8c7247; text-transform: uppercase;">
                ATELIER NILAYA
              </div>
              <div style="font-family: Arial, sans-serif; font-size: 11px; font-weight: bold; letter-spacing: 0.22em; color: #6b555d; text-transform: uppercase; margin-top: 6px;">
                SURAT &middot; SINCE 1954
              </div>
            </td>
          </tr>

          <!-- Hero Greeting -->
          <tr>
            <td style="padding: 28px 28px 20px;">
              <span style="display: inline-block; font-size: 10px; font-weight: bold; letter-spacing: 0.22em; text-transform: uppercase; color: #8c7247; border-bottom: 1px solid #d9b56b; padding-bottom: 2px;">
                ORDER CONFIRMED
              </span>
              <h1 style="font-family: Georgia, serif; font-size: 24px; font-weight: normal; color: #1c0b13; margin: 10px 0 12px; line-height: 1.25;">
                Thank you, {first_name}.
              </h1>
              <p style="margin: 0 0 6px; font-size: 14px; line-height: 1.6; color: #2b1a1f;">
                Your payment has been successfully received and recorded in our atelier books.
              </p>
              <p style="margin: 0; font-size: 14px; line-height: 1.6; color: #2b1a1f;">
                Your piece is now being hand-checked, hallmarked with sovereign BIS purity, and insured before leaving Surat.
              </p>
            </td>
          </tr>

          <!-- Facts Strip with Thin Gold Borders -->
          <tr>
            <td style="padding: 0 28px 24px;">
              <table role="presentation" border="0" cellpadding="0" cellspacing="0" width="100%" style="border-top: 1px solid #d9b56b; border-bottom: 1px solid #d9b56b; padding: 12px 0;">
                <tr>
                  <td class="fact-col" width="36%" style="font-family: Arial, sans-serif; vertical-align: top; padding: 6px 8px 6px 0;">
                    <div style="font-size: 10px; font-weight: bold; letter-spacing: 0.16em; text-transform: uppercase; color: #8c7247;">ORDER NO.</div>
                    <div style="font-family: Georgia, serif; font-size: 15px; font-weight: bold; color: #1c0b13; margin-top: 2px;">{order.order_number}</div>
                  </td>
                  <td class="fact-col" width="30%" style="font-family: Arial, sans-serif; vertical-align: top; padding: 6px 8px;">
                    <div style="font-size: 10px; font-weight: bold; letter-spacing: 0.16em; text-transform: uppercase; color: #8c7247;">DATE</div>
                    <div style="font-size: 13px; color: #2b1a1f; margin-top: 2px;">{order_date_str}</div>
                  </td>
                  <td class="fact-col" width="34%" style="font-family: Arial, sans-serif; vertical-align: top; padding: 6px 0 6px 8px;">
                    <div style="font-size: 10px; font-weight: bold; letter-spacing: 0.16em; text-transform: uppercase; color: #8c7247;">ESTIMATED DELIVERY</div>
                    <div style="font-size: 13px; font-weight: bold; color: #1c0b13; margin-top: 2px;">{estimated_delivery_str}</div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Acquired Items Table -->
          <tr>
            <td style="padding: 0 28px 16px;">
              <div style="font-family: Georgia, serif; font-size: 17px; font-weight: bold; color: #1c0b13; margin-bottom: 4px;">
                Your Acquisition Pieces
              </div>
              <table role="presentation" border="0" cellpadding="0" cellspacing="0" width="100%">
                {items_rendered}
              </table>
            </td>
          </tr>

          <!-- Price Breakup -->
          <tr>
            <td style="padding: 0 28px 24px;">
              <table role="presentation" border="0" cellpadding="0" cellspacing="0" width="100%" style="background-color: #f5eedf; border-radius: 4px; padding: 16px; font-family: Arial, sans-serif;">
                <tr>
                  <td style="padding: 4px 0; font-size: 13px; color: #6b555d;">Precious Bullion Metal Value:</td>
                  <td align="right" style="padding: 4px 0; font-size: 13px; color: #2b1a1f;">₹{gold_val:,.2f}</td>
                </tr>
                <tr>
                  <td style="padding: 4px 0; font-size: 13px; color: #6b555d;">Karigar Bench Making Charges:</td>
                  <td align="right" style="padding: 4px 0; font-size: 13px; color: #2b1a1f;">₹{making_val:,.2f}</td>
                </tr>
                <tr>
                  <td style="padding: 4px 0; font-size: 13px; color: #6b555d;">Certified Gemstones &amp; Pearls:</td>
                  <td align="right" style="padding: 4px 0; font-size: 13px; color: #2b1a1f;">₹{stone_val:,.2f}</td>
                </tr>
                <tr>
                  <td style="padding: 4px 0; font-size: 13px; color: #6b555d;">GST (3% Sovereign Precious Bullion):</td>
                  <td align="right" style="padding: 4px 0; font-size: 13px; color: #2b1a1f;">₹{gst_val:,.2f}</td>
                </tr>
                <tr>
                  <td style="padding: 4px 0; font-size: 13px; color: #6b555d;">White-Glove Insured Armored Shipping:</td>
                  <td align="right" style="padding: 4px 0; font-size: 13px; color: #2b1a1f;">{shipping_str}</td>
                </tr>
                {discount_row}
                <tr>
                  <td colspan="2" style="padding: 8px 0 4px; border-top: 1px solid #d9b56b;"></td>
                </tr>
                <tr>
                  <td style="font-family: Georgia, serif; font-size: 20px; font-weight: bold; color: #1c0b13;">Total Paid:</td>
                  <td align="right" style="font-family: Georgia, serif; font-size: 22px; font-weight: bold; color: #8c7247;">₹{total_val:,.2f}</td>
                </tr>
                <tr>
                  <td colspan="2" style="padding-top: 6px; font-size: 11px; color: #6b555d;">
                    Paid by {pay_method} &middot; Reference {pay_ref}
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Two Buttons (Solid Maroon / Outlined Cream) Stacking on Mobile -->
          <tr>
            <td style="padding: 0 28px 28px;">
              <table role="presentation" class="btn-container" border="0" cellpadding="0" cellspacing="0" width="100%">
                <tr>
                  <td class="btn-cell" width="48%" style="padding-right: 6px;">
                    <a href="{track_url}" target="_blank" style="display: block; padding: 14px 20px; background-color: #1c0b13; color: #d9b56b; font-family: Arial, sans-serif; font-size: 13px; font-weight: bold; letter-spacing: 0.12em; text-transform: uppercase; text-align: center; text-decoration: none; border-radius: 4px; border: 1px solid #1c0b13;">
                      Track your order &rarr;
                    </a>
                  </td>
                  <td class="btn-cell" width="48%" style="padding-left: 6px;">
                    <a href="{invoice_url}" target="_blank" style="display: block; padding: 14px 20px; background-color: transparent; color: #1c0b13; font-family: Arial, sans-serif; font-size: 13px; font-weight: bold; letter-spacing: 0.12em; text-transform: uppercase; text-align: center; text-decoration: none; border-radius: 4px; border: 1px solid #1c0b13;">
                      Download GST invoice
                    </a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- What Happens Next: 3 Numbered Steps -->
          <tr>
            <td style="padding: 0 28px 24px;">
              <div style="font-family: Georgia, serif; font-size: 17px; font-weight: bold; color: #1c0b13; margin-bottom: 12px; border-bottom: 1px solid #e7ddca; padding-bottom: 6px;">
                What happens next
              </div>
              <table role="presentation" border="0" cellpadding="0" cellspacing="0" width="100%" style="font-family: Arial, sans-serif; font-size: 13px; line-height: 1.5; color: #2b1a1f;">
                <tr>
                  <td width="26" style="vertical-align: top; font-family: Georgia, serif; font-size: 16px; font-weight: bold; color: #8c7247; padding-bottom: 12px;">1.</td>
                  <td style="vertical-align: top; padding-bottom: 12px;">
                    <strong>Final Quality Check:</strong> Your jewellery is thoroughly examined at our Surat bench and stamped with official BIS hallmark registry credentials.
                  </td>
                </tr>
                <tr>
                  <td width="26" style="vertical-align: top; font-family: Georgia, serif; font-size: 16px; font-weight: bold; color: #8c7247; padding-bottom: 12px;">2.</td>
                  <td style="vertical-align: top; padding-bottom: 12px;">
                    <strong>Packed and Insured:</strong> Sealed in our velvet presentation folio along with your certified provenance card and GST invoice.
                  </td>
                </tr>
                <tr>
                  <td width="26" style="vertical-align: top; font-family: Georgia, serif; font-size: 16px; font-weight: bold; color: #8c7247;">3.</td>
                  <td style="vertical-align: top;">
                    <strong>Shipped with Tracking:</strong> Dispatched via white-glove armored transit with real-time tracking updates delivered directly to your email and WhatsApp.
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Delivery Address Block -->
          <tr>
            <td style="padding: 0 28px 28px;">
              <div style="font-family: Georgia, serif; font-size: 17px; font-weight: bold; color: #1c0b13; margin-bottom: 8px;">
                Delivery Destination
              </div>
              <div style="background-color: #f6efe1; border-left: 3px solid #8c7247; padding: 12px 16px; font-family: Arial, sans-serif; font-size: 13px; line-height: 1.6; color: #2b1a1f; white-space: pre-line;">
                {order.shipping_address_text}
              </div>
            </td>
          </tr>

          <!-- Statutory Footer -->
          <tr>
            <td style="padding: 24px 28px 30px; background-color: #f2e8d5; border-top: 1px solid #e7ddca; text-align: center; font-family: Arial, sans-serif; font-size: 12px; line-height: 1.6; color: #6b555d;">
              <p style="margin: 0 0 6px;">
                Need personal assistance? <a href="{support_wa_link}" target="_blank" style="color: #8c7247; font-weight: bold; text-decoration: underline;">Chat with our Concierge on WhatsApp</a> or call +91 98251 00000.
              </p>
              <p style="margin: 0 0 4px; color: #2b1a1f;">
                {business_addr} &middot; GSTIN: <strong>{gstin}</strong>
              </p>
              <p style="margin: 10px 0 0; font-size: 11px; color: #8c7247;">
                This formal email was sent because you placed an authenticated order with Atelier Nilaya.
              </p>
            </td>
          </tr>

        </table>

      </td>
    </tr>
  </table>

</body>
</html>
"""


def render_order_confirmation_text(order, site_url: str = None) -> str:
    """Renders plain-text fallback version of confirmation email."""
    if not site_url:
        site_url = get_base_site_url()

    first_name = (order.customer_name.split()[0] if order.customer_name else 'Patron').strip()
    order_date_str = order.created_at.strftime('%d %B %Y') if order.created_at else timezone.now().strftime('%d %B %Y')

    base_date = order.created_at if order.created_at else timezone.now()
    est_delivery_start = (base_date + datetime.timedelta(days=3)).strftime('%d %b')
    est_delivery_end = (base_date + datetime.timedelta(days=5)).strftime('%d %b %Y')

    items_list = list(order.items.select_related('product').all()) if (order.pk and hasattr(order, 'items')) else []
    items_text = "\n".join([
        f"- {item.quantity}x {item.product_name} ({item.metal.replace('_', ' ').title()}) — ₹{item.total_price:,.2f} [HUID: {getattr(item.product, 'huid_number', 'BIS Hallmarked')}]"
        for item in items_list
    ]) or f"- 1x Sovereign Handcrafted Jewellery Heirloom Piece — ₹{order.total_amount:,.2f}"

    def _safe_decimal(val):
        if isinstance(val, Decimal):
            return val
        if isinstance(val, (int, float, str)):
            try:
                return Decimal(str(val))
            except Exception:
                return Decimal('0.00')
        return Decimal('0.00')

    gold_val = _safe_decimal(getattr(order, 'total_gold_value', 0))
    making_val = _safe_decimal(getattr(order, 'total_making_charge', 0))
    stone_val = _safe_decimal(getattr(order, 'total_stone_value', 0))
    gst_val = _safe_decimal(getattr(order, 'gst_amount', 0))
    ship_val = _safe_decimal(getattr(order, 'shipping_amount', 0))
    total_val = _safe_decimal(getattr(order, 'total_amount', 0))

    return f"""ATELIER NILAYA • SURAT · SINCE 1954
ORDER CONFIRMATION: {order.order_number}

Thank you, {first_name}.

Your payment has been successfully received and recorded in our atelier books.
Your piece is now being hand-checked, hallmarked with sovereign BIS purity, and insured before leaving Surat.

ORDER FACTS:
- Order No: {order.order_number}
- Order Date: {order_date_str}
- Estimated Delivery: {est_delivery_start} – {est_delivery_end}

PIECES ACQUIRED:
{items_text}

PRICE BREAKDOWN:
- Metal Value: ₹{gold_val:,.2f}
- Making Charges: ₹{making_val:,.2f}
- Certified Stones: ₹{stone_val:,.2f}
- GST (3%): ₹{gst_val:,.2f}
- Shipping: ₹{ship_val:,.2f}
- TOTAL PAID: ₹{total_val:,.2f}

Track your order live: {site_url}/orders/track/?order={order.order_number}
Download GST invoice: {site_url}/orders/invoice/{order.order_number}/pdf/

DELIVERY ADDRESS:
{order.shipping_address_text}

WHAT HAPPENS NEXT:
1. Final Quality Check: Inspected at our Surat bench and stamped with BIS hallmark registry.
2. Packed & Insured: Sealed in velvet presentation case with certificate and invoice.
3. Shipped with Tracking: White-glove armored transit with live email and WhatsApp alerts.

SUPPORT & CONCIERGE:
WhatsApp Support: https://wa.me/{getattr(settings, 'ATELIER_SUPPORT_WHATSAPP', '919825100000')}
GSTIN: {getattr(settings, 'ATELIER_GSTIN', '24AAAAA0000A1Z5')}
{getattr(settings, 'ATELIER_BUSINESS_ADDRESS', 'Mughalisara, Surat, Gujarat 395003, India')}

This email was sent because you placed an authenticated order with Atelier Nilaya.
"""


def send_order_confirmation_email(order, request=None) -> bool:
    """
    Dispatches premium, table-based 600px HTML order confirmation + plain-text fallback.
    Logs every attempt with provider response into NotificationLog.
    """
    site_url = get_base_site_url(request)
    subject = f"Your Atelier Nilaya order {order.order_number} is confirmed"
    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'Atelier Nilaya <orders@ateliernilaya.com>')
    recipient = order.customer_email

    html_content = render_order_confirmation_html(order, site_url=site_url)
    plain_text = render_order_confirmation_text(order, site_url=site_url)

    log_entry = NotificationLog.objects.create(
        order=order if order.pk else None,
        channel='email',
        template_name='order_confirmation_premium',
        recipient=recipient,
        status='queued',
        message_payload=f"Subject: {subject}\nTo: {recipient}",
    )

    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=plain_text,
            from_email=from_email,
            to=[recipient]
        )
        msg.attach_alternative(html_content, "text/html")
        # fail_silently=False so any real network or provider error is captured and logged
        send_res = msg.send(fail_silently=False)

        log_entry.status = 'sent'
        log_entry.provider_response = f"Django EmailBackend dispatched successfully (send_count: {send_res})"
        log_entry.sent_at = timezone.now()
        log_entry.save(update_fields=['status', 'provider_response', 'sent_at'])
        return True

    except Exception as e:
        import traceback
        err_tb = traceback.format_exc()
        log_entry.status = 'failed'
        log_entry.error_message = f"{str(e)}\n\n{err_tb}"
        log_entry.provider_response = "SMTP / Provider Exception"
        log_entry.save(update_fields=['status', 'error_message', 'provider_response'])
        return False
