# --------------------------------------------------------------------------
# Owner area: dashboard, add, edit, delete, close/reopen
# --------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    props = db.session.scalars(
        select(Property).where(Property.owner_id == g.user.id)
        .options(selectinload(Property.images)).order_by(Property.id.desc())).all()
    return render_template("dashboard.html", props=[p.to_dict(private=True) for p in props])


@app.route("/add", methods=["GET", "POST"])
@app.route("/add/", methods=["GET", "POST"])
@app.route("/add-property", methods=["GET", "POST"])
@app.route("/add_property", methods=["GET", "POST"])
@login_required
def add_property():
    form = {"whatsapp_number": g.user.phone or "", "owner_name": g.user.name or ""}
    if request.method == "POST":
        form = request.form.to_dict()
        is_admin = bool(g.user.is_admin)
        data, errors = parse_property_form(request.form, is_admin)
        files = [f for f in request.files.getlist("images") if f and f.filename]
        doc_file = request.files.get("ownership_doc")
        if len(files) > MAX_IMAGES:
            errors.append("e_images_count")
        urls = []
        doc_ref = None
        if not errors:
            try:
                urls = save_images(files)
                doc_ref = save_ownership_doc(doc_file)
            except ImageError as e:
                for u in urls:
                    remove_upload(u)
                errors.append(e.key)
        if errors:
            for e in errors:
                flash_t(e)
        else:
            prop = Property(owner_id=g.user.id,
                            status="approved" if is_admin else "pending",
                            is_verified=data["is_verified"],
                            ownership_doc=doc_ref)
            _apply_form(prop, data)
            prop.images = [Image(image_url=u) for u in urls]
            db.session.add(prop)
            commit_or_cleanup(urls, doc_ref)
            flash_t("flash_added" if is_admin else "flash_added_pending", "success")
            return redirect(url_for("dashboard"))
    return render_template("add_property.html", form=form, editing=False,
                           images=[], pid=None)


@app.route("/edit/<int:pid>", methods=["GET", "POST"])
@login_required
def edit_property(pid):
    prop = get_property_or_404(pid)
    if not can_manage(prop):
        abort(403)
    is_admin = bool(g.user.is_admin)
    form = _form_values(prop)
    if request.method == "POST":
        form = request.form.to_dict()
        data, errors = parse_property_form(request.form, is_admin)
        existing = {img.id: img for img in prop.images}
        to_delete = {int(raw) for raw in request.form.getlist("delete_image")
                     if raw.isdigit() and int(raw) in existing}
        files = [f for f in request.files.getlist("images") if f and f.filename]
        doc_file = request.files.get("ownership_doc")
        if len(existing) - len(to_delete) + len(files) > MAX_IMAGES:
            errors.append("e_images_count")
        urls = []
        new_doc_ref = None
        if not errors:
            try:
                urls = save_images(files)
                new_doc_ref = save_ownership_doc(doc_file)
            except ImageError as e:
                for u in urls:
                    remove_upload(u)
                errors.append(e.key)
        if errors:
            for e in errors:
                flash_t(e)
        else:
            _apply_form(prop, data)
            old_doc = prop.ownership_doc
            if new_doc_ref:
                prop.ownership_doc = new_doc_ref
            if is_admin:
                prop.is_verified = data["is_verified"]
            elif prop.status != "closed":
                prop.status = "pending"
                prop.is_verified = False
            removed_urls = []
            for img_id in to_delete:
                removed_urls.append(existing[img_id].image_url)
                prop.images.remove(existing[img_id])
            for url in urls:
                prop.images.append(Image(image_url=url))
            commit_or_cleanup(urls, new_doc_ref)
            for url in removed_urls:
                remove_upload(url)
            if new_doc_ref and old_doc:
                remove_ownership_doc(old_doc)
            flash_t("flash_updated", "success")
            return redirect(url_for("admin") if is_admin else url_for("dashboard"))
    gallery = [{"id": img.id, "url": img.image_url} for img in prop.images]
    return render_template("add_property.html", form=form, editing=True,
                           images=gallery, pid=pid)


@app.route("/delete/<int:pid>", methods=["POST"])
@login_required
def delete_property(pid):
    prop = get_property_or_404(pid)
    if not can_manage(prop):
        abort(403)
    urls = [img.image_url for img in prop.images]
    doc_ref = prop.ownership_doc
    db.session.delete(prop)                      # cascades images + favorites
    db.session.commit()
    for url in urls:
        remove_upload(url)
    remove_ownership_doc(doc_ref)
    flash_t("flash_deleted", "success")
    back = request.form.get("back")
    return redirect(back if back in (url_for("admin"), url_for("dashboard"))
                    else url_for("dashboard"))


@app.route("/status/<int:pid>", methods=["POST"])
@login_required
def change_status(pid):
    prop = get_property_or_404(pid)
    if not can_manage(prop):
        abort(403)
    action = request.form.get("action")
    if action == "close" and prop.status == "approved":
        prop.status = "closed"
    elif action == "reopen" and prop.status == "closed":
        prop.status = "approved" if g.user.is_admin else "pending"
        if not g.user.is_admin:
            prop.is_verified = False
    else:
        abort(400)
    db.session.commit()
    flash_t("flash_status", "success")
    return redirect(url_for("dashboard"))


# --------------------------------------------------------------------------
# Admin (approve / reject / verified toggle)
# --------------------------------------------------------------------------
@app.route("/admin")
@admin_required
def admin():
    props = db.session.scalars(
        select(Property)
        .options(selectinload(Property.images), selectinload(Property.owner))
        .order_by(case((Property.status == "pending", 0), else_=1), Property.id.desc())).all()
    rows = [p.to_dict(private=True) for p in props]
    return render_template("admin.html", props=rows,
                           pending=[r for r in rows if r["status"] == "pending"])


@app.route("/admin/action/<int:pid>", methods=["POST"])
@admin_required
def admin_action(pid):
    prop = get_property_or_404(pid)
    action = request.form.get("action")
    if action == "approve":
        prop.status = "approved"
        prop.reject_reason = None
    elif action == "reject":
        prop.status = "rejected"
        reason = (request.form.get("reason") or "").strip()
        prop.reject_reason = reason[:300] if reason else None
    elif action == "verify":
        prop.is_verified = True
    elif action == "unverify":
        prop.is_verified = False
    else:
        abort(400)
    db.session.commit()
    flash_t("flash_status", "success")
    return redirect(url_for("admin"))

@app.route("/admin/doc/<int:pid>")
@admin_required
