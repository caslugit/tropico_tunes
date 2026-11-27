from datetime import date, timedelta
from decimal import Decimal

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import Cart, Coupon, Order, OrderItem, Payment, ProductVariant, Review, Shipment
from app.services.payment import SimulatedPaymentGateway
from app.services.shipping import SimulatedShippingService


orders_bp = Blueprint("orders", __name__)


def active_cart():
    return Cart.query.filter_by(user_id=current_user.id, active=True).first()


@orders_bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    cart = active_cart()
    if not cart or not cart.items:
        flash("Seu carrinho está vazio.", "info")
        return redirect(url_for("shop.catalog"))
    if not current_user.addresses:
        flash("Cadastre um endereço antes de continuar.", "info")
        return redirect(url_for("auth.profile"))

    address_id = request.form.get("address_id", current_user.addresses[0].id, type=int)
    address = next((a for a in current_user.addresses if a.id == address_id), current_user.addresses[0])
    shipping = SimulatedShippingService().quote(address.zip_code, cart.subtotal)
    coupon = None
    discount = Decimal("0.00")
    coupon_code = request.form.get("coupon", "").strip().upper()
    if coupon_code:
        coupon = Coupon.query.filter_by(code=coupon_code).first()
        if coupon and coupon.is_valid():
            discount = coupon.discount_for(cart.subtotal)
        else:
            coupon = None
            flash("Cupom inválido ou esgotado.", "error")
    total = cart.subtotal - discount + shipping.price

    if request.method == "POST" and request.form.get("action") == "finish":
        method = request.form.get("payment_method", "")
        result = SimulatedPaymentGateway().charge(method)
        if not result.approved:
            flash("Forma de pagamento inválida.", "error")
            return redirect(url_for("orders.checkout"))
        try:
            order = Order(
                user_id=current_user.id,
                address_text=address.formatted,
                status="pagamento aprovado",
                subtotal=cart.subtotal,
                discount=discount,
                shipping_cost=shipping.price,
                total=total,
            )
            db.session.add(order)
            db.session.flush()
            for item in cart.items:
                variant = item.variant
                result_stock = db.session.execute(
                    update(ProductVariant)
                    .where(ProductVariant.id == variant.id, ProductVariant.stock >= item.quantity)
                    .values(stock=ProductVariant.stock - item.quantity)
                )
                if result_stock.rowcount != 1:
                    raise ValueError(f"Estoque insuficiente para {variant.product.name}.")
                db.session.add(OrderItem(order_id=order.id, variant_id=variant.id, product_name=variant.product.name, size_name=variant.size.name, color_name=variant.color.name, quantity=item.quantity, unit_price=variant.product.price))
            installments = min(12, max(1, request.form.get("installments", 1, type=int)))
            db.session.add(Payment(order_id=order.id, method=method, status=result.status, transaction_reference=result.reference, installments=installments))
            db.session.add(Shipment(order_id=order.id, estimated_delivery=date.today() + timedelta(days=shipping.business_days)))
            if coupon:
                coupon.used_count += 1
            cart.active = False
            db.session.commit()
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
            return redirect(url_for("cart.view_cart"))
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Falha ao concluir checkout do cliente %s", current_user.id)
            flash("Não foi possível concluir o pedido. Nenhuma cobrança foi realizada.", "error")
            return redirect(url_for("orders.checkout"))
        current_app.logger.info("Pedido %s criado pelo cliente %s", order.number, current_user.id)
        flash("Pagamento aprovado e pedido confirmado!", "success")
        return redirect(url_for("orders.order_detail", order_id=order.id))

    return render_template("orders/checkout.html", cart=cart, address=address, shipping=shipping, coupon=coupon, discount=discount, total=total)


@orders_bp.get("/pedidos")
@login_required
def my_orders():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    return render_template("orders/list.html", orders=orders)


@orders_bp.get("/pedidos/<int:order_id>")
@login_required
def order_detail(order_id):
    order = Order.query.filter_by(id=order_id, user_id=current_user.id).first_or_404()
    product_ids = {item.variant.product_id for item in order.items}
    reviews = Review.query.filter(
        Review.user_id == current_user.id,
        Review.product_id.in_(product_ids),
    ).all() if product_ids else []
    return render_template(
        "orders/detail.html",
        order=order,
        reviews_by_product={review.product_id: review for review in reviews},
    )


@orders_bp.post("/pedidos/<int:order_id>/demonstracao/avancar")
@login_required
def advance_demo_order(order_id):
    order = Order.query.filter_by(id=order_id, user_id=current_user.id).first_or_404()
    stages = ["aguardando pagamento", "pagamento aprovado", "preparando pedido", "enviado", "entregue"]
    if order.status in stages[:-1]:
        order.status = stages[stages.index(order.status) + 1]
        if order.shipment:
            order.shipment.status = order.status
        db.session.commit()
    return jsonify(
        status=order.status,
        step=order.tracking_step,
        delivered=order.status == "entregue",
    )

