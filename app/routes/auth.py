import re

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from email_validator import EmailNotValidError, validate_email

from app.extensions import db
from app.models import Address, User


auth_bp = Blueprint("auth", __name__)


def _normalized_email(value):
    try:
        return validate_email(value.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return None


def _valid_password(password):
    return (
        len(password) >= 8
        and any(char.isupper() for char in password)
        and any(char.islower() for char in password)
        and any(char.isdigit() for char in password)
    )


def _safe_next(target):
    return target if target and target.startswith("/") and not target.startswith("//") else None


def _address_values():
    required = ["street", "number", "neighborhood", "city", "state", "zip_code"]
    values = {field: request.form.get(field, "").strip() for field in required}
    zip_digits = re.sub(r"\D", "", values["zip_code"])
    if any(not values[field] for field in required):
        return None, "Preencha todos os campos obrigatórios do endereço."
    if len(zip_digits) != 8 or not re.fullmatch(r"[A-Za-z]{2}", values["state"]):
        return None, "Informe um CEP e uma UF válidos."
    values["zip_code"] = f"{zip_digits[:5]}-{zip_digits[5:]}"
    values["state"] = values["state"].upper()
    values["label"] = request.form.get("label", "Principal").strip()[:50] or "Principal"
    values["complement"] = request.form.get("complement", "").strip()
    return values, None


@auth_bp.route("/cadastro", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("shop.home"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = _normalized_email(request.form.get("email", ""))
        password = request.form.get("password", "")
        if len(name) < 2 or not email or not _valid_password(password):
            flash("Informe nome, e-mail válido e senha com 8 caracteres, maiúscula, minúscula e número.", "error")
        elif User.query.filter_by(email=email).first():
            flash("Este e-mail já está cadastrado.", "error")
        else:
            user = User(name=name, email=email, phone=request.form.get("phone", "").strip(), role="customer")
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Bem-vindo à TRÓPICO!", "success")
            return redirect(url_for("shop.home"))
    return render_template("auth/register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("shop.home"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user, remember=bool(request.form.get("remember")))
            return redirect(_safe_next(request.args.get("next")) or url_for("shop.home"))
        flash("E-mail ou senha inválidos.", "error")
    return render_template("auth/login.html")


@auth_bp.post("/logout")
@login_required
def logout():
    logout_user()
    flash("Você saiu da sua conta.", "info")
    return redirect(url_for("shop.home"))


@auth_bp.route("/recuperar-senha", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        flash("Se o e-mail estiver cadastrado, enviaremos as instruções de recuperação.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot.html")


@auth_bp.route("/perfil", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        current_user.name = request.form.get("name", "").strip() or current_user.name
        current_user.phone = request.form.get("phone", "").strip()
        db.session.commit()
        flash("Perfil atualizado.", "success")
        return redirect(url_for("auth.profile"))
    return render_template("auth/profile.html")


@auth_bp.post("/perfil/endereco")
@login_required
def add_address():
    values, error = _address_values()
    if error:
        flash(error, "error")
    else:
        address = Address(user_id=current_user.id, **values)
        db.session.add(address)
        db.session.commit()
        flash("Endereço adicionado.", "success")
    return redirect(url_for("auth.profile"))


@auth_bp.post("/perfil/endereco/<int:address_id>/editar")
@login_required
def edit_address(address_id):
    address = Address.query.filter_by(id=address_id, user_id=current_user.id).first_or_404()
    values, error = _address_values()
    if error:
        flash(error, "error")
    else:
        for field, value in values.items():
            setattr(address, field, value)
        db.session.commit()
        flash("Endereço atualizado.", "success")
    return redirect(url_for("auth.profile"))


@auth_bp.post("/perfil/endereco/<int:address_id>/excluir")
@login_required
def delete_address(address_id):
    address = Address.query.filter_by(id=address_id, user_id=current_user.id).first_or_404()
    db.session.delete(address)
    db.session.commit()
    flash("Endereço excluído.", "info")
    return redirect(url_for("auth.profile"))

