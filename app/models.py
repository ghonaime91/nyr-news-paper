from datetime import datetime, timezone
from sqlalchemy import event
from sqlalchemy.engine import Engine
import sqlite3
from app import db


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    # Enable SQLite foreign key enforcement per connection
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class Role(db.Model):
    __tablename__ = 'role'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(50), nullable=False, default="user", unique=True)
    users = db.relationship('User', backref='role', lazy=True)


class User(db.Model):
    __tablename__ = 'user'

    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(30), nullable=False)
    last_name = db.Column(db.String(30), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey('role.id'), nullable=False)
    is_active = db.Column(db.Boolean, default=False, nullable=False)

    # Keep comments and articles when user is deleted
    comments = db.relationship('Comment', backref='user', lazy=True)
    articles = db.relationship(
        'Article',
        backref='author',
        lazy=True,
        foreign_keys='Article.author_id'
    )

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()


class Category(db.Model):
    __tablename__ = 'category'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)

    # Keep articles when category is deleted
    articles = db.relationship('Article', backref='category', lazy=True)


class Article(db.Model):
    __tablename__ = 'article'

    id = db.Column(db.Integer, primary_key=True)
    is_approved = db.Column(db.Boolean, default=False, nullable=False)
    title = db.Column(db.Text, nullable=False)
    content = db.Column(db.Text, nullable=False)

    category_id = db.Column(
        db.Integer,
        db.ForeignKey('category.id', ondelete='SET NULL'),
        nullable=True
    )
    author_id = db.Column(
        db.Integer,
        db.ForeignKey('user.id', ondelete='SET NULL'),
        nullable=True
    )

    image = db.Column(db.String(255), nullable=True, default='none')
    audio = db.Column(db.String(255), nullable=True, default='none')
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    # Cascade delete comments when article is deleted
    comments = db.relationship(
        'Comment',
        backref='article',
        cascade='all, delete-orphan',
        passive_deletes=True,
        lazy=True
    )

    @property
    def author_display_name(self):
        if self.author:
            return f"{self.author.first_name} {self.author.last_name}".strip()
        return "Deleted User"


class Comment(db.Model):
    __tablename__ = 'comment'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey('user.id', ondelete='SET NULL'),
        nullable=True
    )
    article_id = db.Column(
        db.Integer,
        db.ForeignKey('article.id', ondelete='CASCADE'),
        nullable=False
    )
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    @property
    def commenter_display_name(self):
        if self.user:
            return f"{self.user.first_name} {self.user.last_name}".strip()
        return "Deleted User"