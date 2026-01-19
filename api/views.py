from django_filters import rest_framework as filters
from rest_framework import permissions, viewsets, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import BasePermission
from django.shortcuts import get_object_or_404

from .models import (
    Product,
    Category,
    Wishlist,
    Cart,
    CartItem,
    Delivery,
    Invoice,
    UserProfile,
)
from .serializers import *
from django.core.mail import EmailMessage
from django.conf import settings
import os
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token

class IsShopkeeper(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.username == 'shop_meher'

class ShopkeeperWritePermission(BasePermission):
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True  # Allow read for all
        return request.user.is_authenticated and request.user.username == 'shop_meher'

class ProductFilter(filters.FilterSet):
    min_price = filters.NumberFilter(field_name="price", lookup_expr='gte')
    max_price = filters.NumberFilter(field_name="price", lookup_expr='lte')
    category = filters.CharFilter(field_name="category__slug")

    class Meta:
        model = Product
        fields = ['category', 'min_price', 'max_price', 'is_featured']

class ProductViewSet(viewsets.ModelViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    permission_classes = [ShopkeeperWritePermission]
    filterset_class = ProductFilter
    filter_backends = [filters.DjangoFilterBackend]
    lookup_field = 'slug'
    search_fields = ['name', 'description']
    ordering_fields = ['price', 'name', 'created_at']

    @action(detail=True, methods=['get'])
    def related(self, request, slug=None):
        product = self.get_object()
        related_products = Product.objects.filter(
            category=product.category,
            in_stock=True
        ).exclude(id=product.id)[:4]
        serializer = self.get_serializer(related_products, many=True, context={'request': request})
        return Response(serializer.data)

class WishlistViewSet(viewsets.ModelViewSet):
    serializer_class = WishlistSerializer

    def get_queryset(self):
        return Wishlist.objects.filter(user=self.request.user)

    @action(detail=False, methods=['post'])
    def toggle(self, request):
        product_id = request.data.get('product_id')
        product = get_object_or_404(Product, id=product_id)

        wishlist_item, created = Wishlist.objects.get_or_create(
            user=request.user,
            product=product
        )

        if not created:
            wishlist_item.delete()
            return Response({'status': 'removed'})

        return Response({'status': 'added'})


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [ShopkeeperWritePermission]


class CartViewSet(viewsets.ViewSet):
    permission_classes = [permissions.IsAuthenticated]

    def get_cart(self, user):
        cart, created = Cart.objects.get_or_create(user=user)
        return cart

    def list(self, request):
        cart = self.get_cart(request.user)
        serializer = CartSerializer(cart, context={'request': request})
        return Response(serializer.data)

    import logging
    logger = logging.getLogger(__name__)

    @action(detail=False, methods=['post'])
    def add_item(self, request):
        try:
            self.logger.info(f"Add item request data: {request.data} from user {request.user}")
            product_id = request.data.get('product_id')
            quantity = request.data.get('quantity', 1)
            if quantity is None:
                quantity = 1
            else:
                try:
                    quantity = float(quantity)
                except Exception as e:
                    self.logger.error(f"Invalid quantity value: {quantity}. Error: {str(e)}")
                    return Response({'detail': 'Invalid quantity value'}, status=400)

            product = get_object_or_404(Product, id=product_id, in_stock=True)

            cart = self.get_cart(request.user)
            cart_item, created = CartItem.objects.get_or_create(
                cart=cart,
                product=product,
                defaults={'quantity': quantity}
            )
            if not created:
                cart_item.quantity += quantity
                cart_item.save()

            serializer = CartSerializer(cart, context={'request': request})
            return Response(serializer.data)
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            self.logger.error(f"Error in add_item: {str(e)}\n{tb}", exc_info=True)
            return Response({'detail': f'Failed to add item to cart: {str(e)}', 'traceback': tb}, status=500)

    @action(detail=False, methods=['patch'])
    def update_item(self, request):
        item_id = request.data.get('item_id')
        quantity = request.data.get('quantity')
        cart_item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)

        if quantity <= 0:
            cart_item.delete()
        else:
            cart_item.quantity = quantity
            cart_item.save()

        cart = self.get_cart(request.user)
        serializer = CartSerializer(cart, context={'request': request})
        return Response(serializer.data)

    @action(detail=False, methods=['delete'])
    def remove_item(self, request):
        item_id = request.data.get('item_id')
        cart_item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
        cart_item.delete()

        cart = self.get_cart(request.user)
        serializer = CartSerializer(cart, context={'request': request})
        return Response(serializer.data)

    @action(detail=False, methods=['post'])
    def checkout(self, request):
        try:
            cart = self.get_cart(request.user)
            if not cart.items.exists():
                return Response({'detail': 'Cart is empty'}, status=status.HTTP_400_BAD_REQUEST)

            # Check user address, phone, and name validation
            profile = getattr(request.user, 'profile', None)
            if not profile or not profile.address or not profile.address.strip():
                return Response({'detail': 'Address required for delivery'}, status=status.HTTP_400_BAD_REQUEST)

            if not profile or not profile.phone or not profile.phone.strip():
                return Response({'detail': 'Phone number required for delivery'}, status=status.HTTP_400_BAD_REQUEST)

            if not request.user.first_name or not request.user.first_name.strip() or not request.user.last_name or not request.user.last_name.strip():
                return Response({'detail': 'Full name required for delivery'}, status=status.HTTP_400_BAD_REQUEST)

            # Create full address snapshot including name and phone
            full_address = f"{request.user.get_full_name()}\n{profile.phone}\n{profile.address}"

            # Create deliveries from cart items
            deliveries = []
            total_amount = 0
            for item in cart.items.all():
                delivery = Delivery.objects.create(
                    user=request.user,
                    product=item.product,
                    quantity=item.quantity,
                    total_price=item.subtotal,
                    address_snapshot=full_address,
                    status='pending'
                )
                deliveries.append(delivery)
                total_amount += item.subtotal

            # Create invoice for this order
            invoice = Invoice.objects.create(
                user=request.user,
                total_amount=total_amount,
                customer_name=request.user.get_full_name(),
                customer_email=request.user.email,
                customer_phone=profile.phone,
                customer_address=profile.address,
                status='generated'
            )
            # Add all deliveries to the invoice
            invoice.deliveries.set(deliveries)
            invoice.save()

            # Clear cart after successful checkout
            cart.items.all().delete()

            # Send order confirmation email
            try:
                subject = "Order Confirmation - Meher Foods"
                body = f"Dear {request.user.get_full_name()},\n\nThank you for your order. Here are the details:\n\n"
                for delivery in deliveries:
                    body += f"- {delivery.product.name} x {delivery.quantity} = PKR {delivery.total_price}\n"
                body += f"\nTotal: PKR {total_amount}\nInvoice Number: {invoice.invoice_number}\n"
                body += f"\nDelivery Address:\n{profile.address}\n\nPhone: {profile.phone}\n\nRegards,\nMeher Foods Team"

                to_email = request.user.email
                email = EmailMessage(subject=subject, body=body, to=[to_email])
                email.send(fail_silently=False)
            except Exception as email_error:
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Failed to send order confirmation email to {request.user.email}: {str(email_error)}", exc_info=True)

            # Return created deliveries and invoice
            serializer = DeliverySerializer(deliveries, many=True)
            return Response({
                'message': 'Checkout successful',
                'invoice_number': invoice.invoice_number,
                'deliveries': serializer.data
            })
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Checkout error for user {request.user}: {str(e)}", exc_info=True)
            return Response({'detail': f'Checkout failed: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=False, methods=['delete'])
    def clear_cart(self, request):
        cart = self.get_cart(request.user)
        cart.items.all().delete()
        serializer = CartSerializer(cart, context={'request': request})
        return Response(serializer.data)





# Simple home endpoint used in urls.py
@api_view(['GET'])
def home_data(request):
    featured = Product.objects.filter(is_featured=True, in_stock=True)[:8]
    serializer = ProductSerializer(featured, many=True, context={'request': request})
    return Response({'featured': serializer.data})


# Contact form endpoint
@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def contact_view(request):
    serializer = ContactSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data

    # Use Web3Forms to send contact email
    import urllib.parse
    import urllib.request

    web3forms_key = getattr(settings, 'WEB3FORMS_ACCESS_KEY', 'your-web3forms-key-here')  # Replace with actual key

    form_data = {
        'access_key': web3forms_key,
        'name': data['name'],
        'email': data['email'],
        'subject': data['subject'],
        'message': data['message'],
    }

    try:
        encoded_data = urllib.parse.urlencode(form_data).encode('utf-8')
        req = urllib.request.Request('https://api.web3forms.com/submit', data=encoded_data, method='POST')
        with urllib.request.urlopen(req) as response:
            result = response.read().decode('utf-8')
            # Web3Forms returns success message on success
            if 'success' in result.lower():
                return Response({'detail': 'Message sent successfully'})
            else:
                return Response({'detail': 'Failed to send message', 'error': result}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    except Exception as e:
        return Response({'detail': 'Failed to send message', 'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

# Authentication Views
@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def register(request):
    serializer = UserRegistrationSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.save()
        # create auth token
        token, _ = Token.objects.get_or_create(user=user)
        return Response({
            'user': UserSerializer(user).data,
            'token': token.key,
            'message': 'User created successfully'
        }, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def login_view(request):
    identifier = request.data.get('username') or request.data.get('email')
    password = request.data.get('password')
    if not identifier or not password:
        return Response({'detail': 'Username/email and password required'}, status=status.HTTP_400_BAD_REQUEST)

    # First try to authenticate directly (identifier may be username)
    user = authenticate(request, username=identifier, password=password)

    # If direct auth failed and identifier looks like an email, try resolving to a username
    if user is None:
        # Use filter().first() to avoid MultipleObjectsReturned if duplicate emails exist
        user_obj = User.objects.filter(email__iexact=identifier).first()
        if user_obj:
            user = authenticate(request, username=user_obj.username, password=password)

    # Development-only master-password bypass: when DEBUG=True, allow login with a shared dev password
    # WARNING: This is intentionally permissive and should never be enabled in production.
    if user is None and settings.DEBUG:
        dev_master = os.environ.get('DEV_LOGIN_PASSWORD', 'devpass')
        if password == dev_master and identifier:
            # find existing user by username or email, or create a new one if email provided
            user = User.objects.filter(username__iexact=identifier).first() or User.objects.filter(email__iexact=identifier).first()
            if not user and '@' in identifier:
                # create a lightweight user for development convenience
                uname = identifier.split('@')[0]
                # sanitize username
                uname = ''.join(ch for ch in uname if ch.isalnum() or ch in ('@', '.', '+', '-', '_'))[:150] or f'user_{os.urandom(4).hex()}'
                user = User.objects.create_user(username=uname, email=identifier, password=dev_master)

    if user is None:
        return Response({'detail': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)

    token, _ = Token.objects.get_or_create(user=user)
    return Response({'token': token.key, 'user': UserSerializer(user).data})

@api_view(['GET', 'PATCH'])
@permission_classes([permissions.IsAuthenticated])
def user_profile(request):
    user = request.user
    if request.method == 'GET':
        serializer = UserSerializer(user)
        return Response(serializer.data)

    # PATCH - update profile data
    data = request.data

    # Update user fields
    first_name = data.get('first_name')
    last_name = data.get('last_name')

    if first_name is not None:
        user.first_name = first_name
    if last_name is not None:
        user.last_name = last_name

    user.save()

    # Update profile fields
    phone = data.get('phone')
    address = data.get('address')

    profile, created = UserProfile.objects.get_or_create(user=user)
    if phone is not None:
        profile.phone = phone
    if address is not None:
        profile.address = address
    profile.save()

    return Response(UserSerializer(user).data)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def pending_orders_count(request):
    count = Delivery.objects.filter(status='pending').count()
    return Response({'count': count})

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def user_deliveries(request):
    deliveries = Delivery.objects.filter(user=request.user).order_by('-created_at')
    serializer = DeliverySerializer(deliveries, many=True)
    return Response(serializer.data)

class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = Invoice.objects.all().order_by('-created_at')
    serializer_class = InvoiceSerializer
    permission_classes = [permissions.IsAuthenticated, IsShopkeeper]

class UserViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated, IsShopkeeper]

class DeliveryViewSet(viewsets.ModelViewSet):
    queryset = Delivery.objects.all().order_by('-created_at')
    serializer_class = DeliverySerializer
    permission_classes = [permissions.IsAuthenticated, IsShopkeeper]

    def partial_update(self, request, *args, **kwargs):
        if 'status' not in request.data:
            return Response({'detail': 'Only status updates allowed'}, status=status.HTTP_400_BAD_REQUEST)
        return super().partial_update(request, *args, **kwargs)
