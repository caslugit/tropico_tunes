from app import create_app
from app.extensions import db
from app.models import Order, User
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


def test_registers_admin_and_redirects_to_panel():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        response = app.test_client().post(
            "/cadastro",
            data={"name": "Admin Teste", "email": "admin@teste.com", "password": "Senha@123", "role": "admin"},
        )
        user = User.query.filter_by(email="admin@teste.com").one()
        assert response.status_code == 302
        assert response.location == "/admin"
        assert user.is_admin


def test_order_tracking_step_follows_delivery_status():
    order = Order(status="pagamento aprovado")
    assert order.tracking_step == 1
    order.status = "enviado"
    assert order.tracking_step == 2
    order.status = "entregue"
    assert order.tracking_step == 3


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

