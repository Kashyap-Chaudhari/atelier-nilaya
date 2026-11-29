from django.contrib import admin, messages
from django.utils.html import format_html
from django.urls import path, reverse
from django.shortcuts import redirect, get_object_or_404
from .models import Order, OrderItem, OrderStatusHistory, ShippingAddress, Coupon
from notifications.models import NotificationLog
from notifications.services import dispatch_order_confirmation


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('product_name', 'sku', 'metal', 'size', 'engraving_text', 'unit_price', 'quantity', 'total_price')


class OrderStatusHistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 0
    readonly_fields = ('status', 'comment', 'changed_by', 'created_at')


class NotificationLogInline(admin.TabularInline):
    model = NotificationLog
    extra = 0
    fields = ('channel', 'template_name', 'recipient', 'status', 'provider_response', 'error_message', 'sent_at', 'created_at')
    readonly_fields = ('channel', 'template_name', 'recipient', 'status', 'provider_response', 'error_message', 'sent_at', 'created_at')
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'order_number', 'customer_name', 'customer_phone', 'status',
        'total_amount', 'opt_in_order_updates', 'confirmation_sent_at',
        'resend_action_button', 'created_at'
    )
    list_filter = ('status', 'opt_in_order_updates', 'is_made_to_order', 'is_advance_payment', 'created_at')
    search_fields = ('order_number', 'customer_name', 'customer_phone', 'customer_email')
    readonly_fields = ('confirmation_sent_at', 'resend_action_button')
    inlines = [OrderItemInline, OrderStatusHistoryInline, NotificationLogInline]
    actions = ['resend_confirmation_action']

    def resend_action_button(self, obj):
        url = reverse('admin:order_resend_confirmation', args=[obj.pk])
        return format_html(
            '<a class="button" href="{}" style="background:#682D3C;color:#FFFFFF;padding:4px 10px;border-radius:4px;font-weight:bold;text-decoration:none;">Resend Notifications</a>',
            url
        )
    resend_action_button.short_description = "Resend (Email & WA)"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('<int:order_id>/resend-confirmation/', self.admin_site.admin_view(self.resend_confirmation_view), name='order_resend_confirmation'),
        ]
        return custom_urls + urls

    def resend_confirmation_view(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        results = dispatch_order_confirmation(order, request=request, force=True)
        email_ok = results.get('email', False)
        wa_ok = results.get('whatsapp', False)
        
        if email_ok or wa_ok:
            messages.success(
                request,
                f"Confirmation re-dispatched for {order.order_number}: Email={'Sent' if email_ok else 'Failed'}, WhatsApp={'Sent' if wa_ok else 'Failed'}."
            )
        else:
            messages.error(
                request,
                f"Failed to dispatch notifications for {order.order_number}. Check NotificationLog inline below for provider error."
            )
        return redirect(reverse('admin:orders_order_change', args=[order.pk]))

    def resend_confirmation_action(self, request, queryset):
        success_count = 0
        for order in queryset:
            res = dispatch_order_confirmation(order, request=request, force=True)
            if res.get('email') or res.get('whatsapp'):
                success_count += 1
        self.message_user(request, f"Successfully re-dispatched confirmation notifications for {success_count} order(s).")
    resend_confirmation_action.short_description = "Resend Confirmation (Email + WhatsApp)"

@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_type', 'discount_value', 'min_order_amount', 'is_active')

@admin.register(ShippingAddress)
class ShippingAddressAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'phone', 'city', 'pincode', 'created_at')
