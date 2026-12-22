"""Tableau de bord : accès à l'eau potable au Togo.

Lancement :  streamlit run app.py   (depuis le dossier dashboard)
Les données de dashboard/data sont produites par la dernière cellule de Analyse_eau_potable_Togo.ipynb.
"""
import base64
import json
import math
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).parent / "data"
REGIONS = ["Savanes", "Kara", "Centrale", "Plateaux", "Maritime"]
# état de l'ouvrage : couleur (du plus avancé au moins avancé ; le réseau TdE est suivi à part)
ETATS = {"Remis à la communauté": "#0AAC23", "Réceptionné, à remettre": "#FBB315", "À réceptionner": "#DC3C3D"}
COULEURS_POINTS = {"Réseau TdE": "#6A4CE2", **ETATS}
BLEU, ORANGE, GRIS, ENCRE, ENCRE2 = "#1F77B4", "#FF7F0E", "#A3A29C", "#1A202C", "#4A5568"
POLICE = "Century Gothic, CenturyGothic, AppleGothic, Questrial, sans-serif"
RAMPE_BLEUE = ["#E3EFF9", "#9DC8F7", "#4A97DB", "#1757AC", "#0E3D7E"]
RAMPE_ORANGE = ["#FEF1EA", "#F9B592", "#F47230", "#B8480F", "#6E2806"]
ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/"
FONDS = {"Fond clair": ESRI + "Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
         "Satellite": ESRI + "World_Imagery/MapServer/tile/{z}/{y}/{x}"}
# nom affiché : (colonne, titre de légende, rampe, unité, décimales)
INDICATEURS = {
    "Points d'eau": ("points", "Points<br>d'eau", RAMPE_BLEUE, "", 0),
    "Zone inondable (%)": ("sensible", "Zone<br>inond. (%)", RAMPE_ORANGE, " %", 0),
    "Risque des ouvrages": ("irio", "Risque<br>moyen", RAMPE_ORANGE, "", 0),
    "Priorité de création": ("ipa", "Priorité", RAMPE_BLEUE, "", 1),
}
DEFAUTS = {"region": "Toutes", "niveau": "Canton", "indicateur": "Points d'eau", "programme": "Tous"}

st.set_page_config(page_title="Accès à l'eau potable au Togo", page_icon=str(Path(__file__).parent / "assets" / "logo.png"), layout="wide", initial_sidebar_state="collapsed")


def fr(x, d=0):
    return f"{x:,.{d}f}".replace(",", "\u202f").replace(".", ",")


def pct(a, b, d=0):
    return f"{fr(100 * a / b, d)}\u00a0%" if b else "n. d."


@st.cache_data
def charger():
    cantons = pd.read_csv(DATA / "cantons.csv")
    ouvrages = pd.read_csv(DATA / "ouvrages.csv")
    geo = {n: json.loads((DATA / f"{n}.geojson").read_text(encoding="utf-8")) for n in ("cantons", "prefectures", "regions")}
    return cantons, ouvrages, geo


@st.cache_data
def emprises():
    """Boîte englobante (ouest, sud, est, nord) de chaque région."""
    def points(c):
        if isinstance(c[0], (int, float)):
            yield c
        else:
            for x in c:
                yield from points(x)
    r = {}
    for f in charger()[2]["regions"]["features"]:
        xs, ys = zip(*[(p[0], p[1]) for p in points(f["geometry"]["coordinates"])])
        r[f["properties"]["region"]] = (min(xs), min(ys), max(xs), max(ys))
    r["Toutes"] = (min(v[0] for v in r.values()), min(v[1] for v in r.values()), max(v[2] for v in r.values()), max(v[3] for v in r.values()))
    return r


st.html(f"<style>{(Path(__file__).parent / 'style.css').read_text(encoding='utf-8')}</style>")


def accueil():
    """Écran d'accueil animé au premier affichage ; style.css l'efface dès que la carte est dessinée.
    Le conteneur reste en place ensuite, vide, pour que rien ne soit remonté dans la page."""
    premier = not st.session_state.get("accueil_vu", False)
    st.session_state.accueil_vu = True
    logo = base64.b64encode((Path(__file__).parent / "assets" / "logo.png").read_bytes()).decode() if premier else ""
    with st.container(key="accueil"):
        st.html(f"""<div class="accueil" role="status">
<div class="accueil-logo"><i></i><i></i><i></i><img src="data:image/png;base64,{logo}" alt=""></div>
<strong>Accès à l'eau potable au Togo</strong><span>Chargement de la carte et des indicateurs…</span>
<div class="accueil-barre"><i></i></div><div class="accueil-eau"><i></i><i></i></div></div>""" if premier else "<div hidden></div>")


accueil()
CANTONS, OUVRAGES, GEO = charger()
for k, v in DEFAUTS.items():
    st.session_state.setdefault(k, v)
st.session_state.setdefault("controles_visibles", True)
st.session_state.setdefault("vue", 0)


def reinitialiser():
    st.session_state.update(DEFAUTS)
    st.session_state.vue += 1          # force le recentrage de la carte


def basculer_controles():
    st.session_state.controles_visibles = not st.session_state.controles_visibles


def resultats_cles():
    """Résultats nationaux, indépendants des filtres : (chiffre, titre, explication)."""
    o, c = OUVRAGES, CANTONS
    pot, coso, loc, hab = o[o.potable], o[o.source == "COSO"], o[o.precision == "point"], c.pop_2022.sum()
    part_pts = lambda r: pct((pot.region == r).sum(), len(pot))
    part_pop = lambda r: pct(c[c.region == r].pop_2022.sum(), hab)
    inond = lambda r: pct(loc[loc.region == r].zone_sensible.sum(), (loc.region == r).sum())
    equipee = c[c.canton_id.isin(pot.canton_id)].pop_2022.sum()
    manque = (4 * coso.fragilite).round()
    tete = c[c["rang"].notna()].sort_values("rang").canton.head(5).tolist()
    return [
        (pct(equipee, hab, 1), "de la population vit dans un canton où un point d'eau potable est recensé",
         f"Le pays compte {fr(len(pot))} points d'eau potables recensés, soit {fr(hab / len(pot))} habitants par point."),
        (part_pts("Savanes"), "des points d'eau potables se trouvent dans les Savanes",
         f"La région abrite {part_pop('Savanes')} de la population. À l'inverse, les Plateaux réunissent {part_pop('Plateaux')} des habitants et {fr((pot.region == 'Plateaux').sum())} point d'eau recensé, la Maritime {part_pop('Maritime')} des habitants et {part_pts('Maritime')} des points."),
        (pct(coso.etat.eq("Remis à la communauté").sum(), len(coso), 1), "des ouvrages COSO sont remis à la communauté",
         f"{fr(coso.etat.eq('Réceptionné, à remettre').sum())} ouvrages réceptionnés attendent leur remise et {fr(coso.etat.eq('À réceptionner').sum())} restent à réceptionner."),
        (pct((manque >= 2).sum(), len(coso)), "des ouvrages COSO manquent d'au moins deux conditions de gestion sur quatre",
         f"Plan de maintenance, fonds d'entretien, remise officielle, audit social : seuls {fr((manque == 0).sum())} ouvrages sur {fr(len(coso))} réunissent les quatre."),
        (pct(loc.zone_sensible.sum(), len(loc), 1), "des ouvrages localisés sont en zone inondable sensible",
         f"La part atteint {inond('Maritime')} dans la Maritime et {inond('Savanes')} dans les Savanes."),
        (tete[0], "est le canton rural le plus prioritaire pour un nouveau point d'eau",
         f"Suivent {', '.join(tete[1:4])} et {tete[4]}. Le classement combine manque de points d'eau, densité de bâtiments, risque d'inondation et pauvreté."),
    ]


# ── Fenêtre « Détails » ────────────────────────────────────────────────────────
@st.dialog("Comprendre le projet", width="large")
def details():
    contexte, resultats, reco, methode, donnees = st.tabs(["Contexte et problématique", "Résultats clés", "Recommandations", "Méthode", "Données"])
    contexte.markdown(f"""
#### Contexte
L'accès à l'eau potable conditionne la santé, la scolarité et l'activité des ménages. Au Togo, {fr(CANTONS.pop_2022.sum() / 1e6, 1)} millions d'habitants se répartissent entre cinq régions aux besoins très différents. Deux ensembles d'ouvrages sont étudiés ici : ceux du réseau de la TdE et ceux du projet COSO. Leur utilité dans la durée dépend de leur emplacement, de leur gestion et de leur exposition aux inondations, qui peuvent endommager les installations et contaminer l'eau.

#### Problématique
> **Où les points d'eau manquent-ils le plus au Togo, lesquels sont fragiles ou exposés aux inondations, et où faut-il entretenir ou construire en priorité ?**

#### Objectifs
1. **Cartographier** la répartition et l'état des points d'eau.
2. **Analyser** l'état des ouvrages et de leur gestion selon les régions.
3. **Comparer** la pression démographique aux infrastructures existantes.
4. **Croiser** le risque d'inondation avec l'emplacement des ouvrages.
5. **Recommander** où entretenir et où créer de nouveaux forages.
""")
    resultats.html('<p class="sous">À l\'échelle du pays, quels que soient les filtres choisis</p><div class="resultats">' + "".join(
        f"<div><b>{v}</b><p><strong>{t}</strong>{x}</p></div>" for v, t, x in resultats_cles()) + "</div>")
    reco.markdown("""
**1. Suivre le parc.** Mettre en place un suivi régulier de l'état de fonctionnement et de la position GPS de chaque ouvrage, puis étendre le recensement à tous les points d'eau, en commençant par les Plateaux.

**2. Entretenir le parc.** Adopter un plan de maintenance pour chaque ouvrage COSO, en commençant par les Savanes. Régulariser les 32 ouvrages potables achevés depuis au moins 12 mois auxquels il manque deux conditions de gestion ou plus.

**3. Protéger les ouvrages exposés.** Inspecter les têtes de forage avant la saison des pluies à Afagnangan, Vogan, Aflao-Sagbado, Agbodrafo, Togblekope et Mandouri. Traiter en premier Mango, Galangashie et Mogou, où se cumulent zone sensible et gestion incomplète.

**4. Créer de nouveaux points d'eau, après étude de terrain.** Neuf cantons ruraux restent dans les 20 premiers dans au moins 80 % des 5 000 jeux de poids testés : Barkoissi, Anié, Kolo-Kopé, Kouvé, Abobo, Nagbéni, Ountivou, Notsé et Kidjabou. Tous demandent une conception adaptée aux inondations. Pour les cantons urbains, privilégier l'extension du réseau.
""")
    methode.markdown("""
| Indicateur | Calcul |
|---|---|
| **Priorité de création** (0 à 100, par canton) | 40 % habitants par ouvrage potable accessible (voisins à moins de 5 km compris) + 20 % densité de bâtiments + 20 % part en zone sensible + 20 % pauvreté |
| **Risque des ouvrages** (0 à 100, par ouvrage) | Moyenne géométrique de l'aléa (susceptibilité à 250 m), de l'exposition (bâtiments et population du canton) et de la vulnérabilité (isolement et pauvreté) |
| **Conditions de gestion** | Plan de maintenance, fonds d'entretien, remise officielle, audit social |
| **Besoin** (0 à 100, par canton) | Priorité de création sans la composante inondation ; les quadrants sont séparés par les médianes des cantons ruraux |
| **Niveau de susceptibilité** | Quatre quarts du territoire, du moins au plus inondable ; « très élevé » correspond à la zone sensible |
| **Zone sensible** | Quart du territoire le plus susceptible à l'inondation |
| **État des ouvrages COSO** | *Remis* : remise officielle à la communauté enregistrée ; *réceptionné* : travaux réceptionnés, remise à faire ; *à réceptionner* : travaux achevés ou en cours |
| **Priorité d'entretien** (0 à 100, par ouvrage) | Moyenne du risque de l'ouvrage et de la part des conditions de gestion manquantes (plan, fonds, remise, audit), pour les ouvrages COSO achevés depuis au moins 12 mois ; risque seul pour le réseau TdE |

Aux niveaux région et préfecture, la priorité est une moyenne pondérée par la population et la zone sensible une moyenne pondérée par la superficie. Les forages maraîchers ne comptent pas comme eau potable.
""")
    donnees.markdown("Sources : TdE, projet COSO, population par subdivision administrative, indices FSI et FRI (population, bâtiments, richesse relative).")
    a, b = donnees.columns(2)
    a.download_button("Indicateurs par canton (CSV)", CANTONS.drop(columns="pref_2010").rename(columns={"pop_2022": "population"}).to_csv(index=False).encode("utf-8-sig"), "cantons.csv", "text/csv", width="stretch")
    b.download_button("Ouvrages (CSV)", OUVRAGES.drop(columns=["annee_fin", "recul_12m"]).to_csv(index=False).encode("utf-8-sig"), "ouvrages.csv", "text/csv", width="stretch")


# ── Sélection courante ─────────────────────────────────────────────────────────
region, programme = st.session_state.region, st.session_state.programme
cantons = CANTONS if region == "Toutes" else CANTONS[CANTONS.region == region]
ouv = OUVRAGES if region == "Toutes" else OUVRAGES[OUVRAGES.region == region]
if programme != "Tous":
    ouv = ouv[ouv.source == programme]
potables = ouv[ouv.potable]
coso, localises = ouv[ouv.source == "COSO"], ouv[ouv.precision == "point"]
pop = cantons.pop_2022.sum()
pop_equipee = cantons[cantons.canton_id.isin(potables.canton_id)].pop_2022.sum()


# ── Graphiques ─────────────────────────────────────────────────────────────────
def habiller(fig, hauteur, **kw):
    fig.update_layout(height=hauteur, font=dict(family=POLICE, size=12, color=ENCRE), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      separators=", ", hoverlabel=dict(bgcolor="white", font=dict(family=POLICE, color=ENCRE)),
                      **{"margin": dict(l=8, r=8, t=8, b=8), "legend": dict(orientation="h", x=.5, xanchor="center", y=-.04, yanchor="top"), **kw})
    return fig


def barres_doubles(noms, a, b, nom_a, nom_b, extra=None):
    fig = go.Figure()
    for v, n, c in ((a, nom_a, BLEU), (b, nom_b, ORANGE)):
        fig.add_bar(y=noms, x=v, name=n, orientation="h", marker=dict(color=c, cornerradius=3), text=[f"{fr(x)} %" for x in v], textposition="outside",
                    cliponaxis=False, customdata=extra, hovertemplate="%{y}<br>" + n + " : %{text}" + ("<br>%{customdata}" if extra is not None else "") + "<extra></extra>")
    fig.update_yaxes(autorange="reversed", ticksuffix="  ", automargin=True)
    fig.update_xaxes(visible=False, range=[0, max([*a, *b, 1]) * 1.15])
    return habiller(fig, 285, barmode="group", bargap=.28 if len(noms) > 2 else .6, bargroupgap=.06)


def graphe_demographie():
    maille = "region" if region == "Toutes" else "prefecture"
    t = cantons.groupby(maille).pop_2022.sum().to_frame("pop")
    t["n"] = potables.groupby(maille).size()
    t = t.fillna(0)
    t = t.loc[REGIONS] if maille == "region" else t.sort_values("pop", ascending=False).head(8)
    return barres_doubles(t.index, 100 * t["pop"] / pop, 100 * t.n / max(len(potables), 1), "Part de la population", "Part des points d'eau potables",
                          [f"{fr(p)} habitants, {int(n)} points d'eau potables" + (f"<br>{fr(p / n)} habitants par point d'eau" if n else "") for p, n in zip(t["pop"], t.n)])


def graphe_etat():
    maille = "region" if region == "Toutes" else "prefecture"
    t = coso.groupby([maille, "etat"]).size().unstack(fill_value=0).reindex(columns=list(ETATS), fill_value=0)
    t = t.loc[[r for r in REGIONS if r in t.index]] if maille == "region" else t.loc[t.sum(axis=1).sort_values(ascending=False).index]
    n, noms = t.sum(axis=1), [f"{k} ({v})" for k, v in t.sum(axis=1).items()]
    fig = go.Figure()
    for e, c in ETATS.items():
        p = 100 * t[e] / n
        fig.add_bar(y=noms, x=p, name=e, orientation="h", marker=dict(color=c, line=dict(color="white", width=2)), text=[f"{fr(x)} %" if x >= 7 else "" for x in p],
                    textposition="inside", insidetextanchor="middle", textangle=0, textfont=dict(color=ENCRE if e == "Réceptionné, à remettre" else "white"),
                    customdata=t[e], hovertemplate="%{y}<br>" + e + " : %{customdata} ouvrages (%{x:.0f} %)<extra></extra>")
    fig.update_yaxes(autorange="reversed", ticksuffix="  ", automargin=True)
    fig.update_xaxes(visible=False, range=[0, 100])
    return habiller(fig, 285, barmode="stack", bargap=.4 if len(noms) > 2 else .65, legend=dict(orientation="h", x=.45, xanchor="center", y=-.04, yanchor="top", traceorder="normal", font=dict(size=11)))


def graphe_inondation():
    maille = "region" if region == "Toutes" else "prefecture"
    loc = localises.groupby(maille).zone_sensible.agg(["mean", "size"])
    loc = loc.loc[[r for r in REGIONS if r in loc.index]] if maille == "region" else loc.nlargest(8, "size")
    surf = cantons.assign(s=cantons.part_sensible * cantons.km2).groupby(maille)[["s", "km2"]].sum().loc[loc.index]
    return barres_doubles([f"{r} ({int(n)})" for r, n in loc["size"].items()], list(100 * surf.s / surf.km2), list(100 * loc["mean"]), "Superficie en zone sensible", "Ouvrages en zone sensible")


def donut():
    v = [pop_equipee, pop - pop_equipee]
    fig = go.Figure(go.Pie(labels=["Avec point d'eau recensé", "Sans point d'eau recensé"], values=v, hole=.5, sort=False, direction="clockwise", domain=dict(x=[0, .62]),
                           marker=dict(colors=[BLEU, ORANGE], line=dict(color="white", width=2)), text=[pct(x, pop, 1) for x in v], textinfo="text",
                           textfont=dict(size=12), insidetextfont=dict(color=["white", ENCRE]), hovertemplate="%{label}<br>%{value:,.0f} habitants (%{text})<extra></extra>"))
    fig.add_annotation(x=.31, y=.5, xref="paper", yref="paper", xanchor="center", showarrow=False, text=f"<b>Total : {fr(pop)}</b>", font=dict(size=13))
    return habiller(fig, 296, margin=dict(l=4, r=4, t=4, b=4), legend=dict(x=.68, y=.5, yanchor="middle", font=dict(size=12.5)))


def carte(fond, afficher_ouvrages):
    col, titre, rampe, unite, dec = INDICATEURS[st.session_state.indicateur]
    niveau = st.session_state.niveau
    cle, geo = {"Région": ("region", "regions"), "Préfecture": ("prefecture", "prefectures"), "Canton": ("canton_id", "cantons")}[niveau]
    t = cantons.assign(w=cantons.IPA * cantons.pop_2022, s=cantons.part_sensible * cantons.km2)
    t = t.groupby(cle).agg(pop=("pop_2022", "sum"), km2=("km2", "sum"), w=("w", "sum"), s=("s", "sum"), nom=("canton" if niveau == "Canton" else cle, "first"))
    t["n"] = potables.groupby(cle).size()
    t["n"] = t.n.fillna(0).astype(int)
    t["ipa"], t["sensible"], t["points"] = t.w / t["pop"], 100 * t.s / t.km2, t.n.where(t.n > 0)
    t["irio"] = ouv.groupby(cle).IRIO.mean()
    d = t.dropna(subset=[col])
    bas, haut = (0, 100) if col == "sensible" else (0, d[col].max()) if col == "points" else (d[col].min(), d[col].max())
    if not haut > bas:
        bas, haut = min(0, bas if pd.notna(bas) else 0), max(haut if pd.notna(haut) else 1, 1)
    fig = go.Figure()
    fig.add_choroplethmap(geojson=GEO[geo], featureidkey=f"properties.{cle}", locations=t.index, z=[0] * len(t), colorscale=[[0, "#E5E7EB"], [1, "#E5E7EB"]], showscale=False,
                          marker=dict(opacity=.75, line=dict(color="white", width=.6)), customdata=t.nom, hovertemplate="%{customdata} : aucun ouvrage recensé<extra></extra>")
    fig.add_choroplethmap(geojson=GEO[geo], featureidkey=f"properties.{cle}", locations=d.index, z=d[col], zmin=bas, zmax=haut, colorscale=rampe,
                          marker=dict(opacity=.82, line=dict(color="white", width=.6)),
                          customdata=[[n, fr(v, dec) + unite, fr(p), k] for n, v, p, k in zip(d.nom, d[col], d["pop"], d.n)],
                          hovertemplate="<b>%{customdata[0]}</b> : %{customdata[1]}<br>%{customdata[2]} habitants<br>%{customdata[3]} ouvrages potables<extra></extra>",
                          colorbar=dict(title=dict(text=f"<b>{titre}</b>", font=dict(size=11)), x=.99, xanchor="right", y=.055, yanchor="bottom", len=215, lenmode="pixels", thickness=14,
                                        bgcolor="rgba(255,255,255,.93)", outlinewidth=0, tickfont=dict(size=11), nticks=6, xpad=6, ypad=8))
    if afficher_ouvrages:
        fig.add_scattermap(lon=ouv.longitude, lat=ouv.latitude, mode="markers", marker=dict(size=9, color="white"), hoverinfo="skip", showlegend=False)
        for e, c in COULEURS_POINTS.items():
            q = ouv[ouv.etat == e]
            if len(q):
                fig.add_scattermap(lon=q.longitude, lat=q.latitude, mode="markers", name=e, marker=dict(size=6.5, color=c),
                                   customdata=[[n, u, k, fr(r)] for n, u, k, r in zip(q.nom, q.usage, q.canton, q.IRIO)],
                                   hovertemplate="<b>%{customdata[0]}</b><br>" + e + "<br>%{customdata[1]}, canton %{customdata[2]}<br>Risque d'inondation : %{customdata[3]} / 100<extra></extra>")
    larg, haut_px, panneau = 474, 657, st.session_state.controles_visibles
    o, s_, e, n_ = emprises()[region]
    merc = lambda y: math.degrees(math.log(math.tan(math.pi / 4 + math.radians(y) / 2)))
    utile = larg - 70 - (190 if panneau and region != "Toutes" else 0)      # largeur libre entre panneau et légende
    zoom = min(math.log2((haut_px - 40) * 360 / (512 * (merc(n_) - merc(s_)))), math.log2(max(utile - 15, 100) * 360 / (512 * (e - o))))
    px_deg = 512 * 2 ** zoom / 360
    decalage = ((190 if panneau else 0) - 70) / 2 / px_deg
    fig.update_layout(map=dict(style="white-bg", center=dict(lon=(o + e) / 2 - decalage, lat=(s_ + n_) / 2), zoom=zoom,
                               layers=[dict(sourcetype="raster", source=[FONDS[fond]], sourceattribution="Tiles © Esri", below="traces"),
                                       dict(sourcetype="geojson", source=GEO["regions"], type="line", color="#4A4A4A", line=dict(width=1.2))]),
                      uirevision=f"{region}-{panneau}-{st.session_state.vue}")
    return habiller(fig, haut_px, margin=dict(l=0, r=0, t=0, b=0), legend=dict(x=.012, y=.8, xanchor="left", yanchor="top", orientation="v", bgcolor="rgba(255,255,255,.93)", font=dict(size=11)))


# Les graphiques suivants renvoient None si la sélection est vide.
H2 = 272


def graphe_usages():
    """Objectif 1 : à quoi servent les ouvrages recensés."""
    if ouv.empty:
        return None
    n = ouv.usage.replace({"Centre communautaire": "Centre commun."}).value_counts()
    fig = go.Figure(go.Bar(y=n.index, x=n, orientation="h", marker=dict(color=[ORANGE if u == "Maraîchage" else BLEU for u in n.index], cornerradius=3),
                           text=n, textposition="outside", cliponaxis=False, hovertemplate="%{y} : %{x} ouvrages<extra></extra>"))
    fig.update_yaxes(autorange="reversed", ticksuffix="  ", automargin=True)
    fig.update_xaxes(visible=False, range=[0, n.max() * 1.15])
    return habiller(fig, H2, bargap=.35 if len(n) > 2 else .65)


def graphe_sans_point():
    """Objectif 3 : où vivent les habitants des cantons sans point d'eau recensé."""
    q = cantons[~cantons.canton_id.isin(potables.canton_id)]
    if q.empty:
        return None
    t = q.groupby("prefecture").agg(p=("pop_2022", "sum"), n=("canton", "size")).nlargest(10, "p")
    total = cantons.groupby("prefecture").pop_2022.sum()
    fig = go.Figure(go.Bar(y=t.index, x=t.p, orientation="h", marker=dict(color=ORANGE, cornerradius=3), cliponaxis=False, textposition="outside",
                           text=[f"{fr(v / 1e3)} 000 ({pct(v, total[k])})" for k, v in t.p.items()], customdata=t.n,
                           hovertemplate="%{y} : %{text} des habitants<br>%{customdata} cantons sans point d'eau recensé<extra></extra>"))
    fig.update_yaxes(autorange="reversed", ticksuffix="  ", automargin=True)
    fig.update_xaxes(visible=False, range=[0, t.p.max() * 1.28])
    return habiller(fig, H2, bargap=.28 if len(t) > 2 else .65)


def graphe_exposition():
    """Objectif 4 : niveau de susceptibilité à l'inondation au droit des ouvrages localisés."""
    if localises.empty:
        return None
    noms = ["Faible", "Modéré", "Élevé", "Très élevé"]
    q = localises.assign(k=pd.cut(localises.H, [-1, .25, .5, .75, 1.01], labels=noms, right=False))
    fig = go.Figure()
    for src, c in (("TdE", BLEU), ("COSO", ORANGE)):
        n = q[q.source == src].k.value_counts().reindex(noms)
        if n.sum():
            fig.add_bar(x=noms, y=n, name=src, marker=dict(color=c, cornerradius=3), text=n, textposition="outside", cliponaxis=False, hovertemplate=src + ", niveau %{x} : %{y} ouvrages<extra></extra>")
    fig.update_yaxes(visible=False, rangemode="tozero")
    return habiller(fig, H2, barmode="group", bargap=.3, bargroupgap=.06, margin=dict(l=8, r=8, t=22, b=8), showlegend=True, legend=dict(orientation="h", x=.5, xanchor="center", y=-.12, yanchor="top"))


def graphe_conditions():
    """Objectif 5 : ouvrages selon le nombre de conditions de gestion manquantes."""
    if coso.empty:
        return None
    n = (4 * coso.fragilite).round().astype(int).value_counts().reindex(range(5), fill_value=0)
    fig = go.Figure(go.Bar(x=["Aucune", "1", "2", "3", "4"], y=n, marker=dict(color=[BLEU, BLEU, ORANGE, ORANGE, ORANGE], cornerradius=3), text=n, textposition="outside",
                           cliponaxis=False, hovertemplate="Conditions manquantes : %{x}<br>%{y} ouvrages<extra></extra>"))
    fig.update_yaxes(visible=False, rangemode="tozero")
    fig.update_xaxes(type="category")
    fig.update_xaxes(title=dict(text="Conditions manquantes sur 4", font=dict(size=11), standoff=4))
    return habiller(fig, H2, bargap=.35, margin=dict(l=8, r=8, t=22, b=44))


def graphe_strategie():
    """Objectif 5 : besoin et inondation, pour choisir le type d'ouvrage à créer."""
    tous = CANTONS[CANTONS["rang"].notna()]
    besoin = 100 * (.4 * tous.S_deficit + .2 * tous.S_bati + .2 * tous.S_pauvrete) / .8
    mb, mi = besoin.median(), 100 * tous.part_sensible.median()
    q = tous.assign(besoin=besoin)
    q = q if region == "Toutes" else q[q.region == region]
    if q.empty:
        return None
    fig = go.Figure()
    for sel, nom, c, t in ((q["rang"] > 20, "Autres cantons ruraux", "#B8BEC7", 6), (q["rang"] <= 20, "20 cantons prioritaires", ORANGE, 10)):
        r = q[sel]
        if len(r):
            fig.add_scatter(x=100 * r.part_sensible, y=r.besoin, mode="markers", name=nom, marker=dict(size=t, color=c, line=dict(color="white", width=1)),
                            customdata=r[["canton", "prefecture", "strategie"]], hovertemplate="<b>%{customdata[0]}</b> (%{customdata[1]})<br>%{customdata[2]}<br>Besoin : %{y:.0f} / 100<br>Zone sensible : %{x:.0f} %<extra></extra>")
    fig.add_vline(x=mi, line=dict(color="#8A94A3", width=1))
    fig.add_hline(y=mb, line=dict(color="#8A94A3", width=1))
    for x, y, t, a, v in ((0, 97, "Créer, standard", "left", "top"), (100, 97, "Créer, anti-inondation", "right", "top"), (0, 3, "Surveiller", "left", "bottom"), (100, 3, "Protéger l'existant", "right", "bottom")):
        fig.add_annotation(x=x, y=y, text=f"<b>{t}</b>", showarrow=False, xanchor=a, yanchor=v, font=dict(size=11, color=ENCRE2), bgcolor="rgba(255,255,255,.85)")
    fig.update_xaxes(range=[-2, 102], title=dict(text="Part du canton en zone sensible (%)", font=dict(size=11), standoff=4), showgrid=False, zeroline=False, linecolor="#CBD5E1")
    fig.update_yaxes(range=[0, 100], title=dict(text="Besoin", font=dict(size=11)), gridcolor="#EEF1F5", zeroline=False)
    return habiller(fig, H2, margin=dict(l=52, r=8, t=4, b=4), showlegend=True, legend=dict(orientation="h", x=.5, xanchor="center", y=-.2, yanchor="top"))


def graphe_composantes():
    """Objectif 5 : ce qui explique la priorité des premiers cantons."""
    t = cantons[cantons["rang"].notna()].sort_values("rang").head(8)
    if t.empty:
        return None
    fig = go.Figure()
    for col, nom, poids, c in (("S_deficit", "Manque de points d'eau", 40, BLEU), ("S_bati", "Bâtiments", 20, ORANGE), ("S_inondation", "Inondation", 20, "#00B894"), ("S_pauvrete", "Pauvreté", 20, "#F2A600")):
        fig.add_bar(y=t.canton, x=poids * t[col], name=nom, orientation="h", marker=dict(color=c, line=dict(color="white", width=1.5)), hovertemplate="%{y}<br>" + nom + " : %{x:.1f} points sur " + str(poids) + "<extra></extra>")
    for k, v in zip(t.canton, t.IPA):
        fig.add_annotation(y=k, x=v, text=f"<b>{fr(v)}</b>", showarrow=False, xanchor="left", xshift=4)
    fig.update_yaxes(autorange="reversed", ticksuffix="  ", automargin=True)
    fig.update_xaxes(visible=False, range=[0, t.IPA.max() * 1.1])
    return habiller(fig, H2, barmode="stack", bargap=.32, legend=dict(orientation="h", x=.45, xanchor="center", y=-.02, yanchor="top", traceorder="normal", font=dict(size=11)))


CONFIG = {"displayModeBar": False, "displaylogo": False}


def tracer(fig, cle, **config):
    st.plotly_chart(fig, theme=None, width="stretch", key=cle, config={**CONFIG, **config})


# ── En-tête ────────────────────────────────────────────────────────────────────
with st.container(key="entete", horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
    st.html("<h1>Accès à l'eau potable au Togo</h1><p>Répartition, état, pression démographique et risque d'inondation des points d'eau</p>")
    if st.button("Détails", icon=":material/info:", type="primary", key="btn_details"):
        details()


@st.fragment
def priorites():
    """Objectif 5 : où créer des points d'eau, quels ouvrages entretenir."""
    with st.container(key="tableau"):
        with st.container(key="tableau_tete", horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
            st.html("<h2>Où agir ?</h2>")
            action = st.segmented_control("Action", ["Créer", "Entretenir"], default="Créer", required=True, key="action", label_visibility="collapsed")
        if action == "Créer":
            t = cantons[cantons["rang"].notna()].sort_values("rang").rename(columns={"canton": "a", "region": "b", "IPA": "p"})
            a, b, aide = "Canton rural", "Région", "Priorité de création d'un point d'eau, de 0 à 100"
        else:
            t = potables[potables.recul_12m & (potables.source == "COSO")].assign(p=lambda d: d.priorite_maintenance)
            aide = "Risque d'inondation et conditions de gestion manquantes, de 0 à 100"
            if t.empty:
                t, aide = potables[potables.source == "TdE"].assign(p=lambda d: d.IRIO), "Risque d'inondation de l'ouvrage, de 0 à 100"
            t = t.sort_values("p", ascending=False).rename(columns={"nom": "a", "canton": "b"})
            a, b = "Ouvrage", "Canton"
        st.dataframe(t[["a", "b", "p"]].head(20), hide_index=True, height=172, width="stretch", row_height=32, key=f"t_{action}", column_config={
            "a": st.column_config.TextColumn(a, width=130), "b": st.column_config.TextColumn(b, width=90),
            "p": st.column_config.NumberColumn("Priorité", format="%.1f", width=75, help=aide)})


gauche, centre, droite = st.columns([371, 624, 498])

# ── Colonne gauche : indicateurs et tableau ────────────────────────────────────
with gauche:
    def kpi(couleur, valeur, libelle, icone):
        return f'<div class="kpi {couleur}"><div><b>{valeur}</b><span>{libelle}</span></div><i>{icone}</i></div>'
    remis = coso.etat.eq("Remis à la communauté").sum()
    with st.container(key="kpis"):
        st.html(kpi("bleu", fr(len(potables)), f"Points d'eau potables, sur {fr(len(ouv))} ouvrages recensés", "water_drop")
                + kpi("vert", pct(remis, len(coso), 1), "Ouvrages COSO remis à la communauté", "task_alt")
                + kpi("jaune", fr(pop / len(potables)) if len(potables) else "Aucun", "Habitants par point d'eau potable" if len(potables) else "Point d'eau potable recensé", "groups")
                + kpi("peche", pct(localises.zone_sensible.sum(), len(localises), 1), "Ouvrages localisés en zone inondable sensible", "flood"))
    priorites()

# ── Colonne centrale : deux cartes à onglets ───────────────────────────────────
# onglet : (sous-titre, graphique) ; tout tient dans la hauteur de la carte de droite
OUVRAGES_ONGLETS = {
    "État": ("État des ouvrages COSO, en % (nombre d'ouvrages)", lambda: graphe_etat() if len(coso) else None),
    "Usages": ("Nombre d'ouvrages par usage ; maraîchage en orange", graphe_usages),
    "Gestion": ("Ouvrages COSO selon le nombre de conditions de gestion manquantes", graphe_conditions),
    "Inondation": ("Superficie et ouvrages en zone inondable sensible, en % (nombre)", lambda: graphe_inondation() if len(localises) else None),
    "Exposition": ("Ouvrages localisés, par niveau de susceptibilité à l'inondation", graphe_exposition),
}
BESOINS_ONGLETS = {
    "Accès": ("Population avec ou sans point d'eau recensé dans son canton", donut),
    "Démographie": ("Poids démographique et points d'eau potables, en % du total", lambda: graphe_demographie() if len(potables) else None),
    "Sans point": ("Habitants des cantons sans point d'eau recensé, par préfecture (part)", graphe_sans_point),
    "Stratégie": ("Type d'intervention par canton rural, selon le besoin en points d'eau et l'inondation", graphe_strategie),
    "Priorités": ("Ce qui compose la priorité de création des premiers cantons (0 à 100)", graphe_composantes),
}


@st.fragment          # changer d'onglet ne recalcule que cette carte
def carte_onglets(cle, titre, onglets, hauteur):
    with st.container(key=cle):
        with st.container(key=f"{cle}_tete", horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
            st.html(f"<h2>{titre}</h2>")
            choix = st.segmented_control(titre, list(onglets), default=next(iter(onglets)), required=True, key=f"onglet_{cle}", label_visibility="collapsed")
        sous, graphe = onglets[choix]
        fig = graphe()
        st.html(f'<p class="sous">{sous}</p>')
        if fig is None:
            st.html('<p class="vide">Aucun élément pour cette sélection.</p>')
        else:
            tracer(fig.update_layout(height=hauteur), f"g_{cle}_{list(onglets).index(choix)}")


with centre:
    carte_onglets("diagnostic", "Ouvrages", OUVRAGES_ONGLETS, 285)
    carte_onglets("population", "Besoins", BESOINS_ONGLETS, 268)

# ── Colonne droite : carte ─────────────────────────────────────────────────────
with droite, st.container(key="carte"):
    with st.container(key="carte_boutons", horizontal=True, horizontal_alignment="distribute"):
        st.button("Vue d'ensemble", on_click=reinitialiser, key="btn_vue")
        st.button("Masquer contrôles" if st.session_state.controles_visibles else "Afficher contrôles", on_click=basculer_controles, key="btn_controles")
    with st.container(key="fond"):
        fond = st.radio("Fond de carte", list(FONDS), key="fond_carte", label_visibility="collapsed")
        montrer = st.checkbox("Ouvrages", value=True, key="montrer")
    # Le panneau est masqué en CSS et non retiré : Streamlit oublierait sinon les filtres choisis.
    with st.container(key="controles"):
        st.selectbox("Région :", ["Toutes", *REGIONS], key="region")
        st.selectbox("Niveau :", ["Région", "Préfecture", "Canton"], key="niveau")
        st.selectbox("Indicateur :", list(INDICATEURS), key="indicateur")
        st.selectbox("Programme :", ["Tous", "TdE", "COSO"], key="programme")
    tracer(carte(fond, montrer), "g_carte", scrollZoom=True, displayModeBar=True, modeBarButtons=[["zoomInMap", "zoomOutMap"]])
    if not st.session_state.controles_visibles:
        st.html("<style>.st-key-controles { display: none !important; }</style>")
