from datetime import datetime
from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from app.database import Base


class TimestampMixin:
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    phone = Column(String(20), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, index=True)
    active = Column(Boolean, default=True, nullable=False)
    customer = relationship("Customer", back_populates="user", uselist=False)
    delivery_boy = relationship("DeliveryBoy", back_populates="user", uselist=False)


class DeliveryBoy(Base, TimestampMixin):
    __tablename__ = "delivery_boys"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    area = Column(String(120))
    user = relationship("User", back_populates="delivery_boy")
    customers = relationship("Customer", back_populates="delivery_boy")


class Customer(Base, TimestampMixin):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    address = Column(Text, nullable=False)
    area = Column(String(120), nullable=False)
    landmark = Column(String(120))
    active = Column(Boolean, default=True, nullable=False)
    delivery_charge = Column(Float, default=70.0, nullable=False)
    delivery_boy_id = Column(Integer, ForeignKey("delivery_boys.id"))
    user = relationship("User", back_populates="customer")
    delivery_boy = relationship("DeliveryBoy", back_populates="customers")
    subscriptions = relationship("Subscription", back_populates="customer")
    orders = relationship("Order", back_populates="customer")
    pauses = relationship("DeliveryPause", back_populates="customer")
    deliveries = relationship("Delivery", back_populates="customer")
    bills = relationship("MonthlyBill", back_populates="customer")


class ProductCategory(Base, TimestampMixin):
    __tablename__ = "product_categories"
    id = Column(Integer, primary_key=True)
    name = Column(String(80), unique=True, nullable=False)
    products = relationship("Product", back_populates="category")


class Product(Base, TimestampMixin):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    description = Column(Text)
    category_id = Column(Integer, ForeignKey("product_categories.id"), nullable=False)
    price = Column(Float, nullable=False)
    unit = Column(String(30), nullable=False)
    packet_size = Column(String(30))
    image_path = Column(String(255))
    active = Column(Boolean, default=True, nullable=False)
    stock = Column(Float, default=0)
    category = relationship("ProductCategory", back_populates="products")


class Subscription(Base, TimestampMixin):
    __tablename__ = "subscriptions"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    customer = relationship("Customer", back_populates="subscriptions")
    items = relationship("SubscriptionItem", back_populates="subscription", cascade="all, delete-orphan")


class SubscriptionItem(Base):
    __tablename__ = "subscription_items"
    id = Column(Integer, primary_key=True)
    subscription_id = Column(Integer, ForeignKey("subscriptions.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Float, nullable=False)
    subscription = relationship("Subscription", back_populates="items")
    product = relationship("Product")


class Order(Base, TimestampMixin):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    delivery_date = Column(Date, nullable=False, index=True)
    status = Column(String(30), default="locked", nullable=False)
    locked_at = Column(DateTime)
    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("customer_id", "delivery_date", name="uq_customer_delivery_date"),)


class OrderItem(Base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Float, nullable=False)
    price_snapshot = Column(Float, nullable=False)
    order = relationship("Order", back_populates="items")
    product = relationship("Product")


class AdditionalRequest(Base, TimestampMixin):
    __tablename__ = "additional_requests"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    delivery_date = Column(Date, nullable=False)
    text = Column(Text, nullable=False)
    recurring = Column(Boolean, default=False, nullable=False)
    special_instructions = Column(Text)


class DeliveryPause(Base, TimestampMixin):
    __tablename__ = "delivery_pauses"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    reason = Column(Text)
    status = Column(String(20), default="pending", nullable=False)
    customer = relationship("Customer", back_populates="pauses")


class Delivery(Base, TimestampMixin):
    __tablename__ = "deliveries"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    delivery_boy_id = Column(Integer, ForeignKey("delivery_boys.id"), nullable=False)
    delivery_date = Column(Date, nullable=False, index=True)
    status = Column(String(20), default="pending", nullable=False)
    completed_at = Column(DateTime)
    customer = relationship("Customer", back_populates="deliveries")
    delivery_boy = relationship("DeliveryBoy")
    items = relationship("DeliveryItem", back_populates="delivery", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("customer_id", "delivery_date", name="uq_customer_delivery_record"),)


class DeliveryItem(Base):
    __tablename__ = "delivery_items"
    id = Column(Integer, primary_key=True)
    delivery_id = Column(Integer, ForeignKey("deliveries.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    ordered_quantity = Column(Float, nullable=False)
    delivered_quantity = Column(Float, default=0, nullable=False)
    price_snapshot = Column(Float, nullable=False)
    delivery = relationship("Delivery", back_populates="items")
    product = relationship("Product")


class MonthlyBill(Base, TimestampMixin):
    __tablename__ = "monthly_bills"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    month = Column(String(7), nullable=False, index=True)
    milk_amount = Column(Float, default=0, nullable=False)
    additional_amount = Column(Float, default=0, nullable=False)
    delivery_charge = Column(Float, default=0, nullable=False)
    total = Column(Float, default=0, nullable=False)
    status = Column(String(20), default="pending", nullable=False)
    paid_at = Column(DateTime)
    payment_reference = Column(String(120))
    finalized = Column(Boolean, default=False, nullable=False)
    customer = relationship("Customer", back_populates="bills")
    items = relationship("BillItem", back_populates="bill", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("customer_id", "month", name="uq_customer_month"),)


class BillItem(Base):
    __tablename__ = "bill_items"
    id = Column(Integer, primary_key=True)
    bill_id = Column(Integer, ForeignKey("monthly_bills.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Float, nullable=False)
    price_snapshot = Column(Float, nullable=False)
    amount = Column(Float, nullable=False)
    bill = relationship("MonthlyBill", back_populates="items")
    product = relationship("Product")


class StoreSetting(Base, TimestampMixin):
    __tablename__ = "store_settings"
    id = Column(Integer, primary_key=True)
    key = Column(String(120), unique=True, nullable=False)
    value = Column(Text, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    actor_id = Column(Integer, ForeignKey("users.id"))
    action = Column(String(120), nullable=False)
    entity = Column(String(80))
    entity_id = Column(Integer)
    details = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
