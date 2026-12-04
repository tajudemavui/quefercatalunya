"""Proves de les dues bases de dades. Ús: python recollida/test_magatzem.py"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import magatzem as m  # noqa: E402

FONT = "Font de prova"


def acte(ident, *sessions, font=FONT):
    return {"id": ident, "font": font, "titol": ident,
            "sessions": [[ini, fi, ""] for ini, fi in sessions]}


class Global(unittest.TestCase):
    def test_nova_i_conservacio_de_passades(self):
        g = {}
        m.fusiona(g, [acte("a", ("2026-11-01", "2026-11-01"), ("2026-11-20", "2026-11-20"))], {FONT}, "2026-11-01")
        # Mesos després, la font només publica la sessió futura, i amb la data canviada.
        m.fusiona(g, [acte("a", ("2026-11-22", "2026-11-22"))], {FONT}, "2026-11-10")
        self.assertEqual([s[0] for s in g["a"]["sessions"]], ["2026-11-01", "2026-11-22"])
        self.assertEqual(g["a"]["vist_primer"], "2026-11-01")
        self.assertEqual(g["a"]["vist_darrer"], "2026-11-10")

    def test_una_activitat_passada_no_es_perd_mai(self):
        g = {}
        m.fusiona(g, [acte("a", ("2026-11-01", "2026-11-01"))], {FONT}, "2026-11-01")
        m.fusiona(g, [], {FONT}, "2027-06-01")
        self.assertIn("a", g)
        self.assertNotIn("retirada", g["a"])

    def test_retirada_si_la_font_funciona_i_ja_no_la_publica(self):
        g = {}
        m.fusiona(g, [acte("a", ("2026-12-01", "2026-12-01")), acte("b", ("2026-12-02", "2026-12-02")),
                      acte("c", ("2026-12-03", "2026-12-03"))], {FONT}, "2026-11-01")
        r = m.fusiona(g, [acte("b", ("2026-12-02", "2026-12-02")), acte("c", ("2026-12-03", "2026-12-03"))],
                      {FONT}, "2026-11-02")
        self.assertEqual(r["retirades"], 1)
        self.assertEqual(g["a"]["retirada"], "2026-11-02")
        self.assertEqual([a["id"] for a in m.activa(g, "2026-11-02", "2026-12-30")], ["b", "c"])
        # Si torna a aparèixer, es reactiva.
        m.fusiona(g, [acte("a", ("2026-12-01", "2026-12-01")), acte("b", ("2026-12-02", "2026-12-02")),
                      acte("c", ("2026-12-03", "2026-12-03"))], {FONT}, "2026-11-03")
        self.assertNotIn("retirada", g["a"])

    def test_font_caiguda_no_retira_res(self):
        g = {}
        m.fusiona(g, [acte("a", ("2026-12-01", "2026-12-01"))], {FONT}, "2026-11-01")
        m.fusiona(g, [], set(), "2026-11-02")
        self.assertNotIn("retirada", g["a"])

    def test_font_que_retorna_massa_poc_no_retira_res(self):
        g = {}
        tots = [acte(str(i), ("2026-12-01", "2026-12-01")) for i in range(10)]
        m.fusiona(g, tots, {FONT}, "2026-11-01")
        r = m.fusiona(g, tots[:2], {FONT}, "2026-11-02")
        self.assertEqual(r["retirades"], 0)

    def test_desa_i_carrega_es_identic_i_determinista(self):
        g = {}
        m.fusiona(g, [acte("b", ("2026-12-01", "2026-12-01")), acte("à", ("2026-12-01", "2026-12-01"))],
                  {FONT}, "2026-11-01")
        with tempfile.TemporaryDirectory() as d:
            r1, r2 = Path(d) / "1.xz", Path(d) / "2.xz"
            m.desa(g, r1)
            m.desa(dict(reversed(list(g.items()))), r2)
            self.assertEqual(r1.read_bytes(), r2.read_bytes())
            self.assertEqual(m.carrega(r1), g)


class Activa(unittest.TestCase):
    def test_treu_el_passat_i_activa_el_futur_quan_toca(self):
        g = {}
        m.fusiona(g, [acte("lluny", ("2027-02-15", "2027-02-15")),
                      acte("mixta", ("2026-11-01", "2026-11-01"), ("2026-11-20", "2026-11-20")),
                      acte("passada", ("2026-11-01", "2026-11-02"))], {FONT}, "2026-11-01")
        ara = {a["id"]: a for a in m.activa(g, "2026-11-10", "2026-12-25")}
        self.assertEqual(set(ara), {"mixta"})
        self.assertEqual(ara["mixta"]["sessions"], [["2026-11-20", "2026-11-20", ""]])
        self.assertNotIn("vist_primer", ara["mixta"])
        despres = [a["id"] for a in m.activa(g, "2027-01-05", "2027-02-19")]
        self.assertEqual(despres, ["lluny"])
        self.assertEqual(m.activa(g, "2027-02-16", "2027-04-01"), [])

    def test_activitat_en_curs_es_mostra(self):
        g = {}
        m.fusiona(g, [acte("expo", ("2026-11-01", "2026-12-20"))], {FONT}, "2026-11-01")
        self.assertEqual(len(m.activa(g, "2026-12-10", "2027-01-20")), 1)


if __name__ == "__main__":
    unittest.main()
