from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from django.contrib.auth.models import User
from .models import Product, Category, Cart, CartItem, Invoice, Delivery, UserProfile

class CartAPITestCase(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='testuser', password='testpass')
        self.client.force_authenticate(user=self.user)

        self.category = Category.objects.create(name='Test Category', slug='test-category')
        self.product = Product.objects.create(
            name='Test Product',
            slug='test-product',
            price=100,
            category=self.category,
            in_stock=True
        )

    def test_add_item_to_cart(self):
        url = reverse('cart-add-item')
        data = {'product_id': self.product.id, 'quantity': 2}
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('items', response.data)
        self.assertEqual(len(response.data['items']), 1)
        self.assertEqual(response.data['items'][0]['quantity'], 2)

    def test_add_item_invalid_quantity(self):
        url = reverse('cart-add-item')
        data = {'product_id': self.product.id, 'quantity': 'invalid'}
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_update_item_quantity(self):
        cart = Cart.objects.create(user=self.user)
        cart_item = CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        url = reverse('cart-update-item')
        data = {'item_id': cart_item.id, 'quantity': 5}
        response = self.client.patch(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        cart_item.refresh_from_db()
        self.assertEqual(cart_item.quantity, 5)

    def test_remove_item_from_cart(self):
        cart = Cart.objects.create(user=self.user)
        cart_item = CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        url = reverse('cart-remove-item')
        data = {'item_id': cart_item.id}
        response = self.client.delete(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(CartItem.objects.filter(id=cart_item.id).exists())

class CheckoutAPITestCase(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='checkoutuser',
            email='checkout@example.com',
            password='testpass',
            first_name='John',
            last_name='Doe'
        )
        self.client.force_authenticate(user=self.user)

        # Create user profile
        self.profile = UserProfile.objects.create(
            user=self.user,
            phone='1234567890',
            address='123 Test Street, Test City'
        )

        self.category = Category.objects.create(name='Test Category', slug='test-category')
        self.product1 = Product.objects.create(
            name='Test Product 1',
            slug='test-product-1',
            price=100,
            category=self.category,
            in_stock=True
        )
        self.product2 = Product.objects.create(
            name='Test Product 2',
            slug='test-product-2',
            price=200,
            category=self.category,
            in_stock=True
        )

    def test_checkout_creates_invoice_and_deliveries(self):
        # Add items to cart
        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, product=self.product1, quantity=2)
        CartItem.objects.create(cart=cart, product=self.product2, quantity=1)

        url = reverse('cart-checkout')
        response = self.client.post(url, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('invoice_number', response.data)
        self.assertIn('deliveries', response.data)

        # Check that invoice was created
        invoice = Invoice.objects.filter(user=self.user).first()
        self.assertIsNotNone(invoice)
        self.assertEqual(invoice.customer_name, 'John Doe')
        self.assertEqual(invoice.customer_email, 'checkout@example.com')
        self.assertEqual(invoice.customer_phone, '1234567890')
        self.assertEqual(invoice.customer_address, '123 Test Street, Test City')
        self.assertEqual(invoice.total_amount, 400)  # (2*100) + (1*200)
        self.assertEqual(invoice.status, 'generated')

        # Check that deliveries were created and linked to invoice
        deliveries = Delivery.objects.filter(user=self.user)
        self.assertEqual(deliveries.count(), 2)
        for delivery in deliveries:
            self.assertIn(delivery, invoice.deliveries.all())

        # Check that cart was cleared
        cart.refresh_from_db()
        self.assertEqual(cart.items.count(), 0)

    def test_checkout_fails_without_profile(self):
        # Remove profile
        self.profile.delete()

        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, product=self.product1, quantity=1)

        url = reverse('cart-checkout')
        response = self.client.post(url, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Profile required for delivery', response.data['detail'])

    def test_checkout_fails_with_empty_cart(self):
        url = reverse('cart-checkout')
        response = self.client.post(url, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Cart is empty', response.data['detail'])

class InvoiceModelTestCase(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='invoicetest',
            email='invoice@example.com',
            password='testpass',
            first_name='Jane',
            last_name='Smith'
        )
        self.category = Category.objects.create(name='Test Category', slug='test-category')
        self.product = Product.objects.create(
            name='Test Product',
            slug='test-product',
            price=150,
            category=self.category,
            in_stock=True
        )

    def test_invoice_number_generation(self):
        invoice = Invoice.objects.create(
            user=self.user,
            total_amount=150,
            customer_name='Jane Smith',
            customer_email='invoice@example.com',
            customer_address='456 Test Ave'
        )

        self.assertTrue(invoice.invoice_number.startswith('INV-'))
        self.assertEqual(len(invoice.invoice_number), 16)  # INV-YYYYMMDD-XXX format

    def test_invoice_str_representation(self):
        invoice = Invoice.objects.create(
            user=self.user,
            total_amount=150,
            customer_name='Jane Smith',
            customer_email='invoice@example.com',
            customer_address='456 Test Ave'
        )

        expected_str = f"{invoice.invoice_number} - Jane Smith - PKR 150"
        self.assertEqual(str(invoice), expected_str)

    def test_invoice_items_count_property(self):
        invoice = Invoice.objects.create(
            user=self.user,
            total_amount=300,
            customer_name='Jane Smith',
            customer_email='invoice@example.com',
            customer_address='456 Test Ave'
        )

        # Create deliveries and add to invoice
        delivery1 = Delivery.objects.create(
            user=self.user,
            product=self.product,
            quantity=1,
            total_price=150,
            address_snapshot='Test Address'
        )
        delivery2 = Delivery.objects.create(
            user=self.user,
            product=self.product,
            quantity=1,
            total_price=150,
            address_snapshot='Test Address'
        )

        invoice.deliveries.set([delivery1, delivery2])
        self.assertEqual(invoice.items_count, 2)

class UserProfileAPITestCase(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='testuser2', password='testpass')
        self.client.force_authenticate(user=self.user)

    def test_get_user_profile(self):
        url = reverse('user-profile')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], self.user.username)

    def test_patch_user_profile(self):
        url = reverse('user-profile')
        data = {'first_name': 'Test', 'last_name': 'User', 'phone': '1234567890', 'address': '123 Test St'}
        response = self.client.patch(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Test')
        self.assertEqual(self.user.last_name, 'User')
