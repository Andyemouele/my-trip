"""Mode « je connais seulement le pays » : villes proposées et nuits réparties."""

import pytest

from roadtrip.suggestions import pays_proposables, proposer_villes, repartir_nuits


@pytest.mark.parametrize("pays", pays_proposables())
@pytest.mark.parametrize("nuits", [3, 10, 21])
def test_nuits_exactes_et_villes_du_pays(pays, nuits):
    p = proposer_villes(pays, nuits)
    assert sum(n for _, n in p.villes) == max(nuits, len(p.villes))
    assert all(n >= 1 for _, n in p.villes)
    assert len({v for v, _ in p.villes}) == len(p.villes)


def test_rythme():
    assert len(proposer_villes("Japon", 14, "intense").villes) > len(proposer_villes("Japon", 14, "tranquille").villes)


def test_ville_d_arrivee_a_la_fin():
    p = proposer_villes("Thaïlande", 12)
    assert p.ville_depart == "Bangkok"
    assert [v for v, _ in p.villes].index("Bangkok") == len(p.villes) - 1


def test_repartition():
    assert repartir_nuits(["Tokyo", "Nara"], 5) == [4, 1]          # Tokyo : 4 nuits conseillées, Nara : 1
    assert repartir_nuits([], 5) == []


@pytest.mark.parametrize("gouts, attendues", [
    (["plage", "calme"], {"Koh Samui", "Krabi", "Koh Phangan"}),
    (["culture", "gastronomie"], {"Chiang Mai", "Ayutthaya"}),
])
def test_gouts(gouts, attendues):
    villes = {v for v, _ in proposer_villes("Thaïlande", 12, "équilibré", gouts).villes}
    assert attendues <= villes


def test_seulement_des_villes_qui_correspondent():
    villes = [v for v, _ in proposer_villes("Vietnam", 14, "équilibré", ["nature"]).villes]
    assert "Hô Chi Minh-Ville" not in villes and {"Sapa", "Ninh Binh"} <= set(villes)
