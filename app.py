import os
import sqlite3
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, g, jsonify, abort)
from jinja2 import ChoiceLoader, DictLoader
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "db.sqlite")
MANAGER_CODE = "MGR-2026"          # required to register as a manager

app = Flask(__name__)
app.secret_key = "change-this-secret-key"

# --------------------------------------------------------------------------
# Shared template partials (kept in memory so no extra files are needed)
# --------------------------------------------------------------------------
SHARED_TEMPLATES = {
"_head.html": r"""
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css" rel="stylesheet">
<style>
  body{background:#f4f6fb;font-family:'Segoe UI',system-ui,-apple-system,sans-serif;color:#1f2937}
  .navbar{background:linear-gradient(90deg,#1f2a7a,#3b4cca)}
  .navbar .nav-link{color:rgba(255,255,255,.8)!important;font-weight:500}
  .navbar .nav-link:hover,.navbar .nav-link.active{color:#fff!important}
  .navbar .nav-link.active{border-bottom:2px solid #fff}
  .card{border:0;border-radius:.9rem;box-shadow:0 2px 14px rgba(31,42,122,.08)}
  .hero{background:linear-gradient(120deg,#1f2a7a,#3b4cca 60%,#6c7bff);color:#fff;border-radius:1.2rem}
  .stat-icon{width:48px;height:48px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:1.4rem}
  .table thead th{font-size:.72rem;text-transform:uppercase;letter-spacing:.05em;color:#6b7280;white-space:nowrap}
  .auth-card{max-width:460px;margin:2.5rem auto}
  .btn-primary{background:#3b4cca;border-color:#3b4cca}
  .btn-primary:hover{background:#1f2a7a;border-color:#1f2a7a}
  .page-title{font-weight:700;color:#1f2a7a}
  .avatar{width:84px;height:84px;border-radius:50%;background:#3b4cca;color:#fff;font-size:2.2rem;
          display:flex;align-items:center;justify-content:center;margin:0 auto}
</style>
""",
"_nav.html": r"""
{% set ep = request.endpoint %}
<nav class="navbar navbar-expand-lg navbar-dark sticky-top shadow-sm">
  <div class="container">
    <a class="navbar-brand fw-bold" href="{{ url_for('index') }}"><i class="bi bi-calendar-event me-2"></i>EventPro</a>
    <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#nav"><span class="navbar-toggler-icon"></span></button>
    <div class="collapse navbar-collapse" id="nav">
      <ul class="navbar-nav me-auto">
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='index' }}" href="{{ url_for('index') }}">Home</a></li>
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='about' }}" href="{{ url_for('about') }}">About</a></li>
        {% if session.user_id %}
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='dashboard' }}" href="{{ url_for('dashboard') }}">Dashboard</a></li>
        <li class="nav-item"><a class="nav-link {{ 'active' if ep in ('view_events','view_event') }}" href="{{ url_for('view_events') }}">Events</a></li>
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='view_budgets' }}" href="{{ url_for('view_budgets') }}">Budgets</a></li>
        {% if session.role == 'guest' %}
        <li class="nav-item"><a class="nav-link {{ 'active' if ep in ('add_event','edit_event') }}" href="{{ url_for('add_event') }}">Add Event</a></li>
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='add_budget' }}" href="{{ url_for('add_budget') }}">Add Budget</a></li>
        {% else %}
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='cost_management' }}" href="{{ url_for('cost_management') }}">Cost Management</a></li>
        {% endif %}
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='chatbot' }}" href="{{ url_for('chatbot') }}">Chatbot</a></li>
        {% endif %}
      </ul>
      <ul class="navbar-nav">
        {% if session.user_id %}
        <li class="nav-item dropdown">
          <a class="nav-link dropdown-toggle" href="#" data-bs-toggle="dropdown"><i class="bi bi-person-circle me-1"></i>{{ session.name }}
            <span class="badge bg-light text-primary text-capitalize ms-1">{{ session.role }}</span></a>
          <ul class="dropdown-menu dropdown-menu-end">
            <li><a class="dropdown-item" href="{{ url_for('profile') }}"><i class="bi bi-person me-2"></i>Profile</a></li>
            <li><hr class="dropdown-divider"></li>
            <li><a class="dropdown-item text-danger" href="{{ url_for('logout') }}"><i class="bi bi-box-arrow-right me-2"></i>Logout</a></li>
          </ul>
        </li>
        {% else %}
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='manager_login' }}" href="{{ url_for('manager_login') }}">Manager Login</a></li>
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='guest_login' }}" href="{{ url_for('guest_login') }}">Guest Login</a></li>
        <li class="nav-item"><a class="nav-link {{ 'active' if ep=='register' }}" href="{{ url_for('register') }}">Register</a></li>
        {% endif %}
      </ul>
    </div>
  </div>
</nav>
{% with msgs = get_flashed_messages(with_categories=true) %}
{% if msgs %}<div class="container mt-3">
  {% for c, m in msgs %}
  <div class="alert alert-{{ c }} alert-dismissible fade show shadow-sm" role="alert">{{ m }}
    <button type="button" class="btn-close" data-bs-dismiss="alert"></button></div>
  {% endfor %}
</div>{% endif %}
{% endwith %}
""",
"_foot.html": r"""
<footer class="text-center text-muted small py-4">&copy; 2026 EventPro &middot; Event Management Software</footer>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
""",
"_pager.html": r"""
{% if pages > 1 %}
<nav class="mt-3"><ul class="pagination justify-content-center mb-0">
  <li class="page-item {{ 'disabled' if page <= 1 }}"><a class="page-link" href="{{ page_url(page-1) }}">&laquo;</a></li>
  {% for p in range(1, pages+1) %}
  <li class="page-item {{ 'active' if p == page }}"><a class="page-link" href="{{ page_url(p) }}">{{ p }}</a></li>
  {% endfor %}
  <li class="page-item {{ 'disabled' if page >= pages }}"><a class="page-link" href="{{ page_url(page+1) }}">&raquo;</a></li>
</ul></nav>
{% endif %}
""",
}
app.jinja_env.loader = ChoiceLoader([DictLoader(SHARED_TEMPLATES), app.jinja_env.loader])


# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('manager','guest')),
  phone TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  guest_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  event_type TEXT,
  description TEXT,
  event_date TEXT NOT NULL,
  venue TEXT,
  guests_count INTEGER DEFAULT 1,
  status TEXT DEFAULT 'Pending',
  final_cost REAL DEFAULT 0,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE budgets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  guest_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  amount REAL NOT NULL,
  note TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE prices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item TEXT UNIQUE NOT NULL,
  category TEXT,
  unit TEXT,
  unit_price REAL NOT NULL
);
CREATE TABLE costs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  item TEXT NOT NULL,
  quantity REAL NOT NULL,
  unit_price REAL NOT NULL,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def init_db():
    """Create db.sqlite; if it already exists, delete and regenerate it."""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)

    db.execute("INSERT INTO users(name,email,password,role,phone) VALUES(?,?,?,?,?)",
               ("Event Manager", "manager@events.com", generate_password_hash("manager123"), "manager", "9000000001"))
    db.execute("INSERT INTO users(name,email,password,role,phone) VALUES(?,?,?,?,?)",
               ("Demo Guest", "guest@events.com", generate_password_hash("guest123"), "guest", "9000000002"))

    prices = [
        ("Venue Rental", "Venue", "per day", 25000), ("Catering", "Food", "per plate", 650),
        ("Decoration Package", "Decor", "per package", 18000), ("Sound & DJ", "Entertainment", "per event", 12000),
        ("Photography", "Media", "per event", 15000), ("Stage Lighting", "Decor", "per event", 8000),
        ("Security Staff", "Staffing", "per person", 1200), ("Guest Shuttle", "Transport", "per trip", 5000),
        ("Floral Arrangement", "Decor", "per event", 6000), ("Custom Cake", "Food", "per cake", 3500),
    ]
    db.executemany("INSERT INTO prices(item,category,unit,unit_price) VALUES(?,?,?,?)", prices)

    seed_events = [
        ("Sharma Wedding Reception", "Wedding", "Grand reception dinner with live music.", "2027-01-15", "Grand Palace, Belagavi", 250, 400000),
        ("Annual Tech Meetup", "Conference", "Developer community meetup.", "2026-11-10", "Convention Hall", 120, 150000),
        ("Aarav's Birthday Party", "Birthday", "Kids birthday with games.", "2027-02-02", "Green Lawn Resort", 60, 50000),
    ]
    for title, etype, desc, date, venue, n, bud in seed_events:
        cur = db.execute("INSERT INTO events(guest_id,title,event_type,description,event_date,venue,guests_count) VALUES(2,?,?,?,?,?,?)",
                         (title, etype, desc, date, venue, n))
        db.execute("INSERT INTO budgets(event_id,guest_id,amount,note) VALUES(?,2,?,?)", (cur.lastrowid, bud, "Initial budget"))

    seed_costs = {1: [("Venue Rental", 2, 25000), ("Catering", 250, 650), ("Decoration Package", 1, 18000), ("Photography", 1, 15000)],
                  2: [("Venue Rental", 1, 25000), ("Catering", 120, 650), ("Sound & DJ", 1, 12000)]}
    for eid, rows in seed_costs.items():
        for item, qty, up in rows:
            db.execute("INSERT INTO costs(event_id,item,quantity,unit_price) VALUES(?,?,?,?)", (eid, item, qty, up))
        recalc(db, eid)
    db.execute("UPDATE events SET status='Approved' WHERE id=2")
    db.commit()
    db.close()


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def login_required(role=None):
    def deco(f):
        @wraps(f)
        def wrapper(*a, **kw):
            if "user_id" not in session:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("guest_login"))
            if role and session.get("role") != role:
                flash("You do not have access to that page.", "danger")
                return redirect(url_for("dashboard"))
            return f(*a, **kw)
        return wrapper
    return deco


def to_float(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def recalc(db, event_id):
    """Recompute the event's final cost; any cost change puts it back for guest approval."""
    total = db.execute("SELECT COALESCE(SUM(quantity*unit_price),0) FROM costs WHERE event_id=?",
                       (event_id,)).fetchone()[0]
    status = "Awaiting Approval" if total > 0 else "Pending"
    db.execute("UPDATE events SET final_cost=?, status=? WHERE id=?", (total, status, event_id))


def paginate(sql, params, page, per_page=8):
    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM ({sql})", params).fetchone()[0]
    pages = max(1, -(-total // per_page))
    page = min(max(page, 1), pages)
    rows = db.execute(f"{sql} LIMIT ? OFFSET ?", list(params) + [per_page, (page - 1) * per_page]).fetchall()
    return rows, page, pages, total


EVENT_SQL = """
SELECT e.*, u.name AS guest_name, u.email AS guest_email,
  COALESCE((SELECT amount FROM budgets b WHERE b.event_id=e.id ORDER BY b.id DESC LIMIT 1),0) AS budget
FROM events e JOIN users u ON u.id=e.guest_id WHERE 1=1"""


def get_event_or_404(event_id):
    sql, params = EVENT_SQL + " AND e.id=?", [event_id]
    if session["role"] == "guest":
        sql += " AND e.guest_id=?"
        params.append(session["user_id"])
    e = get_db().execute(sql, params).fetchone()
    if not e:
        abort(404)
    return e


def parse_event_form():
    f = request.form
    title, date = f.get("title", "").strip(), f.get("event_date", "").strip()
    try:
        guests = int(f.get("guests_count") or 1)
    except ValueError:
        guests = 0
    if not title or not date or guests < 1:
        return None, "Title, date and a valid guest count are required."
    return dict(title=title, event_type=f.get("event_type", "Other"), description=f.get("description", "").strip(),
                event_date=date, venue=f.get("venue", "").strip(), guests_count=guests), None


@app.context_processor
def helpers():
    def page_url(p):
        args = request.args.to_dict()
        args["page"] = p
        return url_for(request.endpoint, **args)
    return dict(page_url=page_url)


@app.template_filter("inr")
def inr(v):
    return "₹{:,.2f}".format(v or 0)


@app.template_filter("sbadge")
def sbadge(s):
    return {"Approved": "success", "Awaiting Approval": "warning text-dark",
            "Pending": "secondary", "Rejected": "danger"}.get(s, "secondary")


@app.errorhandler(404)
def not_found(_):
    flash("The requested record was not found.", "warning")
    return redirect(url_for("index"))


# --------------------------------------------------------------------------
# Public pages & auth
# --------------------------------------------------------------------------
@app.route("/")
def index():
    db = get_db()
    stats = dict(
        events=db.execute("SELECT COUNT(*) FROM events").fetchone()[0],
        guests=db.execute("SELECT COUNT(*) FROM users WHERE role='guest'").fetchone()[0],
        approved=db.execute("SELECT COUNT(*) FROM events WHERE status='Approved'").fetchone()[0])
    return render_template("index.html", stats=stats)


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        name, email = f.get("name", "").strip(), f.get("email", "").strip().lower()
        role, pw = f.get("role", "guest"), f.get("password", "")
        if not name or not email or len(pw) < 6:
            flash("Name, email and a password of at least 6 characters are required.", "danger")
        elif pw != f.get("confirm"):
            flash("Passwords do not match.", "danger")
        elif role == "manager" and f.get("manager_code") != MANAGER_CODE:
            flash("Invalid manager access code.", "danger")
        else:
            try:
                db = get_db()
                db.execute("INSERT INTO users(name,email,password,role,phone) VALUES(?,?,?,?,?)",
                           (name, email, generate_password_hash(pw), "manager" if role == "manager" else "guest",
                            f.get("phone", "").strip()))
                db.commit()
                flash("Registration successful. Please log in.", "success")
                return redirect(url_for("manager_login" if role == "manager" else "guest_login"))
            except sqlite3.IntegrityError:
                flash("That email is already registered.", "danger")
    return render_template("manager_guest_registration.html")


def _login(role, template):
    if request.method == "POST":
        email, pw = request.form.get("email", "").strip().lower(), request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email=? AND role=?", (email, role)).fetchone()
        if user and check_password_hash(user["password"], pw):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"])
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template(template)


@app.route("/manager/login", methods=["GET", "POST"])
def manager_login():
    return _login("manager", "manager_login.html")


@app.route("/guest/login", methods=["GET", "POST"])
def guest_login():
    return _login("guest", "guest_login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


@app.route("/profile", methods=["GET", "POST"])
@login_required()
def profile():
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    if request.method == "POST":
        f = request.form
        name = f.get("name", "").strip()
        if not name:
            flash("Name cannot be empty.", "danger")
        else:
            db.execute("UPDATE users SET name=?, phone=? WHERE id=?", (name, f.get("phone", "").strip(), user["id"]))
            if f.get("new_password"):
                if not check_password_hash(user["password"], f.get("current_password", "")):
                    flash("Current password is incorrect; password not changed.", "danger")
                elif len(f["new_password"]) < 6:
                    flash("New password must be at least 6 characters.", "danger")
                else:
                    db.execute("UPDATE users SET password=? WHERE id=?",
                               (generate_password_hash(f["new_password"]), user["id"]))
                    flash("Password updated.", "success")
            db.commit()
            session["name"] = name
            flash("Profile updated.", "success")
            return redirect(url_for("profile"))
    if session["role"] == "guest":
        count = db.execute("SELECT COUNT(*) FROM events WHERE guest_id=?", (user["id"],)).fetchone()[0]
    else:
        count = db.execute("SELECT COUNT(*) FROM costs").fetchone()[0]
    return render_template("profile.html", user=user, count=count)


# --------------------------------------------------------------------------
# Events
# --------------------------------------------------------------------------
@app.route("/events")
@login_required()
def view_events():
    q, status = request.args.get("q", "").strip(), request.args.get("status", "")
    sql, params = EVENT_SQL, []
    if session["role"] == "guest":
        sql += " AND e.guest_id=?"
        params.append(session["user_id"])
    if q:
        sql += " AND (e.title LIKE ? OR e.venue LIKE ? OR u.name LIKE ?)"
        params += [f"%{q}%"] * 3
    if status:
        sql += " AND e.status=?"
        params.append(status)
    sql += " ORDER BY e.event_date DESC"
    rows, page, pages, total = paginate(sql, params, request.args.get("page", 1, type=int))
    return render_template("view_event.html", event=None, events=rows, page=page, pages=pages, total=total,
                           q=q, status=status)


@app.route("/events/<int:event_id>")
@login_required()
def view_event(event_id):
    e = get_event_or_404(event_id)
    db = get_db()
    costs = db.execute("SELECT *, quantity*unit_price AS total FROM costs WHERE event_id=? ORDER BY id", (event_id,)).fetchall()
    budgets = db.execute("SELECT * FROM budgets WHERE event_id=? ORDER BY id DESC", (event_id,)).fetchall()
    return render_template("view_event.html", event=e, costs=costs, budgets=budgets)


@app.route("/events/add", methods=["GET", "POST"])
@login_required("guest")
def add_event():
    if request.method == "POST":
        data, err = parse_event_form()
        if err:
            flash(err, "danger")
            return render_template("add_event.html", event=request.form)
        db = get_db()
        cur = db.execute("INSERT INTO events(guest_id,title,event_type,description,event_date,venue,guests_count) "
                         "VALUES(?,?,?,?,?,?,?)",
                         (session["user_id"], data["title"], data["event_type"], data["description"],
                          data["event_date"], data["venue"], data["guests_count"]))
        budget = to_float(request.form.get("budget"))
        if budget and budget > 0:
            db.execute("INSERT INTO budgets(event_id,guest_id,amount,note) VALUES(?,?,?,?)",
                       (cur.lastrowid, session["user_id"], budget, "Initial budget"))
        db.commit()
        flash("Event created. The manager will now prepare the cost estimate.", "success")
        return redirect(url_for("view_event", event_id=cur.lastrowid))
    return render_template("add_event.html", event={})


@app.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@login_required("guest")
def edit_event(event_id):
    e = get_event_or_404(event_id)
    if e["status"] == "Approved":
        flash("Approved events can no longer be edited.", "warning")
        return redirect(url_for("view_event", event_id=event_id))
    if request.method == "POST":
        data, err = parse_event_form()
        if err:
            flash(err, "danger")
            return render_template("add_event.html", event=dict(request.form, id=event_id))
        db = get_db()
        db.execute("UPDATE events SET title=?,event_type=?,description=?,event_date=?,venue=?,guests_count=? WHERE id=?",
                   (data["title"], data["event_type"], data["description"], data["event_date"], data["venue"],
                    data["guests_count"], event_id))
        db.commit()
        flash("Event updated.", "success")
        return redirect(url_for("view_event", event_id=event_id))
    return render_template("add_event.html", event=e)


@app.route("/events/<int:event_id>/delete", methods=["POST"])
@login_required("guest")
def delete_event(event_id):
    get_event_or_404(event_id)
    db = get_db()
    db.execute("DELETE FROM events WHERE id=?", (event_id,))
    db.commit()
    flash("Event deleted.", "info")
    return redirect(url_for("view_events"))


@app.route("/events/<int:event_id>/decision", methods=["POST"])
@login_required("guest")
def event_decision(event_id):
    e = get_event_or_404(event_id)
    if e["status"] != "Awaiting Approval":
        flash("This event has no pending cost to approve.", "warning")
    else:
        approve = request.form.get("decision") == "approve"
        db = get_db()
        db.execute("UPDATE events SET status=? WHERE id=?", ("Approved" if approve else "Rejected", event_id))
        db.commit()
        flash("Final cost approved. Your event is confirmed!" if approve else
              "Final cost rejected. The manager can revise the costs.", "success" if approve else "warning")
    return redirect(url_for("view_event", event_id=event_id))


# --------------------------------------------------------------------------
# Budgets
# --------------------------------------------------------------------------
@app.route("/budgets")
@login_required()
def view_budgets():
    db = get_db()
    q, event_id = request.args.get("q", "").strip(), request.args.get("event", type=int)
    sql = ("SELECT b.*, e.title AS event_title, u.name AS guest_name FROM budgets b "
           "JOIN events e ON e.id=b.event_id JOIN users u ON u.id=b.guest_id WHERE 1=1")
    params, ev_sql, ev_params = [], "SELECT id,title FROM events", []
    if session["role"] == "guest":
        sql += " AND b.guest_id=?"
        params.append(session["user_id"])
        ev_sql += " WHERE guest_id=?"
        ev_params.append(session["user_id"])
    if q:
        sql += " AND (e.title LIKE ? OR b.note LIKE ?)"
        params += [f"%{q}%"] * 2
    if event_id:
        sql += " AND b.event_id=?"
        params.append(event_id)
    sql += " ORDER BY b.id DESC"
    rows, page, pages, total = paginate(sql, params, request.args.get("page", 1, type=int))
    events = db.execute(ev_sql + " ORDER BY title", ev_params).fetchall()
    return render_template("view_budgets.html", budgets=rows, events=events, page=page, pages=pages,
                           total=total, q=q, event_id=event_id)


@app.route("/budgets/add", methods=["GET", "POST"])
@login_required("guest")
def add_budget():
    db = get_db()
    events = db.execute("SELECT id,title,status FROM events WHERE guest_id=? ORDER BY event_date DESC",
                        (session["user_id"],)).fetchall()
    if request.method == "POST":
        eid, amount = request.form.get("event_id", type=int), to_float(request.form.get("amount"))
        if not any(e["id"] == eid for e in events) or not amount or amount <= 0:
            flash("Select one of your events and enter a valid budget amount.", "danger")
        else:
            db.execute("INSERT INTO budgets(event_id,guest_id,amount,note) VALUES(?,?,?,?)",
                       (eid, session["user_id"], amount, request.form.get("note", "").strip()))
            db.commit()
            flash("Current budget updated.", "success")
            return redirect(url_for("view_budgets"))
    return render_template("add_budget.html", events=events, selected=request.args.get("event_id", type=int))


@app.route("/budgets/<int:budget_id>/delete", methods=["POST"])
@login_required("guest")
def delete_budget(budget_id):
    db = get_db()
    db.execute("DELETE FROM budgets WHERE id=? AND guest_id=?", (budget_id, session["user_id"]))
    db.commit()
    flash("Budget entry deleted.", "info")
    return redirect(url_for("view_budgets"))


# --------------------------------------------------------------------------
# Cost management (manager)
# --------------------------------------------------------------------------
@app.route("/costs")
@login_required("manager")
def cost_management():
    db = get_db()
    q, event_id = request.args.get("q", "").strip(), request.args.get("event", type=int)
    prices = db.execute("SELECT * FROM prices ORDER BY category, item").fetchall()
    events = db.execute("SELECT e.id,e.title,e.status,u.name AS guest_name FROM events e "
                        "JOIN users u ON u.id=e.guest_id ORDER BY e.event_date DESC").fetchall()
    sql = ("SELECT c.*, c.quantity*c.unit_price AS total, e.title AS event_title, e.status AS event_status "
           "FROM costs c JOIN events e ON e.id=c.event_id WHERE 1=1")
    params = []
    if q:
        sql += " AND (c.item LIKE ? OR e.title LIKE ?)"
        params += [f"%{q}%"] * 2
    if event_id:
        sql += " AND c.event_id=?"
        params.append(event_id)
    sql += " ORDER BY c.id DESC"
    rows, page, pages, total = paginate(sql, params, request.args.get("page", 1, type=int))
    return render_template("cost_management.html", prices=prices, events=events, costs=rows, page=page,
                           pages=pages, total=total, q=q, event_id=event_id)


def _price_form():
    f = request.form
    item, price = f.get("item", "").strip(), to_float(f.get("unit_price"))
    if not item or price is None or price < 0:
        return None
    return item, f.get("category", "").strip(), f.get("unit", "").strip(), price


@app.route("/prices/add", methods=["POST"])
@login_required("manager")
def add_price():
    data = _price_form()
    if not data:
        flash("Item name and a valid price are required.", "danger")
    else:
        try:
            db = get_db()
            db.execute("INSERT INTO prices(item,category,unit,unit_price) VALUES(?,?,?,?)", data)
            db.commit()
            flash("Price added.", "success")
        except sqlite3.IntegrityError:
            flash("An item with that name already exists.", "danger")
    return redirect(url_for("cost_management"))


@app.route("/prices/<int:price_id>/update", methods=["POST"])
@login_required("manager")
def update_price(price_id):
    data = _price_form()
    if not data:
        flash("Item name and a valid price are required.", "danger")
    else:
        try:
            db = get_db()
            db.execute("UPDATE prices SET item=?,category=?,unit=?,unit_price=? WHERE id=?", data + (price_id,))
            db.commit()
            flash("Price updated (existing event costs keep their original rate).", "success")
        except sqlite3.IntegrityError:
            flash("An item with that name already exists.", "danger")
    return redirect(url_for("cost_management"))


@app.route("/prices/<int:price_id>/delete", methods=["POST"])
@login_required("manager")
def delete_price(price_id):
    db = get_db()
    db.execute("DELETE FROM prices WHERE id=?", (price_id,))
    db.commit()
    flash("Price deleted.", "info")
    return redirect(url_for("cost_management"))


def _cost_form():
    f = request.form
    item, qty, up = f.get("item", "").strip(), to_float(f.get("quantity")), to_float(f.get("unit_price"))
    if not item or not qty or qty <= 0 or up is None or up < 0:
        return None
    return item, qty, up


@app.route("/costs/add", methods=["POST"])
@login_required("manager")
def add_cost():
    db = get_db()
    eid, data = request.form.get("event_id", type=int), _cost_form()
    if not data or not db.execute("SELECT 1 FROM events WHERE id=?", (eid,)).fetchone():
        flash("Choose an event and enter a valid item, quantity and unit price.", "danger")
    else:
        db.execute("INSERT INTO costs(event_id,item,quantity,unit_price) VALUES(?,?,?,?)", (eid,) + data)
        recalc(db, eid)
        db.commit()
        flash("Cost added. The event is now awaiting guest approval.", "success")
    return redirect(url_for("cost_management", event=eid) if eid else url_for("cost_management"))


@app.route("/costs/<int:cost_id>/update", methods=["POST"])
@login_required("manager")
def update_cost(cost_id):
    db = get_db()
    row, data = db.execute("SELECT event_id FROM costs WHERE id=?", (cost_id,)).fetchone(), _cost_form()
    if not row or not data:
        flash("Enter a valid item, quantity and unit price.", "danger")
        return redirect(url_for("cost_management"))
    db.execute("UPDATE costs SET item=?,quantity=?,unit_price=? WHERE id=?", data + (cost_id,))
    recalc(db, row["event_id"])
    db.commit()
    flash("Cost updated. The guest must re-approve the final cost.", "success")
    return redirect(url_for("cost_management", event=row["event_id"]))


@app.route("/costs/<int:cost_id>/delete", methods=["POST"])
@login_required("manager")
def delete_cost(cost_id):
    db = get_db()
    row = db.execute("SELECT event_id FROM costs WHERE id=?", (cost_id,)).fetchone()
    if row:
        db.execute("DELETE FROM costs WHERE id=?", (cost_id,))
        recalc(db, row["event_id"])
        db.commit()
        flash("Cost deleted.", "info")
    return redirect(url_for("cost_management"))


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
@app.route("/dashboard")
@login_required()
def dashboard():
    return render_template("dashboard.html")


@app.route("/api/dashboard")
@login_required()
def api_dashboard():
    db = get_db()
    cond = " WHERE e.guest_id=:uid" if session["role"] == "guest" else ""
    p = {"uid": session["user_id"]}
    stats = db.execute(f"""
        SELECT COUNT(*) AS total,
          COALESCE(SUM(e.status='Approved'),0) AS approved,
          COALESCE(SUM(e.status='Awaiting Approval'),0) AS awaiting,
          COALESCE(SUM(e.status='Pending'),0) AS pending,
          COALESCE(SUM(CASE WHEN e.status='Approved' THEN e.final_cost END),0) AS approved_cost,
          COALESCE(SUM((SELECT amount FROM budgets b WHERE b.event_id=e.id ORDER BY b.id DESC LIMIT 1)),0) AS budget
        FROM events e {cond}""", p).fetchone()
    status = db.execute(f"SELECT e.status AS label, COUNT(*) AS value FROM events e {cond} GROUP BY e.status", p).fetchall()
    bvc = db.execute(f"""SELECT e.title AS label,
        COALESCE((SELECT amount FROM budgets b WHERE b.event_id=e.id ORDER BY b.id DESC LIMIT 1),0) AS budget,
        e.final_cost AS cost FROM events e {cond} ORDER BY e.id DESC LIMIT 8""", p).fetchall()
    items = db.execute(f"""SELECT c.item AS label, ROUND(SUM(c.quantity*c.unit_price),2) AS value
        FROM costs c JOIN events e ON e.id=c.event_id {cond} GROUP BY c.item ORDER BY value DESC LIMIT 8""", p).fetchall()
    monthly = db.execute(f"""SELECT substr(e.event_date,1,7) AS label, COUNT(*) AS value
        FROM events e {cond} GROUP BY label ORDER BY label""", p).fetchall()
    return jsonify(stats=dict(stats), status=[dict(r) for r in status], budget_vs_cost=[dict(r) for r in bvc],
                   items=[dict(r) for r in items], monthly=[dict(r) for r in monthly])


# --------------------------------------------------------------------------
# Select-response chatbot (predefined questions -> database answers)
# --------------------------------------------------------------------------
CHAT_QUERIES = {
"manager": [
 ("status_summary", "How many events are in each status?",
  """SELECT status AS Status, COUNT(*) AS Events, ROUND(COALESCE(SUM(final_cost),0),2) AS "Total Cost (₹)"
     FROM events GROUP BY status"""),
 ("pending_costing", "Which events are waiting for costs from me?",
  """SELECT e.title AS Event, u.name AS Guest, e.event_date AS Date, e.venue AS Venue, e.guests_count AS Guests
     FROM events e JOIN users u ON u.id=e.guest_id WHERE e.status='Pending' ORDER BY e.event_date"""),
 ("awaiting_approval", "Which events are awaiting guest approval?",
  """SELECT e.title AS Event, u.name AS Guest, e.event_date AS Date, ROUND(e.final_cost,2) AS "Final Cost (₹)"
     FROM events e JOIN users u ON u.id=e.guest_id WHERE e.status='Awaiting Approval' ORDER BY e.event_date"""),
 ("approved_events", "Which events have been approved?",
  """SELECT e.title AS Event, u.name AS Guest, e.event_date AS Date, ROUND(e.final_cost,2) AS "Final Cost (₹)"
     FROM events e JOIN users u ON u.id=e.guest_id WHERE e.status='Approved' ORDER BY e.event_date"""),
 ("revenue", "What is the approved vs. awaiting revenue?",
  """SELECT ROUND(COALESCE(SUM(CASE WHEN status='Approved' THEN final_cost END),0),2) AS "Approved (₹)",
            ROUND(COALESCE(SUM(CASE WHEN status='Awaiting Approval' THEN final_cost END),0),2) AS "Awaiting Approval (₹)"
     FROM events"""),
 ("top_items", "Which cost items contribute the most?",
  """SELECT item AS Item, ROUND(SUM(quantity),2) AS "Total Qty", ROUND(SUM(quantity*unit_price),2) AS "Total Cost (₹)"
     FROM costs GROUP BY item ORDER BY SUM(quantity*unit_price) DESC LIMIT 10"""),
 ("over_budget", "Which events exceed the guest's current budget?",
  """SELECT Event, Guest, ROUND(budget,2) AS "Budget (₹)", ROUND(cost,2) AS "Final Cost (₹)", ROUND(cost-budget,2) AS "Over By (₹)"
     FROM (SELECT e.title AS Event, u.name AS Guest, e.final_cost AS cost,
             COALESCE((SELECT amount FROM budgets b WHERE b.event_id=e.id ORDER BY b.id DESC LIMIT 1),0) AS budget
           FROM events e JOIN users u ON u.id=e.guest_id) WHERE cost > budget AND cost > 0"""),
 ("no_budget", "Which events have no budget informed yet?",
  """SELECT e.title AS Event, u.name AS Guest, e.event_date AS Date FROM events e JOIN users u ON u.id=e.guest_id
     WHERE NOT EXISTS (SELECT 1 FROM budgets b WHERE b.event_id=e.id)"""),
 ("upcoming", "Which events are upcoming?",
  """SELECT e.title AS Event, u.name AS Guest, e.event_date AS Date, e.venue AS Venue, e.status AS Status
     FROM events e JOIN users u ON u.id=e.guest_id WHERE e.event_date >= date('now') ORDER BY e.event_date"""),
 ("guest_list", "Who are the registered guests?",
  """SELECT u.name AS Name, u.email AS Email, COALESCE(u.phone,'-') AS Phone, COUNT(e.id) AS Events
     FROM users u LEFT JOIN events e ON e.guest_id=u.id WHERE u.role='guest' GROUP BY u.id ORDER BY u.name"""),
 ("price_list", "What is the current price list?",
  """SELECT item AS Item, category AS Category, unit AS Unit, ROUND(unit_price,2) AS "Unit Price (₹)"
     FROM prices ORDER BY category, item"""),
],
"guest": [
 ("my_events", "Show all my events",
  """SELECT title AS Event, event_date AS Date, venue AS Venue, status AS Status, ROUND(final_cost,2) AS "Final Cost (₹)"
     FROM events WHERE guest_id=:uid ORDER BY event_date"""),
 ("my_awaiting", "Which events need my approval?",
  """SELECT title AS Event, event_date AS Date, ROUND(final_cost,2) AS "Final Cost (₹)"
     FROM events WHERE guest_id=:uid AND status='Awaiting Approval'"""),
 ("my_approved", "Which of my events are approved?",
  """SELECT title AS Event, event_date AS Date, ROUND(final_cost,2) AS "Final Cost (₹)"
     FROM events WHERE guest_id=:uid AND status='Approved'"""),
 ("my_budget", "What is my current budget for each event?",
  """SELECT e.title AS Event, ROUND(COALESCE((SELECT amount FROM budgets b WHERE b.event_id=e.id ORDER BY b.id DESC LIMIT 1),0),2) AS "Current Budget (₹)"
     FROM events e WHERE e.guest_id=:uid"""),
 ("my_bvc", "How does my budget compare with the final cost?",
  """SELECT Event, ROUND(budget,2) AS "Budget (₹)", ROUND(cost,2) AS "Final Cost (₹)", ROUND(budget-cost,2) AS "Remaining (₹)"
     FROM (SELECT e.title AS Event, e.final_cost AS cost,
             COALESCE((SELECT amount FROM budgets b WHERE b.event_id=e.id ORDER BY b.id DESC LIMIT 1),0) AS budget
           FROM events e WHERE e.guest_id=:uid)"""),
 ("my_upcoming", "Which of my events are upcoming?",
  """SELECT title AS Event, event_date AS Date, venue AS Venue, status AS Status
     FROM events WHERE guest_id=:uid AND event_date >= date('now') ORDER BY event_date"""),
 ("my_breakdown", "Show the cost breakdown of my events",
  """SELECT e.title AS Event, c.item AS Item, c.quantity AS Qty, ROUND(c.unit_price,2) AS "Unit Price (₹)",
            ROUND(c.quantity*c.unit_price,2) AS "Total (₹)"
     FROM costs c JOIN events e ON e.id=c.event_id WHERE e.guest_id=:uid ORDER BY e.title, c.id"""),
 ("my_spend", "What is my total approved spend?",
  """SELECT COUNT(*) AS "Approved Events", ROUND(COALESCE(SUM(final_cost),0),2) AS "Total Approved (₹)"
     FROM events WHERE guest_id=:uid AND status='Approved'"""),
],
}


@app.route("/chatbot", methods=["GET", "POST"])
@login_required()
def chatbot():
    queries = CHAT_QUERIES[session["role"]]
    selected = request.form.get("query")
    label = cols = rows = None
    item = next((q for q in queries if q[0] == selected), None)
    if item:
        cur = get_db().execute(item[2], {"uid": session["user_id"]})
        rows, cols, label = cur.fetchall(), [d[0] for d in cur.description], item[1]
    return render_template("chatbot.html", options=[(q[0], q[1]) for q in queries],
                           selected=selected, label=label, cols=cols, rows=rows)


if __name__ == "__main__":
    init_db()
    app.run(debug=True, use_reloader=False)