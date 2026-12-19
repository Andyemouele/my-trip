"""Règles de qualité du code, vérifiées automatiquement à chaque lancement des tests."""

import ast
from pathlib import Path

import pytest

PAQUET = Path(__file__).resolve().parent.parent / "roadtrip"
MODULES = sorted(PAQUET.glob("*.py"))
SANS_INTERFACE = ["config", "donnees", "saisie", "temps", "horaires", "transports", "planning",
                  "optimisation", "moteur", "affichage", "modeles"]


def fonctions(fichier):
    for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
        if isinstance(noeud, ast.FunctionDef):
            yield noeud


def lignes_de_code(fonction):
    """Lignes de la fonction, sans sa docstring."""
    debut = fonction.body[1].lineno if ast.get_docstring(fonction) and len(fonction.body) > 1 else fonction.lineno
    return fonction.end_lineno - debut + 1


@pytest.mark.parametrize("fichier", MODULES, ids=lambda f: f.name)
def test_docstrings_et_annotations(fichier):
    assert ast.get_docstring(ast.parse(fichier.read_text(encoding="utf-8"))), "module sans docstring"
    for f in fonctions(fichier):
        assert ast.get_docstring(f), f"{f.name} sans docstring"
        assert f.returns is not None, f"{f.name} sans type de retour"
        assert all(a.annotation is not None for a in f.args.args if a.arg != "self"), f"{f.name} non annotée"


@pytest.mark.parametrize("fichier", MODULES, ids=lambda f: f.name)
def test_fonctions_courtes(fichier):
    longues = [(f.name, lignes_de_code(f)) for f in fonctions(fichier) if lignes_de_code(f) > 50]
    assert not longues


@pytest.mark.parametrize("nom", SANS_INTERFACE)
def test_calcul_sans_print_ni_input(nom):
    arbre = ast.parse((PAQUET / f"{nom}.py").read_text(encoding="utf-8"))
    appels = {n.func.id for n in ast.walk(arbre) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert not appels & {"print", "input"}


@pytest.mark.parametrize("fichier", MODULES, ids=lambda f: f.name)
def test_aucune_variable_globale_modifiee(fichier):
    arbre = ast.parse(fichier.read_text(encoding="utf-8"))
    assert not [n for n in ast.walk(arbre) if isinstance(n, ast.Global)]
