import json
from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase, Client
from django.utils import timezone
from orders.models import Order, OrderItem
from payments.models import Payment
from notifications.models import NotificationLog
from notifications.services import (
    dispatch_order_confirmation,
    normalize_phone_number
)
from notifications.emails import render_order_confirmation_html, render_order_confirmation_text


class NotificationTestSuite(TestCase):
    def setUp(self):
        self.client = Client()
        self.order = Order.objects.create(
            order_number="NIL-2026-UNIT01",
            customer_name="Kashyap Chaudhari",
            customer_email="kashyap@ateliernilaya.com",
            customer_phone="+91 98251 00000",
            shipping_address_text="Mughalisara, Surat, Gujarat - 395003",
            status="new",
            total_gold_value=Decimal("150000.00"),
            total_making_charge=Decimal("15000.00"),
            total_stone_value=Decimal("10000.00"),
            gst_amount=Decimal("5250.00"),
            shipping_amount=Decimal("0.00"),
            total_amount=Decimal("180250.00"),
            opt_in_order_updates=True
        )
        self.payment = Payment.objects.create(
            order=self.order,
            razorpay_order_id="order_nilaya_NIL-2026-UNIT01",
            amount=Decimal("180250.00"),
            currency="INR",
            status="created"
        )

    def test_phone_normalization(self):
        self.assertEqual(normalize_phone_number("+91 98251 00000"), "919825100000")
        self.assertEqual(normalize_phone_number("9825100000"), "919825100000")
        self.assertEqual(normalize_phone_number("09825100000"), "919825100000")
        self.assertEqual(normalize_phone_number("919825100000"), "919825100000")

    def test_email_rendering_contains_required_elements(self):
        html = render_order_confirmation_html(self.order)
        text = render_order_confirmation_text(self.order)

        # Subject & Preheader
        self.assertIn("Your piece is now with our artisans in Surat.", html)
        self.assertIn("ATELIER NILAYA", html)
        self.assertIn("SURAT &middot; SINCE 1954", html)
        self.assertIn("ORDER CONFIRMED", html)
        self.assertIn("Thank you, Kashyap.", html)
        self.assertIn("NIL-2026-UNIT01", html)
        self.assertIn("Track your order", html)
        self.assertIn("Download GST invoice", html)
        self.assertIn("What happens next", html)
        self.assertIn("Final Quality Check", html)
        self.assertIn("Packed and Insured", html)
        self.assertIn("Shipped with Tracking", html)
        self.assertIn("GSTIN", html)
        self.assertIn("#1c0b13", html)  # Maroon outer
        self.assertIn("#fbf7ee", html)  # Cream card
        self.assertIn("#d9b56b", html)  # Gold border
        self.assertIn("Georgia", html)
        self.assertIn("Arial", html)

        self.assertIn("Your piece is now being hand-checked", text)
        self.assertIn("NIL-2026-UNIT01", text)

    @patch('notifications.services.call_meta_whatsapp_api')
    def test_idempotent_dispatch(self, mock_wa):
        mock_wa.return_value = (True, {"messages": [{"id": "wamid.test"}]}, "")

        # 1. First dispatch
        res1 = dispatch_order_confirmation(self.order)
        self.assertFalse(res1['skipped'])
        self.assertTrue(res1['email'])
        self.assertTrue(res1['whatsapp'])

        self.order.refresh_from_db()
        self.assertIsNotNone(self.order.confirmation_sent_at)

        # 2. Second dispatch (repeated webhook) -> MUST BE SKIPPED
        res2 = dispatch_order_confirmation(self.order)
        self.assertTrue(res2['skipped'])

        # 3. Forced dispatch (Resend button clicked by admin) -> MUST PROCEED
        res3 = dispatch_order_confirmation(self.order, force=True)
        self.assertFalse(res3['skipped'])

    @patch('notifications.services.call_meta_whatsapp_api')
    def test_webhook_payment_captured_updates_and_triggers_confirmation(self, mock_wa):
        mock_wa.return_value = (True, {"messages": [{"id": "wamid.webhook"}]}, "")

        webhook_payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test_998877",
                        "order_id": "order_nilaya_NIL-2026-UNIT01",
                        "amount": 18025000,
                        "currency": "INR",
                        "status": "captured"
                    }
                }
            }
        }

        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(
                '/payments/razorpay-webhook/',
                data=json.dumps(webhook_payload),
                content_type='application/json'
            )
            self.assertEqual(resp.status_code, 200)

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'confirmed')
        self.assertIsNotNone(self.order.confirmation_sent_at)

        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'captured')
        self.assertEqual(self.payment.razorpay_payment_id, 'pay_test_998877')

        # Verify NotificationLog recorded entries
        logs = NotificationLog.objects.filter(order=self.order)
        self.assertTrue(logs.filter(channel='email', status='sent').exists())
        self.assertTrue(logs.filter(channel='whatsapp', status='sent').exists())
