from django.contrib import admin
from .models import Category, Product, ProductImage, Wishlist, Delivery, UserProfile, Invoice


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'price', 'in_stock', 'is_featured')
    prepopulated_fields = {'slug': ('name',)}
    inlines = [ProductImageInline]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):
    list_display = ('user', 'product', 'created_at')


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ('order_name', 'user', 'get_user_email', 'get_user_phone', 'product', 'quantity', 'total_price', 'status', 'created_at')
    list_filter = ('status', 'created_at', 'product__category')
    search_fields = ('order_name', 'user__username', 'user__email', 'product__name')
    readonly_fields = ('order_name', 'created_at')
    list_editable = ('status',)
    ordering = ('-created_at',)

    fieldsets = (
        ('Order Information', {
            'fields': ('order_name', 'created_at')
        }),
        ('Customer Information', {
            'fields': ('user', 'get_user_email', 'get_user_phone', 'address_snapshot'),
            'classes': ('collapse',)
        }),
        ('Order Details', {
            'fields': ('product', 'quantity', 'total_price', 'status')
        }),
    )

    def get_user_email(self, obj):
        return obj.user.email
    get_user_email.short_description = 'Email'
    get_user_email.admin_order_field = 'user__email'

    def get_user_phone(self, obj):
        profile = getattr(obj.user, 'profile', None)
        return profile.phone if profile else ''
    get_user_phone.short_description = 'Phone'
    get_user_phone.admin_order_field = 'user__profile__phone'

    # Custom actions for delivery management
    actions = ['mark_as_shipped', 'mark_as_delivered', 'mark_as_cancelled']

    def mark_as_shipped(self, request, queryset):
        queryset.update(status='shipped')
        self.message_user(request, f'{queryset.count()} order(s) marked as shipped.')
    mark_as_shipped.short_description = 'Mark selected orders as shipped'

    def mark_as_delivered(self, request, queryset):
        queryset.update(status='delivered')
        self.message_user(request, f'{queryset.count()} order(s) marked as delivered.')
    mark_as_delivered.short_description = 'Mark selected orders as delivered'

    def mark_as_cancelled(self, request, queryset):
        queryset.update(status='cancelled')
        self.message_user(request, f'{queryset.count()} order(s) marked as cancelled.')
    mark_as_cancelled.short_description = 'Mark selected orders as cancelled'


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'address')
    search_fields = ('user__username', 'user__email', 'phone')


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('invoice_number', 'user', 'customer_name', 'customer_email', 'total_amount', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('invoice_number', 'user__username', 'customer_name', 'customer_email')
    readonly_fields = ('invoice_number', 'created_at', 'updated_at')
    ordering = ('-created_at',)

    fieldsets = (
        ('Invoice Information', {
            'fields': ('invoice_number', 'created_at', 'updated_at')
        }),
        ('Customer Information', {
            'fields': ('user', 'customer_name', 'customer_email', 'customer_phone', 'customer_address'),
        }),
        ('Invoice Details', {
            'fields': ('total_amount', 'status', 'deliveries'),
        }),
    )

    filter_horizontal = ('deliveries',)

    # Custom actions for invoice management
    actions = ['mark_as_sent', 'mark_as_paid', 'mark_as_cancelled']

    def mark_as_sent(self, request, queryset):
        queryset.update(status='sent')
        self.message_user(request, f'{queryset.count()} invoice(s) marked as sent.')
    mark_as_sent.short_description = 'Mark selected invoices as sent'

    def mark_as_paid(self, request, queryset):
        queryset.update(status='paid')
        self.message_user(request, f'{queryset.count()} invoice(s) marked as paid.')
    mark_as_paid.short_description = 'Mark selected invoices as paid'

    def mark_as_cancelled(self, request, queryset):
        queryset.update(status='cancelled')
        self.message_user(request, f'{queryset.count()} invoice(s) marked as cancelled.')
    mark_as_cancelled.short_description = 'Mark selected invoices as cancelled'


# Register image model (read-only via inline)
admin.site.register(ProductImage)
