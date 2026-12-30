"""Verificación y división del dataset de inspección (corrosión / empaque dañado).

Solo usa la biblioteca estándar: se puede ejecutar en cualquier equipo sin instalar nada.

Estructura de entrada (lo que exporta CVAT en formato "YOLO 1.1", más las fotos):

    <raiz>/images/ARTICULO__001.jpg      <- ARTICULO identifica UN artículo físico (o lote)
    <raiz>/labels/ARTICULO__001.txt      <- una línea por defecto: "clase x y ancho alto" (0 a 1)
                                            archivo VACÍO = foto revisada sin defectos

Reglas que implementa (docs: Proyecto/06 Protocolo de datos del vault):
- División 70/20/10 por ARTÍCULO FÍSICO o lote, nunca por foto: fotos del mismo artículo en
  conjuntos distintos filtrarían información y darían métricas infladas.
- Una foto sin archivo de etiquetas es "sin revisar", no "sana": se rechaza.

Uso:
    python -m ml.dataset verificar --raiz ml/data/crudo
    python -m ml.dataset dividir   --raiz ml/data/crudo --salida ml/data/dataset --semilla 42
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import random
import re
import shutil
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

CLASES = ("corrosion", "empaque_danado")  # el índice es el número de clase en las etiquetas
EXT_VALIDAS = {".jpg", ".jpeg", ".png"}
EXT_NO_SOPORTADAS = {".heic", ".heif"}  # formato por defecto del iPhone: Ultralytics no lo lee
NOMBRE = re.compile(r"^([A-Za-z0-9-]+)__([A-Za-z0-9-]+)$")  # ARTICULO__toma (sin la extensión)
RAZONES = (("train", 0.70), ("val", 0.20), ("test", 0.10))

MINIMO_IMAGENES_POR_CLASE = 300  # meta: 500 (Protocolo de datos)
MINIMO_ARTICULOS_POR_CLASE = 30  # con menos, val y test no representan nada
PORCENTAJE_SANAS = (0.05, 0.25)  # el protocolo prevé ~10 %
TOLERANCIA = 1e-6


class ErrorDataset(Exception):
    """El dataset tiene problemas que impiden continuar."""


@dataclass
class Caja:
    clase: int
    x: float
    y: float
    ancho: float
    alto: float


@dataclass
class Foto:
    ruta: Path
    grupo: str
    cajas: list[Caja] = field(default_factory=list)

    @property
    def clases(self) -> set[int]:
        return {c.clase for c in self.cajas}


@dataclass
class Informe:
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    fotos: list[Foto] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errores

    def resumen(self) -> dict:
        grupos = {f.grupo for f in self.fotos}
        por_clase = {}
        for i, nombre in enumerate(CLASES):
            con = [f for f in self.fotos if i in f.clases]
            por_clase[nombre] = {
                "fotos": len(con),
                "cajas": sum(1 for f in self.fotos for c in f.cajas if c.clase == i),
                "articulos": len({f.grupo for f in con}),
            }
        sanas = [f for f in self.fotos if not f.cajas]
        return {
            "fotos": len(self.fotos),
            "articulos": len(grupos),
            "sanas": {"fotos": len(sanas), "articulos": len({f.grupo for f in sanas})},
            "por_clase": por_clase,
        }


def grupo_de(nombre: str) -> str | None:
    """'GRFJ-L03-A012__004.jpg' -> 'GRFJ-L03-A012'. None si no sigue la convención."""
    m = NOMBRE.match(Path(nombre).stem)
    return m.group(1) if m else None


def leer_etiquetas(ruta: Path) -> tuple[list[Caja], list[str]]:
    """Lee un .txt de etiquetas YOLO. Devuelve (cajas, errores)."""
    cajas: list[Caja] = []
    errores: list[str] = []
    for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
        if not linea.strip():
            continue
        partes = linea.split()
        donde = f"{ruta.name}:{n}"
        if len(partes) != 5:
            errores.append(f"{donde}: se esperaban 5 valores y hay {len(partes)} (¿es segmentación en vez de cajas?)")
            continue
        try:
            clase = int(partes[0])
            x, y, w, h = (float(v) for v in partes[1:])
        except ValueError:
            errores.append(f"{donde}: valores no numéricos")
            continue
        if not 0 <= clase < len(CLASES):
            errores.append(f"{donde}: clase {clase} fuera de rango (0 a {len(CLASES) - 1})")
        elif not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1):
            errores.append(f"{donde}: coordenadas fuera de 0 a 1 o caja vacía")
        elif x - w / 2 < -TOLERANCIA or x + w / 2 > 1 + TOLERANCIA or y - h / 2 < -TOLERANCIA or y + h / 2 > 1 + TOLERANCIA:
            errores.append(f"{donde}: la caja se sale de la imagen")
        else:
            cajas.append(Caja(clase, x, y, w, h))
    return cajas, errores


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def verificar(raiz: Path) -> Informe:
    """Revisa el dataset crudo y devuelve errores (impiden dividir) y avisos (a considerar)."""
    inf = Informe()
    imagenes, etiquetas = raiz / "images", raiz / "labels"
    if not imagenes.is_dir() or not etiquetas.is_dir():
        inf.errores.append(f"Faltan las carpetas 'images' y 'labels' dentro de {raiz}")
        return inf

    archivos = sorted(p for p in imagenes.iterdir() if p.is_file())
    stems_img = set()
    for p in archivos:
        ext = p.suffix.lower()
        if ext in EXT_NO_SOPORTADAS:
            inf.errores.append(f"{p.name}: formato HEIC/HEIF; expórtala a JPEG (ver la guía de captura)")
            continue
        if ext not in EXT_VALIDAS:
            inf.errores.append(f"{p.name}: extensión no soportada (usa .jpg o .png)")
            continue
        grupo = grupo_de(p.name)
        if grupo is None:
            inf.errores.append(f"{p.name}: no sigue la convención ARTICULO__toma (letras, números y guiones; dos guiones bajos)")
            continue
        if p.stem in stems_img:
            inf.errores.append(f"{p.name}: nombre repetido con otra extensión")
            continue
        stems_img.add(p.stem)
        txt = etiquetas / f"{p.stem}.txt"
        if not txt.is_file():
            inf.errores.append(f"{p.name}: sin archivo de etiquetas (un .txt vacío significa 'sin defectos')")
            continue
        cajas, errs = leer_etiquetas(txt)
        inf.errores.extend(errs)
        inf.fotos.append(Foto(p, grupo, cajas))

    for txt in sorted(etiquetas.glob("*.txt")):
        if txt.stem not in stems_img and txt.name != "classes.txt":
            inf.errores.append(f"{txt.name}: etiquetas sin foto")

    _revisar_duplicados(inf)
    _revisar_volumen(inf)
    return inf


def _revisar_duplicados(inf: Informe) -> None:
    por_hash: dict[str, list[Foto]] = defaultdict(list)
    for f in inf.fotos:
        por_hash[_sha256(f.ruta)].append(f)
    for fotos in por_hash.values():
        if len(fotos) < 2:
            continue
        nombres = ", ".join(f.ruta.name for f in fotos)
        if len({f.grupo for f in fotos}) > 1:
            inf.errores.append(f"Fotos idénticas en artículos distintos (fuga entre conjuntos): {nombres}")
        else:
            inf.avisos.append(f"Fotos idénticas dentro de un mismo artículo (no aportan): {nombres}")


def _revisar_volumen(inf: Informe) -> None:
    if not inf.fotos:
        return
    r = inf.resumen()
    for nombre, d in r["por_clase"].items():
        if d["fotos"] < MINIMO_IMAGENES_POR_CLASE:
            inf.avisos.append(f"{nombre}: {d['fotos']} fotos; el protocolo pide al menos {MINIMO_IMAGENES_POR_CLASE} (meta 500)")
        if d["articulos"] < MINIMO_ARTICULOS_POR_CLASE:
            inf.avisos.append(
                f"{nombre}: solo {d['articulos']} artículos distintos; con menos de {MINIMO_ARTICULOS_POR_CLASE} "
                "los conjuntos val y test quedan con muy pocos artículos y las métricas serán poco fiables"
            )
    pct = r["sanas"]["fotos"] / r["fotos"]
    bajo, alto = PORCENTAJE_SANAS
    if not bajo <= pct <= alto:
        inf.avisos.append(f"Fotos sin defectos: {pct:.0%}; el protocolo prevé cerca del 10 % ({bajo:.0%} a {alto:.0%})")


# --- División ----------------------------------------------------------------


def asignar_grupos(fotos: list[Foto], semilla: int = 42) -> dict[str, str]:
    """Reparte ARTÍCULOS (no fotos) en train/val/test buscando las proporciones 70/20/10,
    tanto en total de fotos como por clase. Es determinista para una semilla dada."""
    grupos: dict[str, list[Foto]] = defaultdict(list)
    for f in fotos:
        grupos[f.grupo].append(f)

    def vector(fs: list[Foto]) -> list[int]:
        return [len(fs)] + [sum(1 for f in fs if i in f.clases) for i in range(len(CLASES))] + [sum(1 for f in fs if not f.cajas)]

    vectores = {g: vector(fs) for g, fs in grupos.items()}
    total = [sum(v[c] for v in vectores.values()) for c in range(len(CLASES) + 2)]
    objetivo = {s: [r * t for t in total] for s, r in RAZONES}
    actual = {s: [0] * len(total) for s, _ in RAZONES}

    orden = sorted(grupos)
    random.Random(semilla).shuffle(orden)
    orden.sort(key=lambda g: -vectores[g][0])  # primero los grandes (estable: conserva el azar entre iguales)

    asignacion: dict[str, str] = {}
    for g in orden:
        v = vectores[g]
        mejor, mejor_ganancia = None, None
        for s, _ in RAZONES:
            ganancia = sum(
                v[c] / max(total[c], 1) * (objetivo[s][c] - actual[s][c]) / max(objetivo[s][c], 1)
                for c in range(len(total))
            )
            if mejor_ganancia is None or ganancia > mejor_ganancia + TOLERANCIA:
                mejor, mejor_ganancia = s, ganancia
        asignacion[g] = mejor  # type: ignore[assignment]
        for c in range(len(total)):
            actual[mejor][c] += v[c]  # type: ignore[index]
    return asignacion


def dividir(raiz: Path, salida: Path, semilla: int = 42) -> dict:
    """Verifica, divide y copia el dataset a `salida` (formato Ultralytics). No borra nada:
    si `salida` ya tiene contenido, se rechaza para no mezclar ni pisar datos."""
    inf = verificar(raiz)
    if not inf.ok:
        raise ErrorDataset("El dataset tiene errores; corrígelos antes de dividir:\n- " + "\n- ".join(inf.errores))
    if len({f.grupo for f in inf.fotos}) < 3:
        raise ErrorDataset("Hacen falta al menos 3 artículos distintos para tener train, val y test.")
    if salida.exists() and any(salida.iterdir()):
        raise ErrorDataset(f"{salida} ya tiene contenido. Elige una carpeta nueva (no se pisa ni se borra nada).")

    asignacion = asignar_grupos(inf.fotos, semilla)
    filas = []
    for f in inf.fotos:
        split = asignacion[f.grupo]
        for sub in ("images", "labels"):
            (salida / sub / split).mkdir(parents=True, exist_ok=True)
        shutil.copy2(f.ruta, salida / "images" / split / f.ruta.name)
        shutil.copy2(raiz / "labels" / f"{f.ruta.stem}.txt", salida / "labels" / split / f"{f.ruta.stem}.txt")
        filas.append((f.ruta.name, f.grupo, split, ",".join(CLASES[i] for i in sorted(f.clases)) or "sana"))

    with (salida / "manifiesto.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["imagen", "articulo", "conjunto", "clases"])
        w.writerows(sorted(filas))

    nombres = "\n".join(f"  {i}: {n}" for i, n in enumerate(CLASES))
    (salida / "dataset.yaml").write_text(
        f"path: {salida.resolve().as_posix()}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n{nombres}\n",
        encoding="utf-8",
    )
    # Garantía final: ningún artículo en dos conjuntos.
    conjuntos: dict[str, set[str]] = defaultdict(set)
    for _, grupo, split, _ in filas:
        conjuntos[grupo].add(split)
    assert all(len(s) == 1 for s in conjuntos.values()), "un artículo quedó en dos conjuntos"
    return resumen_division(filas, inf)


def resumen_division(filas: list[tuple], inf: Informe) -> dict:
    out: dict = {}
    for s, _ in RAZONES:
        fs = [f for f in filas if f[2] == s]
        out[s] = {
            "fotos": len(fs),
            "porcentaje": round(len(fs) / max(len(filas), 1), 3),
            "articulos": len({f[1] for f in fs}),
            **{n: sum(1 for f in fs if n in f[3].split(",")) for n in CLASES},
            "sanas": sum(1 for f in fs if f[3] == "sana"),
        }
    return out


# --- Línea de comandos ----------------------------------------------------------


def _imprimir_informe(inf: Informe) -> None:
    r = inf.resumen()
    print(f"Fotos: {r['fotos']} | Artículos: {r['articulos']} | Sin defectos: {r['sanas']['fotos']}")
    for n, d in r["por_clase"].items():
        print(f"  {n}: {d['fotos']} fotos, {d['cajas']} cajas, {d['articulos']} artículos")
    for a in inf.avisos:
        print("AVISO:", a)
    for e in inf.errores:
        print("ERROR:", e)
    print("Resultado:", "CORRECTO" if inf.ok else f"{len(inf.errores)} error(es)")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="orden", required=True)
    v = sub.add_parser("verificar", help="revisa el dataset crudo")
    v.add_argument("--raiz", type=Path, required=True)
    d = sub.add_parser("dividir", help="verifica y divide en train/val/test por artículo")
    d.add_argument("--raiz", type=Path, required=True)
    d.add_argument("--salida", type=Path, required=True)
    d.add_argument("--semilla", type=int, default=42)
    a = p.parse_args(argv)

    if a.orden == "verificar":
        inf = verificar(a.raiz)
        _imprimir_informe(inf)
        return 0 if inf.ok else 1
    try:
        resumen = dividir(a.raiz, a.salida, a.semilla)
    except ErrorDataset as e:
        print("ERROR:", e)
        return 1
    for s, d_ in resumen.items():
        print(s, d_)
    print(f"Listo: {a.salida / 'dataset.yaml'}  (semilla {a.semilla}; reproducible)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
