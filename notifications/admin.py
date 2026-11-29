from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from .models import NotificationLog


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'order_reference', 'channel_badge', 'template_name', 'recipient', 'status_badge', 'sent_at', 'created_at')
    list_filter = ('channel', 'status', 'created_at')
    search_fields = ('recipient', 'template_name', 'order__order_number', 'error_message', 'provider_response')
    readonly_fields = (
        'order', 'channel', 'template_name', 'recipient', 'status',
        'sent_at', 'created_at', 'provider_response', 'error_message', 'message_payload'
    )
    ordering = ('-created_at',)

    def order_reference(self, obj):
        if obj.order:
            url = reverse('admin:orders_order_change', args=[obj.order.pk])
            return format_html('<a href="{}" style="font-weight:bold;color:#682D3C;">{}</a>', url, obj.order.order_number)
        return "—"
    order_reference.short_description = "Order"

    def channel_badge(self, obj):
        color = "#25D366" if obj.channel == 'whatsapp' else "#007BFF"
        text_color = "#FFFFFF"
        label = "WhatsApp" if obj.channel == 'whatsapp' else "Email"
        return format_html(
            '<span style="background:{};color:{};padding:2px 8px;border-radius:10px;font-size:11px;font-weight:bold;">{}</span>',
            color, text_color, label
        )
    channel_badge.short_description = "Channel"

    def status_badge(self, obj):
        if obj.status == 'sent':
            return format_html('<span style="color:#28a745;font-weight:bold;">● Sent</span>')
        elif obj.status == 'failed':
            return format_html('<span style="color:#dc3545;font-weight:bold;">● Failed</span>')
        return format_html('<span style="color:#ffc107;font-weight:bold;">● Queued</span>')
    status_badge.short_description = "Status"
