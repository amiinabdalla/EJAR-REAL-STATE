@app.route("/api/properties")
def api_properties():
    props = db.session.scalars(build_property_query(request.args)).all()
    fav_ids = favorite_ids_for(g.user)
    return jsonify([p.to_dict(fav_ids) for p in props])      # public: no owner data


@app.route("/property/<int:pid>")
def property_detail(pid):
    prop = get_property_or_404(pid)
    manageable = can_manage(prop)
    if prop.status != "approved" and not manageable:
        abort(404)
    return render_template("property.html",
                           p=prop.to_dict(favorite_ids_for(g.user)),
                           owner_name=prop.owner_name,
                           manageable=manageable,
                           plus_code=plus_code(prop.latitude, prop.longitude))


@app.route("/lang/<code>")
def set_lang(code):
    if code in LANGS:
        session["lang"] = code
    ref = request.referrer or ""
    if ref.startswith(request.host_url):
        return redirect(ref)
    return redirect(url_for("index"))


@app.route("/uploads/<path:filename>")
def uploads(filename):
    return send_from_directory(UPLOAD_DIR, filename, max_age=60 * 60 * 24 * 365)


@app.route("/favicon.ico")
def favicon_ico():
    return redirect(url_for("static", filename="favicon.svg"), code=301)


@app.route("/healthz")
def healthz():
    return "ok"


@app.route("/robots.txt")
def robots():
    body = ("User-agent: *\nDisallow: /admin\nDisallow: /dashboard\nDisallow: /add\n"
            "Disallow: /my-favorites\n"
            f"Sitemap: {url_for('sitemap', _external=True)}\n")
    return Response(body, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap():
    urls = [url_for("index", _external=True)]
    ids = db.session.scalars(select(Property.id).where(Property.status == "approved"))
    urls += [url_for("property_detail", pid=i, _external=True) for i in ids]
    xml = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>")
    return Response(xml, mimetype="application/xml")


# --------------------------------------------------------------------------
# Favorites (saved properties)
# --------------------------------------------------------------------------
@app.route("/favorite/<int:pid>", methods=["POST"])
def toggle_favorite(pid):
    wants_json = request.headers.get("X-Requested-With") == "fetch"
    detail_url = url_for("property_detail", pid=pid)
    if g.user is None:
        login_url = url_for("login", next=detail_url)
        if wants_json:
            return jsonify(login_url=login_url), 401
        flash_t("flash_need_login")
        return redirect(login_url)

    prop = get_property_or_404(pid)
    if prop.status != "approved" and not can_manage(prop):
        abort(404)

    fav = db.session.scalar(select(Favorite).where(
        Favorite.user_id == g.user.id, Favorite.property_id == pid))
    if fav is None:
        db.session.add(Favorite(user_id=g.user.id, property_id=pid))
        favorited = True
    else:
        db.session.delete(fav)
        favorited = False
    try:
        db.session.commit()
    except IntegrityError:            # double click race: row already exists
        db.session.rollback()
        favorited = True

    if wants_json:
        return jsonify(favorited=favorited)
    return redirect(safe_next(request.form.get("next"), default=detail_url))


@app.route("/my-favorites")
@login_required
def my_favorites():
    props = db.session.scalars(
        select(Property)
        .join(Favorite, Favorite.property_id == Property.id)
        .where(Favorite.user_id == g.user.id, Property.status == "approved")
        .options(selectinload(Property.images))
        .order_by(Favorite.id.desc())).all()
    ids = {p.id for p in props}
    return render_template("favorites.html", props=[p.to_dict(ids) for p in props])


# --------------------------------------------------------------------------
# Accounts
# --------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("dashboard"))
    form = {}
    if request.method == "POST":
        form = request.form.to_dict()
        if rate_limited("auth:" + (request.remote_addr or "")):
            flash_t("e_rate")
            return render_template("register.html", form=form), 429
        errors = []
        name = form.get("name", "").strip()
        email = form.get("email", "").strip().lower()
        phone = clean_whatsapp(form.get("phone"))
        password = form.get("password", "")
        if not name or len(name) > 80:
            errors.append("e_name")
        if not EMAIL_RE.match(email) or len(email) > 120:
            errors.append("e_email")
        if len(password) < 8 or len(password) > 200:
            errors.append("e_password_short")
        if phone and not 8 <= len(phone) <= 15:
            errors.append("e_whatsapp")
        if not errors and db.session.scalar(select(User.id).where(User.email == email)):
            errors.append("e_email_taken")
        if errors:
            for e in errors:
                flash_t(e)
        else:
            user = User(name=name, email=email, phone=phone,
                        password_hash=generate_password_hash(password))
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash_t("e_email_taken")
                return render_template("register.html", form=form)
            session.clear()
            session["user_id"] = user.id
            session.permanent = True
            flash_t("flash_welcome", "success")
            return redirect(safe_next(request.args.get("next")))
    return render_template("register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    form = {}
    if request.method == "POST":
        form = request.form.to_dict()
        if rate_limited("auth:" + (request.remote_addr or "")):
            flash_t("e_rate")
            return render_template("login.html", form=form), 429
        email = form.get("email", "").strip().lower()
        user = db.session.scalar(select(User).where(User.email == email))
        if user and check_password_hash(user.password_hash, form.get("password", "")):
            session.clear()
            session["user_id"] = user.id
            session.permanent = True
            flash_t("flash_logged_in", "success")
            return redirect(safe_next(request.args.get("next") or form.get("next")))
        flash_t("e_login")
    return render_template("login.html", form=form)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash_t("flash_logged_out", "success")
    return redirect(url_for("index"))

