r"""Genera informe/informe.docx a partir de los CSV de datos/.

Escribe el XML de Word directamente (sin python-docx), porque en esta
computadora el Control de aplicaciones de Windows bloquea lxml.

Uso (desde la carpeta del proyecto):
    .venv\Scripts\python.exe scripts\generar_informe.py
"""
import csv, sys, zipfile
from pathlib import Path
from xml.sax.saxutils import escape

R = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
D = R / "datos"

# ---------------------------------------------------------------- datos
st = {(r["mes"], r["tipo"]): r for r in csv.DictReader(open(D / "cuadro_segun_tipo.csv", encoding="utf-8"))}
sa = {(r["mes"], r["actividad"]): r for r in csv.DictReader(open(D / "cuadro_socioambiental_actividad.csv", encoding="utf-8"))}
MES = {"01": "ene", "02": "feb", "03": "mar", "04": "abr", "05": "may", "06": "jun",
       "07": "jul", "08": "ago", "09": "set", "10": "oct", "11": "nov", "12": "dic"}
meses = sorted({m for m, _ in st})
tabla_def = []
for m in meses:
    T = int(st[(m, "TOTAL")]["casos"]); S = int(st[(m, "Socioambiental")]["casos"])
    Mi = int(sa[(m, "Minería")]["casos"]); H = int(sa[(m, "Hidrocarburos")]["casos"])
    etiqueta = f"{MES[m[5:]]} {m[:4]}" + ("*" if m == "2025-08" else "")
    tabla_def.append([etiqueta, str(T), str(S), str(Mi), str(H), f"{100 * Mi / S:.1f}%".replace(".", ",")])

radios = list(csv.DictReader(open(D / "radios.csv", encoding="utf-8")))
def seg(t): m, s = t.split(":"); return int(m) * 60 + int(s)
def mmss(x): return f"{x // 60}:{x % 60:02d}"
tabla_rad = []
for radio in dict.fromkeys(r["radio"] for r in radios):
    fs = [r for r in radios if r["radio"] == radio]
    dur = {t: sum(seg(f["minuto_fin"]) - seg(f["minuto"]) for f in fs if f["tipo"] == t) for t in ("musica", "publicidad")}
    total = max(seg(f["minuto_fin"]) for f in fs)
    noticias = sum(f["tipo"] in ("noticia", "anuncio") for f in fs)
    tabla_rad.append([radio, fs[0]["provincia"], mmss(total), mmss(dur["musica"]), mmss(dur["publicidad"]), str(noticias)])

# ------------------------------------------------------------ XML Word
def run(t, b=False, i=False, sz=None):
    rpr = ("<w:b/>" if b else "") + ("<w:i/>" if i else "") + (f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>' if sz else "")
    return f'<w:r>{"<w:rPr>" + rpr + "</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{escape(t)}</w:t></w:r>'

def par(partes, estilo=None, after=None, jc=None, keep=False, sz=None):
    """partes: str o lista de (texto, negrita) / (texto, negrita, cursiva)."""
    if isinstance(partes, str):
        partes = [(partes, False)]
    ppr = (f'<w:pStyle w:val="{estilo}"/>' if estilo else "") + ("<w:keepNext/>" if keep else "") \
        + (f'<w:spacing w:after="{after}"/>' if after is not None else "") + (f'<w:jc w:val="{jc}"/>' if jc else "")
    rs = "".join(run(p[0], p[1], p[2] if len(p) > 2 else False, sz) for p in partes)
    return f'<w:p>{"<w:pPr>" + ppr + "</w:pPr>" if ppr else ""}{rs}</w:p>'

def vineta(partes):
    if isinstance(partes, str):
        partes = [(partes, False)]
    rs = "".join(run(p[0], p[1]) for p in partes)
    return f'<w:p><w:pPr><w:pStyle w:val="Lista"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>{rs}</w:p>'

def tabla(encabezado, filas, anchos, alinear_izq=1):
    total = sum(anchos)
    def celda(t, w, head=False, izq=True):
        sh = '<w:shd w:val="clear" w:color="auto" w:fill="1F4E79"/>' if head else ""
        rpr = '<w:rPr><w:b/><w:color w:val="FFFFFF"/><w:sz w:val="19"/></w:rPr>' if head else '<w:rPr><w:sz w:val="19"/></w:rPr>'
        jc = "left" if izq else "center"
        return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{sh}<w:vAlign w:val="center"/></w:tcPr>'
                f'<w:p><w:pPr><w:spacing w:before="20" w:after="20"/><w:jc w:val="{jc}"/></w:pPr>'
                f'<w:r>{rpr}<w:t xml:space="preserve">{escape(t)}</w:t></w:r></w:p></w:tc>')
    borde = '<w:{0} w:val="single" w:sz="4" w:space="0" w:color="A6A6A6"/>'
    bordes = "".join(borde.format(x) for x in ("top", "bottom", "insideH"))
    x = (f'<w:tbl><w:tblPr><w:tblW w:w="{total}" w:type="dxa"/><w:jc w:val="center"/>'
         f'<w:tblBorders>{bordes}</w:tblBorders><w:tblLayout w:type="fixed"/>'
         f'<w:tblCellMar><w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr>'
         f'<w:tblGrid>{"".join(f"<w:gridCol w:w=\"{w}\"/>" for w in anchos)}</w:tblGrid>')
    x += '<w:tr><w:trPr><w:tblHeader/></w:trPr>' + "".join(celda(t, w, True, k < alinear_izq) for k, (t, w) in enumerate(zip(encabezado, anchos))) + "</w:tr>"
    for f in filas:
        x += "<w:tr>" + "".join(celda(t, w, False, k < alinear_izq) for k, (t, w) in enumerate(zip(f, anchos))) + "</w:tr>"
    return x + "</w:tbl>"

nota = lambda t: par([(t, False, True)], estilo="Nota")

cuerpo = []
A = cuerpo.append
A(par("Conflictos sociales y radio local en el Perú: de documentos escaneados y audio a datos", estilo="Titulo"))
A(par([("Informe de la clase 2 · 30 de noviembre de 2026", False, True)], estilo="Subtitulo"))

A(par("1. Pregunta", estilo="Titulo1"))
A(par("En los departamentos mineros del Perú, ¿la renta minera reduce la conflictividad social o solo cambia "
      "aquello por lo que se protesta? Este informe todavía no responde esa pregunta. Pone a prueba algo previo: "
      "si dos fuentes que no vienen como datos —los reportes escaneados de la Defensoría del Pueblo y la radio "
      "local— se pueden convertir en tablas confiables para responderla."))

A(par("2. Fuentes y cómo se extrajeron", estilo="Titulo1"))
A(vineta([("Defensoría del Pueblo. ", True), ("Diez reportes mensuales de conflictos sociales (agosto 2025 – julio 2026; "
          "no están los de noviembre 2025 ni enero 2026), cinco páginas cada uno, escaneados como imagen. Se leyeron con "
          "PaddleOCR (50 páginas, 2.021 renglones, confianza media 0,994). Un programa ubica seis cuadros por su título "
          "—la numeración cambia entre reportes— y los guarda como seis CSV con la columna “mes”. Luego se verificó, "
          "mes por mes, que las filas sumen el TOTAL de cada cuadro y que las categorías y sus nombres coincidan.", False)]))
A(vineta([("Radios locales. ", True), ("Del catálogo de 348 radios del proyecto Tremor se eligieron dos de Apurímac que "
          "respondieron en la prueba del 30 de noviembre: Super Stereo (Andahuaylas) y Phallcha (Challhuahuacho, "
          "Cotabambas, zona de Las Bambas). Se grabaron cinco minutos de ambas a la vez (21:14 h), se transcribieron con "
          "Whisper (large-v3-turbo, en la tarjeta gráfica) y cada tramo se clasificó leyendo la transcripción como "
          "noticia, anuncio, música, publicidad o ruido.", False)]))

A(par("3. Lo que muestran los reportes de la Defensoría", estilo="Titulo1", keep=True))
A(par([("Tabla 1. ", True), ("Conflictos sociales registrados por mes, total y socioambientales por actividad (número de casos)", False)],
      estilo="Leyenda", keep=True))
A(tabla(["Mes", "Total de conflictos", "Socio-ambientales", "Minería", "Hidrocarburos", "Minería / socio-ambientales"],
        tabla_def, [1300, 1500, 1500, 1200, 1400, 1900]))
A(nota("Fuente: Defensoría del Pueblo, Reportes de Conflictos Sociales N.° 258–269 (cuadros “Según tipo” y "
       "“Conflictos socioambientales, según actividad”). * En agosto 2025 las actividades suman 100 casos aunque el "
       "TOTAL del cuadro dice 98; el porcentaje se calcula sobre 98."))

A(par("4. Lo que se escuchó en las radios", estilo="Titulo1", keep=True))
A(par([("Tabla 2. ", True), ("Contenido de cinco minutos de grabación por radio (minutos:segundos)", False)], estilo="Leyenda", keep=True))
A(tabla(["Radio", "Provincia", "Grabado", "Música", "Publicidad", "Noticias y anuncios"],
        tabla_rad, [2700, 1500, 1100, 1100, 1200, 1200]))
A(nota("Fuente: grabación propia del 30 de noviembre de 2026; datos/radios.csv. La publicidad de Phallcha es una "
       "identificación de la emisora (“99.1 FM”)."))

A(par("5. Hallazgo", estilo="Titulo1"))
A(par("La conflictividad total no creció en el año —entre 190 y 204 casos al mes— y los conflictos socioambientales "
      "fueron casi la mitad todo el periodo. Lo que cambió es su contenido: los conflictos mineros pasaron de 59–62 casos "
      "(60–62 % de los socioambientales) entre agosto y diciembre de 2025 a 61–65 casos (63–66 %) en 2026, mientras los "
      "de hidrocarburos bajaron de 30 a 16. Es decir, el número de conflictos se mantuvo, pero se concentró más en la "
      "minería, lo que es coherente con la idea de que lo que cambia es aquello por lo que se protesta. En las radios, "
      "en cambio, los cinco minutos grabados fueron casi solo música: no hubo ninguna noticia ni anuncio."))

A(par("6. Limitaciones", estilo="Titulo1"))
A(par([("Errores corregidos durante la extracción.", True)], after=40, keep=True))
for t in [
    "En el cuadro de autoridad competente, el orden de las columnas Poder Judicial, Poder Legislativo y Org. Constitucional "
    "Autónomo cambia entre reportes; cada valor se asignó según la posición de su encabezado y no por su orden.",
    "En el cuadro de muertos y heridos, el OCR leyó los guiones como “=” o “一”: se registraron como cero. También se "
    "unieron nombres de caso partidos en dos renglones y se evitó confundir el encabezado “Total” con la fila TOTAL.",
    "“Multiregional” (febrero 2026) se unificó como “Multirregional”, la grafía de los otros nueve meses.",
    "El filtro de voz de Whisper descartó el canto y la locución, y marcó los cinco minutos como silencio; se transcribió "
    "sin filtro. Las frases que Whisper inventa sobre la música (p. ej., “¡Adiós, Sergio!”) se anotaron como dudosas y no "
    "se contaron como contenido.",
]:
    A(vineta(t))
A(par([("Errores de la fuente que no se corrigieron", True), (" (se dejan como los publica la Defensoría):", False)], after=40, keep=True))
for t in [
    "Agosto 2025: las actividades socioambientales suman 100 y el TOTAL dice 98; Minería figura con 62,2 % (sería 60,2 %).",
    "Julio 2026: el TOTAL de muertos y heridos solo tiene guiones (cero), aunque el caso Jimbe registra 7 heridos.",
    "Conflictos nuevos de mayo 2026: 8 según los reportes de mayo y junio, 4 según el de julio.",
    "Callao deja de figurar en el cuadro por región desde abril 2026, y el reporte de agosto titula su cuadro de muertos y "
    "heridos como “julio 2025”.",
]:
    A(vineta(t))
A(par("Además, cada reporte es un extracto de cinco páginas: los cuadros que quedan cortados al final no se usaron, y "
      "faltan dos meses de la serie. La muestra de radio es mínima —dos emisoras, cinco minutos, de noche— y no permite "
      "decir nada sobre su cobertura de los conflictos: para eso habría que grabar los noticieros de la mañana y por "
      "más tiempo."))

body = "".join(cuerpo) + ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                          '<w:pgMar w:top="1134" w:right="1247" w:bottom="1134" w:left="1247" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>')
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
document = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {NS}><w:body>{body}</w:body></w:document>'

def estilo(id_, nombre, ppr="", rpr="", base="Normal"):
    return (f'<w:style w:type="paragraph" w:styleId="{id_}"><w:name w:val="{nombre}"/><w:basedOn w:val="{base}"/>'
            f'<w:qFormat/><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>')
F = '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {NS}>'
          f'<w:docDefaults><w:rPrDefault><w:rPr>{F}<w:sz w:val="21"/><w:szCs w:val="21"/><w:lang w:val="es-PE"/></w:rPr></w:rPrDefault>'
          '<w:pPrDefault><w:pPr><w:spacing w:after="100" w:line="259" w:lineRule="auto"/><w:jc w:val="both"/></w:pPr></w:pPrDefault></w:docDefaults>'
          '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
          + estilo("Titulo", "Title", '<w:spacing w:after="40"/><w:jc w:val="left"/>', f'{F}<w:b/><w:color w:val="1F4E79"/><w:sz w:val="32"/><w:szCs w:val="32"/>')
          + estilo("Subtitulo", "Subtitle", '<w:spacing w:after="160"/><w:jc w:val="left"/>', '<w:color w:val="595959"/>')
          + estilo("Titulo1", "heading 1", '<w:keepNext/><w:spacing w:before="200" w:after="80"/><w:jc w:val="left"/><w:outlineLvl w:val="0"/>',
                   f'{F}<w:b/><w:color w:val="1F4E79"/><w:sz w:val="24"/><w:szCs w:val="24"/>')
          + estilo("Leyenda", "caption", '<w:spacing w:after="60"/><w:jc w:val="left"/>', '<w:sz w:val="19"/>')
          + estilo("Nota", "Nota", '<w:spacing w:before="60" w:after="60"/><w:jc w:val="left"/>', '<w:color w:val="595959"/><w:sz w:val="17"/>')
          + estilo("Lista", "List Paragraph", '<w:spacing w:after="60"/><w:ind w:left="357" w:hanging="357"/>')
          + '</w:styles>')
numbering = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:numbering {NS}>'
             '<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/>'
             '<w:lvlText w:val="•"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="357" w:hanging="357"/></w:pPr></w:lvl></w:abstractNum>'
             '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')
content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="xml" ContentType="application/xml"/>'
                 '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                 '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                 '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
                 '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                 '</Types>')
rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '</Relationships>')
doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>'
            '</Relationships>')
core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        '<dc:title>Conflictos sociales y radio local en el Perú</dc:title><dc:language>es-PE</dc:language></cp:coreProperties>')

salida = R / "informe" / "informe.docx"
with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", content_types)
    z.writestr("_rels/.rels", rels)
    z.writestr("word/document.xml", document)
    z.writestr("word/styles.xml", styles)
    z.writestr("word/numbering.xml", numbering)
    z.writestr("word/_rels/document.xml.rels", doc_rels)
    z.writestr("docProps/core.xml", core)
print("escrito", salida)
for f in tabla_def: print(f)
for f in tabla_rad: print(f)
