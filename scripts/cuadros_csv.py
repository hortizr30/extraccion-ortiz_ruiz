"""Arma un CSV por cada cuadro que se repite en los diez reportes.

Lee el OCR de datos/ocr/ (los .json, que guardan la posición de cada
fragmento) y escribe en datos/:
    cuadro_estado_region.csv          Conflictos por estado, según región
    cuadro_autoridad_tipo.csv         Conflictos por autoridad competente, según tipo
    cuadro_nuevos_por_mes.csv         Conflictos nuevos registrados, por mes (últimos 13 meses)
    cuadro_segun_tipo.csv             Conflictos según tipo
    cuadro_socioambiental_actividad.csv  Conflictos socioambientales, según actividad
    cuadro_muertos_heridos.csv        Muertos y/o heridos en conflictos sociales, por caso

Cada CSV lleva la columna "mes" (mes del reporte, AAAA-MM). Los cuadros se
buscan por su título, no por su número, porque la numeración cambia entre
reportes. Al final imprime cuántas filas tiene cada CSV en cada mes y las
verificaciones (sumas contra el TOTAL del propio cuadro).

Uso: .venv\\Scripts\\python.exe scripts\\cuadros_csv.py
"""
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
OCR = RAIZ / "datos" / "ocr"
SALIDA = RAIZ / "datos"

MESES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
         "jul": 7, "ago": 8, "set": 9, "sep": 9, "oct": 10, "nov": 11, "dic": 12}

avisos = []


# ----------------------------------------------------------------- utilidades
def paginas(carpeta):
    """Devuelve la lista de renglones (con fragmentos) de todo el reporte."""
    renglones = []
    for p in sorted(carpeta.glob("pagina-*.json")):
        for r in json.loads(p.read_text(encoding="utf-8")):
            r["pagina"] = int(p.stem[-2:])
            for f in r["fragmentos"]:
                f["xc"] = (f["caja"][0] + f["caja"][2]) / 2
            renglones.append(r)
    return renglones


def es_numero(t):
    return re.fullmatch(r"-?\d+([.,]\d+)?%?", t.strip()) is not None


def numero(t):
    t = t.strip().replace("%", "").replace(",", ".")
    return float(t) if "." in t else int(t)


def bloque(renglones, titulo, mes):
    """Renglones del cuadro cuyo título contiene `titulo`, hasta 'Fuente'."""
    for i, r in enumerate(renglones):
        if titulo in r["texto"].upper():
            fin = i + 1
            while fin < len(renglones) and not renglones[fin]["texto"].startswith("Fuente"):
                fin += 1
            if fin == len(renglones):
                avisos.append(f"{mes}: '{titulo}' sin línea 'Fuente' (cuadro cortado)")
            return renglones[i + 1:fin]
    avisos.append(f"{mes}: no se encontró '{titulo}'")
    return None


def filas_simples(cuerpo, n_valores, mes, cuadro):
    """Renglones 'etiqueta | v1 | v2 ...' desde la fila TOTAL."""
    filas, dentro = [], False
    for r in cuerpo:
        textos = [f["texto"] for f in r["fragmentos"]]
        if textos and textos[0].strip().upper() == "TOTAL":
            dentro = True
        if not dentro:
            continue
        etiqueta = " ".join(t for t in textos if not es_numero(t)).strip()
        valores = [numero(t) for t in textos if es_numero(t)]
        if len(valores) != n_valores:
            avisos.append(f"{mes} {cuadro}: '{r['texto']}' tiene {len(valores)} valores, se esperaban {n_valores}")
        filas.append((etiqueta, valores, r))
    return filas


# ------------------------------------------------------------------- cuadros
def estado_region(cuerpo, mes):
    out = []
    for etiqueta, v, _ in filas_simples(cuerpo, 4, mes, "estado_region"):
        etiqueta = {"Multiregional": "Multirregional"}.get(etiqueta, etiqueta)  # una sola grafía
        out.append({"mes": mes, "region": etiqueta, "total": v[0], "porcentaje": v[1],
                    "activo": v[2], "latente": v[3]})
    return out


COLUMNAS_AUTORIDAD = {  # palabra del encabezado -> columna del CSV
    "nacional": "gobierno_nacional", "regional": "gobierno_regional", "local": "gobierno_local",
    "judicial": "poder_judicial", "legislativo": "poder_legislativo", "const.": "org_const_autonomo",
}


def autoridad_tipo(cuerpo, mes):
    # El orden de las tres últimas columnas cambia entre reportes: se ordena
    # por la posición horizontal de cada encabezado.
    posiciones = {}
    for r in cuerpo:
        if r["texto"].startswith("TOTAL"):
            break
        for f in r["fragmentos"]:
            clave = f["texto"].strip().lower()
            if clave in COLUMNAS_AUTORIDAD:
                posiciones[COLUMNAS_AUTORIDAD[clave]] = f["xc"]
    orden = sorted(posiciones, key=posiciones.get)
    if len(orden) != 6:
        avisos.append(f"{mes} autoridad_tipo: encabezados encontrados {orden}")
    out = []
    for etiqueta, v, _ in filas_simples(cuerpo, 8, mes, "autoridad_tipo"):
        fila = {"mes": mes, "tipo": etiqueta, "total": v[0], "porcentaje": v[1]}
        fila.update(dict(zip(orden, v[2:])))
        out.append(fila)
    return out


def nuevos_por_mes(cuerpo, mes):
    textos = [[f["texto"].strip() for f in r["fragmentos"]] for r in cuerpo]
    anios = next(t for t in textos if all(re.fullmatch(r"20\d\d", x) for x in t))
    meses = next(t for t in textos if t and t[0][:3].lower() in MESES and len(t) >= 12)
    valores = next(t for t in textos if len(t) >= 12 and all(es_numero(x) for x in t))
    if len(valores) != len(meses):
        avisos.append(f"{mes} nuevos_por_mes: {len(meses)} meses y {len(valores)} valores")
    anio, out = int(anios[0]), []
    for i, (m, v) in enumerate(zip(meses, valores)):
        n = MESES[m[:3].lower()]
        if i > 0 and n < MESES[meses[i - 1][:3].lower()]:
            anio += 1  # pasa de diciembre a enero
        out.append({"mes": mes, "periodo": f"{anio}-{n:02d}", "casos_nuevos": numero(v)})
    return out


def segun_tipo(cuerpo, mes):
    return [{"mes": mes, "tipo": e, "casos": v[0], "porcentaje": v[1]}
            for e, v, _ in filas_simples(cuerpo, 2, mes, "segun_tipo")]


def socioambiental_actividad(cuerpo, mes):
    return [{"mes": mes, "actividad": e, "casos": v[0], "porcentaje": v[1]}
            for e, v, _ in filas_simples(cuerpo, 2, mes, "socioambiental_actividad")]


COLS_MH = ["muertos_total", "muertos_civiles", "muertos_pnp_ffaa",
           "heridos_total", "heridos_civiles", "heridos_pnp_ffaa"]


GUIONES = {"-", "=", "一", "–", "—", "_"}  # celda con guion (= cero); el OCR a veces lee "=" o "一"


def muertos_heridos(cuerpo, mes):
    """Cada fila empieza en un renglón 'TOTAL' o 'CASO:'; los renglones que no
    empiezan así continúan el nombre del caso anterior (nombres partidos en dos
    renglones). Las celdas vacías o con guion valen cero, y cada número se
    asigna a la columna cuyo encabezado está más cerca en horizontal."""
    centros = sorted(f["xc"] for r in cuerpo for f in r["fragmentos"]
                     if f["texto"].strip() in ("Total", "Civiles", "PNP/", "PNP/ FFAA", "PNP/FFAA"))
    if len(centros) != 6:
        avisos.append(f"{mes} muertos_heridos: {len(centros)} encabezados de columna (se esperaban 6)")
        return []
    limite_etiqueta = centros[0] - (centros[1] - centros[0]) / 2
    out, fila = [], None
    for r in cuerpo:
        frs = r["fragmentos"]
        primero = frs[0]["texto"].strip() if frs else ""
        # "TOTAL" en mayúsculas (el encabezado de columna dice "Total")
        if primero.startswith("TOTAL") or primero.upper().startswith("CASO"):
            fila = {"mes": mes, "caso": "", **{c: 0 for c in COLS_MH}}
            out.append(fila)
        if fila is None:
            continue  # encabezados del cuadro
        etiqueta = " ".join(f["texto"] for f in frs if f["xc"] < limite_etiqueta
                            and not es_numero(f["texto"]) and f["texto"].strip() not in GUIONES)
        fila["caso"] = (fila["caso"] + " " + etiqueta).strip()
        for f in frs:
            if f["xc"] >= limite_etiqueta and es_numero(f["texto"]):
                col = min(range(6), key=lambda k: abs(centros[k] - f["xc"]))
                fila[COLS_MH[col]] = numero(f["texto"])
    return out


CUADROS = {
    "estado_region": ("CONFLICTOS SOCIALES POR ESTADO, SEGÚN REGIÓN", estado_region),
    "autoridad_tipo": ("POR AUTORIDAD COMPETENTE, SEGÚN TIPO", autoridad_tipo),
    "nuevos_por_mes": ("CONFLICTOS SOCIALES NUEVOS REGISTRADOS, POR MES", nuevos_por_mes),
    "segun_tipo": ("PERÚ: CONFLICTOS SOCIALES, SEGÚN TIPO", segun_tipo),
    "socioambiental_actividad": ("CONFLICTOS SOCIOAMBIENTALES, SEGÚN ACTIVIDAD", socioambiental_actividad),
    "muertos_heridos": ("MUERTOS Y/O HERIDOS EN CONFLICTOS SOCIALES", muertos_heridos),
}


# -------------------------------------------------------------- verificación
def verificar(nombre, filas):
    """Compara la suma de las filas (o columnas) con el TOTAL del cuadro y,
    para la serie de conflictos nuevos, cada mes contra los demás reportes."""
    if nombre == "nuevos_por_mes":
        valores = defaultdict(dict)
        for f in filas:
            valores[f["periodo"]][f["mes"]] = f["casos_nuevos"]
        for periodo, por_rep in sorted(valores.items()):
            if len(set(por_rep.values())) > 1:
                avisos.append(f"nuevos_por_mes: {periodo} difiere entre reportes {por_rep}")
        return
    por_mes = defaultdict(list)
    for f in filas:
        por_mes[f["mes"]].append(f)
    for mes, fs in por_mes.items():
        etq = {"estado_region": "region", "autoridad_tipo": "tipo", "segun_tipo": "tipo",
               "socioambiental_actividad": "actividad", "muertos_heridos": "caso"}.get(nombre)
        if etq is None:
            continue
        total = [f for f in fs if f[etq].upper() == "TOTAL"]
        resto = [f for f in fs if f[etq].upper() != "TOTAL"]
        if len(total) != 1:
            avisos.append(f"{mes} {nombre}: {len(total)} filas TOTAL")
            continue
        total = total[0]
        columnas = [c for c in total if isinstance(total[c], int)]
        for c in columnas:
            if resto and sum(f.get(c, 0) for f in resto) != total[c]:
                avisos.append(f"{mes} {nombre}: la suma de '{c}' ({sum(f.get(c, 0) for f in resto)}) "
                              f"no coincide con el TOTAL ({total[c]})")
        for f in fs:  # dentro de cada fila
            if nombre == "estado_region" and f["activo"] + f["latente"] != f["total"]:
                avisos.append(f"{mes} {nombre}: {f['region']} activo+latente != total")
            if nombre == "autoridad_tipo":
                partes = sum(f.get(k, 0) for k in COLUMNAS_AUTORIDAD.values())
                if partes != f["total"]:
                    avisos.append(f"{mes} {nombre}: {f['tipo']} suma de autoridades {partes} != total {f['total']}")
            if nombre == "muertos_heridos":
                for g in ("muertos", "heridos"):
                    if f[f"{g}_civiles"] + f[f"{g}_pnp_ffaa"] != f[f"{g}_total"]:
                        avisos.append(f"{mes} {nombre}: {f['caso']} {g} civiles+PNP/FFAA != total")


def main():
    datos = defaultdict(list)
    for carpeta in sorted(d for d in OCR.iterdir() if d.is_dir()):
        mes = re.search(r"(\d{4}-\d{2})", carpeta.name).group(1)
        renglones = paginas(carpeta)
        for nombre, (titulo, funcion) in CUADROS.items():
            cuerpo = bloque(renglones, titulo, mes)
            if cuerpo is not None:
                datos[nombre] += funcion(cuerpo, mes)

    meses = sorted({f["mes"] for fs in datos.values() for f in fs})
    print("Filas por CSV y mes:")
    print(f"{'cuadro':28s}" + "".join(f"{m:>9s}" for m in meses) + "    total")
    for nombre, filas in datos.items():
        ruta = SALIDA / f"cuadro_{nombre}.csv"
        columnas = list(dict.fromkeys(k for f in filas for k in f))
        with ruta.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=columnas)
            w.writeheader()
            w.writerows(filas)
        n = Counter(f["mes"] for f in filas)
        print(f"{nombre:28s}" + "".join(f"{n.get(m, 0):9d}" for m in meses) + f"{len(filas):9d}")
        verificar(nombre, filas)

    print(f"\nAvisos ({len(avisos)}):" if avisos else "\nSin avisos: todas las sumas cuadran.")
    for a in avisos:
        print("  -", a)


if __name__ == "__main__":
    main()
