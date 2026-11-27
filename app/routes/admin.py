from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from sqlalchemy import func, or_

from app.extensions import db
from app.models import Category, Color, Coupon, Order, OrderItem, Product, ProductImage, ProductVariant, Size, User
from app.utils.decorators import admin_required


admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
ORDER_STATUSES = ["aguardando pagamento", "pagamento aprovado", "preparando pedido", "enviado", "entregue", "cancelado"]


@admin_bp.get("")
@admin_required
def dashboard():
    revenue = db.session.query(func.coalesce(func.sum(Order.total), 0)).filter(Order.status != "cancelado").scalar()
    stats = {
        "products": Product.query.count(),
        "low_stock": ProductVariant.query.filter(ProductVariant.stock <= 5).count(),
        "orders": Order.query.count(),
        "pending": Order.query.filter(Order.status.in_(["aguardando pagamento", "pagamento aprovado"])).count(),
        "customers": User.query.filter_by(role="customer").count(),
        "revenue": revenue,
    }
    recent = Order.query.order_by(Order.created_at.desc()).limit(8).all()
    status_data = db.session.query(Order.status, func.count(Order.id)).group_by(Order.status).all()
    return render_template("admin/dashboard.html", stats=stats, recent=recent, status_data=status_data)


@admin_bp.get("/produtos")
@admin_required
def products():
    return render_template("admin/products.html", products=Product.query.order_by(Product.created_at.desc()).all())


@admin_bp.route("/produtos/novo", methods=["GET", "POST"])
@admin_required
def new_product():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        slug = request.form.get("slug", "").strip().lower()
        category = db.session.get(Category, request.form.get("category_id", type=int))
        description = request.form.get("description", "").strip()
        try:
            price = Decimal(request.form.get("price", "0"))
        except InvalidOperation:
            price = Decimal("-1")
        if not name or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or not category or not description or price <= 0:
            flash("Nome, slug e categoria são obrigatórios.", "error")
        elif Product.query.filter_by(slug=slug).first():
            flash("Este slug já está em uso.", "error")
        else:
            product = Product(name=name, slug=slug, description=description, price=price, category_id=category.id, featured=bool(request.form.get("featured")))
            db.session.add(product)
            image_url = request.form.get("image_url", "").strip()
            if image_url:
                product.images.append(ProductImage(url=image_url, alt_text=name))
            db.session.flush()
            _create_variants(product)
            db.session.commit()
            current_app.logger.info("Produto %s criado pelo administrador %s", product.id, request.remote_addr)
            flash("Produto e variantes criados.", "success")
            return redirect(url_for("admin.products"))
    return render_template("admin/product_form.html", categories=Category.query.all(), product=None)


def _create_variants(product):
    size_names = [value.strip() for value in request.form.get("sizes", "P,M,G,GG").split(",") if value.strip()]
    color_names = [value.strip() for value in request.form.get("colors", "Preto").split(",") if value.strip()]
    initial_stock = max(0, request.form.get("initial_stock", 0, type=int))
    for size_index, size_name in enumerate(size_names[:12]):
        size = Size.query.filter_by(name=size_name).first()
        if not size:
            size = Size(name=size_name[:20], sort_order=100 + size_index)
            db.session.add(size)
            db.session.flush()
        for color_name in color_names[:12]:
            color = Color.query.filter_by(name=color_name).first()
            if not color:
                color = Color(name=color_name[:50], hex_code="#171717")
                db.session.add(color)
                db.session.flush()
            sku = f"TRP-{product.id}-{size.id}-{color.id}"
            product.variants.append(ProductVariant(size_id=size.id, color_id=color.id, sku=sku, stock=initial_stock))


@admin_bp.route("/produtos/<int:product_id>/editar", methods=["GET", "POST"])
@admin_required
def edit_product(product_id):
    product = db.get_or_404(Product, product_id)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        category = db.session.get(Category, request.form.get("category_id", type=int))
        try:
            price = Decimal(request.form.get("price", "0"))
        except InvalidOperation:
            price = Decimal("-1")
        if not name or not description or not category or price <= 0:
            flash("Revise os dados obrigatórios do produto.", "error")
        else:
            product.name = name
            product.description = description
            product.price = price
            product.category_id = category.id
            product.featured = bool(request.form.get("featured"))
            image_url = request.form.get("image_url", "").strip()
            if image_url:
                if product.images:
                    product.images[0].url = image_url
                    product.images[0].alt_text = name
                else:
                    product.images.append(ProductImage(url=image_url, alt_text=name))
            db.session.commit()
            flash("Produto atualizado.", "success")
            return redirect(url_for("admin.products"))
    return render_template("admin/product_form.html", categories=Category.query.all(), product=product)


@admin_bp.post("/produtos/<int:product_id>/status")
@admin_required
def toggle_product(product_id):
    product = db.get_or_404(Product, product_id)
    product.active = not product.active
    db.session.commit()
    flash("Status do produto atualizado.", "success")
    return redirect(url_for("admin.products"))


@admin_bp.get("/estoque")
@admin_required
def inventory():
    variants = ProductVariant.query.join(Product).order_by(Product.name, ProductVariant.stock).all()
    return render_template("admin/inventory.html", variants=variants)


@admin_bp.post("/estoque/<int:variant_id>")
@admin_required
def update_inventory(variant_id):
    variant = db.get_or_404(ProductVariant, variant_id)
    stock = request.form.get("stock", type=int)
    if stock is None or stock < 0:
        flash("Informe uma quantidade válida.", "error")
    else:
        variant.stock = stock
        db.session.commit()
        flash("Estoque atualizado.", "success")
    return redirect(url_for("admin.inventory"))


@admin_bp.get("/pedidos")
@admin_required
def orders():
    query = Order.query.join(User)
    status = request.args.get("status", "").strip()
    search = request.args.get("q", "").strip()
    if status in ORDER_STATUSES:
        query = query.filter(Order.status == status)
    if search:
        filters = [User.name.ilike(f"%{search}%"), User.email.ilike(f"%{search}%")]
        if search.upper().startswith("TRP-") and search[4:].isdigit():
            filters.append(Order.id == int(search[4:]))
        query = query.filter(or_(*filters))
    return render_template("admin/orders.html", orders=query.order_by(Order.created_at.desc()).all(), statuses=ORDER_STATUSES, selected_status=status, search=search)


@admin_bp.post("/pedidos/<int:order_id>/status")
@admin_required
def update_order(order_id):
    order = db.get_or_404(Order, order_id)
    status = request.form.get("status")
    if order.status == "cancelado" and status != "cancelado":
        flash("Um pedido cancelado não pode ser reaberto.", "error")
    elif status in ORDER_STATUSES:
        if status == "cancelado" and order.status != "cancelado":
            for item in order.items:
                item.variant.stock += item.quantity
        order.status = status
        if order.shipment:
            order.shipment.status = status
            tracking_code = request.form.get("tracking_code", "").strip()
            if tracking_code:
                order.shipment.tracking_code = tracking_code[:100]
        db.session.commit()
        current_app.logger.info("Pedido %s alterado para %s", order.number, status)
        flash("Pedido atualizado.", "success")
    return redirect(url_for("admin.orders"))


@admin_bp.get("/clientes")
@admin_required
def customers():
    return render_template("admin/customers.html", customers=User.query.filter_by(role="customer").order_by(User.created_at.desc()).all())


@admin_bp.get("/cupons")
@admin_required
def coupons():
    return render_template("admin/coupons.html", coupons=Coupon.query.all())


@admin_bp.post("/cupons/novo")
@admin_required
def new_coupon():
    code = request.form.get("code", "").strip().upper()
    try:
        value = Decimal(request.form.get("value", "0"))
    except InvalidOperation:
        value = Decimal("-1")
    discount_type = request.form.get("discount_type", "percent")
    coupon_fields, fields_error = _coupon_fields()
    if not re.fullmatch(r"[A-Z0-9_-]{3,40}", code) or value <= 0 or discount_type not in {"percent", "fixed"} or fields_error:
        flash("Informe um código e desconto válidos.", "error")
    elif Coupon.query.filter_by(code=code).first():
        flash("Este código já existe.", "error")
    else:
        coupon = Coupon(code=code, value=value, discount_type=discount_type)
        _update_coupon_fields(coupon, coupon_fields)
        db.session.add(coupon)
        db.session.commit()
        flash("Cupom criado.", "success")
    return redirect(url_for("admin.coupons"))


def _coupon_fields():
    max_uses = request.form.get("max_uses", type=int)
    valid_until = request.form.get("valid_until", "").strip()
    try:
        parsed_date = datetime.fromisoformat(valid_until) if valid_until else None
    except ValueError:
        return None, True
    if max_uses is not None and max_uses < 1:
        return None, True
    return {"active": bool(request.form.get("active")), "max_uses": max_uses, "valid_until": parsed_date}, False


def _update_coupon_fields(coupon, fields):
    for field, value in fields.items():
        setattr(coupon, field, value)


@admin_bp.post("/cupons/<int:coupon_id>/editar")
@admin_required
def edit_coupon(coupon_id):
    coupon = db.get_or_404(Coupon, coupon_id)
    try:
        value = Decimal(request.form.get("value", "0"))
    except InvalidOperation:
        value = Decimal("-1")
    discount_type = request.form.get("discount_type", "percent")
    coupon_fields, fields_error = _coupon_fields()
    if value <= 0 or discount_type not in {"percent", "fixed"} or fields_error:
        flash("Informe um desconto válido.", "error")
    else:
        coupon.value = value
        coupon.discount_type = discount_type
        _update_coupon_fields(coupon, coupon_fields)
        db.session.commit()
        flash("Cupom atualizado.", "success")
    return redirect(url_for("admin.coupons"))


@admin_bp.post("/cupons/<int:coupon_id>/excluir")
@admin_required
def delete_coupon(coupon_id):
    coupon = db.get_or_404(Coupon, coupon_id)
    if coupon.used_count:
        coupon.active = False
        flash("Cupom já utilizado: ele foi desativado para preservar o histórico.", "info")
    else:
        db.session.delete(coupon)
        flash("Cupom excluído.", "info")
    db.session.commit()
    return redirect(url_for("admin.coupons"))


@admin_bp.get("/relatorios")
@admin_required
def reports():
    inventory = db.session.query(Product.name, func.coalesce(func.sum(ProductVariant.stock), 0).label("stock")).join(ProductVariant).group_by(Product.id).order_by(func.sum(ProductVariant.stock)).all()
    best_sellers = db.session.query(OrderItem.product_name, func.sum(OrderItem.quantity).label("units"), func.sum(OrderItem.quantity * OrderItem.unit_price).label("revenue")).join(Order).filter(Order.status != "cancelado").group_by(OrderItem.product_name).order_by(func.sum(OrderItem.quantity).desc()).limit(10).all()
    sales = db.session.query(func.count(Order.id), func.coalesce(func.sum(Order.total), 0)).filter(Order.status != "cancelado").one()
    return render_template("admin/reports.html", inventory=inventory, best_sellers=best_sellers, sales=sales)

