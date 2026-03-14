import calendar
import datetime

from flask import abort, flash, redirect, render_template, request, session, url_for

import forms
from models import Clientes, Detalles_Pedido, Pedidos, Pizzas, db

from . import pedidos


precios = {
    "Chica": 40,
    "Mediana": 80,
    "Grande": 120
}

precio_ingrediente = 10

ingredientes_labels = {
    "Jamon": "Jamón",
    "Pina": "Piña",
    "Champinones": "Champiñones",
}

dias_semana = [
    "lunes",
    "martes",
    "miercoles",
    "jueves",
    "viernes",
    "sabado",
    "domingo",
]

meses = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]

def _get_pedido_session():
    pedido = session.get("pedido")
    if not isinstance(pedido, dict):
        pedido = {"cliente": None, "detalle": []}
        session["pedido"] = pedido
    if "detalle" not in pedido or not isinstance(pedido["detalle"], list):
        pedido["detalle"] = []
    if "cliente" not in pedido:
        pedido["cliente"] = None
    return pedido


def _reset_pedido_session():
    session.pop("pedido", None)
    session.modified = True


def _ventas_del_dia(fecha):
    start = datetime.datetime.combine(fecha, datetime.time.min)
    end = start + datetime.timedelta(days=1)

    ventas = (
        db.session.query(Pedidos, Clientes)
        .join(Clientes, Pedidos.id_cliente == Clientes.id_cliente)
        .filter(Pedidos.fecha >= start, Pedidos.fecha < end)
        .order_by(Pedidos.fecha.desc())
        .all()
    )

    total_dia = sum(float(p.total or 0) for p, _ in ventas)
    resumen_clientes = (
        db.session.query(
            Clientes.nombre.label("nombre"),
            db.func.sum(Pedidos.total).label("total_cliente"),
        )
        .join(Pedidos, Pedidos.id_cliente == Clientes.id_cliente)
        .filter(Pedidos.fecha >= start, Pedidos.fecha < end)
        .group_by(Clientes.id_cliente, Clientes.nombre)
        .order_by(db.func.sum(Pedidos.total).desc(), Clientes.nombre.asc())
        .all()
    )

    return ventas, resumen_clientes, total_dia


def _texto_fecha_larga(fecha):
    return f"{dias_semana[fecha.weekday()]} {fecha.day} de {meses[fecha.month - 1]} de {fecha.year}"


def _texto_mes(year, month):
    return f"{meses[month - 1]} de {year}"


def _normaliza_texto(valor):
    reemplazos = str.maketrans(
        {
            "á": "a",
            "é": "e",
            "í": "i",
            "ó": "o",
            "ú": "u",
            "Á": "a",
            "É": "e",
            "Í": "i",
            "Ó": "o",
            "Ú": "u",
        }
    )
    return (valor or "").strip().lower().translate(reemplazos)


@pedidos.route("/reset", methods=["POST"])
def resetPedido():
    _reset_pedido_session()
    flash("Pedido reiniciado")
    return redirect(url_for("pedidos.nuevoPedido"))


@pedidos.route("/nuevo", methods=["GET","POST"])
def nuevoPedido():
    create_form = forms.PedidoForm(request.form)

    if request.method == "POST" and create_form.validate():
        pedido_session = _get_pedido_session()

        if not pedido_session.get("cliente"):
            pedido_session["cliente"] = {
                "nombre": create_form.nombre.data,
                "direccion": create_form.direccion.data,
                "telefono": create_form.telefono.data,
            }

        tamano = create_form.tamano.data
        ingredientes = create_form.ingredientes.data or []
        cantidad = create_form.cantidad.data

        precio_base = precios[tamano]
        precio_ing = len(ingredientes) * precio_ingrediente

        precio_unitario = precio_base + precio_ing

        subtotal = precio_unitario * cantidad

        pizza = {
            "tamano": tamano,
            "ingredientes": ", ".join(
                ingredientes_labels.get(ingrediente, ingrediente)
                for ingrediente in ingredientes
            ) or "Sin ingredientes extra",
            "cantidad": cantidad,
            "precio_unitario": precio_unitario,
            "subtotal": subtotal,
        }

        pedido_session["detalle"].append(pizza)
        session["pedido"] = pedido_session
        session.modified = True

        flash("Pizza agregada correctamente")

        return redirect(url_for("pedidos.nuevoPedido"))

    pedido_session = _get_pedido_session()
    cliente = pedido_session.get("cliente") or {}
    detalle = pedido_session.get("detalle") or []
    locked = len(detalle) > 0
    total_actual = sum(float(p.get("subtotal", 0)) for p in detalle)
    ventas_hoy, resumen_hoy, total_hoy = _ventas_del_dia(datetime.date.today())

    return render_template(
        "pedidos/agregarPedido.html",
        form=create_form,
        detalle=detalle,
        cliente=cliente,
        locked=locked,
        total_actual=total_actual,
        resumen_hoy=resumen_hoy,
        total_hoy=total_hoy,
        ventas_hoy=ventas_hoy,
    )


@pedidos.route("/quitar/<int:index>")
def quitarPizza(index):

    pedido_session = _get_pedido_session()
    detalle = pedido_session.get("detalle") or []

    if index < len(detalle):
        detalle.pop(index)
        flash("Pizza eliminada")

    # Si ya no hay detalle, permitir volver a editar cliente
    if not detalle:
        pedido_session["cliente"] = None

    pedido_session["detalle"] = detalle
    session["pedido"] = pedido_session
    session.modified = True

    return redirect(url_for("pedidos.nuevoPedido"))


@pedidos.route("/terminar", methods=["POST"])
def terminarPedido():
    pedido_session = _get_pedido_session()
    cliente_data = pedido_session.get("cliente") or {}
    detalle_items = pedido_session.get("detalle") or []

    if not cliente_data or not detalle_items:
        flash("Falta capturar cliente y/o agregar pizzas antes de finalizar")
        return redirect(url_for("pedidos.nuevoPedido"))

    nombre = cliente_data.get("nombre")
    direccion = cliente_data.get("direccion")
    telefono = cliente_data.get("telefono")

    total = sum(float(p.get("subtotal", 0)) for p in detalle_items)
    try:
        cliente = Clientes.query.filter_by(telefono=telefono).first() if telefono else None

        if not cliente:
            cliente = Clientes(nombre=nombre, direccion=direccion, telefono=telefono)
            db.session.add(cliente)
            db.session.flush()
        else:
            cliente.nombre = nombre
            cliente.direccion = direccion
            db.session.flush()

        pedido = Pedidos(
            id_cliente=cliente.id_cliente,
            fecha=datetime.datetime.now(),
            total=total,
        )
        db.session.add(pedido)
        db.session.flush()

        for p in detalle_items:
            pizza = Pizzas(
                tamano=p["tamano"],
                ingrediente=p["ingredientes"],
                precio=float(p.get("precio_unitario", 0)),
            )
            db.session.add(pizza)
            db.session.flush()

            detalle_row = Detalles_Pedido(
                id_pedido=pedido.id_pedido,
                id_pizza=pizza.id_pizza,
                cantidad=p["cantidad"],
                subtotal=p["subtotal"],
            )
            db.session.add(detalle_row)

        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("Ocurrio un error al registrar el pedido")
        return redirect(url_for("pedidos.nuevoPedido"))

    _reset_pedido_session()
    flash(f"Pedido registrado correctamente. Total: ${total:.2f}")
    return redirect(url_for("pedidos.nuevoPedido"))


@pedidos.route("/ventas/dia")
def ventasDia():
    dia_texto = _normaliza_texto(request.args.get("dia"))
    hoy = datetime.date.today()

    if dia_texto in dias_semana:
        dia_index = dias_semana.index(dia_texto)
    else:
        dia_index = hoy.weekday()
        dia_texto = dias_semana[dia_index]

    ventas_todas = (
        db.session.query(Pedidos, Clientes)
        .join(Clientes, Pedidos.id_cliente == Clientes.id_cliente)
        .order_by(Pedidos.fecha.desc())
        .all()
    )
    ventas = [(pedido, cliente) for pedido, cliente in ventas_todas if pedido.fecha and pedido.fecha.weekday() == dia_index]

    total_dia = sum(float(p.total or 0) for p, _ in ventas)
    resumen_map = {}
    for pedido, cliente in ventas:
        resumen_map.setdefault(cliente.nombre, 0.0)
        resumen_map[cliente.nombre] += float(pedido.total or 0)

    resumen_clientes = [
        {"nombre": nombre, "total_cliente": total}
        for nombre, total in sorted(resumen_map.items(), key=lambda item: (-item[1], item[0]))
    ]

    siguiente_fecha = hoy
    while siguiente_fecha.weekday() != dia_index:
        siguiente_fecha += datetime.timedelta(days=1)

    return render_template(
        "pedidos/ventasDia.html",
        selected_date=siguiente_fecha,
        selected_date_text=dia_texto,
        dia_buscado=dia_texto,
        ventas=ventas,
        resumen_clientes=resumen_clientes,
        total_dia=total_dia,
    )


@pedidos.route("/ventas/<int:id_pedido>")
def detalleVenta(id_pedido: int):
    pedido = db.session.get(Pedidos, id_pedido)
    if not pedido:
        abort(404)

    cliente = Clientes.query.filter_by(id_cliente=pedido.id_cliente).first()

    detalles = (
        db.session.query(Detalles_Pedido, Pizzas)
        .join(Pizzas, Detalles_Pedido.id_pizza == Pizzas.id_pizza)
        .filter(Detalles_Pedido.id_pedido == pedido.id_pedido)
        .all()
    )

    return render_template(
        "pedidos/detalleVenta.html",
        pedido=pedido,
        cliente=cliente,
        detalles=detalles,
    )


@pedidos.route("/ventas/mes")
def ventasMes():
    today = datetime.date.today()
    year = request.args.get("year", str(today.year))
    month_text = _normaliza_texto(request.args.get("mes"))

    try:
        year_i = int(year)
    except ValueError:
        year_i = today.year

    if month_text in meses:
        month_i = meses.index(month_text) + 1
    else:
        month_i = today.month
        month_text = meses[month_i - 1]

    first_day = datetime.date(year_i, month_i, 1)
    last_day = datetime.date(year_i, month_i, calendar.monthrange(year_i, month_i)[1])

    start = datetime.datetime.combine(first_day, datetime.time.min)
    end = datetime.datetime.combine(last_day + datetime.timedelta(days=1), datetime.time.min)

    ventas = (
        db.session.query(Pedidos, Clientes)
        .join(Clientes, Pedidos.id_cliente == Clientes.id_cliente)
        .filter(Pedidos.fecha >= start, Pedidos.fecha < end)
        .order_by(Pedidos.fecha.desc())
        .all()
    )

    total_mes = sum(float(pedido.total or 0) for pedido, _cliente in ventas)

    return render_template(
        "pedidos/ventasMes.html",
        year=year_i,
        month=month_i,
        first_day=first_day,
        last_day=last_day,
        month_input=month_text,
        month_text=_texto_mes(year_i, month_i),
        ventas=ventas,
        total_mes=total_mes,
    )
