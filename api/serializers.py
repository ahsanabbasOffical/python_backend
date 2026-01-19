from rest_framework import serializers
from .models import Category, Product, Wishlist,ProductImage, Delivery, Invoice
from django.contrib.auth.models import User
from django.conf import settings

class UserSerializer(serializers.ModelSerializer):
    profile = serializers.SerializerMethodField()
    deliveries = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'first_name', 'last_name', 'profile', 'deliveries')

    def get_profile(self, obj):
        profile = getattr(obj, 'profile', None)
        if profile:
            return {'phone': profile.phone, 'address': profile.address}
        return {'phone': '', 'address': ''}

    def get_deliveries(self, obj):
        from .models import Delivery
        qs = Delivery.objects.filter(user=obj).order_by('-created_at')[:20]
        return DeliverySerializer(qs, many=True).data


class DeliverySerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)
    user_first_name = serializers.CharField(source='user.first_name', read_only=True)
    user_last_name = serializers.CharField(source='user.last_name', read_only=True)
    user_email = serializers.CharField(source='user.email', read_only=True)

    class Meta:
        from .models import Delivery
        model = Delivery
        fields = ('id', 'order_name', 'user_first_name', 'user_last_name', 'user_email', 'product', 'product_name', 'quantity', 'total_price', 'address_snapshot', 'status', 'created_at')

class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = '__all__'

class ProductImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ('id', 'image_url', 'alt_text')

    def get_image_url(self, obj):
        request = self.context.get('request')
        if obj.image and hasattr(obj.image, 'url'):
            return request.build_absolute_uri(obj.image.url) if request else obj.image.url
        return None

class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = ('id', 'name', 'slug', 'description', 'price', 'is_sold_by_weight', 'weight_in_grams', 'category', 'category_name', 'in_stock', 'is_featured', 'created_at', 'images')

class WishlistSerializer(serializers.ModelSerializer):
    product = ProductSerializer(read_only=True)

    class Meta:
        model = Wishlist
        fields = ('id', 'user', 'product', 'created_at', 'product')

# User Registration Serializer
class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)
    phone = serializers.CharField(write_only=True, required=True)
    address = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = User
        fields = ('username', 'email', 'password', 'password2', 'first_name', 'last_name', 'phone', 'address')

    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({"password": "Password fields didn't match."})
        return attrs

    def create(self, validated_data):
        phone = validated_data.pop('phone')
        address = validated_data.pop('address')
        validated_data.pop('password2')
        user = User.objects.create_user(**validated_data)
        from .models import UserProfile
        UserProfile.objects.create(user=user, phone=phone, address=address)
        return user


# Contact form serializer
class ContactSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    subject = serializers.CharField(max_length=255)
    message = serializers.CharField()


class CartItemSerializer(serializers.ModelSerializer):
    product = ProductSerializer(read_only=True)
    subtotal = serializers.SerializerMethodField()

    class Meta:
        from .models import CartItem
        model = CartItem
        fields = ('id', 'product', 'quantity', 'subtotal')

    def get_subtotal(self, obj):
        return obj.subtotal


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total_items = serializers.SerializerMethodField()
    total = serializers.SerializerMethodField()

    class Meta:
        from .models import Cart
        model = Cart
        fields = ('id', 'user', 'items', 'total_items', 'total', 'created_at', 'updated_at')

    def get_total_items(self, obj):
        return obj.total_items

    def get_total(self, obj):
        return obj.total_price


class InvoiceSerializer(serializers.ModelSerializer):
    deliveries = DeliverySerializer(many=True, read_only=True)
    user_first_name = serializers.CharField(source='user.first_name', read_only=True)
    user_last_name = serializers.CharField(source='user.last_name', read_only=True)

    class Meta:
        model = Invoice
        fields = ('id', 'invoice_number', 'deliveries', 'total_amount', 'customer_name', 'customer_email', 'customer_phone', 'customer_address', 'status', 'created_at', 'user_first_name', 'user_last_name')
