import os
import uuid

from flask import (
    Flask,
    render_template,
    request,
    abort,
    redirect,
    url_for,
    flash
)

from flask_sqlalchemy import SQLAlchemy

from flask_login import (
    LoginManager,
    UserMixin,
    login_user,
    logout_user,
    login_required,
    current_user
)

from werkzeug.utils import secure_filename

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from dotenv import load_dotenv


# =========================================================
# 1. ENVIRONMENT CONFIGURATION
# =========================================================

load_dotenv()

app = Flask(__name__)

secret_key = os.getenv("SECRET_KEY")

if not secret_key:
    raise RuntimeError("SECRET_KEY must be configured in the environment.")

app.config["SECRET_KEY"] = secret_key

database_url = os.getenv(
    "DATABASE_URL",
    "sqlite:///prime_estates.db"
)

# Normalize PostgreSQL URLs for the installed psycopg2 driver.
if database_url.startswith("postgres://"):
    database_url = database_url.replace(
        "postgres://",
        "postgresql://",
        1
    )

if database_url.startswith("postgresql://"):
    database_url = database_url.replace(
        "postgresql://",
        "postgresql+psycopg2://",
        1
    )

app.config["SQLALCHEMY_DATABASE_URI"] = database_url

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.getenv("SESSION_COOKIE_SECURE", "False").lower() == "true"
)

db = SQLAlchemy(app)

# PROPERTY IMAGE UPLOAD CONFIGURATION
app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

def save_property_image(uploaded_image):
    if not uploaded_image or not uploaded_image.filename:
        return None

    original_name = secure_filename(uploaded_image.filename)
    extension = os.path.splitext(original_name)[1].lower()

    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValueError("Only JPG, JPEG, PNG and WEBP images are allowed.")

    filename = f"{uuid.uuid4().hex}{extension}"
    destination = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    uploaded_image.save(destination)

    return url_for("static", filename=f"uploads/{filename}")


def save_gallery_images(uploaded_images):
    gallery_urls = []
    valid_images = [
        image for image in uploaded_images
        if image and image.filename
    ]

    if len(valid_images) > 8:
        raise ValueError("You can upload a maximum of 8 gallery images.")

    for image in valid_images:
        image.stream.seek(0, os.SEEK_END)
        file_size = image.stream.tell()
        image.stream.seek(0)

        if file_size > 5 * 1024 * 1024:
            raise ValueError("Each gallery image must be 5 MB or smaller.")

        image_url = save_property_image(image)
        if image_url:
            gallery_urls.append(image_url)

    return gallery_urls


# =========================================================
# 2. LOGIN MANAGEMENT
# =========================================================

login_manager = LoginManager()

login_manager.init_app(app)

login_manager.login_view = "admin_login"

login_manager.login_message = "Please log in to access the administrator dashboard."

login_manager.login_message_category = "warning"


# =========================================================
# 3. ADMINISTRATOR DATABASE MODEL
# =========================================================

class User(UserMixin, db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    email = db.Column(
        db.String(150),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    role = db.Column(
        db.String(20),
        default="admin",
        nullable=False
    )

    def set_password(self, password):

        self.password_hash = generate_password_hash(password)

    def check_password(self, password):

        return check_password_hash(
            self.password_hash,
            password
        )


@login_manager.user_loader
def load_user(user_id):

    try:
        return db.session.get(User, int(user_id))

    except (ValueError, TypeError):
        return None


# =========================================================
# 4. PROPERTY DATABASE MODEL
# =========================================================

class Property(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    title = db.Column(
        db.String(150),
        nullable=False
    )

    location = db.Column(
        db.String(100),
        nullable=False
    )

    state = db.Column(
        db.String(100),
        nullable=False
    )

    property_type = db.Column(
        db.String(50),
        nullable=False
    )

    purpose = db.Column(
        db.String(20),
        nullable=False
    )

    price = db.Column(
        db.Float,
        nullable=False
    )

    bedrooms = db.Column(
        db.Integer,
        default=0
    )

    bathrooms = db.Column(
        db.Integer,
        default=0
    )

    sqft = db.Column(
        db.Integer,
        default=0
    )

    description = db.Column(
        db.Text,
        nullable=False
    )

    image_url = db.Column(
        db.String(500),
        nullable=False
    )


# =========================================================

# =========================================================

# =========================================================
# PROPERTY IMAGE GALLERY MODEL
# =========================================================

class PropertyImage(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    property_id = db.Column(
        db.Integer,
        db.ForeignKey("property.id"),
        nullable=False
    )

    image_url = db.Column(
        db.String(500),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.current_timestamp()
    )

    property = db.relationship(
        "Property",
        backref=db.backref(
            "gallery_images",
            lazy=True,
            cascade="all, delete-orphan"
        )
    )

# 5. CUSTOMER PROPERTY INQUIRY MODEL
# =========================================================

class Inquiry(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    property_id = db.Column(
        db.Integer,
        db.ForeignKey("property.id"),
        nullable=False
    )

    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    message = db.Column(db.Text, nullable=False)

    status = db.Column(
        db.String(20),
        default="New",
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.current_timestamp()
    )

    property = db.relationship(
        "Property",
        backref=db.backref("inquiries", lazy=True)
    )


# =========================================================
# GENERAL WEBSITE CONTACT MESSAGES
# =========================================================

class ContactMessage(db.Model):

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(30), nullable=True)
    subject = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default="New", nullable=False)
    created_at = db.Column(
        db.DateTime,
        server_default=db.func.current_timestamp()
    )

# 5. SAMPLE PROPERTY DATA
# =========================================================

sample_properties = [

    {
        "title": "Modern Luxury Residence",
        "location": "Beverly Hills",
        "state": "California",
        "property_type": "House",
        "purpose": "Buy",
        "price": 2850000,
        "bedrooms": 5,
        "bathrooms": 4,
        "sqft": 4200,
        "description": "A stunning modern residence featuring elegant architecture, spacious interiors, premium finishes and beautiful outdoor living spaces.",
        "image_url": "https://images.unsplash.com/photo-1600607687920-4e2a09cf159d?w=1000"
    },

    {
        "title": "Luxury City Apartment",
        "location": "Manhattan",
        "state": "New York",
        "property_type": "Apartment",
        "purpose": "Rent",
        "price": 8500,
        "bedrooms": 3,
        "bathrooms": 2,
        "sqft": 1850,
        "description": "An elegant city apartment offering sophisticated interiors and convenient access to Manhattan attractions.",
        "image_url": "https://images.unsplash.com/photo-1600210492486-724fe5c67fb0?w=1000"
    },

    {
        "title": "Contemporary Waterfront Villa",
        "location": "Miami",
        "state": "Florida",
        "property_type": "Villa",
        "purpose": "Buy",
        "price": 3450000,
        "bedrooms": 6,
        "bathrooms": 5,
        "sqft": 5100,
        "description": "A beautiful waterfront villa with contemporary architecture, spacious living areas and exceptional views.",
        "image_url": "https://images.unsplash.com/photo-1600566753086-00f18fb6b3ea?w=1000"
    },

    {
        "title": "Elegant Family Home",
        "location": "Austin",
        "state": "Texas",
        "property_type": "House",
        "purpose": "Buy",
        "price": 950000,
        "bedrooms": 4,
        "bathrooms": 3,
        "sqft": 3100,
        "description": "A welcoming family home combining modern comfort, beautiful design and generous living space.",
        "image_url": "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=1000"
    },

    {
        "title": "Premium Downtown Apartment",
        "location": "Chicago",
        "state": "Illinois",
        "property_type": "Apartment",
        "purpose": "Rent",
        "price": 4200,
        "bedrooms": 2,
        "bathrooms": 2,
        "sqft": 1400,
        "description": "A premium downtown apartment with stylish interiors and excellent city accessibility.",
        "image_url": "https://images.unsplash.com/photo-1600566753190-17f0baa2a6c3?w=1000"
    },

    {
        "title": "Private Luxury Estate",
        "location": "Scottsdale",
        "state": "Arizona",
        "property_type": "Villa",
        "purpose": "Rent",
        "price": 12000,
        "bedrooms": 5,
        "bathrooms": 4,
        "sqft": 4600,
        "description": "A private luxury estate with beautiful architecture, generous outdoor space and premium amenities.",
        "image_url": "https://images.unsplash.com/photo-1600607687920-4e2a09cf159d?w=1000"
    },
    {
        "title": "Oceanfront Luxury Mansion",
        "location": "Malibu",
        "state": "California",
        "property_type": "Villa",
        "purpose": "Buy",
        "price": 4200000,
        "bedrooms": 6,
        "bathrooms": 5,
        "sqft": 5800,
        "description": "An extraordinary oceanfront mansion featuring panoramic ocean views, elegant interiors and private outdoor entertainment spaces.",
        "image_url": "https://images.unsplash.com/photo-1613490493576-7fde63acd811?w=1000"
    },
    {
        "title": "Modern Penthouse Apartment",
        "location": "Los Angeles",
        "state": "California",
        "property_type": "Apartment",
        "purpose": "Rent",
        "price": 9500,
        "bedrooms": 3,
        "bathrooms": 3,
        "sqft": 2200,
        "description": "A sophisticated penthouse with panoramic city views, contemporary finishes and an expansive private terrace.",
        "image_url": "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=1000"
    },
    {
        "title": "Exclusive Golf Course Estate",
        "location": "Scottsdale",
        "state": "Arizona",
        "property_type": "House",
        "purpose": "Buy",
        "price": 1850000,
        "bedrooms": 5,
        "bathrooms": 4,
        "sqft": 3900,
        "description": "A beautiful estate overlooking a golf course with spacious living areas and premium finishes.",
        "image_url": "https://images.unsplash.com/photo-1600566753086-00f18fb6b3ea?w=1000"
    },
    {
        "title": "Contemporary Lakefront Home",
        "location": "Orlando",
        "state": "Florida",
        "property_type": "House",
        "purpose": "Buy",
        "price": 1250000,
        "bedrooms": 4,
        "bathrooms": 3,
        "sqft": 3300,
        "description": "A contemporary lakefront home with beautiful water views, open-plan interiors and a private garden.",
        "image_url": "https://images.unsplash.com/photo-1600607687920-4e2a09cf159d?w=1000"
    },
    {
        "title": "Luxury Skyline Residence",
        "location": "Seattle",
        "state": "Washington",
        "property_type": "Apartment",
        "purpose": "Rent",
        "price": 5800,
        "bedrooms": 2,
        "bathrooms": 2,
        "sqft": 1600,
        "description": "A stylish high-rise residence offering breathtaking skyline views and modern luxury amenities.",
        "image_url": "https://images.unsplash.com/photo-1600210492486-724fe5c67fb0?w=1000"
    },
    {
        "title": "Private Mediterranean Villa",
        "location": "San Diego",
        "state": "California",
        "property_type": "Villa",
        "purpose": "Buy",
        "price": 2750000,
        "bedrooms": 5,
        "bathrooms": 4,
        "sqft": 4400,
        "description": "A Mediterranean-inspired villa with elegant architecture, landscaped gardens and a private swimming pool.",
        "image_url": "https://images.unsplash.com/photo-1600566753190-17f0baa2a6c3?w=1000"
    },
    {
        "title": "Executive Downtown Residence",
        "location": "Boston",
        "state": "Massachusetts",
        "property_type": "Apartment",
        "purpose": "Rent",
        "price": 6200,
        "bedrooms": 3,
        "bathrooms": 2,
        "sqft": 1750,
        "description": "An executive apartment with premium interiors, modern appliances and convenient downtown access.",
        "image_url": "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=1000"
    },
    {
        "title": "Grand Family Estate",
        "location": "Charlotte",
        "state": "North Carolina",
        "property_type": "House",
        "purpose": "Buy",
        "price": 1450000,
        "bedrooms": 5,
        "bathrooms": 4,
        "sqft": 4100,
        "description": "A spacious family estate featuring generous bedrooms, elegant entertaining areas and beautifully landscaped grounds.",
        "image_url": "https://images.unsplash.com/photo-1600566753086-00f18fb6b3ea?w=1000"
    },
    {
        "title": "Luxury Coastal Apartment",
        "location": "Tampa",
        "state": "Florida",
        "property_type": "Apartment",
        "purpose": "Rent",
        "price": 4800,
        "bedrooms": 2,
        "bathrooms": 2,
        "sqft": 1500,
        "description": "A premium coastal apartment with stylish interiors, excellent amenities and convenient access to waterfront attractions.",
        "image_url": "https://images.unsplash.com/photo-1600210492486-724fe5c67fb0?w=1000"
    }

]


# =========================================================
# 6. DATABASE INITIALIZATION
# =========================================================

def initialize_database():

    with app.app_context():

        db.create_all()

        existing_titles = {
            item.title
            for item in Property.query.all()
        }

        added_count = 0

        for item in sample_properties:

            if item["title"] not in existing_titles:

                db.session.add(Property(**item))
                added_count += 1

        db.session.commit()

        print(f"{added_count} new properties added successfully!")
        print(f"Total properties in database: {Property.query.count()}")

        print("Prime Estates database initialized successfully!")
# =========================================================
# 7. HOME PAGE
# =========================================================

@app.route("/")
def home():

    featured_properties = Property.query.limit(3).all()

    return render_template(
        "index.html",
        featured_properties=featured_properties
    )


# =========================================================
# 8. PROPERTY LISTINGS AND SEARCH FILTERS
# =========================================================

@app.route("/properties")
def properties():

    query = Property.query

    location = request.args.get(
        "location",
        ""
    ).strip()

    property_type = request.args.get(
        "type",
        ""
    ).strip()

    purpose = request.args.get(
        "purpose",
        ""
    ).strip()

    if location:

        query = query.filter(
            db.or_(
                Property.location.ilike(f"%{location}%"),
                Property.state.ilike(f"%{location}%")
            )
        )

    if property_type:

        query = query.filter(
            Property.property_type == property_type
        )

    if purpose in ["Buy", "Rent"]:

        query = query.filter(
            Property.purpose == purpose
        )

    all_properties = query.order_by(
        Property.id.desc()
    ).all()

    return render_template(
        "properties.html",
        properties=all_properties,
        location=location,
        selected_type=property_type,
        selected_purpose=purpose
    )


# =========================================================
# 9. INDIVIDUAL PROPERTY DETAILS
# =========================================================

@app.route("/property/<int:property_id>")
def property_detail(property_id):

    property_item = db.session.get(
        Property,
        property_id
    )

    if property_item is None:

        abort(404)

    return render_template(
        "property_detail.html",
        property=property_item
    )


# =========================================================
# 10. ABOUT PAGE
# =========================================================

@app.route("/about")
def about():

    return render_template("about.html")


# =========================================================
# 11. CONTACT PAGE
# =========================================================

@app.route("/contact", methods=["GET", "POST"])
def contact():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()

        if not all([name, email, subject, message]):
            flash("Please complete all required fields.", "error")
            return redirect(url_for("contact"))

        if len(name) > 120 or len(email) > 150:
            flash("Your name or email is too long.", "error")
            return redirect(url_for("contact"))

        if len(phone) > 30 or len(subject) > 150:
            flash("One or more fields exceed the allowed length.", "error")
            return redirect(url_for("contact"))

        if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            flash("Please enter a valid email address.", "error")
            return redirect(url_for("contact"))

        if len(message) > 5000:
            flash("Your message is too long.", "error")
            return redirect(url_for("contact"))

        contact_message = ContactMessage(
            name=name,
            email=email,
            phone=phone or None,
            subject=subject,
            message=message
        )

        try:
            db.session.add(contact_message)
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Unable to save contact message.")
            flash("We could not send your message. Please try again.", "error")
            return redirect(url_for("contact"))

        flash("Thank you! Your message has been sent successfully.", "success")
        return redirect(url_for("contact"))

    return render_template("contact.html")


# =========================================================
# 12. ADMINISTRATOR LOGIN
# =========================================================

@app.route(
    "/admin/login",
    methods=["GET", "POST"]
)
def admin_login():

    if current_user.is_authenticated:

        if current_user.role == "admin":

            return redirect(
                url_for("admin_dashboard")
            )

        logout_user()

    if request.method == "POST":

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        user = User.query.filter_by(
            email=email
        ).first()

        if (
            user
            and user.role == "admin"
            and user.check_password(password)
        ):

            login_user(user)

            flash(
                "Welcome to Prime Estates Administration!",
                "success"
            )

            return redirect(
                url_for("admin_dashboard")
            )

        flash(
            "Invalid administrator email or password.",
            "error"
        )

    return render_template(
        "admin/login.html"
    )


# =========================================================
# 13. ADMINISTRATOR DASHBOARD
# =========================================================


# =========================================================
# CUSTOMER PROPERTY INQUIRY SUBMISSION
# =========================================================

@app.route("/property/<int:property_id>/inquire", methods=["POST"])
def submit_inquiry(property_id):

    property_item = db.session.get(Property, property_id)

    if property_item is None:
        abort(404)

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()
    message = request.form.get("message", "").strip()

    if not all([name, email, phone, message]):
        flash("Please complete all enquiry fields.", "error")
        return redirect(url_for("property_detail", property_id=property_id))

    if len(name) > 120 or len(email) > 120 or len(phone) > 30:
        flash("One or more fields are too long.", "error")
        return redirect(url_for("property_detail", property_id=property_id))

    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        flash("Please enter a valid email address.", "error")
        return redirect(url_for("property_detail", property_id=property_id))

    if len(message) > 5000:
        flash("Your message is too long.", "error")
        return redirect(url_for("property_detail", property_id=property_id))

    inquiry = Inquiry(
        property_id=property_item.id,
        name=name,
        email=email,
        phone=phone,
        message=message,
        status="New"
    )

    db.session.add(inquiry)
    db.session.commit()

    flash("Your enquiry has been submitted successfully. Our team will contact you soon.", "success")

    return redirect(url_for("property_detail", property_id=property_id))


# =========================================================
# ADMIN CUSTOMER INQUIRIES
# =========================================================

@app.route("/admin/enquiries")
@login_required
def admin_enquiries():

    if current_user.role != "admin":
        abort(403)

    inquiries = Inquiry.query.order_by(
        Inquiry.created_at.desc()
    ).all()

    return render_template(
        "admin/enquiries.html",
        inquiries=inquiries
    )


@app.route("/admin/enquiry/<int:inquiry_id>/update", methods=["POST"])
@login_required
def update_enquiry(inquiry_id):

    if current_user.role != "admin":
        abort(403)

    inquiry = db.session.get(Inquiry, inquiry_id)

    if inquiry is None:
        abort(404)

    new_status = request.form.get("status", "").strip()

    if new_status not in ["New", "Contacted", "Closed"]:
        flash("Invalid enquiry status.", "error")
        return redirect(url_for("admin_enquiries"))

    inquiry.status = new_status
    db.session.commit()

    flash("Enquiry status updated successfully.", "success")

    return redirect(url_for("admin_enquiries"))

@app.route("/admin/contact-messages")
@login_required
def admin_contact_messages():

    if current_user.role != "admin":
        abort(403)

    contact_messages = ContactMessage.query.order_by(
        ContactMessage.created_at.desc()
    ).all()

    return render_template(
        "admin/contact_messages.html",
        contact_messages=contact_messages
    )


@app.route("/admin/contact-message/<int:message_id>/update", methods=["POST"])
@login_required
def update_contact_message(message_id):

    if current_user.role != "admin":
        abort(403)

    contact_message = db.session.get(ContactMessage, message_id)

    if contact_message is None:
        abort(404)

    new_status = request.form.get("status", "").strip()

    if new_status not in ["New", "Read", "Replied", "Closed"]:
        flash("Invalid contact message status.", "error")
        return redirect(url_for("admin_contact_messages"))

    contact_message.status = new_status
    db.session.commit()

    flash("Contact message status updated successfully.", "success")

    return redirect(url_for("admin_contact_messages"))

@app.route("/admin/dashboard")
@login_required
def admin_dashboard():

    if current_user.role != "admin":

        abort(403)

    total_properties = Property.query.count()

    buy_properties = Property.query.filter_by(
        purpose="Buy"
    ).count()

    rent_properties = Property.query.filter_by(
        purpose="Rent"
    ).count()

    all_properties = Property.query.order_by(
        Property.id.desc()
    ).all()

    return render_template(
        "admin/dashboard.html",
        total_properties=total_properties,
        buy_properties=buy_properties,
        rent_properties=rent_properties,
        properties=all_properties
    )


# =========================================================

# =========================================================
# 13A. ADD NEW PROPERTY
# =========================================================

@app.route("/admin/property/add", methods=["GET", "POST"])
@login_required
def add_property():

    if current_user.role != "admin":
        abort(403)

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        location = request.form.get("location", "").strip()
        state = request.form.get("state", "").strip()
        property_type = request.form.get("property_type", "").strip()
        purpose = request.form.get("purpose", "").strip()
        description = request.form.get("description", "").strip()
        image_url = request.form.get("image_url", "").strip()

        try:
            price = float(request.form.get("price", 0))
            bedrooms = int(request.form.get("bedrooms", 0))
            bathrooms = int(request.form.get("bathrooms", 0))
            sqft = int(request.form.get("sqft", 0))
        except ValueError:
            flash("Please enter valid numerical values.", "danger")
            return redirect(url_for("add_property"))

        if not all([title, location, state, property_type, purpose, description]):
            flash("Please complete all required fields.", "danger")
            return redirect(url_for("add_property"))

        if price <= 0 or bedrooms < 0 or bathrooms < 0 or sqft < 0:
            flash("Please enter valid property measurements and price.", "danger")
            return redirect(url_for("add_property"))

        try:
            uploaded_image_url = save_property_image(
                request.files.get("image_file")
            )
            if uploaded_image_url:
                image_url = uploaded_image_url
        except ValueError as error:
            flash(str(error), "danger")
            return redirect(url_for("add_property"))

        new_property = Property(
            title=title,
            location=location,
            state=state,
            property_type=property_type,
            purpose=purpose,
            price=price,
            bedrooms=bedrooms,
            bathrooms=bathrooms,
            sqft=sqft,
            description=description,
            image_url=image_url
        )

        db.session.add(new_property)

        try:
            db.session.flush()
            gallery_urls = save_gallery_images(
                request.files.getlist("gallery_images")
            )

            for gallery_url in gallery_urls:
                db.session.add(PropertyImage(
                    property_id=new_property.id,
                    image_url=gallery_url
                ))

        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
            return redirect(url_for("add_property"))

        db.session.commit()

        flash("Property added successfully!", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template("admin/add_property.html")


# =========================================================
# 13B. EDIT PROPERTY
# =========================================================

@app.route("/admin/property/<int:property_id>/edit", methods=["GET", "POST"])
@login_required
def edit_property(property_id):

    if current_user.role != "admin":
        abort(403)

    property_item = db.session.get(Property, property_id)

    if property_item is None:
        abort(404)

    if request.method == "POST":

        try:
            price = float(request.form.get("price", 0))
            bedrooms = int(request.form.get("bedrooms", 0))
            bathrooms = int(request.form.get("bathrooms", 0))
            sqft = int(request.form.get("sqft", 0))
        except ValueError:
            flash("Please enter valid numerical values.", "danger")
            return redirect(url_for("edit_property", property_id=property_id))

        title = request.form.get("title", "").strip()
        location = request.form.get("location", "").strip()
        state = request.form.get("state", "").strip()
        property_type = request.form.get("property_type", "").strip()
        purpose = request.form.get("purpose", "").strip()
        description = request.form.get("description", "").strip()
        image_url = request.form.get("image_url", "").strip()

        if not all([title, location, state, property_type, purpose, description]):
            flash("Please complete all required fields.", "danger")
            return redirect(url_for("edit_property", property_id=property_id))

        if price <= 0 or bedrooms < 0 or bathrooms < 0 or sqft < 0:
            flash("Please enter valid measurements and price.", "danger")
            return redirect(url_for("edit_property", property_id=property_id))

        property_item.title = title
        property_item.location = location
        property_item.state = state
        property_item.property_type = property_type
        property_item.purpose = purpose
        property_item.price = price
        property_item.bedrooms = bedrooms
        property_item.bathrooms = bathrooms
        property_item.sqft = sqft
        property_item.description = description
        try:
            uploaded_image_url = save_property_image(
                request.files.get("image_file")
            )
            if uploaded_image_url:
                image_url = uploaded_image_url
            elif not image_url:
                image_url = property_item.image_url
        except ValueError as error:
            flash(str(error), "danger")
            return redirect(url_for("edit_property", property_id=property_id))

        property_item.image_url = image_url

        try:
            gallery_urls = save_gallery_images(
                request.files.getlist("gallery_images")
            )

            for gallery_url in gallery_urls:
                db.session.add(PropertyImage(
                    property_id=property_item.id,
                    image_url=gallery_url
                ))

        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
            return redirect(url_for("edit_property", property_id=property_id))

        db.session.commit()

        flash("Property updated successfully!", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template(
        "admin/edit_property.html",
        property=property_item
    )

# 14. DELETE PROPERTY
# =========================================================

@app.route("/admin/property/<int:property_id>/delete", methods=["POST"])
@login_required
def delete_property(property_id):
    if current_user.role != "admin":
        abort(403)

    property_item = db.session.get(Property, property_id)

    if property_item is None:
        abort(404)

    try:
        db.session.delete(property_item)
        db.session.commit()
        flash("Property deleted successfully.", "success")
    except Exception:
        db.session.rollback()
        app.logger.exception("Error deleting property.")
        flash("Unable to delete this property.", "danger")

    return redirect(url_for("admin_dashboard"))


# 15. ADMINISTRATOR LOGOUT
# =========================================================

@app.route("/admin/logout")
@login_required
def admin_logout():

    logout_user()

    flash(
        "You have successfully logged out.",
        "success"
    )

    return redirect(
        url_for("admin_login")
    )


# =========================================================
# 15. HEALTH CHECK
# =========================================================

@app.route("/health")
def health():

    return {
        "status": "success",
        "message": "Prime Estates database is running!"
    }


# =========================================================
# 16. ERROR HANDLERS
# =========================================================

@app.errorhandler(403)
def forbidden(error):

    return "Access denied. You are not authorized to view this page.", 403


@app.errorhandler(404)
def page_not_found(error):

    return "The requested page could not be found.", 404


# =========================================================
# =========================================================
# 17. APPLICATION STARTUP
# =========================================================

# Initialize database when loaded by Gunicorn on Render,
# unless a controlled migration is in progress.
if (
    __name__ != "__main__"
    and os.getenv("SKIP_DB_INIT", "False").lower() != "true"
):
    initialize_database()


if __name__ == "__main__":

    initialize_database()

    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 5000)),
        debug=False
    )


