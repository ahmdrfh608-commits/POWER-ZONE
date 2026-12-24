from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-secret-key-before-deployment"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///gym.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="customer", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    orders = db.relationship("Order", backref="customer", lazy=True)


class Plan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    duration_days = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(250), default="")


class Trainer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    specialty = db.Column(db.String(100), nullable=False)
    available = db.Column(db.Boolean, default=True)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    plan_id = db.Column(db.Integer, db.ForeignKey("plan.id"), nullable=False)
    trainer_id = db.Column(db.Integer, db.ForeignKey("trainer.id"), nullable=True)
    payment_method = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(20), default="Pending", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    plan = db.relationship("Plan")
    trainer = db.relationship("Trainer")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("سجّل الدخول أولاً.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("سجّل الدخول أولاً.", "warning")
            return redirect(url_for("login"))
        user = db.session.get(User, session["user_id"])
        if not user or user.role != "admin":
            flash("هذه الصفحة خاصة بالأدمن.", "danger")
            return redirect(url_for("customer"))
        return view(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_user():
    user = db.session.get(User, session.get("user_id")) if session.get("user_id") else None
    return {"current_user": user}


@app.route("/")
def index():
    plans = Plan.query.order_by(Plan.price).all()
    return render_template("index.html", plans=plans)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("اكتب كل البيانات، وكلمة المرور لازم تكون 6 أحرف على الأقل.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("البريد الإلكتروني مسجل بالفعل.", "danger")
        else:
            user = User(name=name, email=email, password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            flash("تم إنشاء الحساب. سجّل الدخول الآن.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            flash("أهلاً بك في نظام إدارة الجيم.", "success")
            return redirect(url_for("admin_dashboard" if user.role == "admin" else "customer"))
        flash("البريد الإلكتروني أو كلمة المرور غير صحيحة.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("تم تسجيل الخروج.", "success")
    return redirect(url_for("index"))


@app.route("/customer")
@login_required
def customer():
    user = db.session.get(User, session["user_id"])
    if user.role == "admin":
        return redirect(url_for("admin_dashboard"))
    plans = Plan.query.order_by(Plan.price).all()
    trainers = Trainer.query.filter_by(available=True).all()
    orders = Order.query.filter_by(user_id=user.id).order_by(Order.created_at.desc()).all()
    return render_template("customer.html", user=user, plans=plans, trainers=trainers, orders=orders)


@app.route("/order", methods=["POST"])
@login_required
def create_order():
    user = db.session.get(User, session["user_id"])
    if user.role == "admin":
        return redirect(url_for("admin_dashboard"))
    plan = db.session.get(Plan, request.form.get("plan_id", type=int))
    trainer_id = request.form.get("trainer_id", type=int)
    payment = request.form.get("payment_method")
    trainer = db.session.get(Trainer, trainer_id) if trainer_id else None
    if not plan or payment not in ["Cash", "Card on arrival"] or (trainer_id and (not trainer or not trainer.available)):
        flash("راجع اختيار الاشتراك أو المدرب أو طريقة الدفع.", "danger")
    else:
        order = Order(user_id=user.id, plan_id=plan.id, trainer_id=trainer.id if trainer else None, payment_method=payment)
        db.session.add(order)
        db.session.commit()
        flash("تم إرسال طلب الاشتراك، انتظر موافقة الإدارة.", "success")
    return redirect(url_for("customer"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    orders = Order.query.order_by(Order.created_at.desc()).all()
    customers = User.query.filter_by(role="customer").order_by(User.created_at.desc()).all()
    plans = Plan.query.order_by(Plan.id).all()
    trainers = Trainer.query.order_by(Trainer.id).all()
    stats = {
        "customers": len(customers),
        "orders": len(orders),
        "pending": Order.query.filter_by(status="Pending").count(),
        "active": Order.query.filter_by(status="Accepted").count()
    }
    return render_template("admin.html", orders=orders, customers=customers, plans=plans, trainers=trainers, stats=stats)


@app.route("/admin/order/<int:order_id>/<action>", methods=["POST"])
@admin_required
def update_order(order_id, action):
    order = db.session.get(Order, order_id)
    if not order:
        flash("الطلب غير موجود.", "danger")
    elif action == "accept" and order.status == "Pending":
        order.status = "Accepted"
        db.session.commit()
        flash("تم قبول الطلب.", "success")
    elif action == "reject" and order.status == "Pending":
        order.status = "Rejected"
        db.session.commit()
        flash("تم رفض الطلب.", "warning")
    else:
        flash("لا يمكن تغيير حالة هذا الطلب.", "danger")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/plan/add", methods=["POST"])
@admin_required
def add_plan():
    name = request.form.get("name", "").strip()
    duration = request.form.get("duration_days", type=int)
    price = request.form.get("price", type=float)
    description = request.form.get("description", "").strip()
    if name and duration and duration > 0 and price is not None and price >= 0:
        db.session.add(Plan(name=name, duration_days=duration, price=price, description=description))
        db.session.commit()
        flash("تمت إضافة الاشتراك.", "success")
    else:
        flash("راجع بيانات الاشتراك.", "danger")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/plan/<int:plan_id>/delete", methods=["POST"])
@admin_required
def delete_plan(plan_id):
    plan = db.session.get(Plan, plan_id)
    if not plan:
        flash("الاشتراك غير موجود.", "danger")
    elif Order.query.filter_by(plan_id=plan_id).first():
        flash("لا يمكن حذف اشتراك مرتبط بطلبات سابقة.", "warning")
    else:
        db.session.delete(plan)
        db.session.commit()
        flash("تم حذف الاشتراك.", "success")
    return redirect(url_for("admin_dashboard"))


def initialize_database():
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(email="admin@gym.com").first():
            admin = User(name="Gym Admin", email="admin@gym.com",
                         password_hash=generate_password_hash("Admin123!"), role="admin")
            db.session.add(admin)
        if Plan.query.count() == 0:
            db.session.add_all([
                Plan(name="Monthly", duration_days=30, price=500, description="اشتراك لمدة شهر كامل"),
                Plan(name="Quarterly", duration_days=90, price=1300, description="اشتراك لمدة 3 شهور"),
                Plan(name="Yearly", duration_days=365, price=4500, description="اشتراك لمدة سنة")
            ])
        if Trainer.query.count() == 0:
            db.session.add_all([
                Trainer(name="Ahmed", specialty="Strength Training"),
                Trainer(name="Mona", specialty="Fitness & Cardio"),
                Trainer(name="Omar", specialty="Bodybuilding")
            ])
        db.session.commit()


initialize_database()

if __name__ == "__main__":
    app.run(debug=True)
