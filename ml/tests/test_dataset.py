import random
from collections import defaultdict
from pathlib import Path

import pytest

from ml import dataset as ds


def foto(raiz: Path, articulo: str, n: int, etiquetas: str | None, *, ext=".jpg", contenido=None):
    """Crea una foto falsa (bytes distintos por foto) y su archivo de etiquetas (None = no crearlo)."""
    (raiz / "images").mkdir(parents=True, exist_ok=True)
    (raiz / "labels").mkdir(parents=True, exist_ok=True)
    nombre = f"{articulo}__{n:03d}"
    (raiz / "images" / f"{nombre}{ext}").write_bytes(contenido or (b"\xff\xd8\xff" + f"{nombre}".encode() + bytes([n])))
    if etiquetas is not None:
        (raiz / "labels" / f"{nombre}.txt").write_text(etiquetas, encoding="utf-8")


COR = "0 0.5 0.5 0.2 0.2\n"
EMP = "1 0.4 0.4 0.3 0.3\n"


def dataset_grande(raiz: Path, semilla=1, articulos=120):
    """120 artículos con 1 a 5 fotos: ~40 % corrosión, ~40 % empaque, ~20 % sanos."""
    r = random.Random(semilla)
    for a in range(articulos):
        tipo = r.choice(["c", "c", "e", "e", "s"])
        for n in range(r.randint(1, 5)):
            foto(raiz, f"ART-{a:04d}", n, {"c": COR, "e": EMP, "s": ""}[tipo])


# --- verificar ------------------------------------------------------------------


def test_un_dataset_correcto_no_da_errores(tmp_path):
    foto(tmp_path, "GRF-A1", 1, COR)
    foto(tmp_path, "GRF-A2", 1, "")  # sana
    inf = ds.verificar(tmp_path)
    assert inf.ok and len(inf.fotos) == 2


def test_foto_sin_etiquetas_es_un_error_no_una_foto_sana(tmp_path):
    foto(tmp_path, "GRF-A1", 1, None)
    inf = ds.verificar(tmp_path)
    assert not inf.ok and "sin archivo de etiquetas" in inf.errores[0]


def test_etiquetas_sin_foto(tmp_path):
    foto(tmp_path, "GRF-A1", 1, COR)
    (tmp_path / "labels" / "HUERFANA__001.txt").write_text(COR)
    assert any("etiquetas sin foto" in e for e in ds.verificar(tmp_path).errores)


def test_classes_txt_de_cvat_se_ignora(tmp_path):
    foto(tmp_path, "GRF-A1", 1, COR)
    (tmp_path / "labels" / "classes.txt").write_text("corrosion\nempaque_danado\n")
    assert ds.verificar(tmp_path).ok


@pytest.mark.parametrize(
    "linea,fragmento",
    [
        ("2 0.5 0.5 0.2 0.2", "fuera de rango"),
        ("0 0.5 0.5 0.2", "5 valores"),
        ("0 0.5 0.5 0.2 0.2 0.1 0.1", "5 valores"),  # segmentación (polígono) en vez de cajas
        ("0 a b c d", "no numéricos"),
        ("0 1.5 0.5 0.2 0.2", "fuera de 0 a 1"),
        ("0 0.5 0.5 0 0.2", "fuera de 0 a 1"),
        ("0 0.95 0.5 0.2 0.2", "se sale de la imagen"),
    ],
)
def test_etiquetas_mal_formadas(tmp_path, linea, fragmento):
    foto(tmp_path, "GRF-A1", 1, linea + "\n")
    inf = ds.verificar(tmp_path)
    assert not inf.ok and any(fragmento in e for e in inf.errores)


def test_caja_pegada_al_borde_es_valida(tmp_path):
    foto(tmp_path, "GRF-A1", 1, "0 0.9 0.5 0.2 0.2\n")  # x+ancho/2 = 1.0 justo
    assert ds.verificar(tmp_path).ok


def test_heic_se_rechaza_con_instruccion(tmp_path):
    foto(tmp_path, "GRF-A1", 1, COR, ext=".heic")
    assert any("HEIC" in e for e in ds.verificar(tmp_path).errores)


@pytest.mark.parametrize("nombre", ["sin_separador", "UNO_solo__001", "dos__guiones__001", "con espacio__001", "ñ__001"])
def test_nombres_que_no_siguen_la_convencion(tmp_path, nombre):
    (tmp_path / "images").mkdir()
    (tmp_path / "labels").mkdir()
    (tmp_path / "images" / f"{nombre}.jpg").write_bytes(b"\xff\xd8\xff")
    (tmp_path / "labels" / f"{nombre}.txt").write_text("")
    assert any("convención" in e for e in ds.verificar(tmp_path).errores)


def test_fotos_identicas_en_articulos_distintos_son_un_error_de_fuga(tmp_path):
    igual = b"\xff\xd8\xff" + b"misma foto"
    foto(tmp_path, "GRF-A1", 1, COR, contenido=igual)
    foto(tmp_path, "GRF-A2", 1, COR, contenido=igual)
    assert any("fuga" in e for e in ds.verificar(tmp_path).errores)


def test_fotos_identicas_dentro_del_mismo_articulo_solo_avisan(tmp_path):
    igual = b"\xff\xd8\xff" + b"misma foto"
    foto(tmp_path, "GRF-A1", 1, COR, contenido=igual)
    foto(tmp_path, "GRF-A1", 2, COR, contenido=igual)
    inf = ds.verificar(tmp_path)
    assert inf.ok and any("no aportan" in a for a in inf.avisos)


def test_avisa_si_hay_pocas_fotos_pocos_articulos_o_demasiadas_sanas(tmp_path):
    foto(tmp_path, "GRF-A1", 1, COR)
    foto(tmp_path, "GRF-A2", 1, "")
    avisos = " ".join(ds.verificar(tmp_path).avisos)
    assert "fotos; el protocolo pide" in avisos and "artículos distintos" in avisos and "sin defectos" in avisos


def test_carpetas_inexistentes(tmp_path):
    assert not ds.verificar(tmp_path).ok


# --- dividir ----------------------------------------------------------------------


def manifiesto(salida: Path):
    filas = (salida / "manifiesto.csv").read_text(encoding="utf-8").splitlines()[1:]
    return [f.split(",", 3) for f in filas]


def test_ningun_articulo_queda_en_dos_conjuntos(tmp_path):
    dataset_grande(tmp_path / "crudo")
    ds.dividir(tmp_path / "crudo", tmp_path / "out")
    donde = defaultdict(set)
    for _, articulo, conjunto, _ in manifiesto(tmp_path / "out"):
        donde[articulo].add(conjunto)
    assert donde and all(len(c) == 1 for c in donde.values())


def test_las_proporciones_se_acercan_a_70_20_10_y_cada_conjunto_tiene_las_dos_clases(tmp_path):
    dataset_grande(tmp_path / "crudo")
    r = ds.dividir(tmp_path / "crudo", tmp_path / "out")
    assert abs(r["train"]["porcentaje"] - 0.70) < 0.05
    assert abs(r["val"]["porcentaje"] - 0.20) < 0.05
    assert abs(r["test"]["porcentaje"] - 0.10) < 0.05
    for s in ("train", "val", "test"):
        assert r[s]["corrosion"] > 0 and r[s]["empaque_danado"] > 0 and r[s]["sanas"] > 0
    # las clases también se reparten de forma pareja, no solo el total de fotos
    total_cor = sum(r[s]["corrosion"] for s in r)
    assert abs(r["test"]["corrosion"] / total_cor - 0.10) < 0.05


def test_todas_las_fotos_se_copian_una_vez_con_su_etiqueta(tmp_path):
    dataset_grande(tmp_path / "crudo")
    n = len(list((tmp_path / "crudo" / "images").iterdir()))
    ds.dividir(tmp_path / "crudo", tmp_path / "out")
    copiadas = list((tmp_path / "out" / "images").rglob("*.jpg"))
    etiquetas = list((tmp_path / "out" / "labels").rglob("*.txt"))
    assert len(copiadas) == n == len(etiquetas) == len(manifiesto(tmp_path / "out"))
    for img in copiadas:
        assert (tmp_path / "out" / "labels" / img.parent.name / f"{img.stem}.txt").is_file()
    assert len(list((tmp_path / "crudo" / "images").iterdir())) == n  # el original no se toca


def test_misma_semilla_mismo_resultado_y_otra_semilla_cambia(tmp_path):
    dataset_grande(tmp_path / "crudo")
    ds.dividir(tmp_path / "crudo", tmp_path / "a", semilla=7)
    ds.dividir(tmp_path / "crudo", tmp_path / "b", semilla=7)
    ds.dividir(tmp_path / "crudo", tmp_path / "c", semilla=8)
    assert manifiesto(tmp_path / "a") == manifiesto(tmp_path / "b")
    assert manifiesto(tmp_path / "a") != manifiesto(tmp_path / "c")


def test_el_yaml_tiene_las_clases_y_los_conjuntos(tmp_path):
    dataset_grande(tmp_path / "crudo")
    ds.dividir(tmp_path / "crudo", tmp_path / "out")
    y = (tmp_path / "out" / "dataset.yaml").read_text(encoding="utf-8")
    assert "train: images/train" in y and "val: images/val" in y and "test: images/test" in y
    assert "0: corrosion" in y and "1: empaque_danado" in y


def test_no_divide_un_dataset_con_errores(tmp_path):
    dataset_grande(tmp_path / "crudo")
    foto(tmp_path / "crudo", "ART-9999", 1, None)  # una foto sin etiquetas
    with pytest.raises(ds.ErrorDataset, match="sin archivo de etiquetas"):
        ds.dividir(tmp_path / "crudo", tmp_path / "out")
    assert not (tmp_path / "out").exists()  # no dejó nada a medias


def test_no_pisa_una_salida_que_ya_tiene_contenido(tmp_path):
    dataset_grande(tmp_path / "crudo")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "importante.txt").write_text("no tocar")
    with pytest.raises(ds.ErrorDataset, match="ya tiene contenido"):
        ds.dividir(tmp_path / "crudo", tmp_path / "out")
    assert (tmp_path / "out" / "importante.txt").read_text() == "no tocar"


def test_hacen_falta_al_menos_tres_articulos(tmp_path):
    foto(tmp_path / "crudo", "A-1", 1, COR)
    foto(tmp_path / "crudo", "A-1", 2, COR)
    foto(tmp_path / "crudo", "A-2", 1, EMP)
    with pytest.raises(ds.ErrorDataset, match="al menos 3"):
        ds.dividir(tmp_path / "crudo", tmp_path / "out")


def test_un_articulo_con_muchas_fotos_no_se_parte_entre_conjuntos(tmp_path):
    for n in range(40):  # un solo artículo enorme
        foto(tmp_path / "crudo", "GRANDE-1", n, COR)
    for a in range(20):
        foto(tmp_path / "crudo", f"CHICO-{a}", 1, EMP)
    ds.dividir(tmp_path / "crudo", tmp_path / "out")
    conj = {c for _, art, c, _ in manifiesto(tmp_path / "out") if art == "GRANDE-1"}
    assert len(conj) == 1


def test_la_linea_de_comandos(tmp_path, capsys):
    dataset_grande(tmp_path / "crudo")
    assert ds.main(["verificar", "--raiz", str(tmp_path / "crudo")]) == 0
    assert ds.main(["dividir", "--raiz", str(tmp_path / "crudo"), "--salida", str(tmp_path / "out")]) == 0
    assert ds.main(["dividir", "--raiz", str(tmp_path / "crudo"), "--salida", str(tmp_path / "out")]) == 1  # ya existe
    assert "Listo" in capsys.readouterr().out
