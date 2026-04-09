from functools import wraps
import os
import random
import re
from flask import (
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload
from werkzeug.utils import secure_filename
from app import app, bcrypt
from app.models import db, User, Role, Category, Article, Comment

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
ALLOWED_AUDIO_EXTENSIONS = {"mp3", "wav", "ogg", "m4a"}


def validate_email(email):
    pattern = r"^[\w\.-]+@[\w\.-]+\.\w+$"
    return bool(re.match(pattern, (email or "").strip()))


def _has_allowed_extension(filename, allowed_extensions):
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].strip().lower()
    return ext in allowed_extensions


def _get_active_admin():
    sess_user = session.get("user")
    if not isinstance(sess_user, dict) or not sess_user.get("id"):
        session.pop("user", None)
        return None

    try:
        uid = int(sess_user["id"])
    except (ValueError, TypeError):
        session.pop("user", None)
        return None

    db_user = User.query.options(joinedload(User.role)).get(uid)
    if not db_user or not db_user.is_active or not db_user.role or db_user.role.title != "admin":
        session.pop("user", None)
        return None

    session["user"] = {
        "id": db_user.id,
        "first_name": db_user.first_name or "",
        "name": f"{db_user.first_name or ''} {db_user.last_name or ''}".strip(),
        "email": db_user.email,
        "role": db_user.role.title,
    }
    return session["user"]


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if _get_active_admin() is None:
            flash("غير مصرح بالدخول", "danger")
            return redirect(url_for("index"))
        return f(*args, **kwargs)

    return decorated_function


def _save_upload(file_storage, subfolder, allowed_extensions=None):
    if not file_storage or not getattr(file_storage, "filename", None):
        return None

    raw_name = file_storage.filename.strip()
    if not raw_name:
        return None

    safe_name = secure_filename(raw_name)
    if not safe_name or safe_name.strip(".") == "":
        return False

    if allowed_extensions is not None and not _has_allowed_extension(
        safe_name, allowed_extensions
    ):
        return False

    unique_name = f"{random.randint(1, 1000000)}_{safe_name}"
    target_folder = os.path.join(app.static_folder, subfolder)
    os.makedirs(target_folder, exist_ok=True)
    file_storage.save(os.path.join(target_folder, unique_name))
    return unique_name


def _delete_upload(filename, subfolder):
    if not filename or filename == "none":
        return
    safe_filename = os.path.basename(filename)
    if not safe_filename or safe_filename != filename:
        return
    file_path = os.path.join(app.static_folder, subfolder, safe_filename)
    if os.path.isfile(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass


def _parse_valid_category_id(raw_value):
    try:
        cat_id = int(str(raw_value or "").strip())
    except (ValueError, TypeError):
        return None
    if cat_id <= 0:
        return None
    category = Category.query.get(cat_id)
    return category.id if category else None


def _commit_or_rollback(error_message="حدث خطأ أثناء حفظ البيانات"):
    try:
        db.session.commit()
        return True
    except SQLAlchemyError:
        db.session.rollback()
        flash(error_message, "danger")
        return False


def _is_primary_admin(user):
    return user.role_id == 1 or (user.role and user.role.title == "admin" and user.id == 1)


# Users module

@app.route("/users")
@admin_required
def show_users():
    users = (
        User.query.options(joinedload(User.role))
        .order_by(User.id.asc())
        .all()
    )
    return render_template("admin/users.html", users=users)


@app.route("/activate/<int:user_id>")
@admin_required
def activate(user_id):
    user = User.query.get_or_404(user_id)
    user.is_active = True
    if _commit_or_rollback("حدث خطأ أثناء تفعيل المستخدم"):
        flash("تم تفعيل المستخدم بنجـاح", "success")
    return redirect(url_for("show_users"))


@app.route("/deactivate/<int:user_id>")
@admin_required
def deactivate(user_id):
    current_admin = _get_active_admin()
    user = User.query.options(joinedload(User.role)).get_or_404(user_id)

    if _is_primary_admin(user) or user.id == current_admin["id"]:
        flash("لا يمكنك الغاء تفعيل المدير", "warning")
        return redirect(url_for("show_users"))

    user.is_active = False
    if _commit_or_rollback("حدث خطأ أثناء إلغاء تفعيل المستخدم"):
        flash("تم الغاء تفعيل المستخدم بنجـاح", "success")
    return redirect(url_for("show_users"))


@app.route("/users/delete/<int:user_id>")
@admin_required
def delete_user(user_id):
    current_admin = _get_active_admin()
    user = User.query.options(joinedload(User.role)).get_or_404(user_id)

    if _is_primary_admin(user) or user.id == current_admin["id"]:
        flash("لا يمكنك حذف حساب المدير", "warning")
        return redirect(url_for("show_users"))

    db.session.delete(user)
    if _commit_or_rollback("حدث خطأ أثناء حذف المستخدم"):
        flash("تم حذف المستخدم بنجـاح", "success")
    return redirect(url_for("show_users"))


@app.route("/users/add", methods=["GET", "POST"])
@admin_required
def add_user():
    roles = Role.query.order_by(Role.id.asc()).all()
    role_ids = {role.id for role in roles}

    if request.method == "POST":
        form_data = {
            "first_name": request.form.get("first_name", "").strip(),
            "last_name": request.form.get("last_name", "").strip(),
            "email": request.form.get("email", "").strip().lower(),
            "password": request.form.get("password", ""),
            "user_role": request.form.get("user_role", "").strip(),
        }

        error = ""
        selected_role_id = None

        if any(value == "" for value in form_data.values()):
            error = "empty input"
        elif not validate_email(form_data["email"]):
            error = "invalid email"
        elif User.query.filter(User.email.ilike(form_data["email"])).first():
            error = "used email"
        else:
            try:
                selected_role_id = int(form_data["user_role"])
                if selected_role_id not in role_ids:
                    error = "role error"
            except (ValueError, TypeError):
                error = "role error"

        if error:
            messages = {
                "empty input": "من فضلك املأ جميع الحقول المطلوبة",
                "invalid email": "صيغة البريد الإلكتروني غير صحيحة",
                "used email": "هذا البريد الإلكتروني مستخدم بالفعل",
                "role error": "الدور الوظيفي المختار غير صحيح",
            }
            flash(messages[error], "danger")
            return render_template(
                "admin/add_user.html",
                error=error,
                form_data=form_data,
                roles=roles,
            )

        hashed_password = bcrypt.generate_password_hash(
            form_data["password"]
        ).decode("utf-8")

        user = User(
            first_name=form_data["first_name"],
            last_name=form_data["last_name"],
            email=form_data["email"],
            password=hashed_password,
            role_id=selected_role_id,
        )
        db.session.add(user)
        if not _commit_or_rollback("حدث خطأ أثناء إضافة المستخدم"):
            return render_template(
                "admin/add_user.html",
                form_data=form_data,
                roles=roles,
            )

        flash("تم إضافة مستخدم جديد بنجاح", "success")
        return redirect(url_for("show_users"))

    return render_template("admin/add_user.html", roles=roles)


@app.route("/users/update/<int:user_id>", methods=["GET", "POST"])
@admin_required
def update_user(user_id):
    current_admin = _get_active_admin()
    roles = Role.query.order_by(Role.id.asc()).all()
    role_ids = {role.id for role in roles}
    user = User.query.options(joinedload(User.role)).get_or_404(user_id)

    if request.method == "POST":
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        raw_role = request.form.get("user_role", "").strip()

        if first_name:
            user.first_name = first_name
        if last_name:
            user.last_name = last_name

        if email and email != user.email.lower():
            if not validate_email(email):
                flash("صيغة البريد الإلكتروني غير صحيحة", "danger")
                return render_template("admin/update_user.html", user=user, roles=roles)

            existing = User.query.filter(
                User.email.ilike(email),
                User.id != user.id,
            ).first()
            if existing:
                flash("هذا البريد الإلكتروني مستخدم لحساب آخر", "danger")
                return render_template("admin/update_user.html", user=user, roles=roles)

            user.email = email

        if password:
            user.password = bcrypt.generate_password_hash(password).decode("utf-8")

        if raw_role:
            try:
                new_role_id = int(raw_role)
            except (ValueError, TypeError):
                flash("الدور الوظيفي المختار غير صحيح", "danger")
                return render_template("admin/update_user.html", user=user, roles=roles)

            if new_role_id not in role_ids:
                flash("الدور الوظيفي المختار غير صحيح", "danger")
                return render_template("admin/update_user.html", user=user, roles=roles)

            if (_is_primary_admin(user) or user.id == current_admin["id"]) and new_role_id != user.role_id:
                flash("لا يمكن تغيير دور المدير الأساسي أو حسابك الحالي", "warning")
                return render_template("admin/update_user.html", user=user, roles=roles)

            user.role_id = new_role_id

        if not _commit_or_rollback("حدث خطأ أثناء تحديث بيانات المستخدم"):
            return render_template("admin/update_user.html", user=user, roles=roles)

        flash("تم تحديث بيانات المستخدم بنجاح", "success")
        return redirect(url_for("show_users"))

    return render_template("admin/update_user.html", user=user, roles=roles)


# Categories module

def get_categories():
    return Category.query.order_by(Category.id.asc()).all()


@app.context_processor
def inject_categories():
    return dict(get_categories=get_categories)


@app.route("/categories")
@admin_required
def show_categories():
    categories = get_categories()
    return render_template("admin/categories.html", categories=categories)


@app.route("/categories/delete/<int:cat_id>")
@admin_required
def delete_category(cat_id):
    category = Category.query.get_or_404(cat_id)
    db.session.delete(category)
    if _commit_or_rollback("حدث خطأ أثناء حذف الفئة"):
        flash("تم حذف الفئة بنجـاح", "success")
    return redirect(url_for("show_categories"))


@app.route("/categories/add", methods=["GET", "POST"])
@admin_required
def add_category():
    if request.method == "POST":
        category_title = request.form.get("title", "").strip()
        if not category_title:
            flash("من فضلك ادخل اسم الفئة", "danger")
            return redirect(url_for("add_category"))

        if Category.query.filter(Category.title.ilike(category_title)).first():
            flash("هذه الفئة موجودة بالفعل", "warning")
            return redirect(url_for("add_category"))

        category = Category(title=category_title)
        db.session.add(category)
        if _commit_or_rollback("حدث خطأ أثناء إضافة الفئة"):
            flash("تم إضافة الفئة بنجـاح", "success")
            return redirect(url_for("show_categories"))

    return render_template("admin/add_category.html")


@app.route("/categories/update/<int:cat_id>", methods=["GET", "POST"])
@admin_required
def update_category(cat_id):
    category = Category.query.get_or_404(cat_id)
    if request.method == "POST":
        category_title = request.form.get("title", "").strip()
        if not category_title or category_title == category.title:
            flash("لم يتم وضع اسم جديد للفئة", "warning")
            return redirect(url_for("update_category", cat_id=category.id))

        duplicate = Category.query.filter(
            Category.title.ilike(category_title),
            Category.id != category.id,
        ).first()
        if duplicate:
            flash("يوجد فئة أخرى بنفس الاسم", "warning")
            return redirect(url_for("update_category", cat_id=category.id))

        category.title = category_title
        if _commit_or_rollback("حدث خطأ أثناء تحديث الفئة"):
            flash("تم تحديث اسم الفئة بنجاح", "success")
            return redirect(url_for("show_categories"))

    return render_template("admin/update_category.html", category=category)


# Subjects module

@app.route("/subjects/add", methods=["GET", "POST"])
@admin_required
def add_subject():
    current_admin = _get_active_admin()
    categories = get_categories()
    if len(categories) < 1:
        flash("برجاء ادخل الفئات اولا", "danger")
        return redirect(url_for("add_category"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        category_id = _parse_valid_category_id(request.form.get("category_id"))

        if not title or not content or category_id is None:
            flash("يجب إدخال العنوان والمحتوى واختيار تصنيف صحيح", "danger")
            return redirect(url_for("add_subject"))

        saved_image = _save_upload(
            request.files.get("image"), "img/uploads", ALLOWED_IMAGE_EXTENSIONS
        )
        if saved_image is False:
            flash("صيغة الصورة غير مدعومة", "danger")
            return redirect(url_for("add_subject"))

        saved_audio = _save_upload(
            request.files.get("audio"), "audio/uploads", ALLOWED_AUDIO_EXTENSIONS
        )
        if saved_audio is False:
            flash("صيغة الملف الصوتي غير مدعومة", "danger")
            if saved_image:
                _delete_upload(saved_image, "img/uploads")
            return redirect(url_for("add_subject"))

        article = Article(
            title=title,
            content=content,
            is_approved=True,
            category_id=category_id,
            author_id=current_admin["id"],
            image=saved_image or "none",
            audio=saved_audio or "none",
        )

        db.session.add(article)
        if not _commit_or_rollback("حدث خطأ أثناء إضافة الموضوع"):
            if saved_image:
                _delete_upload(saved_image, "img/uploads")
            if saved_audio:
                _delete_upload(saved_audio, "audio/uploads")
            return redirect(url_for("add_subject"))

        flash("تم اضافة الموضوع بنجاح", "success")
        return redirect(url_for("show_subjects"))

    return render_template("admin/subjects/add_subject.html", categories=categories)


@app.route("/subjects")
@admin_required
def show_subjects():
    subjects = (
        Article.query.options(
            joinedload(Article.author),
            joinedload(Article.category),
        )
        .order_by(Article.created_at.desc(), Article.id.desc())
        .all()
    )
    return render_template("admin/subjects/show_subjects.html", subjects=subjects)


@app.route("/subjects/<int:sub_id>", methods=["GET", "POST"])
@admin_required
def see_one_subject(sub_id):
    article = (
        Article.query.options(
            joinedload(Article.author),
            joinedload(Article.category),
        )
        .filter(Article.id == sub_id)
        .first_or_404()
    )
    comments = (
        Comment.query.options(joinedload(Comment.user))
        .filter_by(article_id=sub_id)
        .order_by(Comment.created_at.desc(), Comment.id.desc())
        .all()
    )
    return render_template("main/show_subject.html", article=article, comments=comments)


@app.route("/subjects/delete/<int:sub_id>")
@admin_required
def delete_subject(sub_id):
    article = Article.query.get_or_404(sub_id)
    old_image = article.image
    old_audio = article.audio

    db.session.delete(article)
    if _commit_or_rollback("حدث خطأ أثناء حذف الموضوع"):
        _delete_upload(old_image, "img/uploads")
        _delete_upload(old_audio, "audio/uploads")
        flash("تم حذف الموضوع بنجاح", "success")
    return redirect(url_for("show_subjects"))


@app.route("/subjects/update/<int:sub_id>", methods=["GET", "POST"])
@admin_required
def update_subject(sub_id):
    article = Article.query.get_or_404(sub_id)
    categories = get_categories()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        category_id = _parse_valid_category_id(request.form.get("category_id"))

        if not title or not content or category_id is None:
            flash("يجب إدخال جميع الحقول واختيار تصنيف صحيح", "danger")
            return redirect(url_for("update_subject", sub_id=sub_id))

        new_image = _save_upload(
            request.files.get("image"), "img/uploads", ALLOWED_IMAGE_EXTENSIONS
        )
        if new_image is False:
            flash("صيغة الصورة غير مدعومة", "danger")
            return redirect(url_for("update_subject", sub_id=sub_id))

        new_audio = _save_upload(
            request.files.get("audio"), "audio/uploads", ALLOWED_AUDIO_EXTENSIONS
        )
        if new_audio is False:
            flash("صيغة الملف الصوتي غير مدعومة", "danger")
            if new_image:
                _delete_upload(new_image, "img/uploads")
            return redirect(url_for("update_subject", sub_id=sub_id))

        old_image = article.image
        old_audio = article.audio

        article.title = title
        article.content = content
        article.category_id = category_id
        if new_image:
            article.image = new_image
        if new_audio:
            article.audio = new_audio

        if not _commit_or_rollback("حدث خطأ أثناء تحديث المقالة"):
            if new_image:
                _delete_upload(new_image, "img/uploads")
            if new_audio:
                _delete_upload(new_audio, "audio/uploads")
            return redirect(url_for("update_subject", sub_id=sub_id))

        if new_image:
            _delete_upload(old_image, "img/uploads")
        if new_audio:
            _delete_upload(old_audio, "audio/uploads")

        flash("تم تحديث المقالة بنجاح", "success")
        return redirect(url_for("show_subjects"))

    return render_template(
        "admin/subjects/update_subject.html",
        article=article,
        categories=categories,
    )


@app.route("/subjects/approve/<int:sub_id>")
@admin_required
def approve_subject(sub_id):
    subject = Article.query.get_or_404(sub_id)
    subject.is_approved = True
    if _commit_or_rollback("حدث خطأ أثناء اعتماد الموضوع"):
        flash("تم اعتماد الموضوع للنشر ", "success")
    return redirect(url_for("show_subjects"))


@app.route("/subjects/disallow/<int:sub_id>")
@admin_required
def disallow_subject(sub_id):
    subject = Article.query.get_or_404(sub_id)
    subject.is_approved = False
    if _commit_or_rollback("حدث خطأ أثناء إلغاء اعتماد الموضوع"):
        flash("تم الغاء اعتماد الموضوع  ", "success")
    return redirect(url_for("show_subjects"))


@app.route("/comments")
@admin_required
def show_comments():
    comments = (
        Comment.query.options(
            joinedload(Comment.user),
            joinedload(Comment.article),
        )
        .order_by(Comment.created_at.desc(), Comment.id.desc())
        .all()
    )
    return render_template("admin/show_comments.html", comments=comments)


@app.route("/comments/delete/<int:comm_id>")
@admin_required
def delete_comment(comm_id):
    comment = Comment.query.get_or_404(comm_id)
    db.session.delete(comment)
    if _commit_or_rollback("حدث خطأ أثناء حذف التعليق"):
        flash("تم حذف التعليق بنجاح", "success")
    return redirect(url_for("show_comments"))