from sqlalchemy import or_
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.models import Category, Color, Order, OrderItem, Product, ProductVariant, Review, Size


shop_bp = Blueprint("shop", __name__)


@shop_bp.get("/")
def home():
    featured = Product.query.filter_by(active=True, featured=True).limit(4).all()
    newest = Product.query.filter_by(active=True).order_by(Product.created_at.desc()).limit(4).all()
    return render_template("shop/home.html", featured=featured, newest=newest, categories=Category.query.all())


@shop_bp.get("/produtos")
def catalog():
    query = Product.query.filter_by(active=True)
    search = request.args.get("q", "").strip()
    category = request.args.get("categoria", "").strip()
    color = request.args.get("cor", "", type=str).strip()
    size = request.args.get("tamanho", "", type=str).strip()
    min_price = request.args.get("preco_min", type=float)
    max_price = request.args.get("preco_max", type=float)
    if search:
        query = query.filter(or_(Product.name.ilike(f"%{search}%"), Product.description.ilike(f"%{search}%")))
    if category:
        query = query.join(Category).filter(Category.slug == category)
    if min_price is not None:
        query = query.filter(Product.price >= min_price)
    if max_price is not None:
        query = query.filter(Product.price <= max_price)
    if color or size:
        query = query.join(ProductVariant)
        if color:
            query = query.join(Color).filter(Color.name == color)
        if size:
            query = query.join(Size).filter(Size.name == size)
        query = query.filter(ProductVariant.stock > 0).distinct()
    order = request.args.get("ordem", "recentes")
    if order == "menor-preco":
        query = query.order_by(Product.price.asc())
    elif order == "maior-preco":
        query = query.order_by(Product.price.desc())
    else:
        query = query.order_by(Product.created_at.desc())
    return render_template("shop/catalog.html", products=query.all(), categories=Category.query.all(), colors=Color.query.order_by(Color.name).all(), sizes=Size.query.order_by(Size.sort_order).all(), search=search, selected_category=category, selected_color=color, selected_size=size, min_price=min_price, max_price=max_price, order=order)


@shop_bp.get("/produto/<slug>")
def product_detail(slug):
    product = Product.query.filter_by(slug=slug, active=True).first_or_404()
    related = Product.query.filter(Product.category_id == product.category_id, Product.id != product.id, Product.active.is_(True)).limit(4).all()
    current_review = None
    can_review = False
    if current_user.is_authenticated:
        current_review = Review.query.filter_by(user_id=current_user.id, product_id=product.id).first()
        can_review = _customer_received_product(current_user.id, product.id)
    return render_template(
        "shop/product.html",
        product=product,
        related=related,
        current_review=current_review,
        can_review=can_review,
    )


@shop_bp.post("/produto/<slug>/avaliacao")
def save_review(slug):
    product = Product.query.filter_by(slug=slug, active=True).first_or_404()
    if not current_user.is_authenticated:
        flash("Entre na sua conta para avaliar este produto.", "info")
        return redirect(url_for("auth.login", next=url_for("shop.product_detail", slug=slug)))
    if not _customer_received_product(current_user.id, product.id):
        flash("A avaliação é liberada depois que o pedido for entregue.", "error")
        return _review_redirect(slug)

    rating = request.form.get("rating", type=int)
    comment = request.form.get("comment", "").strip()
    if rating not in range(1, 6):
        flash("Escolha uma nota de 1 a 5 estrelas.", "error")
    elif not 10 <= len(comment) <= 1000:
        flash("Conte sua experiÃªncia em um comentÃ¡rio de 10 a 1000 caracteres.", "error")
    else:
        review = Review.query.filter_by(user_id=current_user.id, product_id=product.id).first()
        if review is None:
            review = Review(user_id=current_user.id, product_id=product.id)
            db.session.add(review)
        review.rating = rating
        review.comment = comment
        db.session.commit()
        flash("Sua avaliaÃ§Ã£o foi publicada.", "success")
    return _review_redirect(slug)


def _review_redirect(slug):
    return_to = request.form.get("return_to", "")
    if return_to.startswith("/") and not return_to.startswith("//"):
        return redirect(return_to)
    return redirect(url_for("shop.product_detail", slug=slug, _anchor="avaliacoes"))


def _customer_received_product(user_id, product_id):
    return (
        db.session.query(OrderItem.id)
        .join(Order, Order.id == OrderItem.order_id)
        .join(ProductVariant, ProductVariant.id == OrderItem.variant_id)
        .filter(
            Order.user_id == user_id,
            Order.status == "entregue",
            ProductVariant.product_id == product_id,
        )
        .first()
        is not None
    )

