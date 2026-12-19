"""Point d'entrée ``python main.py`` et lecture du fichier ``.env``."""

import os
import subprocess
import sys
from pathlib import Path

from roadtrip.config import charger_env

RACINE = Path(__file__).resolve().parent.parent


def test_menu_puis_terminal():
    sortie = subprocess.run([sys.executable, "main.py"], input="1\n", capture_output=True, text=True,
                            cwd=RACINE, timeout=60, encoding="utf-8")
    assert "1. L'assistant dans le terminal" in sortie.stdout
    assert "Où en êtes-vous ?" in sortie.stdout


def test_charger_env(tmp_path, monkeypatch):
    monkeypatch.delenv("CLE_DE_TEST", raising=False)
    fichier = tmp_path / ".env"
    fichier.write_text("# commentaire\nCLE_DE_TEST='abc'\nVIDE=\n", encoding="utf-8")
    charger_env(fichier)
    assert os.environ["CLE_DE_TEST"] == "abc" and "VIDE" not in os.environ
    charger_env(tmp_path / "absent.env")          # pas de fichier : rien ne se passe
