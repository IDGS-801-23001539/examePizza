from wtforms import Form
from wtforms import IntegerField, RadioField, SelectMultipleField, StringField, validators
from wtforms.widgets import CheckboxInput, ListWidget


class MultiCheckboxField(SelectMultipleField):
    widget = ListWidget(prefix_label=False)
    option_widget = CheckboxInput()


class PedidoForm(Form):
    nombre = StringField(
        "Nombre",
        [
            validators.DataRequired(message="El campo es requerido"),
            validators.Length(min=4, max=50, message="Requiere entre 4 y 50 caracteres"),
        ],
    )
    direccion = StringField(
        "Direccion",
        [
            validators.DataRequired(message="El campo es requerido"),
            validators.Length(min=10, max=200, message="Requiere entre 10 y 200 caracteres"),
        ],
    )
    telefono = StringField(
        "Telefono",
        [
            validators.DataRequired(message="El campo es requerido"),
            validators.Regexp(
                r"^[0-9+\-\s]{10,20}$",
                message="Captura un telefono valido de 10 a 20 caracteres",
            ),
        ],
    )

    tamano = RadioField(
        "Tamaño",
        choices=[
            ("Chica", "Chica $40"),
            ("Mediana", "Mediana $80"),
            ("Grande", "Grande $120"),
        ],
        default="Chica",
        validators=[validators.DataRequired(message="Selecciona un tamaño")],
    )

    ingredientes = MultiCheckboxField(
        "Ingredientes",
        choices=[
            ("Jamon", "Jamón $10"),
            ("Pina", "Piña $10"),
            ("Champinones", "Champiñones $10"),
        ],
    )

    cantidad = IntegerField(
        "Numero de pizzas",
        [
            validators.DataRequired(message="El campo es requerido"),
            validators.NumberRange(min=1, message="Requiere minimo 1 pizza"),
        ],
    )

