from functools import wraps
import os
import random
import re
from flask import (
    render_template,
    redirect,
    request,
    session,
    url_for,
    flash,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload
from werkzeug.utils import secure_filename
from app import app, bcrypt
from app.models import db, User, Role, Category, Article, Comment

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
ALLOWED_AUDIO_EXTENSIONS = {"mp3", "wav", "ogg", "m4a"}
MAX_CONTENT_LENGTH_HINT = 25 * 1024 * 1024  # 25 MB


def validate_email(email):
    pattern = r"^[\w\.-]+@[\w\.-]+\.\w+$"
    return bool(re.match(pattern, (email or "").strip()))


def get_categories():
    return Category.query.order_by(Category.id.asc()).all()


def _has_allowed_extension(filename, allowed_extensions):
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].strip().lower()
    return ext in allowed_extensions


def _clear_invalid_session():
    session.pop("user", None)


def _get_active_session_user():
    sess_user = session.get("user")
    if not isinstance(sess_user, dict):
        _clear_invalid_session()
        return None

    user_id = sess_user.get("id")
    if not user_id:
        _clear_invalid_session()
        return None

    try:
        uid = int(user_id)
    except (ValueError, TypeError):
        _clear_invalid_session()
        return None

    db_user = User.query.options(joinedload(User.role)).get(uid)
    if not db_user or not db_user.is_active:
        _clear_invalid_session()
        return None

    role_title = db_user.role.title if db_user.role else "user"
    normalized = {
        "id": db_user.id,
        "first_name": db_user.first_name or "",
        "name": f"{db_user.first_name or ''} {db_user.last_name or ''}".strip(),
        "email": db_user.email,
        "role": role_title,
    }
    session["user"] = normalized
    return normalized


def guest_only(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if _get_active_session_user() is not None:
            return redirect(url_for("index"))
        return f(*args, **kwargs)

    return decorated_function


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if _get_active_session_user() is None:
            flash("يجب تسجيل الدخول أولاً", "danger")
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated_function


def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated_function(*args, **kwargs):
            current_user = _get_active_session_user()
            if not current_user or current_user.get("role") not in allowed_roles:
                flash("غير مصرح بالدخول", "danger")
                return redirect(url_for("index"))
            return f(*args, **kwargs)

        return decorated_function

    return decorator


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


def _approved_articles_query():
    return (
        Article.query.options(
            joinedload(Article.author),
            joinedload(Article.category),
        )
        .filter(Article.is_approved == True)
        .order_by(Article.created_at.desc(), Article.id.desc())
    )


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


@app.route("/")
def index():
    approved_query = _approved_articles_query()

    header_subjects = approved_query.limit(2).all()
    rest_subjects = approved_query.offset(2).limit(6).all()
    end_subjects = approved_query.offset(8).limit(2).all()

    return render_template(
        "main/index.html",
        header_subjects=header_subjects,
        rest_subjects=rest_subjects,
        end_subjects=end_subjects,
    )


@app.route("/categories/<int:cat_id>/subjects")
def subjects_by_categories(cat_id):
    if cat_id <= 0:
        return redirect(url_for("index"))

    subjects = (
        Article.query.options(
            joinedload(Article.author),
            joinedload(Article.category),
        )
        .filter(
            Article.category_id == cat_id,
            Article.is_approved == True,
        )
        .order_by(Article.created_at.desc(), Article.id.desc())
        .all()
    )
    return render_template("main/subject_category.html", subjects=subjects)


@app.route("/about")
def about():
    return render_template("main/about.html")


@app.route("/chatbot")
def chatbot():
    return render_template("main/chatbot.html")


@app.route("/login", methods=["GET", "POST"])
@guest_only
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("من فضلك ادخل الايميل وكلمة المرور!", "danger")
            return redirect(url_for("login"))

        user = (
            User.query.options(joinedload(User.role))
            .filter(User.email.ilike(email))
            .first()
        )

        if not user or not user.password:
            flash("من فضلك تأكد من الايميل أو كلمة المرور", "danger")
            return redirect(url_for("login"))

        try:
            password_ok = bcrypt.check_password_hash(user.password, password)
        except ValueError:
            password_ok = False

        if not password_ok:
            flash("من فضلك تأكد من الايميل أو كلمة المرور", "danger")
            return redirect(url_for("login"))

        if not user.is_active:
            flash("حسابك في انتظار التفعيل من قبل المدير", "danger")
            return redirect(url_for("login"))

        role_title = user.role.title if user.role else "user"
        full_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or user.email

        session["user"] = {
            "id": user.id,
            "first_name": user.first_name or "",
            "name": full_name,
            "email": user.email,
            "role": role_title,
        }

        flash(f"مرحبا بعودتك يا  {session['user']['name']}", "success")
        return redirect(url_for("index"))

    return render_template("main/login.html")


@app.route("/signup", methods=["GET", "POST"])
@guest_only
def signup():
    roles = Role.query.filter(Role.title != "admin").order_by(Role.id.asc()).all()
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
            return render_template(
                "main/signup.html",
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
        if not _commit_or_rollback("حدث خطأ أثناء إنشاء الحساب، حاول مرة أخرى"):
            return render_template(
                "main/signup.html",
                error="",
                form_data=form_data,
                roles=roles,
            )

        flash("تم التسجيل بنجاح ولكن حسابك في انتظار موافقة مدير الموقع", "success")
        return redirect(url_for("login"))

    return render_template("main/signup.html", roles=roles)


@app.route("/signout")
def signout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/subjects/all/<int:sub_id>", methods=["GET", "POST"])
def show_one_subject(sub_id):
    if sub_id <= 0:
        return redirect(url_for("index"))

    article = (
        Article.query.options(
            joinedload(Article.author),
            joinedload(Article.category),
        )
        .filter(Article.id == sub_id)
        .first_or_404()
    )
    if not article.is_approved:
        flash("الموضوع في انتظار الموافقة على النشر من قبل المدير", "warning")
        return redirect(url_for("index"))

    comments = (
        Comment.query.options(joinedload(Comment.user))
        .filter_by(article_id=sub_id)
        .order_by(Comment.created_at.asc(), Comment.id.asc())
        .all()
    )

    if request.method == "POST":
        current_user = _get_active_session_user()
        if current_user is None:
            flash("يجب تسجيل الدخول لتتمكن من إضافة تعليق", "danger")
            return redirect(url_for("login"))

        content = request.form.get("content", "").strip()
        if not content:
            flash("يجب إدخال محتوى التعليق", "danger")
            return redirect(url_for("show_one_subject", sub_id=sub_id))

        new_comment = Comment(
            user_id=current_user["id"],
            article_id=sub_id,
            content=content,
        )
        db.session.add(new_comment)
        if _commit_or_rollback("حدث خطأ أثناء إضافة التعليق"):
            flash("تمت إضافة التعليق بنجاح", "success")
        return redirect(url_for("show_one_subject", sub_id=sub_id))

    return render_template(
        "main/show_subject.html", article=article, comments=comments
    )


@app.route("/author/subjects")
@role_required("author")
def show_my_subjects():
    current_user = _get_active_session_user()
    subjects = (
        Article.query.options(joinedload(Article.category))
        .filter(Article.author_id == current_user["id"])
        .order_by(Article.created_at.desc(), Article.id.desc())
        .all()
    )
    return render_template("main/show_my_subjects.html", subjects=subjects)


@app.route("/user/comments")
@login_required
def show_my_comments():
    current_user = _get_active_session_user()
    comments = (
        Comment.query.options(joinedload(Comment.article))
        .filter(Comment.user_id == current_user["id"])
        .order_by(Comment.created_at.desc(), Comment.id.desc())
        .all()
    )
    return render_template("main/show_my_comments.html", comments=comments)


@app.route("/user/comments/delete/<int:comm_id>")
@login_required
def delete_my_comment(comm_id):
    if comm_id <= 0:
        return redirect(url_for("show_my_comments"))

    current_user = _get_active_session_user()
    comment = Comment.query.get_or_404(comm_id)
    if comment.user_id != current_user["id"]:
        flash("غير مصرح بالدخول", "danger")
        return redirect(url_for("show_my_comments"))

    db.session.delete(comment)
    if _commit_or_rollback("حدث خطأ أثناء حذف التعليق"):
        flash("تم حذف التعليق بنجاح", "success")
    return redirect(url_for("show_my_comments"))


@app.route("/author/subjects/add", methods=["GET", "POST"])
@role_required("author")
def author_add_subject():
    current_user = _get_active_session_user()
    categories = get_categories()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        category_id = _parse_valid_category_id(request.form.get("category_id"))

        if not title or not content or category_id is None:
            flash("يجب إدخال العنوان والمحتوى واختيار تصنيف صحيح", "danger")
            return redirect(url_for("author_add_subject"))

        saved_image = _save_upload(
            request.files.get("image"), "img/uploads", ALLOWED_IMAGE_EXTENSIONS
        )
        if saved_image is False:
            flash("صيغة الصورة غير مدعومة", "danger")
            return redirect(url_for("author_add_subject"))

        saved_audio = _save_upload(
            request.files.get("audio"), "audio/uploads", ALLOWED_AUDIO_EXTENSIONS
        )
        if saved_audio is False:
            flash("صيغة الملف الصوتي غير مدعومة", "danger")
            if saved_image:
                _delete_upload(saved_image, "img/uploads")
            return redirect(url_for("author_add_subject"))

        article = Article(
            title=title,
            content=content,
            category_id=category_id,
            author_id=current_user["id"],
            image=saved_image or "none",
            audio=saved_audio or "none",
        )

        db.session.add(article)
        if not _commit_or_rollback("حدث خطأ أثناء حفظ المقالة"):
            if saved_image:
                _delete_upload(saved_image, "img/uploads")
            if saved_audio:
                _delete_upload(saved_audio, "audio/uploads")
            return redirect(url_for("author_add_subject"))

        flash("تم اضافة الموضوع ولكنه في انتظار موافقة المدير", "success")
        return redirect(url_for("show_my_subjects"))

    return render_template("main/author_add_subject.html", categories=categories)


@app.route("/author/subjects/update/<int:sub_id>", methods=["GET", "POST"])
@role_required("author")
def author_update_subject(sub_id):
    if sub_id <= 0:
        return redirect(url_for("show_my_subjects"))

    current_user = _get_active_session_user()
    article = Article.query.get_or_404(sub_id)

    if article.author_id != current_user["id"]:
        flash("غير مصرح بالدخول", "danger")
        return redirect(url_for("show_my_subjects"))

    categories = get_categories()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        category_id = _parse_valid_category_id(request.form.get("category_id"))

        if not title or not content or category_id is None:
            flash("يجب إدخال جميع الحقول واختيار تصنيف صحيح", "danger")
            return redirect(url_for("author_update_subject", sub_id=sub_id))

        new_image = _save_upload(
            request.files.get("image"), "img/uploads", ALLOWED_IMAGE_EXTENSIONS
        )
        if new_image is False:
            flash("صيغة الصورة غير مدعومة", "danger")
            return redirect(url_for("author_update_subject", sub_id=sub_id))

        new_audio = _save_upload(
            request.files.get("audio"), "audio/uploads", ALLOWED_AUDIO_EXTENSIONS
        )
        if new_audio is False:
            flash("صيغة الملف الصوتي غير مدعومة", "danger")
            if new_image:
                _delete_upload(new_image, "img/uploads")
            return redirect(url_for("author_update_subject", sub_id=sub_id))

        old_image = article.image
        old_audio = article.audio

        article.title = title
        article.is_approved = False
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
            return redirect(url_for("author_update_subject", sub_id=sub_id))

        if new_image:
            _delete_upload(old_image, "img/uploads")
        if new_audio:
            _delete_upload(old_audio, "audio/uploads")

        flash("تم تحديث المقالة ولكن التغيير في انتظار الاعتماد من المدير", "success")
        return redirect(url_for("show_my_subjects"))

    return render_template(
        "main/author_update_subject.html",
        article=article,
        categories=categories,
    )


@app.route("/search")
def search():
    search_key = request.args.get("q", "").strip()
    if not search_key:
        results = []
    else:
        results = (
            Article.query.options(
                joinedload(Article.author),
                joinedload(Article.category),
            )
            .filter(
                Article.is_approved == True,
                Article.title.ilike(f"%{search_key}%"),
            )
            .order_by(Article.created_at.desc(), Article.id.desc())
            .all()
        )
    return render_template(
        "main/search_results.html", results=results, num=len(results)
    )


@app.errorhandler(500)
def internal_server_error(e):
    db.session.rollback()
    if app.debug:
        raise e
    return redirect(url_for("index"))