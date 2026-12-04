"""Proves del lector de dies. Ús: python recollida/test_dies.py"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dies import dies_concrets  # noqa: E402

D = date.fromisoformat


class ProvesDies(unittest.TestCase):
    def test_cicle_amb_dates_al_text(self):
        text = ("Programa Divendres 2 d'octubre: Ferran Orriols. Divendres 9 d'octubre: Anna Amigó. "
                "Divendres 6 de novembre: Erxart Casas. Divendres 29 de gener: tancament.")
        dies = dies_concrets(D("2026-10-02"), D("2027-01-29"), "Concert", "Tots els concerts són a les 19 h.", text)
        self.assertEqual(dies, [D("2026-10-02"), D("2026-10-09"), D("2026-11-06"), D("2027-01-29")])
        self.assertNotIn(D("2026-11-10"), dies)

    def test_text_tallat_conserva_el_final(self):
        text = "Divendres 2 d'octubre: A. Divendres 9 d'octubre: B. Divendres 11 de desembre: Ne"
        dies = dies_concrets(D("2026-10-02"), D("2027-01-29"), "Concert", "", text)
        self.assertEqual(dies[-1], D("2027-01-29"))

    def test_dies_de_la_setmana(self):
        dies = dies_concrets(D("2026-11-02"), D("2026-11-24"), "Espectacle", "Dilluns i dimarts: 19.30 h")
        self.assertTrue(all(d.weekday() in (0, 1) for d in dies))
        self.assertEqual(len(dies), 8)  # 4 dilluns i 4 dimarts

    def test_rang_de_dies(self):
        horari = ("De dimecres a dissabtes: 19.30 h Diumenges: 18 h "
                  "Dissabte 21 de novembre, funció doble: 17.30 h i 19.30 h")
        dies = dies_concrets(D("2026-11-12"), D("2026-11-22"), "Espectacle", horari)
        self.assertEqual({d.weekday() for d in dies}, {2, 3, 4, 5, 6})
        self.assertNotIn(D("2026-11-16"), dies)  # dilluns

    def test_dates_soltes_que_no_quadren_no_compten(self):
        text = "Inscripcions fins al 15 d'octubre i 20 d'octubre."
        self.assertIsNone(dies_concrets(D("2026-10-02"), D("2026-11-29"), "Concert", "", text))

    def test_sense_informacio_es_manté_el_periode(self):
        self.assertIsNone(dies_concrets(D("2026-10-18"), D("2026-11-27"), "Festival", "", "Un festival de jazz."))

    def test_exposicio_contínua(self):
        self.assertIsNone(dies_concrets(D("2026-10-01"), D("2026-11-28"), "Exposició", "De dimarts a diumenge"))

    def test_un_sol_dia(self):
        self.assertIsNone(dies_concrets(D("2026-11-12"), D("2026-11-12"), "Concert", "Dijous"))


if __name__ == "__main__":
    unittest.main()
