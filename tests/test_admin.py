import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app import create_app
from app.extensions import db
from app.models import Category, Color, Coupon, Order, OrderItem, Product, ProductVariant, Size, User
from config import TestConfig


class AdminFlowsTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        self.admin = User(name="Admin", email="admin@teste.com", role="admin")
        self.admin.set_password("Admin@123")
        self.customer = User(name="Cliente", email="cliente@teste.com", role="customer")
        self.customer.set_password("Cliente@123")
        category = Category(name="Camisetas", slug="camisetas")
        size = Size(name="M", sort_order=1)
        color = Color(name="Preto", hex_code="#171717")
        self.product = Product(name="Camiseta", slug="camiseta", description="Produto de teste.", price=Decimal("100.00"), category=category)
        self.variant = ProductVariant(product=self.product, size=size, color=color, sku="TESTE-M-PRETO", stock=5)
        db.session.add_all([self.admin, self.customer, self.product, self.variant])
        db.session.commit()

        self.client = self.app.test_client()
        self.client.post("/login", data={"email": self.admin.email, "password": "Admin@123"})

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_admin_pages_render(self):
        for path in ["/admin", "/admin/produtos", "/admin/produtos/novo", "/admin/estoque", "/admin/pedidos", "/admin/clientes", "/admin/cupons", "/admin/relatorios"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_admin_creates_product_with_variants(self):
        response = self.client.post("/admin/produtos/novo", data={
            "name": "Moletom Novo", "slug": "moletom-novo", "description": "Moletom de teste.",
            "price": "249.90", "category_id": self.product.category_id, "sizes": "P,M",
            "colors": "Preto,Areia", "initial_stock": "3", "image_url": "/static/teste.jpg",
        })
        self.assertEqual(response.status_code, 302)
        product = Product.query.filter_by(slug="moletom-novo").one()
        self.assertEqual(len(product.variants), 4)
        self.assertEqual(product.stock, 12)

    def test_cancelled_order_restocks_only_once(self):
        order = Order(user_id=self.customer.id, address_text="Rua Teste, 1", status="enviado", subtotal=100, discount=0, shipping_cost=0, total=100)
        db.session.add(order)
        db.session.flush()
        db.session.add(OrderItem(order_id=order.id, variant_id=self.variant.id, product_name=self.product.name, size_name="M", color_name="Preto", quantity=2, unit_price=100))
        db.session.commit()

        self.client.post(f"/admin/pedidos/{order.id}/status", data={"status": "cancelado"})
        self.assertEqual(self.variant.stock, 7)
        self.client.post(f"/admin/pedidos/{order.id}/status", data={"status": "cancelado"})
        self.assertEqual(self.variant.stock, 7)

    def test_coupon_validity_considers_expiration_and_limit(self):
        valid = Coupon(code="VALIDO", value=10, active=True, max_uses=2, used_count=1, valid_until=datetime.now(timezone.utc) + timedelta(days=1))
        expired = Coupon(code="EXPIRADO", value=10, active=True, valid_until=datetime.now(timezone.utc) - timedelta(days=1))
        exhausted = Coupon(code="ESGOTADO", value=10, active=True, max_uses=1, used_count=1)
        self.assertTrue(valid.is_valid())
        self.assertFalse(expired.is_valid())
        self.assertFalse(exhausted.is_valid())


if __name__ == "__main__":
    unittest.main()
