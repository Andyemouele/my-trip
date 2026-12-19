"""Pays de la simulation (outils/simulation.py) : temps de route réels OSRM (secondes) et fautes de frappe."""
M = {
 "Italie": (["Rome","Florence","Venise","Milan","Naples","Bologne"],
  [[0,10733.1,19838.5,21377.6,8901.9,14504.6],[10727.5,0,10396,11935.1,17248.7,5062.1],[19965.2,10593.3,0,10688.5,26486.4,6414.6],[21273.6,11901.7,10693.4,0,27794.8,8408.1],[9089.3,17394,26499.4,28038.5,0,21165.5],[14732.4,5360.5,6349.8,8642,21253.6,0]]),
 "Espagne": (["Madrid","Barcelone","Valence","Séville","Grenade","Bilbao"],
  [[0,24637.4,14431,20986.6,17210.5,16184.8],[24555.7,0,14416.3,39358.5,33639.4,23660],[14376.6,14199.2,0,25853,19458.1,24198.6],[21136.1,39193.2,25946.7,0,10747.3,33455.7],[17408.2,33610.9,19765.2,10855.5,0,32628.9],[16028.1,23650.8,23996.4,33322.6,32371.2,0]]),
 "États-Unis (Ouest)": (["Los Angeles","San Francisco","Las Vegas","San Diego","Phoenix","Grand Canyon"],
  [[0,25660.1,17912.5,8569.8,24137.1,32048.1],[25584.5,0,38024.3,33940.7,49461.6,52159.9],[17948.4,38178.1,0,22074.8,21620.6,19133.8],[8568,33913.3,22033.7,0,23612.6,35902.6],[24133.1,49469,21541.1,23607,0,15339.7],[32052.1,52281.8,19091.1,35971,15373.3,0]]),
 "Japon": (["Tokyo","Kyoto","Osaka","Hiroshima","Nagoya","Kanazawa"],
  [[0,20218.7,22549.2,37960.2,14901.3,21182.1],[19956.8,0,3565.9,18970.1,7029.6,12410.2],[22323,3572.7,0,17459.6,9395.8,14776.4],[37637.5,18845.5,17479.7,0,24710.3,30090.9],[14636.6,7031,9361.5,24772.5,0,10781.5],[21122.3,12397.4,14727.9,30138.9,10753.6,0]]),
 "Maroc": (["Marrakech","Fès","Casablanca","Rabat","Chefchaouen","Essaouira"],
  [[0,20885,10140.6,12956,27789.8,9745.2],[20907.9,0,11927.6,8252.9,14120.3,27830.3],[10029.8,12000.9,0,4071.9,18905.7,16587.9],[13059,8197.1,4078.7,0,15207.9,19981.4],[27933.1,14240.8,18952.8,15349.3,0,34855.5],[9602.7,27746.4,16641.6,19817.4,34651.2,0]]),
 "Australie": (["Sydney","Melbourne","Brisbane","Canberra","Byron Bay","Gold Coast"],
  [[0,36759.4,39154.7,12598.2,32864.6,36290.1],[36785.6,0,74618.5,28371.8,68328.4,71753.9],[39147.5,74537.6,0,50558.3,7513.4,3815.8],[12581.7,28323.1,50414.6,0,44124.5,47550],[32823.7,68395.7,7530,44234.5,0,4665.4],[36272.9,71844.9,3876.7,47683.7,4638.8,0]]),
}
def temps_supplementaires():
    t = {}
    for villes, d in M.values():
        for i, a in enumerate(villes):
            for j, b in enumerate(villes):
                if i != j: t[(a, b)] = round(d[i][j] / 60)
    return t
VILLES = {
 "France": ["Paris","Lyon","Dijon","Marseille"],
 "Malaisie": ["Kuala Lumpur","George Town","Malacca"],
 "Thaïlande": ["Bangkok","Chiang Mai","Phuket"],
 "Malaisie + Thaïlande": ["Kuala Lumpur","George Town","Malacca","Bangkok","Chiang Mai","Phuket"],
 **{p: v for p, (v, d) in M.items()},
}
# Façons « locales » ou anglaises de taper certaines villes (refusées par la maquette)
VARIANTES = {"Venise":"Venezia","Florence":"Firenze","Naples":"Napoli","Milan":"Milano","Barcelone":"Barcelona",
 "Séville":"Sevilla","Valence":"Valencia","Grenade":"Granada","Fès":"Fes","Marrakech":"Marrakesh",
 "Kuala Lumpur":"KL","George Town":"Penang","Malacca":"Melaka","Bangkok":"BKK","Bologne":"Bologna"}
# Villes très demandées mais absentes des données de la maquette réelle
ABSENTES = {"France": ["Nice","Bordeaux","Annecy","Strasbourg","Avignon"],
 "Malaisie": ["Langkawi","Ipoh","Cameron Highlands"], "Thaïlande": ["Krabi","Ayutthaya","Chiang Rai"],
 "Malaisie + Thaïlande": ["Langkawi","Krabi","Ipoh","Ayutthaya"]}
