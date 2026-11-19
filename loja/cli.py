import click
from flask.cli import with_appcontext

from .accounts import create_root
from .demo import load_demo
from .validation import ValidationError


@click.command("seed-demo")
@with_appcontext
def seed_demo_command():
    """Carrega as seis categorias e os doze produtos fictícios."""
    if load_demo():
        click.echo("Catálogo de demonstração carregado.")
    else:
        click.echo("O catálogo de demonstração já foi carregado.")


@click.command("create-root")
@click.option("--email", prompt="E-mail")
@with_appcontext
def create_root_command(email):
    """Cria a conta Root única com uma palavra-passe pedida no terminal."""
    password = click.prompt("Palavra-passe", hide_input=True, confirmation_prompt="Repita a palavra-passe")
    try:
        create_root(email, password)
    except ValidationError as error:
        raise click.ClickException(str(error)) from error
    click.echo("Conta Root criada.")


def init_app(app):
    app.cli.add_command(seed_demo_command)
    app.cli.add_command(create_root_command)
