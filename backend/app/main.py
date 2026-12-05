from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from apscheduler.schedulers.background import BackgroundScheduler

from app.config import (
    CORS_ORIGINS, DEFAULT_ADMIN_PASSWORD, INITIAL_ADMIN_NAME, INITIAL_ADMIN_PASSWORD,
    INITIAL_ADMIN_PHONE, IS_PRODUCTION, UPLOAD_DIR,
)
from app.database import Base, engine, SessionLocal, get_db
from app.models import (
    User, Customer, DeliveryBoy, ProductCategory, Product, Subscription,
    SubscriptionItem, Order, OrderItem, AdditionalRequest, DeliveryPause,
    Delivery, DeliveryItem, MonthlyBill, BillItem, StoreSetting, AuditLog,
)
from app.auth import hash_password, verify_password, create_token, current_user, require_role

IST = ZoneInfo("Asia/Kolkata")
UPLOAD_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Srinivasa General Store API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


# Pydantic request models
class LoginInput(BaseModel):
    phone: str
    password: str


class PasswordChangeInput(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class PhoneChangeInput(BaseModel):
    current_password: str
    new_phone: str = Field(min_length=7, max_length=20)


class ProductInput(BaseModel):
    name: str
    description: Optional[str] = None
    category_id: int
    price: float = Field(gt=0)
    unit: str
    packet_size: Optional[str] = None
    active: bool = True
    stock: float = Field(default=0, ge=0)


class CustomerInput(BaseModel):
    name: str
    phone: str
    password: str
    address: str
    area: str
    landmark: Optional[str] = None
    delivery_boy_id: Optional[int] = None
    delivery_charge: float = Field(default=70, ge=0)


class OrderAssignmentInput(BaseModel):
    customer_id: int
    delivery_date: date
    delivery_boy_id: int


class PublicCustomerRegistration(BaseModel):
    name: str
    phone: str
    password: str = Field(min_length=6)
    address: str
    area: str
    landmark: Optional[str] = None


class SubscriptionInput(BaseModel):
    items: list[dict]


class PauseInput(BaseModel):
    start_date: date
    end_date: date
    reason: Optional[str] = None


class DeliveryItemInput(BaseModel):
    product_id: int
    delivered_quantity: float = Field(ge=0)


class DeliveryCompleteInput(BaseModel):
    items: list[DeliveryItemInput]


class BillCorrectionInput(BaseModel):
    delivery_charge: Optional[float] = Field(default=None, ge=0)
    status: Optional[str] = None
    payment_reference: Optional[str] = None


def audit(db: Session, actor_id: Optional[int], action: str, entity: str, entity_id: int, details: str = ""):
    db.add(AuditLog(actor_id=actor_id, action=action, entity=entity, entity_id=entity_id, details=details))
    db.commit()


def product_json(product: Product):
    return {
        "id": product.id, "name": product.name, "description": product.description,
        "category_id": product.category_id, "category": product.category.name if product.category else None,
        "price": product.price, "unit": product.unit, "packet_size": product.packet_size,
        "image_path": product.image_path, "active": product.active, "stock": product.stock,
    }


def current_customer(db: Session, user: User):
    if not user.customer:
        raise HTTPException(404, "Customer profile not found")
    return user.customer


@app.on_event("startup")
def startup():
    if not IS_PRODUCTION:
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for name in ["Milk", "Curd and dairy products", "Paneer", "Butter", "Ghee", "Other products"]:
            if not db.query(ProductCategory).filter_by(name=name).first():
                db.add(ProductCategory(name=name))
        db.commit()

        admin_phone = INITIAL_ADMIN_PHONE
        admin = db.query(User).filter_by(role="admin").first()
        if IS_PRODUCTION:
            existing_admins = db.query(User).filter_by(role="admin").all()
            if any(
                account.phone == "9999999999"
                or verify_password(DEFAULT_ADMIN_PASSWORD, account.password_hash)
                for account in existing_admins
            ):
                raise RuntimeError(
                    "Change the development admin phone and password before production startup"
                )
        if not admin:
            if IS_PRODUCTION and (
                admin_phone == "9999999999"
                or "replace" in admin_phone.lower()
                or INITIAL_ADMIN_PASSWORD == DEFAULT_ADMIN_PASSWORD
                or "replace" in INITIAL_ADMIN_PASSWORD.lower()
                or len(INITIAL_ADMIN_PASSWORD) < 12
            ):
                raise RuntimeError(
                    "Set a unique INITIAL_ADMIN_PHONE and a non-default INITIAL_ADMIN_PASSWORD "
                    "of at least 12 characters before creating the production admin"
                )
            admin = User(name=INITIAL_ADMIN_NAME,
                         phone=admin_phone,
                         password_hash=hash_password(INITIAL_ADMIN_PASSWORD),
                         role="admin")
            db.add(admin)
            db.commit()

        # Seed the initial catalogue only once. Admin can later edit or deactivate it.
        milk_category = db.query(ProductCategory).filter_by(name="Milk").first()
        if db.query(Product).count() == 0:
            for name in ["Gold", "Full Cream", "Blue", "Low Fat", "Green"]:
                db.add(Product(name=name, category_id=milk_category.id, price=60.0,
                               unit="litre", packet_size="1 litre", active=True))
            db.commit()

        if not db.query(StoreSetting).filter_by(key="default_delivery_charge").first():
            db.add(StoreSetting(key="default_delivery_charge", value="70"))
            db.commit()
        auto_assign_unassigned_customers(db)
    finally:
        db.close()
    scheduler.start()


@app.on_event("shutdown")
def shutdown():
    scheduler.shutdown(wait=False)


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "time": datetime.now(IST).isoformat()}


@app.post("/api/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter_by(phone=form.username).first()
    if not user or not verify_password(form.password, user.password_hash) or not user.active:
        raise HTTPException(401, "Invalid phone number or password")
    return {"access_token": create_token(user), "token_type": "bearer",
            "role": user.role, "name": user.name, "user_id": user.id}


@app.post("/api/auth/customer-login")
def customer_login(data: LoginInput, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(phone=data.phone).first()
    if not user or user.role != "customer" or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    return {"access_token": create_token(user), "token_type": "bearer", "role": "customer", "name": user.name}


@app.post("/api/auth/register")
def register_customer(data: PublicCustomerRegistration, db: Session = Depends(get_db)):
    if db.query(User).filter_by(phone=data.phone).first():
        raise HTTPException(409, "A user with this phone number already exists")
    customer_user = User(
        name=data.name,
        phone=data.phone,
        password_hash=hash_password(data.password),
        role="customer",
    )
    db.add(customer_user)
    db.flush()
    customer = Customer(
        user_id=customer_user.id,
        address=data.address,
        area=data.area,
        landmark=data.landmark,
        active=True,
        delivery_charge=70.0,
    )
    db.add(customer)
    db.flush()
    auto_assign_customer(db, customer)
    db.commit()
    db.refresh(customer)
    return {
        "access_token": create_token(customer_user),
        "token_type": "bearer",
        "role": "customer",
        "name": customer_user.name,
    }


@app.get("/api/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    customer = user.customer
    return {
        "id": user.id, "name": user.name, "phone": user.phone, "role": user.role,
        "customer": {
            "id": customer.id, "address": customer.address, "area": customer.area,
            "landmark": customer.landmark, "delivery_charge": customer.delivery_charge,
        } if customer else None,
    }


@app.post("/api/auth/change-password")
def change_password(data: PasswordChangeInput, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if verify_password(data.new_password, user.password_hash):
        raise HTTPException(400, "Choose a password different from your current one")
    user.password_hash = hash_password(data.new_password)
    db.commit()
    audit(db, user.id, "change_password", "user", user.id)
    return {"ok": True, "message": "Password changed successfully"}


@app.post("/api/auth/change-phone")
def change_phone(data: PhoneChangeInput, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    new_phone = data.new_phone.strip()
    if not new_phone:
        raise HTTPException(400, "Mobile number cannot be empty")
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if new_phone == user.phone:
        raise HTTPException(400, "This is already your mobile number")
    if db.query(User).filter(User.phone == new_phone, User.id != user.id).first():
        raise HTTPException(409, "This mobile number is already in use")
    old_phone = user.phone
    user.phone = new_phone
    db.commit()
    audit(db, user.id, "change_phone", "user", user.id, f"{old_phone} -> {new_phone}")
    return {"ok": True, "phone": new_phone, "message": "Mobile number updated. Use it next time you sign in."}


# Public catalogue
@app.get("/api/categories")
def categories(db: Session = Depends(get_db)):
    return [{"id": c.id, "name": c.name} for c in db.query(ProductCategory).order_by(ProductCategory.name)]


@app.get("/api/products")
def products(db: Session = Depends(get_db), user: User = Depends(current_user)):
    if user.role == "admin":
        items = db.query(Product).order_by(Product.name).all()
    else:
        items = db.query(Product).filter_by(active=True).order_by(Product.name).all()
    return [product_json(p) for p in items]


@app.delete("/api/admin/products/{product_id}", dependencies=[Depends(require_role("admin"))])
def delete_product(product_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")

    references = (
        db.query(SubscriptionItem).filter_by(product_id=product_id).first(),
        db.query(OrderItem).filter_by(product_id=product_id).first(),
        db.query(DeliveryItem).filter_by(product_id=product_id).first(),
        db.query(BillItem).filter_by(product_id=product_id).first(),
    )
    if any(references):
        product.active = False
        db.commit()
        audit(db, user.id, "deactivate_for_history", "product", product_id, product.name)
        return {"ok": True, "status": "deactivated", "message": "Product removed from the catalogue; historical records are preserved"}

    name = product.name
    db.delete(product)
    db.commit()
    audit(db, user.id, "delete", "product", product_id, name)
    return {"ok": True, "status": "deleted", "message": "Product deleted"}


@app.post("/api/admin/products", dependencies=[Depends(require_role("admin"))])
def create_product(data: ProductInput, db: Session = Depends(get_db), user: User = Depends(current_user)):
    product = Product(**data.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    audit(db, user.id, "create", "product", product.id, product.name)
    return product_json(product)


@app.put("/api/admin/products/{product_id}", dependencies=[Depends(require_role("admin"))])
def update_product(product_id: int, data: ProductInput, db: Session = Depends(get_db), user: User = Depends(current_user)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    for key, value in data.model_dump().items():
        setattr(product, key, value)
    db.commit()
    db.refresh(product)
    audit(db, user.id, "update", "product", product.id, product.name)
    return product_json(product)


@app.post("/api/admin/products/{product_id}/image", dependencies=[Depends(require_role("admin"))])
async def upload_product_image(product_id: int, image: UploadFile = File(...),
                               db: Session = Depends(get_db), user: User = Depends(current_user)):
    if image.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(400, "Only JPG, PNG or WebP images are allowed")
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    suffix = Path(image.filename or "image").suffix.lower()
    filename = f"product-{product_id}-{datetime.now().strftime('%Y%m%d%H%M%S')}{suffix}"
    path = UPLOAD_DIR / filename
    path.write_bytes(await image.read())
    product.image_path = f"/uploads/{filename}"
    db.commit()
    audit(db, user.id, "upload_image", "product", product.id, filename)
    return {"image_path": product.image_path}


# Customers and assignments
@app.get("/api/admin/customers", dependencies=[Depends(require_role("admin"))])
def list_customers(db: Session = Depends(get_db)):
    customers = db.query(Customer).order_by(Customer.created_at.desc()).all()
    return [{
        "id": c.id, "name": c.user.name, "phone": c.user.phone, "address": c.address,
        "area": c.area, "landmark": c.landmark, "active": c.active,
        "delivery_charge": c.delivery_charge, "delivery_boy_id": c.delivery_boy_id,
        "delivery_boy_name": c.delivery_boy.user.name if c.delivery_boy else None,
    } for c in customers]


def auto_assign_customer(db: Session, customer: Customer):
    riders = db.query(DeliveryBoy).join(User).filter(User.active.is_(True)).all()
    if not riders:
        customer.delivery_boy_id = None
        return None

    normalize = lambda value: " ".join((value or "").strip().casefold().split())
    customer_area = normalize(customer.area)
    matching = [rider for rider in riders if customer_area and normalize(rider.area) == customer_area]
    candidates = matching or riders

    if customer.delivery_boy_id and any(r.id == customer.delivery_boy_id for r in candidates):
        return next(r for r in candidates if r.id == customer.delivery_boy_id)

    loads = dict(db.query(Customer.delivery_boy_id, func.count(Customer.id))
                 .filter(Customer.active.is_(True), Customer.delivery_boy_id.isnot(None))
                 .group_by(Customer.delivery_boy_id).all())
    rider = min(candidates, key=lambda candidate: (loads.get(candidate.id, 0), candidate.id))
    customer.delivery_boy_id = rider.id
    return rider


def auto_assign_unassigned_customers(db: Session):
    customers = db.query(Customer).filter_by(active=True).order_by(Customer.id).all()
    for customer in customers:
        auto_assign_customer(db, customer)
    db.flush()
    inactive_deliveries = db.query(Delivery).join(DeliveryBoy).join(User).filter(
        Delivery.status != "completed",
        User.active.is_(False),
    ).all()
    for delivery in inactive_deliveries:
        assigned_boy_id = delivery.customer.delivery_boy_id
        if assigned_boy_id and delivery.delivery_boy_id != assigned_boy_id:
            delivery.delivery_boy_id = assigned_boy_id
    db.commit()


@app.post("/api/admin/customers", dependencies=[Depends(require_role("admin"))])
def create_customer(data: CustomerInput, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if db.query(User).filter_by(phone=data.phone).first():
        raise HTTPException(409, "A user with this phone number already exists")
    customer_user = User(name=data.name, phone=data.phone, password_hash=hash_password(data.password),
                         role="customer")
    db.add(customer_user)
    db.flush()
    customer = Customer(user_id=customer_user.id, address=data.address, area=data.area,
                        landmark=data.landmark, delivery_boy_id=data.delivery_boy_id,
                        delivery_charge=data.delivery_charge)
    db.add(customer)
    db.flush()
    auto_assign_customer(db, customer)
    db.commit()
    db.refresh(customer)
    audit(db, user.id, "create", "customer", customer.id, data.name)
    return {"id": customer.id, "name": data.name, "phone": data.phone}


@app.put("/api/admin/customers/{customer_id}", dependencies=[Depends(require_role("admin"))])
def update_customer(customer_id: int, data: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    customer = db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(404, "Customer not found")
    if "name" in data:
        customer.user.name = data["name"]
    if "address" in data:
        customer.address = data["address"]
    if "area" in data:
        customer.area = data["area"]
    if "landmark" in data:
        customer.landmark = data["landmark"]
    if "delivery_boy_id" in data and data["delivery_boy_id"] is not None:
        rider = db.get(DeliveryBoy, int(data["delivery_boy_id"]))
        if not rider or not rider.user.active:
            raise HTTPException(400, "Selected delivery boy is not active")
        customer.delivery_boy_id = rider.id
    elif "area" in data or not customer.delivery_boy_id:
        auto_assign_customer(db, customer)
    if "delivery_charge" in data:
        customer.delivery_charge = float(data["delivery_charge"])
    if "active" in data:
        customer.active = bool(data["active"])
        customer.user.active = bool(data["active"])
    db.commit()
    audit(db, user.id, "update", "customer", customer.id, str(data))
    return {"ok": True}


@app.post("/api/admin/delivery-boys", dependencies=[Depends(require_role("admin"))])
def create_delivery_boy(name: str = Form(...), phone: str = Form(...),
                        password: str = Form(...), area: str = Form(""),
                        db: Session = Depends(get_db), user: User = Depends(current_user)):
    if db.query(User).filter_by(phone=phone).first():
        raise HTTPException(409, "Phone already exists")
    boy_user = User(name=name, phone=phone, password_hash=hash_password(password), role="delivery_boy")
    db.add(boy_user)
    db.flush()
    boy = DeliveryBoy(user_id=boy_user.id, area=area)
    db.add(boy)
    db.commit()
    auto_assign_unassigned_customers(db)
    audit(db, user.id, "create", "delivery_boy", boy.id, name)
    return {"id": boy.id, "name": name, "phone": phone, "area": area}


@app.get("/api/admin/delivery-boys", dependencies=[Depends(require_role("admin"))])
def list_delivery_boys(db: Session = Depends(get_db)):
    return [{"id": b.id, "name": b.user.name, "phone": b.user.phone, "area": b.area,
             "active": b.user.active} for b in db.query(DeliveryBoy).all()]


@app.delete("/api/admin/delivery-boys/{delivery_boy_id}",
            dependencies=[Depends(require_role("admin"))])
def remove_delivery_boy(delivery_boy_id: int, db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    boy = db.get(DeliveryBoy, delivery_boy_id)
    if not boy:
        raise HTTPException(404, "Delivery boy not found")
    if not boy.user.active:
        raise HTTPException(409, "Delivery boy has already been removed")

    assigned_customers = db.query(Customer).filter_by(delivery_boy_id=boy.id).all()
    boy.user.active = False
    for customer in assigned_customers:
        customer.delivery_boy_id = None
    db.flush()
    auto_assign_unassigned_customers(db)
    audit(db, user.id, "deactivate", "delivery_boy", boy.id, boy.user.name)
    return {
        "ok": True,
        "message": "Delivery boy removed. Pending orders were reassigned where an active rider was available; history was preserved.",
    }


# Subscriptions and dated orders
@app.get("/api/customer/subscription")
def get_subscription(user: User = Depends(require_role("customer")), db: Session = Depends(get_db)):
    customer = current_customer(db, user)
    subscription = db.query(Subscription).filter_by(customer_id=customer.id, active=True).first()
    if not subscription:
        return {"items": []}
    return {"id": subscription.id, "items": [
        {"product_id": i.product_id, "name": i.product.name, "quantity": i.quantity,
         "price": i.product.price} for i in subscription.items
    ]}


@app.put("/api/customer/subscription")
def save_subscription(data: SubscriptionInput, user: User = Depends(require_role("customer")),
                      db: Session = Depends(get_db)):
    customer = current_customer(db, user)
    subscription = db.query(Subscription).filter_by(customer_id=customer.id, active=True).first()
    if not subscription:
        subscription = Subscription(customer_id=customer.id, active=True)
        db.add(subscription)
        db.flush()
    subscription.items.clear()
    for item in data.items:
        product = db.get(Product, int(item["product_id"]))
        quantity = float(item["quantity"])
        if not product or not product.active or quantity < 0:
            raise HTTPException(400, "Invalid or inactive product")
        if quantity:
            db.add(SubscriptionItem(subscription_id=subscription.id,
                                    product_id=product.id, quantity=quantity))
    db.commit()
    return {"ok": True}


def ist_today():
    return datetime.now(IST).date()


def paused_on(db: Session, customer_id: int, target_date: date):
    pause = db.query(DeliveryPause).filter(
        DeliveryPause.customer_id == customer_id,
        DeliveryPause.status == "approved",
        DeliveryPause.start_date <= target_date,
        DeliveryPause.end_date >= target_date,
    ).first()
    return pause is not None


def additional_request_for(db: Session, customer_id: int, target_date: date):
    request = db.query(AdditionalRequest).filter_by(
        customer_id=customer_id,
        delivery_date=target_date,
    ).order_by(AdditionalRequest.created_at.desc()).first()
    if request:
        return request
    return db.query(AdditionalRequest).filter(
        AdditionalRequest.customer_id == customer_id,
        AdditionalRequest.recurring.is_(True),
        AdditionalRequest.delivery_date <= target_date,
    ).order_by(AdditionalRequest.delivery_date.desc(), AdditionalRequest.created_at.desc()).first()


@app.get("/api/customer/orders")
def customer_orders(user: User = Depends(require_role("customer")), db: Session = Depends(get_db)):
    customer = current_customer(db, user)
    today = ist_today()
    now = datetime.now(IST)
    cutoff = now.replace(hour=19, minute=45, second=0, microsecond=0)
    tomorrow = today + timedelta(days=1)
    order = db.query(Order).filter_by(customer_id=customer.id, delivery_date=tomorrow).first()
    items = [{"product_id": i.product_id, "name": i.product.name,
              "quantity": i.quantity, "price": i.price_snapshot} for i in order.items] if order else []
    return {"delivery_date": str(tomorrow), "locked": bool(order and order.status == "locked"),
            "can_modify": not (now >= cutoff) and not (order and order.status == "locked"),
            "cutoff": cutoff.isoformat(), "items": items}


@app.put("/api/customer/orders/tomorrow")
def edit_tomorrow(data: SubscriptionInput, user: User = Depends(require_role("customer")),
                  db: Session = Depends(get_db)):
    customer = current_customer(db, user)
    today = ist_today()
    now = datetime.now(IST)
    if now.hour > 19 or (now.hour == 19 and now.minute >= 45):
        raise HTTPException(409, "Tomorrow's order is locked at 7:45 PM")
    tomorrow = today + timedelta(days=1)
    order = db.query(Order).filter_by(customer_id=customer.id, delivery_date=tomorrow).first()
    if order and order.status == "locked":
        raise HTTPException(409, "This order is already locked")
    if paused_on(db, customer.id, tomorrow):
        raise HTTPException(409, "Deliveries are paused for this date")
    if not order:
        order = Order(customer_id=customer.id, delivery_date=tomorrow, status="draft")
        db.add(order)
        db.flush()
    order.items.clear()
    for item in data.items:
        product = db.get(Product, int(item["product_id"]))
        quantity = float(item["quantity"])
        if not product or not product.active or quantity <= 0:
            continue
        db.add(OrderItem(order_id=order.id, product_id=product.id,
                         quantity=quantity, price_snapshot=product.price))
    db.commit()
    return {"ok": True}


@app.post("/api/customer/additional-requests")
def add_additional_request(text: str = Form(...), delivery_date: date = Form(...),
                           recurring: bool = Form(False), special_instructions: Optional[str] = Form(None),
                           user: User = Depends(require_role("customer")), db: Session = Depends(get_db)):
    customer = current_customer(db, user)
    request = AdditionalRequest(customer_id=customer.id, delivery_date=delivery_date,
                                text=text, recurring=recurring, special_instructions=special_instructions)
    db.add(request)
    db.commit()
    return {"ok": True, "id": request.id}


@app.post("/api/customer/pauses")
def request_pause(data: PauseInput, user: User = Depends(require_role("customer")),
                  db: Session = Depends(get_db)):
    if data.end_date < data.start_date:
        raise HTTPException(400, "End date cannot be before start date")
    customer = current_customer(db, user)
    pause = DeliveryPause(customer_id=customer.id, start_date=data.start_date,
                          end_date=data.end_date, reason=data.reason, status="pending")
    db.add(pause)
    db.commit()
    return {"ok": True, "id": pause.id}


@app.get("/api/customer/pauses")
def my_pauses(user: User = Depends(require_role("customer")), db: Session = Depends(get_db)):
    customer = current_customer(db, user)
    return [{"id": p.id, "start_date": str(p.start_date), "end_date": str(p.end_date),
             "reason": p.reason, "status": p.status} for p in
            db.query(DeliveryPause).filter_by(customer_id=customer.id).order_by(DeliveryPause.created_at.desc())]


@app.get("/api/admin/pauses", dependencies=[Depends(require_role("admin"))])
def admin_pauses(db: Session = Depends(get_db)):
    return [{"id": p.id, "customer_id": p.customer_id,
             "customer_name": p.customer.user.name, "start_date": str(p.start_date),
             "end_date": str(p.end_date), "reason": p.reason, "status": p.status}
            for p in db.query(DeliveryPause).order_by(DeliveryPause.created_at.desc()).all()]


@app.post("/api/admin/pauses/{pause_id}/{action}", dependencies=[Depends(require_role("admin"))])
def pause_action(pause_id: int, action: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if action not in {"approve", "reject", "cancel"}:
        raise HTTPException(400, "Invalid pause action")
    pause = db.get(DeliveryPause, pause_id)
    if not pause:
        raise HTTPException(404, "Pause not found")
    pause.status = {"approve": "approved", "reject": "rejected", "cancel": "cancelled"}[action]
    db.commit()
    audit(db, user.id, action, "delivery_pause", pause.id)
    return {"ok": True}


def generate_tomorrow_orders(force: bool = False):
    db = SessionLocal()
    try:
        now = datetime.now(IST)
        tomorrow = now.date() + timedelta(days=1)
        if not force and now < now.replace(hour=19, minute=45, second=0, microsecond=0):
            return
        customers = db.query(Customer).filter_by(active=True).all()
        for customer in customers:
            if paused_on(db, customer.id, tomorrow):
                continue
            existing = db.query(Order).filter_by(customer_id=customer.id, delivery_date=tomorrow).first()
            if existing:
                existing.status = "locked"
                existing.locked_at = datetime.utcnow()
                db.commit()
                continue
            subscription = db.query(Subscription).filter_by(customer_id=customer.id, active=True).first()
            order = Order(customer_id=customer.id, delivery_date=tomorrow,
                          status="locked", locked_at=datetime.utcnow())
            db.add(order)
            db.flush()
            if subscription:
                for item in subscription.items:
                    if item.product.active:
                        db.add(OrderItem(order_id=order.id, product_id=item.product_id,
                                         quantity=item.quantity, price_snapshot=item.product.price))
            db.commit()
    finally:
        db.close()


@app.post("/api/admin/orders/generate", dependencies=[Depends(require_role("admin"))])
def manual_generate():
    generate_tomorrow_orders(force=True)
    return {"ok": True}


@app.get("/api/admin/orders")
def admin_orders(delivery_date: Optional[date] = None, db: Session = Depends(get_db),
                 user: User = Depends(require_role("admin"))):
    target = delivery_date or ist_today()
    ensure_daily_records(target, db)
    result = []
    for customer in db.query(Customer).filter_by(active=True).order_by(Customer.area, Customer.id).all():
        if paused_on(db, customer.id, target):
            result.append({
                "order_id": None, "customer_id": customer.id,
                "customer_name": customer.user.name, "address": customer.address,
                "phone": customer.user.phone, "status": "paused", "delivery_status": "paused",
                "delivery_boy_name": customer.delivery_boy.user.name if customer.delivery_boy else None,
                "additional_products": "", "special_instructions": "", "items": [],
            })
            continue
        order = db.query(Order).filter_by(customer_id=customer.id, delivery_date=target).first()
        delivery = db.query(Delivery).filter_by(customer_id=customer.id, delivery_date=target).first()
        request = additional_request_for(db, customer.id, target)
        if order:
            items = [{
                "product_id": i.product_id, "name": i.product.name,
                "quantity": i.quantity,
                "delivered_quantity": next(
                    (di.delivered_quantity for di in delivery.items if di.product_id == i.product_id), 0
                ) if delivery else None,
            } for i in order.items]
            status = order.status
        else:
            subscription = db.query(Subscription).filter_by(customer_id=customer.id, active=True).first()
            items = [{
                "product_id": i.product_id, "name": i.product.name,
                "quantity": i.quantity, "delivered_quantity": None,
            } for i in subscription.items] if subscription else []
            status = "repeat subscription" if items else "no order"
        result.append({
            "order_id": order.id if order else None, "customer_id": customer.id,
            "customer_name": customer.user.name, "address": customer.address,
            "phone": customer.user.phone, "status": status,
            "delivery_boy_id": delivery.delivery_boy_id if delivery else customer.delivery_boy_id,
            "delivery_status": (
                "scheduled" if delivery and target > ist_today() else delivery.status
            ) if delivery else (
                "scheduled" if order and order.status == "locked" and order.items else "not_generated"
            ),
            "delivery_boy_name": delivery.delivery_boy.user.name if delivery else (
                customer.delivery_boy.user.name if customer.delivery_boy else None
            ),
            "additional_products": request.text if request else "",
            "special_instructions": request.special_instructions if request else "",
            "items": items,
        })
    return result


def create_delivery_for_order(order: Order, db: Session,
                              delivery_boy_id: Optional[int] = None):
    if paused_on(db, order.customer_id, order.delivery_date):
        return None
    assigned_boy_id = delivery_boy_id or order.customer.delivery_boy_id
    if not assigned_boy_id:
        return None
    existing = db.query(Delivery).filter_by(customer_id=order.customer_id,
                                            delivery_date=order.delivery_date).first()
    if existing:
        if existing.status != "completed" and existing.delivery_boy_id != assigned_boy_id:
            existing.delivery_boy_id = assigned_boy_id
            db.commit()
        return existing
    delivery = Delivery(customer_id=order.customer_id,
                        delivery_boy_id=assigned_boy_id,
                        delivery_date=order.delivery_date)
    db.add(delivery)
    db.flush()
    for item in order.items:
        db.add(DeliveryItem(delivery_id=delivery.id, product_id=item.product_id,
                            ordered_quantity=item.quantity,
                            delivered_quantity=0, price_snapshot=item.price_snapshot))
    db.commit()
    return delivery


def ensure_daily_records(target: date, db: Session):
    today = ist_today()
    if target < today:
        return
    is_future = target > today
    auto_assign_unassigned_customers(db)
    customers = db.query(Customer).filter_by(active=True).all()
    for customer in customers:
        if paused_on(db, customer.id, target):
            continue
        order = db.query(Order).filter_by(customer_id=customer.id, delivery_date=target).first()
        request = additional_request_for(db, customer.id, target)
        if not order:
            if is_future:
                continue
            subscription = db.query(Subscription).filter_by(customer_id=customer.id, active=True).first()
            if not (subscription and subscription.items) and not request:
                continue
            order = Order(
                customer_id=customer.id,
                delivery_date=target,
                status="locked",
                locked_at=datetime.utcnow(),
            )
            db.add(order)
            db.flush()
            if subscription:
                for item in subscription.items:
                    if item.product.active:
                        db.add(OrderItem(
                            order_id=order.id,
                            product_id=item.product_id,
                            quantity=item.quantity,
                            price_snapshot=item.product.price,
                        ))
            db.commit()
        elif not is_future and order.status == "draft":
            order.status = "locked"
            order.locked_at = datetime.utcnow()
            db.commit()

        if is_future and order.status != "locked":
            continue
        if customer.delivery_boy_id and (order.items or request):
            create_delivery_for_order(order, db)


@app.post("/api/admin/orders/assign", dependencies=[Depends(require_role("admin"))])
def assign_order(data: OrderAssignmentInput, db: Session = Depends(get_db),
                 user: User = Depends(current_user)):
    if data.delivery_date < ist_today():
        raise HTTPException(400, "Orders from past dates cannot be reassigned")
    order = db.query(Order).filter_by(
        customer_id=data.customer_id,
        delivery_date=data.delivery_date,
    ).first()
    if not order:
        raise HTTPException(404, "Customer order not found for this date")
    if order.status != "locked":
        raise HTTPException(409, "Only locked orders can be assigned")

    rider = db.get(DeliveryBoy, data.delivery_boy_id)
    if not rider or not rider.user.active:
        raise HTTPException(400, "Selected delivery boy is not active")
    delivery = db.query(Delivery).filter_by(
        customer_id=data.customer_id,
        delivery_date=data.delivery_date,
    ).first()
    if delivery and delivery.status == "completed":
        raise HTTPException(409, "Completed deliveries cannot be reassigned")

    if delivery:
        delivery.delivery_boy_id = rider.id
    elif order.items or additional_request_for(db, data.customer_id, data.delivery_date):
        create_delivery_for_order(order, db, rider.id)
    else:
        raise HTTPException(409, "This order has no products to deliver")
    db.commit()
    audit(db, user.id, "assign", "order", order.id, f"delivery_boy_id={rider.id}")
    return {"ok": True, "delivery_boy_id": rider.id}


@app.post("/api/admin/deliveries/generate")
def generate_today_deliveries(delivery_date: Optional[date] = None,
                              db: Session = Depends(get_db),
                              user: User = Depends(require_role("admin"))):
    target = delivery_date or ist_today()
    before = db.query(Delivery).filter_by(delivery_date=target).count()
    ensure_daily_records(target, db)
    after = db.query(Delivery).filter_by(delivery_date=target).count()
    count = after - before
    return {"ok": True, "created": count}


@app.get("/api/admin/delivery-status", dependencies=[Depends(require_role("admin"))])
def admin_delivery_status(delivery_date: Optional[date] = None, db: Session = Depends(get_db)):
    target = delivery_date or ist_today()
    ensure_daily_records(target, db)
    status_rows = []
    customers = db.query(Customer).filter_by(active=True).order_by(Customer.area, Customer.id).all()
    for customer in customers:
        is_paused = paused_on(db, customer.id, target)
        delivery = db.query(Delivery).filter_by(
            customer_id=customer.id,
            delivery_date=target,
        ).first()
        delivery_boy = delivery.delivery_boy if delivery else customer.delivery_boy
        order = db.query(Order).filter_by(customer_id=customer.id, delivery_date=target).first()
        request = additional_request_for(db, customer.id, target)
        status_rows.append({
            "customer_id": customer.id,
            "customer_name": customer.user.name,
            "phone": customer.user.phone,
            "address": customer.address,
            "area": customer.area,
            "delivery_boy_id": delivery.delivery_boy_id if delivery else customer.delivery_boy_id,
            "delivery_boy_name": delivery_boy.user.name if delivery_boy else None,
            "delivery_boy_phone": delivery_boy.user.phone if delivery_boy else None,
            "delivery_status": "paused" if is_paused else (
                ("scheduled" if target > ist_today() else delivery.status) if delivery else (
                    "scheduled" if order and order.status == "locked" else "not_generated"
                )
            ),
            "completed_at": delivery.completed_at.isoformat() if delivery and delivery.completed_at else None,
            "delivery_id": delivery.id if delivery else None,
            "additional_products": request.text if request else "",
            "items": [{
                "name": item.product.name,
                "quantity": item.ordered_quantity,
                "delivered_quantity": item.delivered_quantity,
            } for item in delivery.items] if delivery else [],
        })
    return status_rows


# Delivery boy
@app.get("/api/delivery/checklist")
def delivery_checklist(delivery_date: Optional[date] = None,
                       user: User = Depends(require_role("delivery_boy")),
                       db: Session = Depends(get_db)):
    boy = user.delivery_boy
    if not boy:
        raise HTTPException(404, "Delivery boy profile not found")
    target = delivery_date or ist_today()
    ensure_daily_records(target, db)
    deliveries = db.query(Delivery).filter_by(delivery_boy_id=boy.id, delivery_date=target).all()
    result = []
    for delivery in deliveries:
        if paused_on(db, delivery.customer_id, target) or not delivery.customer.active:
            continue
        request = additional_request_for(db, delivery.customer_id, target)
        result.append({
            "id": delivery.id,
            "status": "scheduled" if target > ist_today() else delivery.status,
            "is_future": target > ist_today(),
            "delivery_date": target.isoformat(),
            "customer_name": delivery.customer.user.name,
            "address": delivery.customer.address, "phone": delivery.customer.user.phone,
            "items": [{"product_id": i.product_id, "name": i.product.name,
                       "ordered_quantity": i.ordered_quantity,
                       "delivered_quantity": i.delivered_quantity,
                       "unit": i.product.unit} for i in delivery.items],
            "additional_products": request.text if request else "",
            "special_instructions": request.special_instructions if request else "",
        })
    return result


@app.post("/api/delivery/{delivery_id}/complete")
def complete_delivery(delivery_id: int, data: DeliveryCompleteInput,
                      user: User = Depends(require_role("delivery_boy")),
                      db: Session = Depends(get_db)):
    delivery = db.get(Delivery, delivery_id)
    if not delivery or delivery.delivery_boy_id != user.delivery_boy.id:
        raise HTTPException(404, "Delivery not found")
    if delivery.delivery_date > ist_today():
        raise HTTPException(409, "This delivery is scheduled for a future date")
    if paused_on(db, delivery.customer_id, delivery.delivery_date):
        raise HTTPException(409, "This customer is paused for this date")
    for incoming in data.items:
        item = next((i for i in delivery.items if i.product_id == incoming.product_id), None)
        if item:
            item.delivered_quantity = incoming.delivered_quantity
    delivery.status = "completed"
    delivery.completed_at = datetime.utcnow()
    db.commit()
    return {"ok": True}


@app.post("/api/delivery/{delivery_id}/start")
def start_delivery(delivery_id: int, user: User = Depends(require_role("delivery_boy")),
                   db: Session = Depends(get_db)):
    boy = user.delivery_boy
    delivery = db.get(Delivery, delivery_id)
    if not boy or not delivery or delivery.delivery_boy_id != boy.id:
        raise HTTPException(404, "Delivery not found")
    if delivery.delivery_date > ist_today():
        raise HTTPException(409, "This delivery is scheduled for a future date")
    if paused_on(db, delivery.customer_id, delivery.delivery_date):
        raise HTTPException(409, "This customer is paused for this date")
    if delivery.status == "pending":
        delivery.status = "in_progress"
        db.commit()
    return {"ok": True, "status": delivery.status}


def generate_today_delivery_records():
    db = SessionLocal()
    try:
        ensure_daily_records(ist_today(), db)
    finally:
        db.close()


# Billing
def generate_month_bill(db: Session, customer: Customer, month: str):
    bill = db.query(MonthlyBill).filter_by(customer_id=customer.id, month=month).first()
    if bill and bill.finalized:
        return bill
    if not bill:
        bill = MonthlyBill(customer_id=customer.id, month=month)
        db.add(bill)
        db.flush()
    bill.items.clear()
    start = date.fromisoformat(month + "-01")
    if start.month == 12:
        end = date(start.year + 1, 1, 1)
    else:
        end = date(start.year, start.month + 1, 1)

    totals = {}
    deliveries = db.query(Delivery).filter(
        Delivery.customer_id == customer.id,
        Delivery.delivery_date >= start,
        Delivery.delivery_date < end,
        Delivery.status == "completed",
    ).all()
    for delivery in deliveries:
        for item in delivery.items:
            totals[item.product_id] = totals.get(item.product_id, 0.0) + item.delivered_quantity
    milk_amount = 0.0
    for product_id, quantity in totals.items():
        product = db.get(Product, product_id)
        price = product.price if product else 0.0
        amount = quantity * price
        milk_amount += amount
        db.add(BillItem(bill_id=bill.id, product_id=product_id, quantity=quantity,
                        price_snapshot=price, amount=amount))
    bill.milk_amount = milk_amount
    bill.additional_amount = 0.0
    bill.delivery_charge = customer.delivery_charge
    bill.total = bill.milk_amount + bill.additional_amount + bill.delivery_charge
    db.commit()
    db.refresh(bill)
    return bill


@app.post("/api/admin/billing/generate")
def generate_billing(month: Optional[str] = None, db: Session = Depends(get_db),
                     user: User = Depends(require_role("admin"))):
    month = month or ist_today().strftime("%Y-%m")
    count = 0
    for customer in db.query(Customer).filter_by(active=True).all():
        generate_month_bill(db, customer, month)
        count += 1
    audit(db, user.id, "generate_billing", "monthly_bills", 0, month)
    return {"ok": True, "generated": count, "month": month}


@app.get("/api/admin/bills")
def admin_bills(month: Optional[str] = None, db: Session = Depends(get_db),
                user: User = Depends(require_role("admin"))):
    month = month or ist_today().strftime("%Y-%m")
    bills = db.query(MonthlyBill).filter_by(month=month).all()
    return [{
        "id": b.id, "customer_id": b.customer_id, "customer_name": b.customer.user.name,
        "month": b.month, "milk_amount": b.milk_amount, "additional_amount": b.additional_amount,
        "delivery_charge": b.delivery_charge, "total": b.total, "status": b.status,
        "payment_reference": b.payment_reference,
        "items": [{"product_id": i.product_id, "name": i.product.name,
                   "quantity": i.quantity, "price": i.price_snapshot, "amount": i.amount}
                  for i in b.items],
    } for b in bills]


@app.post("/api/admin/bills/{bill_id}")
def correct_bill(bill_id: int, data: BillCorrectionInput, db: Session = Depends(get_db),
                 user: User = Depends(require_role("admin"))):
    bill = db.get(MonthlyBill, bill_id)
    if not bill:
        raise HTTPException(404, "Bill not found")
    if data.delivery_charge is not None:
        bill.delivery_charge = data.delivery_charge
        bill.total = bill.milk_amount + bill.additional_amount + bill.delivery_charge
    if data.status:
        if data.status not in {"pending", "paid"}:
            raise HTTPException(400, "Invalid payment status")
        bill.status = data.status
        bill.paid_at = datetime.utcnow() if data.status == "paid" else None
    if data.payment_reference is not None:
        bill.payment_reference = data.payment_reference
    db.commit()
    audit(db, user.id, "correct_bill", "monthly_bill", bill.id,
          f"status={bill.status}, total={bill.total}")
    return {"ok": True}


@app.get("/api/customer/bills")
def customer_bills(user: User = Depends(require_role("customer")), db: Session = Depends(get_db)):
    customer = current_customer(db, user)
    bills = db.query(MonthlyBill).filter_by(customer_id=customer.id).order_by(MonthlyBill.month.desc()).all()
    return [{
        "id": b.id, "month": b.month, "milk_amount": b.milk_amount,
        "additional_amount": b.additional_amount, "delivery_charge": b.delivery_charge,
        "total": b.total, "status": b.status, "paid_at": b.paid_at.isoformat() if b.paid_at else None,
        "items": [{"name": i.product.name, "quantity": i.quantity,
                   "price": i.price_snapshot, "amount": i.amount} for i in b.items],
    } for b in bills]


@app.get("/api/admin/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(require_role("admin"))):
    month = ist_today().strftime("%Y-%m")
    today = ist_today()
    customers = db.query(Customer).count()
    active_customers = db.query(Customer).filter_by(active=True).count()
    products = db.query(Product).count()
    today_deliveries = db.query(Delivery).filter_by(delivery_date=today).count()
    completed = db.query(Delivery).filter_by(delivery_date=today, status="completed").count()
    bills = db.query(MonthlyBill).filter_by(month=month).all()
    return {
        "total_customers": customers, "active_customers": active_customers,
        "total_products": products, "todays_deliveries": today_deliveries,
        "completed_deliveries": completed,
        "pending_deliveries": today_deliveries - completed,
        "monthly_billed": sum(b.total for b in bills),
        "monthly_paid": sum(b.total for b in bills if b.status == "paid"),
        "monthly_outstanding": sum(b.total for b in bills if b.status != "paid"),
    }


@app.post("/api/admin/upi-qr", dependencies=[Depends(require_role("admin"))])
async def upload_upi_qr(qr: UploadFile = File(...), db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    if qr.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(400, "Only JPG, PNG or WebP images are allowed")
    path = UPLOAD_DIR / "upi-qr.png"
    path.write_bytes(await qr.read())
    setting = db.query(StoreSetting).filter_by(key="upi_qr").first()
    if setting:
        setting.value = "/uploads/upi-qr.png"
    else:
        db.add(StoreSetting(key="upi_qr", value="/uploads/upi-qr.png"))
    db.commit()
    audit(db, user.id, "upload", "upi_qr", 0)
    return {"qr_path": "/uploads/upi-qr.png"}


@app.get("/api/customer/upi-qr")
def customer_upi_qr(db: Session = Depends(get_db),
                    user: User = Depends(require_role("customer"))):
    setting = db.query(StoreSetting).filter_by(key="upi_qr").first()
    return {"qr_path": setting.value if setting else None}


scheduler = BackgroundScheduler(timezone=IST)
scheduler.add_job(generate_tomorrow_orders, "cron", hour=19, minute=45,
                  id="daily-order-cutoff", replace_existing=True)
scheduler.add_job(generate_today_delivery_records, "cron", hour=0, minute=5,
                  id="daily-delivery-records", replace_existing=True)
