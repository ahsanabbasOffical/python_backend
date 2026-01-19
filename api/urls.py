from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'categories', views.CategoryViewSet)
router.register(r'products', views.ProductViewSet)
router.register(r'wishlist', views.WishlistViewSet, basename='wishlist')
router.register(r'cart', views.CartViewSet, basename='cart')
router.register(r'invoices', views.InvoiceViewSet)
router.register(r'deliveries', views.DeliveryViewSet)
router.register(r'users', views.UserViewSet)

urlpatterns = [
    path('', views.home_data, name='home-data'),
    path('contact/', views.contact_view, name='contact'),
    path('auth/register/', views.register, name='register'),
    path('auth/login/', views.login_view, name='login'),
    path('auth/profile/', views.user_profile, name='user-profile'),
    path('pending-orders-count/', views.pending_orders_count, name='pending-orders-count'),
    path('user-deliveries/', views.user_deliveries, name='user-deliveries'),
    path('', include(router.urls)),
]
