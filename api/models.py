from django.db import models
from django.contrib.auth.models import User
from django.core import validators


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    """Product model suitable for both single-item products and weight-based products.

    Fields:
    - name/title
    - slug
    - description
    - price: total price for the product unit (or for the listed weight)
    - is_sold_by_weight: if True, weight_in_grams should be set
    - weight_in_grams: optional integer; used when is_sold_by_weight=True
    - category: FK to Category
    - in_stock, is_featured
    - created_at
    """

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_sold_by_weight = models.BooleanField(default=False)
    weight_in_grams = models.PositiveIntegerField(null=True, blank=True, help_text="Weight in grams for weight-based products")
    category = models.ForeignKey(Category, related_name='products', on_delete=models.CASCADE)
    in_stock = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class ProductImage(models.Model):
    product = models.ForeignKey(Product, related_name='images', on_delete=models.CASCADE)
    # store images in MEDIA_ROOT/product_images/
    image = models.ImageField(upload_to='product_images/', blank=True, null=True)
    alt_text = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"Image for {self.product.name}"


class Wishlist(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['user', 'product']

    def __str__(self):
        return f"{self.user.username}'s wishlist - {self.product.name}"


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    phone = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)

    def __str__(self):
        return f"Profile for {self.user.username}"


class Delivery(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('shipped', 'Shipped'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ]

    order_name = models.CharField(max_length=50, unique=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='deliveries')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    total_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    address_snapshot = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.order_name:
            # Generate order name like ORD-20251008-001
            import datetime
            today = datetime.date.today().strftime('%Y%m%d')
            # Find the next order number for today
            today_orders = Delivery.objects.filter(order_name__startswith=f'ORD-{today}').count()
            self.order_name = f'ORD-{today}-{str(today_orders + 1).zfill(3)}'
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.order_name} - {self.user.username} - {self.status}"


class Invoice(models.Model):
    STATUS_CHOICES = [
        ('generated', 'Generated'),
        ('sent', 'Sent'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled'),
    ]

    invoice_number = models.CharField(max_length=50, unique=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='invoices')
    deliveries = models.ManyToManyField(Delivery, related_name='invoices')
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    customer_name = models.CharField(max_length=200)
    customer_email = models.EmailField()
    customer_phone = models.CharField(max_length=32, blank=True)
    customer_address = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='generated')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            # Generate invoice number like INV-20251008-001
            import datetime
            today = datetime.date.today().strftime('%Y%m%d')
            # Find the next invoice number for today
            today_invoices = Invoice.objects.filter(invoice_number__startswith=f'INV-{today}').count()
            self.invoice_number = f'INV-{today}-{str(today_invoices + 1).zfill(3)}'
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.invoice_number} - {self.customer_name} - PKR {self.total_amount}"

    @property
    def items_count(self):
        return self.deliveries.count()


class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='cart')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Cart for {self.user.username}"

    @property
    def total_items(self):
        return sum(item.quantity for item in self.items.all())

    @property
    def total_price(self):
        return sum(item.subtotal for item in self.items.all())


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1, validators=[validators.MinValueValidator(0.01)])

    class Meta:
        unique_together = ['cart', 'product']

    def __str__(self):
        unit = "kg" if self.product.is_sold_by_weight else "units"
        return f"{self.quantity} {unit} x {self.product.name} in {self.cart.user.username}'s cart"

    @property
    def subtotal(self):
        return self.product.price * self.quantity
