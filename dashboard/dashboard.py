"""
Tableau de bord de supervision - Projet PIC (Tennessee Eastman)
Lancer avec :  streamlit run dashboard.py
"""
import os
import time

import altair as alt
import joblib
import numpy as np
import pandas as pd
import streamlit as st

# ------------------------------------------------------------------
# 1. Où sont les fichiers (le même dossier que dans le notebook)
# ------------------------------------------------------------------
DOSSIER = os.environ.get("PIC_DOSSIER", r"C:\pic\tep")
MODELE = os.path.join(DOSSIER, "modele_final.joblib")
DONNEES = os.path.join(DOSSIER, "demo_run.csv")

# Noms lisibles des capteurs du procédé Tennessee Eastman
NOMS = {
    "xmeas_1": "débit d'alimentation A", "xmeas_2": "débit d'alimentation D",
    "xmeas_3": "débit d'alimentation E", "xmeas_4": "débit d'alimentation A et C",
    "xmeas_5": "débit de recyclage", "xmeas_6": "débit d'entrée du réacteur",
    "xmeas_7": "pression du réacteur", "xmeas_8": "niveau du réacteur",
    "xmeas_9": "température du réacteur", "xmeas_10": "débit de purge",
    "xmeas_11": "température du séparateur", "xmeas_12": "niveau du séparateur",
    "xmeas_13": "pression du séparateur", "xmeas_14": "débit de sortie du séparateur",
    "xmeas_15": "niveau du stripper", "xmeas_16": "pression du stripper",
    "xmeas_17": "débit de sortie du stripper", "xmeas_18": "température du stripper",
    "xmeas_19": "débit de vapeur du stripper", "xmeas_20": "travail du compresseur",
    "xmeas_21": "temp. eau refroid. réacteur",
    "xmeas_22": "temp. eau refroid. séparateur",
    "xmv_1": "vanne alimentation D", "xmv_2": "vanne alimentation E",
    "xmv_3": "vanne alimentation A", "xmv_4": "vanne alimentation A et C",
    "xmv_5": "vanne recyclage compresseur", "xmv_6": "vanne de purge",
    "xmv_7": "vanne de sortie du séparateur", "xmv_8": "vanne de sortie du stripper",
    "xmv_9": "vanne de vapeur du stripper", "xmv_10": "eau de refroidissement réacteur",
    "xmv_11": "débit d'eau du condenseur",
}
for k in range(23, 42):
    NOMS.setdefault(f"xmeas_{k}", f"composition (analyseur {k})")

PANNES = {
    "Saut de température": "saut",
    "Dérive lente de pression": "derive",
    "Capteur de température figé": "fige",
    "Pics aberrants": "pics",
}
SUIVIS = {"xmeas_7": "Pression réacteur", "xmeas_9": "Température réacteur",
          "xmeas_11": "Température séparateur"}

# ------------------------------------------------------------------
# 2. Charger le modèle et les données une seule fois
# ------------------------------------------------------------------
st.set_page_config(page_title="Supervision TEP", page_icon="🏭", layout="wide")


@st.cache_resource
def charger():
    m = joblib.load(MODELE)
    d = pd.read_csv(DONNEES)
    return m, d


try:
    M, DATA = charger()
except FileNotFoundError:
    st.error(f"Fichiers introuvables dans {DOSSIER}. Lance d'abord la cellule G du notebook.")
    st.stop()

SCALER, PCA_M, SEUIL, COLS = M["scaler"], M["pca"], M["seuil_pca"], M["cols"]
ECART = pd.Series(SCALER.scale_, index=COLS)

# ------------------------------------------------------------------
# 3. Style : une salle de contrôle sobre
# ------------------------------------------------------------------
st.markdown("""
<style>
  .block-container {padding-top: 1.6rem; max-width: 1300px;}
  .bandeau {border-radius: 10px; padding: 18px 22px; color: #fff; margin-bottom: 6px;}
  .bandeau h2 {margin: 0; font-size: 1.5rem; color: #fff;}
  .bandeau p {margin: 4px 0 0; opacity: .9;}
  .ok {background: #1f7a4d;} .att {background: #b7791f;} .crit {background: #b42318;}
  .petit {color: #6b7280; font-size: .85rem;}
</style>
""", unsafe_allow_html=True)

# ------------------------------------------------------------------
# 4. La mémoire du tableau de bord (session_state)
# ------------------------------------------------------------------
S = st.session_state
if "i" not in S:
    S.i = 0                 # ligne en cours du fichier
    S.pas = 0               # nombre total de lignes traitées
    S.histo = []            # historique pour les graphiques
    S.tampon = []           # 10 dernières lignes (pour le capteur figé)
    S.panne = None          # type de panne injectée
    S.debut_panne = None    # pas où la panne a commencé
    S.valeur_figee = None
    S.premiere_detection = None
    S.alertes = []          # journal des alertes
    S.en_alerte = False
    S.ms = []               # temps de calcul par ligne


def injecter(ligne, k):
    """Modifie la ligne reçue pour simuler la panne, k = lignes depuis l'injection."""
    if S.panne == "saut":
        ligne["xmeas_9"] += 6 * ECART["xmeas_9"]
    elif S.panne == "derive":
        ligne["xmeas_7"] += k * 0.02 * ECART["xmeas_7"]
    elif S.panne == "fige":
        ligne["xmeas_9"] = S.valeur_figee
    elif S.panne == "pics" and k % 20 == 0:
        ligne["xmeas_11"] += 10 * ECART["xmeas_11"]
    return ligne


def analyser(ligne):
    """Score PCA + règle du capteur figé + explication."""
    x = SCALER.transform(ligne[COLS].to_frame().T.astype(float))
    refait = PCA_M.inverse_transform(PCA_M.transform(x))
    contrib = pd.Series(((x - refait) ** 2)[0], index=COLS)
    score = float(contrib.sum())
    z = pd.Series(x[0], index=COLS)

    S.tampon = (S.tampon + [ligne[COLS].astype(float).values])[-10:]
    figes = []
    if len(S.tampon) == 10:
        ecarts = np.std(np.array(S.tampon), axis=0)
        figes = [c for c, e in zip(COLS, ecarts) if e < 1e-6]
    return score, contrib, z, figes


def niveau(score, figes):
    r = score / SEUIL
    if r > 3:
        return "Critique", "crit"
    if r > 1 or figes:
        return "Attention", "att"
    return "Normal", "ok"


# ------------------------------------------------------------------
# 5. Barre latérale : le "pupitre" de démonstration
# ------------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🎛️ Pupitre de démonstration")
    choix = st.selectbox("Type de panne à injecter", list(PANNES.keys()))
    c1, c2 = st.columns(2)
    if c1.button("⚠️ Injecter", width="stretch", type="primary"):
        S.panne = PANNES[choix]
        S.debut_panne = S.pas
        S.valeur_figee = float(DATA.iloc[S.i]["xmeas_9"])
        S.premiere_detection = None
    if c2.button("🔧 Réparer", width="stretch"):
        S.panne, S.debut_panne, S.premiere_detection = None, None, None
        S.tampon = []
    vitesse = st.slider("Vitesse (lignes par seconde)", 1, 10, 4)
    pause = st.toggle("Pause", value=False)
    st.markdown("---")
    st.markdown(
        f"<p class='petit'>Modèle : PCA ({PCA_M.n_components_} composantes) + règle capteur figé<br>"
        f"Seuil : {SEUIL:.2f} (99ᵉ percentile, données normales jamais vues)<br>"
        f"1 ligne = 3 minutes de fonctionnement réel</p>", unsafe_allow_html=True)


# ------------------------------------------------------------------
# 6. La partie "en direct", rafraîchie toute seule
# ------------------------------------------------------------------
@st.fragment(run_every=1.0)
def direct():
    if not pause:
        for _ in range(vitesse):
            t0 = time.perf_counter()
            ligne = DATA.iloc[S.i].copy()
            if S.panne:
                ligne = injecter(ligne, S.pas - S.debut_panne)
            score, contrib, z, figes = analyser(ligne)
            S.ms.append((time.perf_counter() - t0) * 1000)

            alarme = score > SEUIL or bool(figes)
            if alarme and S.panne and S.premiere_detection is None:
                S.premiere_detection = S.pas - S.debut_panne
            lib, _ = niveau(score, figes)
            if alarme and not S.en_alerte:
                top = z[contrib.sort_values(ascending=False).index[:3]].abs().idxmax()
                cause = f"{NOMS.get(figes[0], figes[0])} ne bouge plus" if figes else NOMS.get(top, top)
                S.alertes.insert(0, {"Heure simulée": f"{S.pas * 3 // 60:02d}h{S.pas * 3 % 60:02d}",
                                     "Niveau": lib, "Capteur principal": cause,
                                     "Score": round(score, 1)})
            S.en_alerte = alarme
            S.histo.append({"pas": S.pas, "score": score,
                            **{SUIVIS[c]: float(z[c]) for c in SUIVIS}})
            S.histo = S.histo[-200:]
            S.dernier = (score, contrib, z, figes)
            S.i = (S.i + 1) % len(DATA)
            S.pas += 1

    if "dernier" not in S:
        st.info("Démarrage…")
        return
    score, contrib, z, figes = S.dernier
    lib, css = niveau(score, figes)

    # --- Bandeau d'état
    if css == "ok":
        texte = "Le procédé fonctionne normalement."
    elif figes:
        texte = f"Capteur probablement figé : {NOMS.get(figes[0], figes[0])} ne varie plus depuis 30 minutes."
    else:
        texte = f"Comportement anormal détecté : score {score:.1f}, soit {score / SEUIL:.1f} × le seuil."
    st.markdown(f"<div class='bandeau {css}'><h2>{'🟢' if css == 'ok' else '🟠' if css == 'att' else '🔴'} "
                f"{lib}</h2><p>{texte}</p></div>", unsafe_allow_html=True)

    # --- Indicateurs
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Lignes analysées", f"{S.pas:,}".replace(",", " "))
    k2.metric("Alertes déclenchées", len(S.alertes))
    k3.metric("Délai de détection",
              f"{S.premiere_detection * 3} min" if S.premiere_detection is not None else "—",
              help="Temps simulé entre l'injection de la panne et la première alerte (1 ligne = 3 min)")
    k4.metric("Temps de calcul / ligne", f"{np.mean(S.ms[-200:]):.1f} ms")

    g, d = st.columns([3, 2])

    # --- Graphique du score avec le seuil
    with g:
        h = pd.DataFrame(S.histo)
        base = alt.Chart(h).encode(x=alt.X("pas:Q", title="Ligne"))
        courbe = base.mark_line(color="#1f4e79").encode(
            y=alt.Y("score:Q", title="Score d'anomalie", scale=alt.Scale(type="symlog")))
        seuil = alt.Chart(pd.DataFrame({"s": [SEUIL]})).mark_rule(
            color="#b42318", strokeDash=[6, 4]).encode(y="s:Q")
        st.markdown("**Score d'anomalie** <span class='petit'>(ligne rouge = seuil d'alerte)</span>",
                    unsafe_allow_html=True)
        st.altair_chart((courbe + seuil).properties(height=230), width="stretch")

        long = h.melt(id_vars="pas", value_vars=list(SUIVIS.values()), var_name="Capteur", value_name="z")
        capteurs = alt.Chart(long).mark_line().encode(
            x=alt.X("pas:Q", title="Ligne"),
            y=alt.Y("z:Q", title="Écart à la normale (écarts-types)"),
            color=alt.Color("Capteur:N", legend=alt.Legend(orient="top", title=None),
                            scale=alt.Scale(range=["#1f4e79", "#c2410c", "#0f766e"])))
        st.markdown("**Capteurs clés**", unsafe_allow_html=True)
        st.altair_chart(capteurs.properties(height=220), width="stretch")

    # --- Explication de l'alerte
    with d:
        st.markdown("**Pourquoi ? Capteurs les plus responsables**")
        top = contrib.sort_values(ascending=False).head(5)
        part = (top / contrib.sum() * 100).round(0)
        expl = pd.DataFrame({
            "Capteur": [NOMS.get(c, c) for c in top.index],
            "Part du score": [f"{p:.0f} %" for p in part],
            "Écart": [f"{abs(z[c]):.1f} σ {'↑' if z[c] > 0 else '↓'}" for c in top.index],
        })
        st.dataframe(expl, hide_index=True, width="stretch")
        if css != "ok":
            # parmi les capteurs les plus responsables, celui qui s'écarte le plus de la normale
            plus_loin = z[top.index[:3]].abs().idxmax()
            principal = NOMS.get(figes[0], figes[0]) if figes else NOMS.get(plus_loin, plus_loin)
            st.warning(f"**Cause probable :** anomalie sur **{principal}**. "
                       f"Action conseillée : vérifier ce capteur et l'équipement associé. "
                       f"Il s'agit d'une indication, pas d'une certitude.")

        st.markdown("**Historique des alertes**")
        if S.alertes:
            st.dataframe(pd.DataFrame(S.alertes[:8]), hide_index=True, width="stretch")
        else:
            st.caption("Aucune alerte pour l'instant.")


st.markdown("## 🏭 Supervision intelligente du procédé")
st.caption("Procédé chimique Tennessee Eastman · détection d'anomalies en temps réel avec explication")
direct()
