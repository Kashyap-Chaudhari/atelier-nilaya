import sys
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.conf import settings
from orders.models import Order, OrderItem
from campaigns.models import JewelleryProduct
from notifications.models import NotificationLog
from notifications.services import (
    send_order_confirmation_email,
    send_order_confirmation_whatsapp,
    normalize_phone_number
)


class Command(BaseCommand):
    help = "Dispatches a sample order confirmation email and WhatsApp message to verify deliverability and provider response."

    def add_arguments(self, parser):
        parser.add_argument('--email', type=str, help='Destination email address for sample email receipt')
        parser.add_argument('--phone', type=str, help='Destination phone number for sample WhatsApp message (E.164, e.g. 919825100000)')
        parser.add_argument('--order', type=str, help='Optional existing order number to test against (e.g. NIL-2026-XXXX)')
        parser.add_argument('--channel', type=str, choices=['all', 'email', 'whatsapp'], default='all', help='Notification channel to test')

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("\n" + "=" * 70))
        self.stdout.write(self.style.MIGRATE_HEADING("ATELIER NILAYA — ORDER CONFIRMATION DELIVERABILITY TEST"))
        self.stdout.write(self.style.MIGRATE_HEADING("=" * 70 + "\n"))

        target_email = options.get('email')
        target_phone = options.get('phone')
        order_ref = options.get('order')
        channel = options.get('channel', 'all')

        # 1. Fetch or synthesize test order
        order = None
        if order_ref:
            order = Order.objects.filter(order_number__iexact=order_ref).first()
            if not order:
                self.stdout.write(self.style.ERROR(f"Order '{order_ref}' not found in database."))
                sys.exit(1)
        else:
            order = Order.objects.order_by('-created_at').first()

        if not order:
            # Create a self-contained test order
            prod = JewelleryProduct.objects.first()
            order = Order(
                order_number="NIL-TEST-DIAGNOSTIC",
                customer_name="Patron Test Suite",
                customer_email=target_email or "test@ateliernilaya.com",
                customer_phone=target_phone or "919825100000",
                shipping_address_text="Atelier Nilaya Private Salon\nMughalisara, Surat, Gujarat - 395003\nIndia",
                status="confirmed",
                total_gold_value=Decimal("152000.00"),
                total_making_charge=Decimal("18000.00"),
                total_stone_value=Decimal("12000.00"),
                gst_amount=Decimal("5460.00"),
                shipping_amount=Decimal("0.00"),
                total_amount=Decimal("187460.00"),
                opt_in_order_updates=True,
                created_at=timezone.now()
            )

        # Apply target overrides
        if target_email:
            order.customer_email = target_email
        if target_phone:
            order.customer_phone = target_phone
        order.opt_in_order_updates = True

        self.stdout.write(f"Testing against Order: {order.order_number}")
        self.stdout.write(f"Customer Name:         {order.customer_name}")
        self.stdout.write(f"Email Recipient:       {order.customer_email}")
        self.stdout.write(f"WhatsApp Recipient:    {normalize_phone_number(order.customer_phone)}")
        self.stdout.write(f"Total Amount:          ₹{order.total_amount:,.2f}")
        self.stdout.write("-" * 70)

        # 2. Test Email Channel
        if channel in ['all', 'email']:
            self.stdout.write(self.style.HTTP_INFO("\n[1/2] Testing Transactional Email Delivery..."))
            self.stdout.write(f"EMAIL_BACKEND:      {getattr(settings, 'EMAIL_BACKEND', 'Not configured')}")
            self.stdout.write(f"EMAIL_HOST:         {getattr(settings, 'EMAIL_HOST', 'Not configured')}")
            self.stdout.write(f"DEFAULT_FROM_EMAIL: {getattr(settings, 'DEFAULT_FROM_EMAIL', 'Not configured')}")

            email_success = send_order_confirmation_email(order)
            latest_email_log = NotificationLog.objects.filter(
                recipient=order.customer_email,
                channel='email'
            ).order_by('-created_at').first()

            if email_success:
                self.stdout.write(self.style.SUCCESS("✓ Email dispatched successfully!"))
                if latest_email_log:
                    self.stdout.write(f"Provider Response:  {latest_email_log.provider_response}")
            else:
                self.stdout.write(self.style.ERROR("✗ Email dispatch failed."))
                if latest_email_log:
                    self.stdout.write(self.style.NOTICE(f"Error Message:     {latest_email_log.error_message}"))

        # 3. Test WhatsApp Cloud API Channel
        if channel in ['all', 'whatsapp']:
            self.stdout.write(self.style.HTTP_INFO("\n[2/2] Testing Meta WhatsApp Cloud API Delivery..."))
            self.stdout.write(f"API Version:        {getattr(settings, 'WHATSAPP_API_VERSION', 'v21.0')}")
            self.stdout.write(f"Phone Number ID:    {getattr(settings, 'WHATSAPP_PHONE_NUMBER_ID', 'Not set')}")
            self.stdout.write(f"Token Configured:   {'Yes' if bool(getattr(settings, 'WHATSAPP_API_TOKEN', '')) else 'NO (Set WHATSAPP_API_TOKEN in env)'}")

            wa_success = send_order_confirmation_whatsapp(order, force=True)
            latest_wa_log = NotificationLog.objects.filter(
                channel='whatsapp'
            ).order_by('-created_at').first()

            if wa_success:
                self.stdout.write(self.style.SUCCESS("✓ WhatsApp Cloud API message accepted by Meta!"))
                if latest_wa_log:
                    self.stdout.write(f"Meta Message ID / Response: {latest_wa_log.provider_response}")
            else:
                self.stdout.write(self.style.ERROR("✗ WhatsApp dispatch failed."))
                if latest_wa_log:
                    self.stdout.write(self.style.NOTICE(f"Error details:      {latest_wa_log.error_message}"))

        self.stdout.write(self.style.MIGRATE_HEADING("\n" + "=" * 70))
        self.stdout.write(self.style.MIGRATE_HEADING("DELIVERABILITY & DNS CHECKLIST (PART 1.6)"))
        self.stdout.write("=" * 70)
        self.stdout.write("To ensure emails land in Inbox instead of Spam, publish these 3 DNS records:\n")
        self.stdout.write("1. SPF (TXT @):")
        self.stdout.write("   v=spf1 include:sendgrid.net include:_spf.google.com ~all\n")
        self.stdout.write("2. DKIM (CNAME / TXT):")
        self.stdout.write("   Configured in your email provider console (e.g. s1._domainkey)\n")
        self.stdout.write("3. DMARC (TXT _dmarc):")
        self.stdout.write("   v=DMARC1; p=quarantine; rua=mailto:dmarc-reports@ateliernilaya.com; pct=100; sp=quarantine\n")
        self.stdout.write("=" * 70 + "\n")
