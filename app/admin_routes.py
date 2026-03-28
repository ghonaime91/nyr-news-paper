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
from werkzeug.utils import secure_filename
from app import app, bcrypt
from app.models import *


def validate_email(email):
    # Validate basic email syntax
    pattern = r'^[\w\.-]+@[\w\.-]+\.\w+$'
    return bool(re.match(pattern, email))


def _is_admin():
    # Verify authenticated admin session
    return 'user' in session and session.get('user', {}).get('role') == 'admin'


# Users module

@app.route("/users")
def show_users():
    if not _is_admin():
        return redirect(url_for("index"))

    users = User.query.all()
    return render_template("admin/users.html", users=users)


@app.route("/activate/<user_id>")
def activate(user_id):
    if not _is_admin():
        return redirect(url_for("index"))

    user = User.query.get_or_404(user_id)
    user.is_active = True
    db.session.commit()
    flash("تم تفعيل المستخدم بنجـاح", "success")
    return redirect(url_for("show_users"))


@app.route("/deactivate/<user_id>")
def deactivate(user_id):
    if not _is_admin():
        return redirect(url_for("index"))

    user = User.query.get_or_404(user_id)
    if user.role_id == 1:
        flash("لا يمكنك الغاء تفعيل المدير", "warning")
        return redirect(url_for("show_users"))

    user.is_active = False
    db.session.commit()
    flash("تم الغاء تفعيل المستخدم بنجـاح", "success")
    return redirect(url_for("show_users"))


@app.route("/users/delete/<user_id>")
def delete_user(user_id):
    if not _is_admin():
        return redirect(url_for("index"))

    user = User.query.get_or_404(user_id)
    if user.role_id == 1:
        flash("لا يمكنك حذف حساب المدير", "warning")
        return redirect(url_for("show_users"))

    # Posts and comments stay via SET NULL foreign keys
    db.session.delete(user)
    db.session.commit()

    flash("تم حذف المستخدم بنجـاح", "success")
    return redirect(url_for("show_users"))


@app.route("/users/add", methods=['GET', 'POST'])
def add_user():
    if not _is_admin():
        return redirect(url_for("index"))

    error = ''
    roles = Role.query.all()
    role_ids = [role.id for role in roles]

    if request.method == 'POST':
        form_data = request.form.to_dict()

        for key in form_data:
            if form_data[key].strip() == '':
                error = 'empty input'
                break

        email_to_check = User.query.filter(User.email == form_data.get('email', '')).first()
        if email_to_check:
            error = 'used email'
        if not validate_email(form_data.get('email', '')):
            error = 'invalid email'

        if error in ('empty input', 'invalid email', 'used email'):
            return render_template(
                "main/signup.html",
                error=error,
                form_data=form_data,
                roles=roles
            )

        try:
            user_role = int(form_data.get('user_role', -1))
        except (ValueError, TypeError):
            user_role = -1

        if user_role not in role_ids:
            return render_template(
                "main/signup.html",
                error='role error',
                form_data=form_data,
                roles=roles
            )

        hashed_password = bcrypt.generate_password_hash(form_data['password']).decode('utf-8')
        user = User(
            first_name=form_data['first_name'].strip(),
            last_name=form_data['last_name'].strip(),
            email=form_data['email'].strip(),
            password=hashed_password,
            role_id=user_role
        )
        db.session.add(user)
        db.session.commit()

        flash('تم إضافة مستخدم جديد بنجاح', "success")
        return redirect(url_for("show_users"))

    return render_template("admin/add_user.html", roles=roles)


@app.route("/users/update/<user_id>", methods=['GET', 'POST'])
def update_user(user_id):
    if not _is_admin():
        return redirect(url_for("index"))

    roles = Role.query.all()
    user = User.query.get_or_404(user_id)

    if request.method == 'POST':
        form_data = request.form.to_dict()
        data_to_update = {}

        for key, val in form_data.items():
            cleaned = val.strip()
            if cleaned != '':
                data_to_update[key] = cleaned

        for key, value in data_to_update.items():
            if key not in ('password', 'user_role') and hasattr(user, key):
                setattr(user, key, value)

        if 'password' in data_to_update:
            user.password = bcrypt.generate_password_hash(data_to_update['password']).decode('utf-8')

        if 'user_role' in data_to_update:
            user.role_id = int(data_to_update['user_role'])

        db.session.commit()
        flash('تم تحديث بيانات  المستخدم بنجاح', "success")
        return redirect(url_for("show_users"))

    return render_template("admin/update_user.html", user=user, roles=roles)


# Categories module

def get_categories():
    # Fetch all categories
    return Category.query.all()


@app.context_processor
def inject_categories():
    return dict(get_categories=get_categories)


@app.route("/categories")
def show_categories():
    if not _is_admin():
        return redirect(url_for("index"))

    categories = get_categories()
    return render_template("admin/categories.html", categories=categories)


@app.route("/categories/delete/<cat_id>")
def delete_category(cat_id):
    if not _is_admin():
        return redirect(url_for("index"))

    category = Category.query.get_or_404(cat_id)
    # Related articles remain with category_id set to NULL
    db.session.delete(category)
    db.session.commit()

    flash("تم حذف الفئة بنجـاح", "success")
    return redirect(url_for("show_categories"))


@app.route("/categories/add", methods=['GET', 'POST'])
def add_category():
    if not _is_admin():
        return redirect(url_for("index"))

    if request.method == 'POST':
        category_title = request.form.get('title', '').strip()
        if category_title == '':
            flash("من فضلك ادخل اسم الفئة", 'danger')
            return redirect(url_for("add_category"))

        category = Category(title=category_title)
        db.session.add(category)
        db.session.commit()
        flash("تم إضافة الفئة بنجـاح", 'success')
        return redirect(url_for("show_categories"))

    return render_template("admin/add_category.html")


@app.route("/categories/update/<cat_id>", methods=['GET', 'POST'])
def update_category(cat_id):
    if not _is_admin():
        return redirect(url_for("index"))

    category = Category.query.get_or_404(cat_id)
    if request.method == "POST":
        category_title = request.form.get('title', '').strip()
        if category_title == '' or category_title == category.title:
            flash("لم يتم وضع اسم جديد للفئة", 'warning')
            return redirect(url_for("update_category", cat_id=category.id))

        category.title = category_title
        db.session.commit()
        flash("تم تحديث اسم الفئة بنجاح", 'success')
        return redirect(url_for("show_categories"))

    return render_template("admin/update_category.html", category=category)


# Subjects module

@app.route("/subjects/add", methods=['GET', 'POST'])
def add_subject():
    if not _is_admin():
        return redirect(url_for("index"))

    categories = get_categories()
    if len(categories) < 1:
        flash("برجاء ادخل الفئات اولا", 'danger')
        return redirect(url_for("add_category"))

    if request.method == "POST":
        form_data = request.form.to_dict()

        for _, val in form_data.items():
            if val.strip() == '':
                flash("يجب ادخال كل من العنوان والمحتوى", "danger")
                return redirect(request.url)

        image_name = 'none'
        if request.files.get("image", None):
            image = request.files["image"]
            if image.filename:
                safe_img = secure_filename(image.filename)
                image_name = f"{random.randint(1, 1000000)}_{safe_img}"
                images_folder = os.path.join(app.static_folder, "img/uploads/")
                os.makedirs(images_folder, exist_ok=True)
                image.save(os.path.join(images_folder, image_name))

        audio_name = 'none'
        if request.files.get("audio", None):
            audio = request.files["audio"]
            if audio.filename:
                safe_aud = secure_filename(audio.filename)
                audio_name = f"{random.randint(1, 1000000)}_{safe_aud}"
                audio_folder = os.path.join(app.static_folder, "audio/uploads/")
                os.makedirs(audio_folder, exist_ok=True)
                audio.save(os.path.join(audio_folder, audio_name))

        article = Article(
            title=form_data.get('title'),
            content=form_data.get('content'),
            is_approved=True,
            category_id=form_data.get('category_id'),
            author_id=session['user']['id'],
            image=image_name,
            audio=audio_name,
        )

        db.session.add(article)
        db.session.commit()
        flash("تم اضافة الموضوع بنجاح", 'success')
        return redirect(url_for("show_subjects"))

    return render_template("admin/subjects/add_subject.html", categories=categories)


@app.route("/subjects")
def show_subjects():
    if not _is_admin():
        return redirect(url_for("index"))

    subjects = Article.query.order_by(Article.created_at.desc()).all()
    return render_template("admin/subjects/show_subjects.html", subjects=subjects)


@app.route("/subjects/<sub_id>", methods=['GET', 'POST'])
def see_one_subject(sub_id):
    if not _is_admin():
        return redirect(url_for("index"))

    article = Article.query.get_or_404(sub_id)
    comments = Comment.query.filter_by(article_id=sub_id).order_by(Comment.created_at.desc()).all()
    return render_template("main/show_subject.html", article=article, comments=comments)


@app.route("/subjects/delete/<sub_id>")
def delete_subject(sub_id):
    if not _is_admin():
        return redirect(url_for("index"))

    article = Article.query.get_or_404(sub_id)
    if article.image != 'none':
        image_path = os.path.join(app.static_folder, f"img/uploads/{article.image}")
        if os.path.exists(image_path):
            os.remove(image_path)

    if article.audio != 'none':
        audio_path = os.path.join(app.static_folder, f"audio/uploads/{article.audio}")
        if os.path.exists(audio_path):
            os.remove(audio_path)

    db.session.delete(article)
    db.session.commit()
    flash("تم حذف الموضوع بنجاح", 'success')
    return redirect(url_for("show_subjects"))


@app.route("/subjects/update/<sub_id>", methods=['GET', 'POST'])
def update_subject(sub_id):
    if not _is_admin():
        return redirect(url_for("index"))

    article = Article.query.get_or_404(sub_id)
    categories = get_categories()

    if request.method == "POST":
        form_data = request.form.to_dict()

        for _, val in form_data.items():
            if val.strip() == '':
                flash("يجب ادخال جميع الحقول", "danger")
                return redirect(request.url)

        image_name = article.image
        if request.files.get("image", None):
            image = request.files["image"]
            if image.filename:
                safe_img = secure_filename(image.filename)
                image_name = f"{random.randint(1, 1000000)}_{safe_img}"
                images_folder = os.path.join(app.static_folder, "img/uploads/")
                os.makedirs(images_folder, exist_ok=True)
                if article.image != "none":
                    old_image_path = os.path.join(images_folder, article.image)
                    if os.path.exists(old_image_path):
                        os.remove(old_image_path)
                image.save(os.path.join(images_folder, image_name))

        audio_name = article.audio
        if request.files.get("audio", None):
            audio = request.files["audio"]
            if audio.filename:
                safe_aud = secure_filename(audio.filename)
                audio_name = f"{random.randint(1, 1000000)}_{safe_aud}"
                audio_folder = os.path.join(app.static_folder, "audio/uploads/")
                os.makedirs(audio_folder, exist_ok=True)
                if article.audio != "none":
                    old_audio_path = os.path.join(audio_folder, article.audio)
                    if os.path.exists(old_audio_path):
                        os.remove(old_audio_path)
                audio.save(os.path.join(audio_folder, audio_name))

        article.title = form_data['title']
        article.content = form_data['content']
        article.category_id = form_data['category_id']
        article.image = image_name
        article.audio = audio_name

        db.session.commit()
        flash("تم تحديث المقالة بنجاح", "success")
        return redirect(url_for("show_subjects"))

    return render_template(
        "admin/subjects/update_subject.html",
        article=article,
        categories=categories
    )


@app.route("/subjects/approve/<sub_id>")
def approve_subject(sub_id):
    if not _is_admin():
        return redirect(url_for("index"))

    subject = Article.query.get_or_404(sub_id)
    subject.is_approved = True
    db.session.commit()
    flash("تم اعتماد الموضوع للنشر ", 'success')
    return redirect(url_for("show_subjects"))


@app.route("/subjects/disallow/<sub_id>")
def disallow_subject(sub_id):
    if not _is_admin():
        return redirect(url_for("index"))

    subject = Article.query.get_or_404(sub_id)
    subject.is_approved = False
    db.session.commit()
    flash("تم الغاء اعتماد الموضوع  ", 'success')
    return redirect(url_for("show_subjects"))


@app.route("/comments")
def show_comments():
    if not _is_admin():
        return redirect(url_for("index"))

    comments = Comment.query.order_by(Comment.created_at.desc()).all()
    return render_template("admin/show_comments.html", comments=comments)


@app.route("/comments/delete/<comm_id>")
def delete_comment(comm_id):
    if not _is_admin():
        return redirect(url_for("index"))

    comment = Comment.query.get_or_404(comm_id)
    db.session.delete(comment)
    db.session.commit()
    flash("تم حذف التعليق بنجاح", 'success')
    return redirect(url_for("show_comments"))