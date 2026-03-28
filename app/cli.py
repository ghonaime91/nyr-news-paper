import click
from flask.cli import AppGroup
from app import db, bcrypt
from app.models import Role, User

admin_cli = AppGroup("admin", help="Administrative CLI commands.")


def _get_or_create_role(role_title: str) -> Role:
    # Fetch role case-insensitively or create if missing
    role = Role.query.filter(Role.title.ilike(role_title)).first()
    if not role:
        role = Role(title=role_title.lower())
        db.session.add(role)
        db.session.flush()
    return role


@admin_cli.command("init-roles")
def init_roles():
    # Ensure default roles exist
    default_roles = ["admin", "author", "user"]
    for title in default_roles:
        _get_or_create_role(title)
    db.session.commit()
    click.echo("Default roles initialized successfully.")


@admin_cli.command("create-admin")
@click.option("--first-name", required=True, prompt=True, help="Admin first name.")
@click.option("--last-name", required=True, prompt=True, help="Admin last name.")
@click.option("--email", required=True, prompt=True, help="Admin email address.")
@click.option(
    "--password",
    required=True,
    prompt=True,
    hide_input=True,
    confirmation_prompt=True,
    help="Admin password.",
)
def create_admin(first_name: str, last_name: str, email: str, password: str):
    # Create a new active admin account with hashed password
    normalized_email = email.strip().lower()
    existing_user = User.query.filter_by(email=normalized_email).first()
    if existing_user:
        click.secho(f"Error: User with email '{normalized_email}' already exists.", fg="red")
        return

    admin_role = _get_or_create_role("admin")
    hashed_password = bcrypt.generate_password_hash(password).decode("utf-8")

    admin_user = User(
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        email=normalized_email,
        password=hashed_password,
        role_id=admin_role.id,
        is_active=True,
    )
    db.session.add(admin_user)
    db.session.commit()
    click.secho(f"Admin user '{normalized_email}' created successfully.", fg="green")


@admin_cli.command("set-role")
@click.option("--email", required=True, prompt=True, help="Target user email address.")
@click.option("--role", required=True, prompt=True, help="Target role title (e.g. admin, author, user).")
@click.option("--activate/--no-activate", default=True, help="Activate account when assigning role.")
def set_role(email: str, role: str, activate: bool):
    # Update an existing user's role safely from CLI
    normalized_email = email.strip().lower()
    user = User.query.filter_by(email=normalized_email).first()
    if not user:
        click.secho(f"Error: User with email '{normalized_email}' not found.", fg="red")
        return

    target_role = _get_or_create_role(role.strip())
    user.role_id = target_role.id
    if activate:
        user.is_active = True

    db.session.commit()
    click.secho(
        f"Updated '{normalized_email}' to role '{target_role.title}' (active={user.is_active}).",
        fg="green",
    )