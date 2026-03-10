from flask import Flask, render_template, redirect, url_for, request, flash, make_response
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin,
    login_user, logout_user,
    login_required, current_user
)
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
from xhtml2pdf import pisa
from io import BytesIO
import os
import secrets

app = Flask(__name__)
app.config['SECRET_KEY'] = 'cali-apartments-secret'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'images', 'houses')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}

# ---------------- MAIL CONFIG ----------------
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'derekush02@gmail.com'
app.config['MAIL_PASSWORD'] = 'aprlobwwxwodvqoz'
app.config['MAIL_DEFAULT_SENDER'] = ('Cali Apartments', 'derekush02@gmail.com')

db = SQLAlchemy(app)
mail = Mail(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'tenant_login'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def send_approval_email(to_email, full_name, house_number):
    try:
        msg = Message(
            subject='🏠 Booking Approved - Cali Apartments',
            recipients=[to_email]
        )
        msg.body = f"""Hi {full_name},

Great news! Your booking request for House {house_number} at Cali Apartments has been approved.

You can now log in to your tenant account using the details below:

  Login page        : http://127.0.0.1:5000/tenant/login
  House Number      : {house_number}
  Temporary Password: 0000

Important: Once you log in, you will be asked to set your own password immediately.

Welcome to Cali Apartments!

— The Cali Apartments Team
"""
        mail.send(msg)
        return True
    except Exception as e:
        print(f"Email error: {e}")
        return False


def send_reset_email(to_email, reset_link, name):
    try:
        msg = Message(
            subject='🔑 Password Reset - Cali Apartments',
            recipients=[to_email]
        )
        msg.body = f"""Hi {name},

We received a request to reset your Cali Apartments password.

Click the link below to reset it:

  {reset_link}

This link expires in 1 hour. If you did not request a password reset, ignore this email.

— The Cali Apartments Team
"""
        mail.send(msg)
        return True
    except Exception as e:
        print(f"Reset email error: {e}")
        return False


# ---------------- MODELS ----------------

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=True)
    house_number = db.Column(db.String(20), nullable=True)
    email = db.Column(db.String(120), nullable=True)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    property_id = db.Column(db.Integer, db.ForeignKey('property.id'))
    password_set = db.Column(db.Boolean, default=False)

    payments = db.relationship('Payment', backref='tenant', lazy=True)
    maintenance_requests = db.relationship('MaintenanceRequest', backref='tenant', lazy=True)


class Property(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    house_number = db.Column(db.String(20), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=False)
    rent = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default='Available')
    image_filename = db.Column(db.String(200), nullable=True)


class BookingRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    id_number = db.Column(db.String(30), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    house_number = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), default='Pending')
    date_submitted = db.Column(db.DateTime, default=datetime.utcnow)


class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    month = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), default='Paid')
    date_paid = db.Column(db.DateTime, default=datetime.utcnow)


class MaintenanceRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    issue = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='Open')
    date_submitted = db.Column(db.DateTime, default=datetime.utcnow)


class PasswordResetToken(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    token = db.Column(db.String(100), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    used = db.Column(db.Boolean, default=False)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ---------------- PUBLIC ----------------

@app.route('/')
def home():
    return render_template('public/landing.html')


@app.route('/houses')
def houses():
    properties = Property.query.filter_by(status='Available').all()
    return render_template('public/houses.html', properties=properties)


@app.route('/houses/<house_number>')
def house_detail(house_number):
    property = Property.query.filter_by(house_number=house_number).first_or_404()
    return render_template('public/housedetails.html', property=property)


@app.route('/houses/<house_number>/book', methods=['GET', 'POST'])
def book_house(house_number):
    property = Property.query.filter_by(house_number=house_number).first_or_404()

    if property.status != 'Available':
        flash("This house is no longer available.", "danger")
        return redirect(url_for('houses'))

    if request.method == 'POST':
        existing = BookingRequest.query.filter_by(
            house_number=house_number, status='Pending'
        ).first()
        if existing:
            flash("This house already has a pending booking.", "danger")
            return redirect(url_for('house_detail', house_number=house_number))

        booking = BookingRequest(
            full_name=request.form['full_name'],
            phone=request.form['phone'],
            id_number=request.form['id_number'],
            email=request.form['email'],
            house_number=house_number
        )
        db.session.add(booking)
        db.session.commit()
        flash("Booking submitted! You'll receive an email once it's approved.", "success")
        return redirect(url_for('houses'))

    return render_template('public/bookhouse.html', property=property)


# ---------------- TENANT AUTH ----------------

@app.route('/tenant/login', methods=['GET', 'POST'])
def tenant_login():
    if request.method == 'POST':
        house_number = request.form['house_number']
        password = request.form['password']

        tenant = User.query.filter_by(house_number=house_number, role='tenant').first()

        if tenant and check_password_hash(tenant.password, password):
            login_user(tenant)
            if not tenant.password_set:
                return redirect(url_for('set_password'))
            return redirect(url_for('tenant_dashboard'))

        flash("Invalid credentials.", "danger")

    return render_template('tenant/login.html')


@app.route('/tenant/forgot-password', methods=['GET', 'POST'])
def tenant_forgot_password():
    if request.method == 'POST':
        house_number = request.form['house_number']
        email = request.form['email']

        tenant = User.query.filter_by(house_number=house_number, role='tenant', email=email).first()

        if tenant:
            token = secrets.token_urlsafe(32)
            reset = PasswordResetToken(user_id=tenant.id, token=token)
            db.session.add(reset)
            db.session.commit()

            reset_link = url_for('tenant_reset_password', token=token, _external=True)
            send_reset_email(email, reset_link, f"House {house_number}")

        flash("If that account exists, a reset link has been sent to your email.", "success")
        return redirect(url_for('tenant_login'))

    return render_template('tenant/forgotpassword.html')


@app.route('/tenant/reset-password/<token>', methods=['GET', 'POST'])
def tenant_reset_password(token):
    reset = PasswordResetToken.query.filter_by(token=token, used=False).first()

    if not reset:
        flash("Invalid or expired reset link.", "danger")
        return redirect(url_for('tenant_login'))

    diff = datetime.utcnow() - reset.created_at
    if diff.total_seconds() > 3600:
        flash("Reset link has expired. Please request a new one.", "danger")
        return redirect(url_for('tenant_forgot_password'))

    if request.method == 'POST':
        password = request.form['password']
        confirm = request.form['confirm_password']

        if password != confirm:
            flash("Passwords do not match.", "danger")
            return redirect(url_for('tenant_reset_password', token=token))
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return redirect(url_for('tenant_reset_password', token=token))

        user = User.query.get(reset.user_id)
        user.password = generate_password_hash(password)
        user.password_set = True
        reset.used = True
        db.session.commit()

        flash("Password reset successfully! Please log in.", "success")
        return redirect(url_for('tenant_login'))

    return render_template('tenant/resetpassword.html', token=token)


@app.route('/tenant/set-password', methods=['GET', 'POST'])
@login_required
def set_password():
    if current_user.role != 'tenant':
        return redirect(url_for('home'))
    if current_user.password_set:
        return redirect(url_for('tenant_dashboard'))

    if request.method == 'POST':
        password = request.form['password']
        confirm = request.form['confirm_password']

        if password != confirm:
            flash("Passwords do not match.", "danger")
            return redirect(url_for('set_password'))
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return redirect(url_for('set_password'))

        current_user.password = generate_password_hash(password)
        current_user.password_set = True
        db.session.commit()

        flash("Password set! Welcome to Cali Apartments.", "success")
        return redirect(url_for('tenant_dashboard'))

    return render_template('tenant/setpassword.html')


@app.route('/tenant/dashboard')
@login_required
def tenant_dashboard():
    if current_user.role != 'tenant':
        return redirect(url_for('home'))
    property = Property.query.get(current_user.property_id)
    return render_template('tenant/dashboard.html', property=property)


@app.route('/tenant/payments', methods=['GET', 'POST'])
@login_required
def tenant_payments():
    if current_user.role != 'tenant':
        return redirect(url_for('home'))

    if request.method == 'POST':
        payment = Payment(
            tenant_id=current_user.id,
            amount=request.form['amount'],
            month=request.form['month'],
            status='Paid'
        )
        db.session.add(payment)
        db.session.commit()
        flash("Payment recorded successfully.", "success")
        return redirect(url_for('tenant_payments'))

    payments = Payment.query.filter_by(tenant_id=current_user.id).order_by(Payment.date_paid.desc()).all()
    property = Property.query.get(current_user.property_id)
    return render_template('tenant/payments.html', payments=payments, property=property)


@app.route('/tenant/maintenance', methods=['GET', 'POST'])
@login_required
def tenant_maintenance():
    if current_user.role != 'tenant':
        return redirect(url_for('home'))

    if request.method == 'POST':
        req = MaintenanceRequest(
            tenant_id=current_user.id,
            issue=request.form['issue'],
            description=request.form['description']
        )
        db.session.add(req)
        db.session.commit()
        flash("Maintenance request submitted.", "success")
        return redirect(url_for('tenant_maintenance'))

    requests = MaintenanceRequest.query.filter_by(
        tenant_id=current_user.id
    ).order_by(MaintenanceRequest.date_submitted.desc()).all()
    property = Property.query.get(current_user.property_id)
    return render_template('tenant/maintenance.html', requests=requests, property=property)


# ---------------- ADMIN AUTH ----------------

@app.route('/admin/register', methods=['GET', 'POST'])
def admin_register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm = request.form['confirm_password']

        if password != confirm:
            flash("Passwords do not match.", "danger")
            return redirect(url_for('admin_register'))

        if User.query.filter_by(username=username).first():
            flash("Admin already exists.", "danger")
            return redirect(url_for('admin_register'))

        admin = User(
            username=username,
            email=email,
            password=generate_password_hash(password),
            role='admin',
            password_set=True
        )
        db.session.add(admin)
        db.session.commit()
        flash("Admin registered. Login now.", "success")
        return redirect(url_for('admin_login'))

    return render_template('admin/register.html')


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        admin = User.query.filter_by(username=username, role='admin').first()

        if admin and check_password_hash(admin.password, password):
            login_user(admin)
            return redirect(url_for('admin_dashboard'))

        flash("Invalid credentials.", "danger")

    return render_template('admin/login.html')


@app.route('/admin/forgot-password', methods=['GET', 'POST'])
def admin_forgot_password():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']

        admin = User.query.filter_by(username=username, role='admin', email=email).first()

        if admin:
            token = secrets.token_urlsafe(32)
            reset = PasswordResetToken(user_id=admin.id, token=token)
            db.session.add(reset)
            db.session.commit()

            reset_link = url_for('admin_reset_password', token=token, _external=True)
            send_reset_email(email, reset_link, username)

        flash("If that account exists, a reset link has been sent to your email.", "success")
        return redirect(url_for('admin_login'))

    return render_template('admin/forgotpassword.html')


@app.route('/admin/reset-password/<token>', methods=['GET', 'POST'])
def admin_reset_password(token):
    reset = PasswordResetToken.query.filter_by(token=token, used=False).first()

    if not reset:
        flash("Invalid or expired reset link.", "danger")
        return redirect(url_for('admin_login'))

    diff = datetime.utcnow() - reset.created_at
    if diff.total_seconds() > 3600:
        flash("Reset link has expired. Please request a new one.", "danger")
        return redirect(url_for('admin_forgot_password'))

    if request.method == 'POST':
        password = request.form['password']
        confirm = request.form['confirm_password']

        if password != confirm:
            flash("Passwords do not match.", "danger")
            return redirect(url_for('admin_reset_password', token=token))
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return redirect(url_for('admin_reset_password', token=token))

        user = User.query.get(reset.user_id)
        user.password = generate_password_hash(password)
        reset.used = True
        db.session.commit()

        flash("Password reset successfully! Please log in.", "success")
        return redirect(url_for('admin_login'))

    return render_template('admin/resetpassword.html', token=token)


@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    total = Property.query.count()
    available = Property.query.filter_by(status='Available').count()
    occupied = Property.query.filter_by(status='Occupied').count()
    total_tenants = User.query.filter_by(role='tenant').count()
    open_requests = MaintenanceRequest.query.filter_by(status='Open').count()
    total_payments = db.session.query(db.func.sum(Payment.amount)).scalar() or 0
    pending_bookings = BookingRequest.query.filter_by(status='Pending').count()

    return render_template(
        'admin/dashboard.html',
        total=total, available=available, occupied=occupied,
        total_tenants=total_tenants, open_requests=open_requests,
        total_payments=total_payments, pending_bookings=pending_bookings
    )


@app.route('/admin/properties', methods=['GET', 'POST'])
@login_required
def admin_properties():
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    if request.method == 'POST':
        image_filename = None
        file = request.files.get('image')
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            image_filename = filename

        prop = Property(
            house_number=request.form['house_number'],
            description=request.form['description'],
            rent=request.form['rent'],
            image_filename=image_filename
        )
        db.session.add(prop)
        db.session.commit()
        flash("Property added successfully.", "success")

    properties = Property.query.all()
    return render_template('admin/properties.html', properties=properties)


@app.route('/admin/properties/delete/<int:id>')
@login_required
def delete_property(id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    prop = Property.query.get_or_404(id)
    db.session.delete(prop)
    db.session.commit()
    flash("Property deleted.", "success")
    return redirect(url_for('admin_properties'))


@app.route('/admin/tenants')
@login_required
def admin_tenants():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    tenants = User.query.filter_by(role='tenant').all()
    return render_template('admin/tenants.html', tenants=tenants)


@app.route('/admin/tenants/delete/<int:id>')
@login_required
def delete_tenant(id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    tenant = User.query.get_or_404(id)
    if tenant.property_id:
        prop = Property.query.get(tenant.property_id)
        if prop:
            prop.status = 'Available'
    db.session.delete(tenant)
    db.session.commit()
    flash("Tenant removed.", "success")
    return redirect(url_for('admin_tenants'))


@app.route('/admin/payments')
@login_required
def admin_payments():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    payments = Payment.query.order_by(Payment.date_paid.desc()).all()
    total = db.session.query(db.func.sum(Payment.amount)).scalar() or 0
    return render_template('admin/payments.html', payments=payments, total=total)


@app.route('/admin/maintenance')
@login_required
def admin_maintenance():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    requests = MaintenanceRequest.query.order_by(MaintenanceRequest.date_submitted.desc()).all()
    return render_template('admin/maintenance.html', requests=requests)


@app.route('/admin/maintenance/update/<int:id>', methods=['POST'])
@login_required
def update_maintenance(id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    req = MaintenanceRequest.query.get_or_404(id)
    req.status = request.form['status']
    db.session.commit()
    flash("Status updated.", "success")
    return redirect(url_for('admin_maintenance'))


@app.route('/admin/houses')
@login_required
def admin_houses():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    properties = Property.query.all()
    return render_template('admin/houses.html', properties=properties)


@app.route('/admin/bookings')
@login_required
def admin_bookings():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    bookings = BookingRequest.query.order_by(BookingRequest.date_submitted.desc()).all()
    return render_template('admin/bookings.html', bookings=bookings)


@app.route('/admin/bookings/approve/<int:id>')
@login_required
def approve_booking(id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    booking = BookingRequest.query.get_or_404(id)

    if booking.status != 'Pending':
        flash("Booking already processed.", "danger")
        return redirect(url_for('admin_bookings'))

    house = Property.query.filter_by(house_number=booking.house_number).first()

    if not house or house.status == 'Occupied':
        flash("House is no longer available.", "danger")
        return redirect(url_for('admin_bookings'))

    tenant = User(
        house_number=booking.house_number,
        email=booking.email,
        password=generate_password_hash('0000'),
        role='tenant',
        property_id=house.id,
        password_set=False
    )
    house.status = 'Occupied'
    booking.status = 'Approved'

    db.session.add(tenant)
    db.session.commit()

    email_sent = send_approval_email(
        to_email=booking.email,
        full_name=booking.full_name,
        house_number=booking.house_number
    )

    if email_sent:
        flash(f"Booking approved! Email sent to {booking.email}.", "success")
    else:
        flash(f"Approved but email failed. Tell tenant manually — House: {booking.house_number}, Password: 0000", "danger")

    return redirect(url_for('admin_bookings'))


@app.route('/admin/bookings/reject/<int:id>')
@login_required
def reject_booking(id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    booking = BookingRequest.query.get_or_404(id)
    booking.status = 'Rejected'
    db.session.commit()
    flash("Booking rejected.", "success")
    return redirect(url_for('admin_bookings'))


# ---------------- REPORTS ----------------

@app.route('/admin/reports')
@login_required
def admin_reports():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    return render_template('admin/reports.html')


@app.route('/admin/reports/occupancy')
@login_required
def report_occupancy():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    properties = Property.query.all()
    total = len(properties)
    occupied = sum(1 for p in properties if p.status == 'Occupied')
    available = sum(1 for p in properties if p.status == 'Available')
    tenants = User.query.filter_by(role='tenant').all()
    tenant_map = {t.house_number: t for t in tenants}
    generated = datetime.utcnow().strftime('%d %b %Y, %H:%M')
    return render_template('admin/reportoccupancy.html',
        properties=properties, total=total, occupied=occupied,
        available=available, tenant_map=tenant_map, generated=generated)


@app.route('/admin/reports/occupancy/pdf')
@login_required
def report_occupancy_pdf():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    properties = Property.query.all()
    total = len(properties)
    occupied = sum(1 for p in properties if p.status == 'Occupied')
    available = sum(1 for p in properties if p.status == 'Available')
    tenants = User.query.filter_by(role='tenant').all()
    tenant_map = {t.house_number: t for t in tenants}
    generated = datetime.utcnow().strftime('%d %b %Y, %H:%M')
    html = render_template('admin/reportoccupancy.html',
        properties=properties, total=total, occupied=occupied,
        available=available, tenant_map=tenant_map, generated=generated, pdf=True)
    buf = BytesIO()
    pisa.CreatePDF(html, dest=buf)
    pdf = buf.getvalue()
    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = 'attachment; filename=occupancy_report.pdf'
    return response


@app.route('/admin/reports/revenue')
@login_required
def report_revenue():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    payments = Payment.query.order_by(Payment.month).all()
    total = sum(p.amount for p in payments)
    # Group by month
    by_month = {}
    for p in payments:
        by_month.setdefault(p.month, 0)
        by_month[p.month] += p.amount
    tenants = {u.id: u for u in User.query.filter_by(role='tenant').all()}
    generated = datetime.utcnow().strftime('%d %b %Y, %H:%M')
    return render_template('admin/reportrevenue.html',
        payments=payments, total=total, by_month=by_month,
        tenants=tenants, generated=generated)


@app.route('/admin/reports/revenue/pdf')
@login_required
def report_revenue_pdf():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    payments = Payment.query.order_by(Payment.month).all()
    total = sum(p.amount for p in payments)
    by_month = {}
    for p in payments:
        by_month.setdefault(p.month, 0)
        by_month[p.month] += p.amount
    tenants = {u.id: u for u in User.query.filter_by(role='tenant').all()}
    generated = datetime.utcnow().strftime('%d %b %Y, %H:%M')
    html = render_template('admin/reportrevenue.html',
        payments=payments, total=total, by_month=by_month,
        tenants=tenants, generated=generated, pdf=True)
    buf = BytesIO()
    pisa.CreatePDF(html, dest=buf)
    pdf = buf.getvalue()
    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = 'attachment; filename=revenue_report.pdf'
    return response


@app.route('/admin/reports/maintenance')
@login_required
def report_maintenance():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    reqs = MaintenanceRequest.query.order_by(MaintenanceRequest.date_submitted.desc()).all()
    total = len(reqs)
    open_count = sum(1 for r in reqs if r.status == 'Open')
    in_progress = sum(1 for r in reqs if r.status == 'In Progress')
    resolved = sum(1 for r in reqs if r.status == 'Resolved')
    tenants = {u.id: u for u in User.query.filter_by(role='tenant').all()}
    generated = datetime.utcnow().strftime('%d %b %Y, %H:%M')
    return render_template('admin/reportmaintenance.html',
        reqs=reqs, total=total, open_count=open_count,
        in_progress=in_progress, resolved=resolved,
        tenants=tenants, generated=generated)


@app.route('/admin/reports/maintenance/pdf')
@login_required
def report_maintenance_pdf():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    reqs = MaintenanceRequest.query.order_by(MaintenanceRequest.date_submitted.desc()).all()
    total = len(reqs)
    open_count = sum(1 for r in reqs if r.status == 'Open')
    in_progress = sum(1 for r in reqs if r.status == 'In Progress')
    resolved = sum(1 for r in reqs if r.status == 'Resolved')
    tenants = {u.id: u for u in User.query.filter_by(role='tenant').all()}
    generated = datetime.utcnow().strftime('%d %b %Y, %H:%M')
    html = render_template('admin/reportmaintenance.html',
        reqs=reqs, total=total, open_count=open_count,
        in_progress=in_progress, resolved=resolved,
        tenants=tenants, generated=generated, pdf=True)
    buf = BytesIO()
    pisa.CreatePDF(html, dest=buf)
    pdf = buf.getvalue()
    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = 'attachment; filename=maintenance_report.pdf'
    return response


@app.route('/admin/reports/tenants')
@login_required
def report_tenants():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    tenants = User.query.filter_by(role='tenant').all()
    tenant_data = []
    for t in tenants:
        prop = Property.query.get(t.property_id) if t.property_id else None
        total_paid = sum(p.amount for p in t.payments)
        tenant_data.append({'tenant': t, 'property': prop, 'total_paid': total_paid})
    generated = datetime.utcnow().strftime('%d %b %Y, %H:%M')
    return render_template('admin/reporttenants.html',
        tenant_data=tenant_data, generated=generated)


@app.route('/admin/reports/tenants/pdf')
@login_required
def report_tenants_pdf():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    tenants = User.query.filter_by(role='tenant').all()
    tenant_data = []
    for t in tenants:
        prop = Property.query.get(t.property_id) if t.property_id else None
        total_paid = sum(p.amount for p in t.payments)
        tenant_data.append({'tenant': t, 'property': prop, 'total_paid': total_paid})
    generated = datetime.utcnow().strftime('%d %b %Y, %H:%M')
    html = render_template('admin/reporttenants.html',
        tenant_data=tenant_data, generated=generated, pdf=True)
    buf = BytesIO()
    pisa.CreatePDF(html, dest=buf)
    pdf = buf.getvalue()
    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = 'attachment; filename=tenants_report.pdf'
    return response


# ---------------- LOGOUT ----------------

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

# ---------------- INIT ----------------

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)