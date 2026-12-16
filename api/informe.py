from io import BytesIO
from textwrap import wrap

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas


def generar(f, autor, motivo):
    salida = BytesIO()
    pdf = Canvas(salida, pagesize=A4, invariant=True)
    pdf.setTitle("SIRA | Informe de situación")
    y = 0

    def pagina():
        nonlocal y
        pdf.setFillColorRGB(0.04, 0.15, 0.21)
        pdf.rect(0, 770, 600, 80, fill=1, stroke=0)
        pdf.setFillColorRGB(1, 1, 1)
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawString(40, 798, "SIRA   /   Informe de situación")
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawRightString(554, 798, "SIMULACIÓN   /   HUANCAYO")
        pdf.setFillColorRGB(0.1, 0.2, 0.26)
        pdf.setFont("Helvetica", 9)
        pdf.drawString(
            40,
            25,
            f"Uso académico     |     {f['id']}     |     Revisión {f['revision']}",
        )
        pdf.drawRightString(554, 25, str(pdf.getPageNumber()))
        y = 740

    def linea(s, titulo=False):
        nonlocal y
        for l in wrap(str(s), 74 if titulo else 88):
            if y < 64:
                pdf.showPage()
                pagina()
            pdf.setFont(
                "Helvetica-Bold" if titulo else "Helvetica", 12 if titulo else 10
            )
            pdf.drawString(40, y, l)
            y -= 17
        y -= 5

    def voz(fuente):
        if not fuente.get("audio"):
            return
        a = fuente["modelos"]["audio"]
        res = a.get("resultado") or {}
        linea(
            f"Voz · Whisper ({a['estado']}) / "
            + (res.get("transcripcion") or "Sin transcripción automática")
        )
        if a.get("correccion"):
            rev = a["correccion"]
            linea(
                f"Transcripción v{a['revision_texto']} por {rev['autor']} / {rev['texto']} · {rev['motivo']}"
            )
        analisis = a.get("analisis", {}).get("resultado") or {}
        if analisis:
            linea(
                f"Urgencia por reglas sobre la voz / {analisis.get('urgencia', 'DESCONOCIDA')}"
            )
        for n in analisis.get("necesidades", []):
            linea(f"BETO sobre voz / {n['codigo']} · {n['intencion']}")
        if res.get("urgencia_experimental"):
            linea(
                f"TF-IDF experimental sobre el original / {res['urgencia_experimental']}. Sin efecto en prioridad."
            )

    pagina()
    p, m = f["prioridad"], f["meta"]
    linea(f"Incidente {f['numero']:03}  /  {f['situacion']}  /  {p['visible']}", True)
    linea(f"Revisión por {autor} el {f['actualizado']} (UTC). Motivo: {motivo}")
    linea(
        f"Escenario histórico al {f['corte']} (Lima). {1 + len(f.get('fuentes', []))} reporte(s)."
    )
    linea(
        m.get("referencia")
        or (
            "Punto marcado en el mapa"
            if m.get("lat") is not None
            else "Ubicación pendiente"
        )
    )
    if m.get("lat") is not None:
        linea(f"Coordenadas / {m['lat']}, {m['lon']}")
    linea(m.get("texto") or "Sin mensaje escrito.")
    voz(f)
    linea("Evaluación automática y revisión humana", True)
    if f.get("reglas_texto"):
        linea("Reglas de texto / " + f["reglas_texto"])
    linea(
        f"Reglas r1. Banda calculada {p['nivel']}. Intervalo {p['min']:.1f} a {p['max']:.1f} sobre 100."
    )
    if p.get("peligro"):
        linea(
            "R01 activa la revisión inmediata por mención de peligro, independientemente del intervalo."
        )
    linea(
        "Factores (escala de 0 a 1): "
        + ", ".join(
            k + " = " + ("pendiente" if v is None else f"{v:.2f}")
            for k, v in p["factores"].items()
        )
    )
    linea(
        "U urgencia, D daño, N necesidad, M lluvia, T espera. Los intervalos representan evidencia faltante."
    )
    for k, r in f["modelos"].items():
        detalle = r.get("resultado") or {}
        valor = detalle.get("urgencia") or detalle.get("severidad") or ""
        if k == "imagen" and r["estado"] == "REVISAR":
            valor = "Daño sin determinar. Se requiere revisión visual."
        if "acumulado_mm" in detalle:
            valor = f"ERA5 histórico, {detalle['acumulado_mm']:.2f} mm en 6 h. Sin efecto en prioridad."
        linea(f"{k} ({f['versiones'][k]})   /   {r['estado']}   {valor}")
    for fuente in f.get("fuentes", []):
        linea(
            f"Fuente I-{fuente['numero']:03} / {fuente['meta']['referencia']} / {fuente['meta']['texto'] or 'Sin mensaje escrito'}"
        )
        voz(fuente)
    for nota in f.get("notas", []):
        linea("Aclaración: " + nota["texto"])
    if f.get("correccion"):
        if f["correccion"].get("dano") == "DESCONOCIDO":
            linea(
                "Daño desconocido por revisión humana. Se excluyó la estimación visual del cálculo."
            )
        linea("Corrección: " + f["correccion"]["motivo"])
    linea("Necesidades y coberturas", True)
    if not f["necesidades"]:
        linea("Sin solicitudes detectadas. Revisar con la fuente.")
    for n in f["necesidades"]:
        detalle = "Cantidad pendiente"
        if n.get("cantidad"):
            detalle = f"{n['grupo']} / {n['unidad']}. Requerido {n['cantidad']}, atendido {n['atendido']}, saldo {n['cantidad'] - n['atendido']}."
        linea(f"{n['nombre']} - {n['estado']} - {detalle}")
    for mov in f["atenciones"]:
        linea(
            f"{mov['referencia']} / {mov['accion']} / {mov['cantidad']} {mov.get('unidad', '')} / {mov.get('autor', '')} / {mov.get('hora', '')}"
        )
    linea("Tareas de revisión", True)
    for t in f["tareas"]:
        linea(
            f"{t['regla']}   {t['descripcion']}   /   "
            + t.get("estado", "Resuelta" if t["resuelta"] else "Pendiente")
            + " / "
            + t.get("responsable", "Sin asignar")
            + " "
            + t.get("plazo", "")
        )
    pdf.save()
    return salida.getvalue()
