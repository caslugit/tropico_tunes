from app import create_app
from app.extensions import db
from decimal import Decimal

from app.models import Address, Category, Color, Order, OrderItem, Product, ProductVariant, Review, Size, User
from config import TestConfig


def test_home_loads():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        response = app.test_client().get("/")
        assert response.status_code == 200
        assert b"TR\xc3\x93PICO" in response.data


def test_admin_requires_login():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        response = app.test_client().get("/admin")
        assert response.status_code == 302
        assert "/login" in response.location


def test_registers_customer_account():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        response = app.test_client().post(
            "/cadastro",
            data={"name": "Cliente Teste", "email": "cliente@teste.com", "password": "Senha@123", "role": "customer"},
        )
        user = User.query.filter_by(email="cliente@teste.com").one()
        assert response.status_code == 302
        assert response.location == "/"
        assert user.role == "customer"


def test_public_registration_cannot_create_admin():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        response = app.test_client().post(
            "/cadastro",
            data={"name": "Admin Teste", "email": "admin@teste.com", "password": "Senha@123", "role": "admin"},
        )
        user = User.query.filter_by(email="admin@teste.com").one()
        assert response.status_code == 302
        assert response.location == "/"
        assert not user.is_admin


def test_order_tracking_step_follows_delivery_status():
    order = Order(status="pagamento aprovado")
    assert order.tracking_step == 1
    order.status = "preparando pedido"
    assert order.tracking_step == 2
    order.status = "enviado"
    assert order.tracking_step == 3
    order.status = "entregue"
    assert order.tracking_step == 4


def test_authenticated_header_has_logout_and_logout_ends_session():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        user = User(name="Cliente", email="logout@teste.com", role="customer")
        user.set_password("Senha@123")
        db.session.add(user)
        db.session.commit()

        client = app.test_client()
        client.post("/login", data={"email": user.email, "password": "Senha@123"})
        response = client.get("/")
        assert response.status_code == 200
        assert b"Sair da conta" in response.data

        response = client.post("/logout")
        assert response.status_code == 302
        assert response.location == "/"
        assert b"Sair da conta" not in client.get("/").data


def test_address_rejects_invalid_zip_code():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        user = User(name="Cliente", email="endereco@teste.com", role="customer")
        user.set_password("Senha@123")
        db.session.add(user)
        db.session.commit()

        client = app.test_client()
        client.post("/login", data={"email": user.email, "password": "Senha@123"})
        response = client.post("/perfil/endereco", data={
            "street": "Rua Teste", "number": "10", "neighborhood": "Centro",
            "city": "São Paulo", "state": "SP", "zip_code": "123",
        })
        assert response.status_code == 302
        assert len(user.addresses) == 0


def test_address_normalizes_zip_code_and_state():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        user = User(name="Cliente", email="cep@teste.com", role="customer")
        user.set_password("Senha@123")
        db.session.add(user)
        db.session.commit()

        client = app.test_client()
        client.post("/login", data={"email": user.email, "password": "Senha@123"})
        response = client.post("/perfil/endereco", data={
            "street": "Praça da Sé", "number": "1", "neighborhood": "Sé",
            "city": "São Paulo", "state": "sp", "zip_code": "01001000",
        })
        assert response.status_code == 302
        assert user.addresses[0].zip_code == "01001-000"
        assert user.addresses[0].state == "SP"


def test_customer_can_edit_and_delete_own_address():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        user = User(name="Cliente", email="editar@teste.com", role="customer")
        user.set_password("Senha@123")
        db.session.add(user)
        db.session.flush()
        address = Address(user_id=user.id, street="Rua Antiga", number="1", neighborhood="Centro", city="Recife", state="PE", zip_code="50000-000")
        db.session.add(address)
        db.session.commit()

        client = app.test_client()
        client.post("/login", data={"email": user.email, "password": "Senha@123"})
        response = client.post(f"/perfil/endereco/{address.id}/editar", data={
            "label": "Trabalho", "street": "Rua Nova", "number": "20", "neighborhood": "Boa Vista",
            "city": "Recife", "state": "pe", "zip_code": "50010000",
        })
        assert response.status_code == 302
        assert db.session.get(Address, address.id).street == "Rua Nova"
        assert db.session.get(Address, address.id).label == "Trabalho"

        response = client.post(f"/perfil/endereco/{address.id}/excluir")
        assert response.status_code == 302
        assert db.session.get(Address, address.id) is None


def create_purchased_product(user):
    category = Category(name="Camisetas", slug="camisetas")
    size = Size(name="M", sort_order=1)
    color = Color(name="Preto", hex_code="#000000")
    product = Product(
        name="Camiseta Teste",
        slug="camiseta-teste",
        description="Uma camiseta para testes.",
        price=Decimal("159.90"),
        category=category,
    )
    variant = ProductVariant(product=product, size=size, color=color, sku="CAM-TESTE-M", stock=5)
    order = Order(
        user_id=user.id,
        address_text="Rua Teste, 10",
        status="entregue",
        subtotal=product.price,
        discount=Decimal("0.00"),
        shipping_cost=Decimal("0.00"),
        total=product.price,
    )
    db.session.add_all([product, variant, order])
    db.session.flush()
    db.session.add(OrderItem(
        order_id=order.id,
        variant_id=variant.id,
        product_name=product.name,
        size_name=size.name,
        color_name=color.name,
        quantity=1,
        unit_price=product.price,
    ))
    db.session.commit()
    return product


def test_customer_can_publish_and_update_review_for_purchased_product():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        user = User(name="Cliente", email="avaliacao@teste.com", role="customer")
        user.set_password("Senha@123")
        db.session.add(user)
        db.session.commit()
        product = create_purchased_product(user)

        client = app.test_client()
        client.post("/login", data={"email": user.email, "password": "Senha@123"})
        product_page = client.get(f"/produto/{product.slug}")
        assert product_page.status_code == 200
        assert b"Avalie sua compra" in product_page.data

        order = Order.query.filter_by(user_id=user.id).one()
        order_page = client.get(f"/pedidos/{order.id}").get_data(as_text=True)
        assert "Chegou a hora de avaliar" in order_page

        response = client.post(
            f"/produto/{product.slug}/avaliacao",
            data={"rating": "5", "comment": "Qualidade excelente e ótimo caimento."},
            follow_redirects=True,
        )
        assert response.status_code == 200
        assert "Sua avaliação foi publicada." in response.get_data(as_text=True)
        assert "avaliaÃ" not in response.get_data(as_text=True)
        assert Review.query.one().rating == 5
        assert product.average_rating == 5
        assert "Qualidade excelente" in client.get(f"/produto/{product.slug}").get_data(as_text=True)

        client.post(
            f"/produto/{product.slug}/avaliacao",
            data={"rating": "4", "comment": "Muito boa, mas o tamanho ficou um pouco amplo."},
        )
        assert Review.query.count() == 1
        assert Review.query.one().rating == 4


def test_review_is_locked_until_order_is_delivered():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        user = User(name="Cliente", email="aguardando@teste.com", role="customer")
        user.set_password("Senha@123")
        db.session.add(user)
        db.session.commit()
        product = create_purchased_product(user)
        order = Order.query.filter_by(user_id=user.id).one()
        order.status = "enviado"
        db.session.commit()

        client = app.test_client()
        client.post("/login", data={"email": user.email, "password": "Senha@123"})
        product_page = client.get(f"/produto/{product.slug}").get_data(as_text=True)
        assert "Avalie sua compra" not in product_page
        assert "for entregue" in product_page

        response = client.post(
            f"/produto/{product.slug}/avaliacao",
            data={"rating": "5", "comment": "Ainda não deveria ser publicada."},
        )
        assert response.status_code == 302
        assert Review.query.count() == 0

        progress = client.post(f"/pedidos/{order.id}/demonstracao/avancar")
        assert progress.status_code == 200
        assert progress.get_json()["delivered"] is True
        assert db.session.get(Order, order.id).status == "entregue"
        assert "Chegou a hora de avaliar" in client.get(f"/pedidos/{order.id}").get_data(as_text=True)


def test_review_requires_a_verified_purchase():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        user = User(name="Cliente", email="semcompra@teste.com", role="customer")
        user.set_password("Senha@123")
        category = Category(name="Acessórios", slug="acessorios")
        product = Product(name="Gorro", slug="gorro", description="Gorro teste.", price=Decimal("99.90"), category=category)
        db.session.add_all([user, product])
        db.session.commit()

        client = app.test_client()
        client.post("/login", data={"email": user.email, "password": "Senha@123"})
        response = client.post(
            f"/produto/{product.slug}/avaliacao",
            data={"rating": "5", "comment": "Eu gostei bastante deste produto."},
        )
        assert response.status_code == 302
        assert Review.query.count() == 0

