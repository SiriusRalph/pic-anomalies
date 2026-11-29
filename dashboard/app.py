"""Tableau de bord Streamlit : surveillance des capteurs, alertes, gravité, explication, historique et GitHub.

Lancer en local :  streamlit run app.py      (l'API doit tourner sur API_URL)
"""
import os

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")
GITHUB_REPO = os.getenv("GITHUB_REPO", "SiriusRalph/pic-anomalies")
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main")

SEV_COLORS = {
    "normal": "#8a94a6",
    "faible": "#e0b000",
    "moyenne": "#e8710a",
    "critique": "#d93025",
}
SEV_ORDER = ["normal", "faible", "moyenne", "critique"]
SEV_EMOJI = {"normal": "🟢", "faible": "🟡", "moyenne": "🟠", "critique": "🔴"}

SENSOR_LABELS = {
    "xmeas_1": "Débit d'alimentation A",
    "xmeas_2": "Débit d'alimentation D",
    "xmeas_3": "Débit d'alimentation E",
    "xmeas_4": "Débit d'alimentation A et C",
    "xmeas_5": "Débit de recyclage",
    "xmeas_6": "Débit d'entrée du réacteur",
    "xmeas_7": "Pression du réacteur",
    "xmeas_8": "Niveau du réacteur",
    "xmeas_9": "Température du réacteur",
    "xmeas_10": "Débit de purge",
    "xmeas_11": "Température du séparateur",
    "xmeas_12": "Niveau du séparateur",
    "xmeas_13": "Pression du séparateur",
    "xmeas_14": "Débit de sortie du séparateur",
    "xmeas_15": "Niveau du stripper",
    "xmeas_16": "Pression du stripper",
    "xmeas_17": "Débit de sortie du stripper",
    "xmeas_18": "Température du stripper",
    "xmeas_19": "Débit de vapeur du stripper",
    "xmeas_20": "Travail du compresseur",
    "xmeas_21": "Temp. eau refroid. réacteur",
    "xmeas_22": "Temp. eau refroid. séparateur",
    "xmv_1": "Vanne alimentation D",
    "xmv_2": "Vanne alimentation E",
    "xmv_3": "Vanne alimentation A",
    "xmv_4": "Vanne alimentation A et C",
    "xmv_5": "Vanne recyclage compresseur",
    "xmv_6": "Vanne de purge",
    "xmv_7": "Vanne de sortie du séparateur",
    "xmv_8": "Vanne de sortie du stripper",
    "xmv_9": "Vanne de vapeur du stripper",
    "xmv_10": "Eau de refroidissement réacteur",
    "xmv_11": "Débit d'eau du condenseur",
}


def label_sensor(code: str) -> str:
    lbl = SENSOR_LABELS.get(code)
    return f"{lbl} ({code})" if lbl else code


st.set_page_config(page_title="Surveillance usine", page_icon="🏭", layout="wide")
st.markdown(
    """<style>
    div[data-testid="stMetricValue"] {font-size: 1.6rem;}
    .alert-card {border-left: 6px solid var(--c); padding: .6rem 1rem; border-radius: 6px;
                 background: rgba(127,127,127,.08); margin-bottom: .6rem;}
    </style>""",
    unsafe_allow_html=True,
)


# ------------------------------------------------------------------ accès API
def api(method: str, path: str, **kw):
    try:
        r = requests.request(method, f"{st.session_state.api_url}{path}", timeout=30, **kw)
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        st.session_state.api_error = str(e)
        return None


# ------------------------------------------------------------------ accès GitHub
@st.cache_data(ttl=120)
def fetch_gh_commits(repo: str, branch: str, limit: int = 15):
    r = requests.get(
        f"https://api.github.com/repos/{repo}/commits",
        params={"sha": branch, "per_page": limit},
        timeout=10,
    )
    r.raise_for_status()
    return [
        {
            "sha": c["sha"][:7],
            "date": c["commit"]["author"]["date"][:19].replace("T", " "),
            "auteur": c["commit"]["author"]["name"],
            "message": c["commit"]["message"].splitlines()[0],
        }
        for c in r.json()
    ]


@st.cache_data(ttl=120)
def fetch_gh_tree(repo: str, branch: str):
    r = requests.get(
        f"https://api.github.com/repos/{repo}/git/trees/{branch}",
        params={"recursive": "1"},
        timeout=10,
    )
    r.raise_for_status()
    return [
        {"fichier": item["path"], "taille_octets": item.get("size", 0)}
        for item in r.json().get("tree", [])
        if item.get("type") == "blob"
    ]


@st.cache_data(ttl=120)
def fetch_gh_raw(repo: str, branch: str, path: str) -> str:
    r = requests.get(
        f"https://raw.githubusercontent.com/{repo}/{branch}/{path}",
        timeout=10,
    )
    r.raise_for_status()
    return r.text


if "api_url" not in st.session_state:
    st.session_state.api_url = API_URL

# ------------------------------------------------------------------ barre latérale
with st.sidebar:
    st.header("🏭 Surveillance usine")
    st.session_state.api_url = st.text_input("Adresse de l'API", st.session_state.api_url)
    health = api("GET", "/health")
    if health:
        st.success(f"API connectée · modèle {health['version']}")
        st.caption(
            "Rapports IA : "
            + ("Gemini" if health.get("rapport_llm") == "gemini" else "mode local (pas de clé GEMINI_API_KEY)")
        )
    else:
        st.error("API injoignable. Lancez l'API puis rechargez la page.")
        st.stop()

    st.divider()
    st.subheader("Mode démo")
    st.caption("Envoie des mesures simulées tant que le flux Kafka n'est pas branché.")
    faults = api("GET", "/simulate/faults") or ["aucune"]
    fault = st.selectbox("Situation simulée", faults, format_func=lambda f: f.replace("_", " ").capitalize())
    intensity = st.slider("Intensité de la panne", 0.2, 2.0, 1.0, 0.1, disabled=fault == "aucune")
    n = st.number_input("Nombre de mesures", 1, 500, 20)
    if st.button("Envoyer les mesures", width="stretch", type="primary"):
        res = api("POST", "/simulate", params={"n": n, "fault": fault, "intensity": intensity})
        if res:
            st.toast(f"{res['n']} mesures envoyées, {res['alertes']} alertes")
    live = st.toggle("Démo continue (5 mesures / rafraîchissement)")

    st.divider()
    refresh = st.select_slider("Rafraîchissement", [2, 5, 10, 30, 60], value=5, format_func=lambda s: f"{s} s")
    window = st.select_slider(
        "Fenêtre affichée", [100, 200, 500, 1000, 2000], value=500, format_func=lambda s: f"{s} mesures"
    )
    if st.button("Vider l'historique", width="stretch"):
        api("DELETE", "/history")
        st.rerun()

model = api("GET", "/model") or {}
thresholds = model.get("thresholds", {})


# ------------------------------------------------------------------ graphiques
def score_chart(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["id"],
            y=df["score"],
            mode="lines",
            name="Score",
            line=dict(color="#4c6ef5", width=1.5),
            hoverinfo="skip",
        )
    )
    for sev in SEV_ORDER[1:]:
        d = df[df["severity"] == sev]
        if len(d):
            fig.add_trace(
                go.Scatter(
                    x=d["id"],
                    y=d["score"],
                    mode="markers",
                    name=sev.capitalize(),
                    marker=dict(color=SEV_COLORS[sev], size=7),
                    customdata=d[["main_feature"]].applymap(label_sensor),
                    hovertemplate="Mesure %{x}<br>Score %{y:.3f}<br>Capteur : %{customdata[0]}",
                )
            )
    for sev, t in thresholds.items():
        fig.add_hline(
            y=t,
            line_dash="dot",
            line_color=SEV_COLORS[sev],
            annotation_text=f"seuil {sev}",
            annotation_position="top left",
        )
    fig.update_layout(
        height=320,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis_title="Mesure n°",
        yaxis_title="Score d'anomalie",
        legend=dict(orientation="h", y=1.12),
    )
    return fig


def sensor_chart(df: pd.DataFrame, sensors: list[str]) -> go.Figure:
    fig = go.Figure()
    for s in sensors:
        vals = df["values"].apply(lambda v: v.get(s) if isinstance(v, dict) else None)
        base = vals.head(50)
        z = (vals - base.mean()) / (base.std() or 1)
        fig.add_trace(
            go.Scatter(
                x=df["id"],
                y=z,
                mode="lines",
                name=label_sensor(s),
                customdata=vals,
                hovertemplate=f"{label_sensor(s)}<br>valeur %{{customdata:.3f}}",
            )
        )
    alerts = df[df["is_alert"]]
    for _, a in alerts.iterrows():
        fig.add_vline(x=a["id"], line_color=SEV_COLORS[a["severity"]], opacity=0.08, line_width=3)
    fig.update_layout(
        height=320,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis_title="Mesure n°",
        yaxis_title="Écart à la normale (écarts-types)",
        legend=dict(orientation="h", y=1.12),
    )
    return fig


def shap_chart(top: list[dict]) -> go.Figure:
    t = list(reversed(top))
    fig = go.Figure(
        go.Bar(
            x=[x["contribution"] for x in t],
            y=[f"{x['label']} ({x['feature']})" for x in t],
            orientation="h",
            marker_color=["#d93025" if x["contribution"] > 0 else "#8a94a6" for x in t],
            text=[f"{x['part']:.0%}" for x in t],
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig.update_layout(
        height=60 + 45 * len(t),
        margin=dict(l=10, r=50, t=10, b=10),
        xaxis_title="Contribution à l'anomalie (SHAP)",
    )
    return fig


def alert_card(a: dict):
    exp = a.get("explanation") or {}
    cap = label_sensor(a.get("main_feature", ""))
    st.markdown(
        f"""<div class="alert-card" style="--c:{SEV_COLORS[a['severity']]}">
        <b>{SEV_EMOJI[a['severity']]} Alerte {a['severity']}</b> · mesure n°{a['id']} · {a['machine_id']}
        · {a['ts'][11:19]} UTC · score {a['score']:.3f} · {cap}<br>{exp.get('text', '')}</div>""",
        unsafe_allow_html=True,
    )


# ------------------------------------------------------------------ zone temps réel
st.title("Détection d'anomalies sur les capteurs")
tab_live, tab_alerts, tab_hist, tab_model, tab_github = st.tabs(
    ["Temps réel", "Alertes", "Historique", "Modèle", "GitHub (pic-anomalies)"]
)


@st.fragment(run_every=refresh)
def live_view():
    if live:
        api("POST", "/simulate", params={"n": 5, "fault": fault, "intensity": intensity})
    hist = api("GET", "/history", params={"limit": window}) or []
    stats = api("GET", "/stats") or {}
    if not hist:
        st.info(
            "Aucune mesure reçue. Utilisez le mode démo dans la barre latérale, "
            "ou envoyez des mesures sur POST /predict."
        )
        return
    df = pd.DataFrame(hist)
    last = df.iloc[-1]

    c = st.columns(5)
    c[0].metric("Mesures reçues", f"{stats.get('total', 0):,}".replace(",", " "))
    c[1].metric("Alertes", stats.get("alertes", 0))
    c[2].metric("Taux d'alerte", f"{stats.get('taux_alerte', 0):.1%}")
    c[3].metric("État actuel", f"{SEV_EMOJI[last['severity']]} {last['severity'].capitalize()}")
    ms = stats.get("temps_detection_moyen_ms")
    c[4].metric("Temps de détection moyen", f"{ms:.2f} ms" if ms else "–")

    st.subheader("Score d'anomalie")
    st.plotly_chart(score_chart(df), width="stretch")

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Capteurs")
        recent_alerts = df[df["is_alert"]]
        default = list(recent_alerts["main_feature"].value_counts().index[:3]) or model.get("features", [])[:3]
        sensors = st.multiselect(
            "Capteurs affichés",
            model.get("features", []),
            default=default,
            format_func=label_sensor,
            key="sensors",
        )
        if sensors:
            st.plotly_chart(sensor_chart(df, sensors), width="stretch")
    with right:
        st.subheader("Dernières alertes")
        last_alerts = df[df["is_alert"]].tail(5).iloc[::-1]
        if last_alerts.empty:
            st.success("Aucune alerte sur la fenêtre affichée.")
        for _, a in last_alerts.iterrows():
            alert_card(a.to_dict())


with tab_live:
    live_view()

# ------------------------------------------------------------------ alertes
with tab_alerts:
    f1, f2 = st.columns([2, 1])
    sev_filter = f1.multiselect("Gravité", SEV_ORDER[1:], default=SEV_ORDER[1:])
    limit = f2.number_input("Nombre max.", 10, 5000, 200)
    alerts = api("GET", "/alerts", params={"limit": limit}) or []
    alerts = [a for a in alerts if a["severity"] in sev_filter]
    if not alerts:
        st.info("Aucune alerte pour ces filtres.")
    else:
        adf = pd.DataFrame(alerts).iloc[::-1]
        adf["gravité"] = adf["severity"].map(lambda s: f"{SEV_EMOJI[s]} {s}")
        adf["capteur"] = adf["main_feature"].map(label_sensor)
        adf["explication"] = adf["explanation"].map(lambda e: (e or {}).get("text", ""))
        table = adf[["id", "ts", "machine_id", "gravité", "score", "capteur", "explication"]].rename(
            columns={"id": "n°", "ts": "heure (UTC)", "machine_id": "machine", "capteur": "capteur principal"}
        )
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            height=280,
            column_config={"score": st.column_config.NumberColumn(format="%.3f")},
        )

        st.subheader("Détail d'une alerte")
        pick = st.selectbox(
            "Alerte",
            adf["id"].tolist(),
            format_func=lambda i: f"n°{i} · {adf.set_index('id').loc[i, 'gravité']}",
        )
        detail = api("GET", f"/alerts/{pick}")
        if detail and detail.get("explanation"):
            exp = detail["explanation"]
            alert_card(detail)
            a, b = st.columns([3, 2])
            a.plotly_chart(shap_chart(exp["top"]), width="stretch")
            b.markdown("**Capteurs en cause**")
            b.dataframe(
                pd.DataFrame(
                    [
                        {
                            "capteur": label_sensor(t["feature"]),
                            "valeur": round(t["value"], 3),
                            "habituelle": round(t["valeur_habituelle"], 3),
                            "sens": t["sens"],
                            "part": f"{t['part']:.0%}",
                        }
                        for t in exp["top"]
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
            if detail.get("missing"):
                b.warning("Capteurs manquants remplacés : " + ", ".join(label_sensor(m) for m in detail["missing"]))
            b.caption(
                f"Méthode d'explication : {exp['method']} · temps de détection "
                f"{detail.get('detection_ms', 0):.2f} ms · modèle {detail.get('model_version')}"
            )

            st.subheader("Rapport pour l'opérateur")
            rep = detail.get("report")
            c1, c2 = st.columns([1, 1])
            if c1.button(
                "📄 Générer le rapport (IA)" if not rep else "🔄 Régénérer le rapport",
                key=f"rep_{pick}",
            ):
                with st.spinner("Rédaction du rapport..."):
                    rep = api("POST", f"/alerts/{pick}/report", params={"force": bool(rep)})
            if rep:
                with st.container(border=True):
                    st.markdown(rep["text"])
                st.caption(f"Source : {rep['source']} · à vérifier par l'opérateur avant toute action")
                with st.expander("Résumé envoyé au modèle de langage"):
                    st.code(rep["resume"], language=None)

# ------------------------------------------------------------------ historique
with tab_hist:
    stats = api("GET", "/stats") or {}
    if stats.get("total"):
        a, b = st.columns(2)
        sev = stats["par_gravite"]
        fig = go.Figure(
            go.Bar(
                x=[s.capitalize() for s in SEV_ORDER],
                y=[sev[s] for s in SEV_ORDER],
                marker_color=[SEV_COLORS[s] for s in SEV_ORDER],
                text=[sev[s] for s in SEV_ORDER],
                textposition="outside",
            )
        )
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), title="Mesures par gravité")
        a.plotly_chart(fig, width="stretch")
        top = stats["capteurs_les_plus_en_cause"]
        if top:
            fig2 = go.Figure(
                go.Bar(
                    x=[t["alertes"] for t in top][::-1],
                    y=[label_sensor(t["feature"]) for t in top][::-1],
                    orientation="h",
                    marker_color="#4c6ef5",
                )
            )
            fig2.update_layout(
                height=300,
                margin=dict(l=10, r=10, t=30, b=10),
                title="Capteurs les plus souvent en cause",
            )
            b.plotly_chart(fig2, width="stretch")

        hist = api("GET", "/history", params={"limit": 10000}) or []
        hdf = pd.DataFrame(hist)
        values = pd.json_normalize(hdf.pop("values"))
        hdf["explication"] = hdf.pop("explanation").map(lambda e: (e or {}).get("text", ""))
        export = pd.concat([hdf.drop(columns=["missing"]), values], axis=1)
        st.download_button(
            "Télécharger l'historique (CSV)",
            export.to_csv(index=False).encode("utf-8"),
            "historique_detection.csv",
            "text/csv",
        )
        st.dataframe(
            hdf[["id", "ts", "machine_id", "severity", "score", "main_feature", "explication"]].iloc[::-1],
            hide_index=True,
            width="stretch",
            height=350,
        )
    else:
        st.info("Historique vide.")

# ------------------------------------------------------------------ modèle
with tab_model:
    c = st.columns(3)
    c[0].metric("Modèle", model.get("name", "–"))
    c[1].metric("Version", model.get("version", "–"))
    c[2].metric("Explication", model.get("explication", "–"))
    st.markdown("**Seuils d'alerte** (sur le score d'anomalie)")
    st.dataframe(
        pd.DataFrame([{"gravité": f"{SEV_EMOJI[k]} {k}", "seuil": v} for k, v in thresholds.items()]),
        hide_index=True,
    )
    st.caption(
        f"Entraîné le {model.get('trained_at', '–')} · fichier {model.get('path', '–')} · "
        f"{model.get('n_features', 0)} variables"
    )
    if st.button("Recharger le modèle (après mise à jour par le Membre 2)"):
        api("POST", "/model/reload")
        st.rerun()

# ------------------------------------------------------------------ github
with tab_github:
    c1, c2, c3 = st.columns([2, 2, 1])
    gh_repo = c1.text_input("Dépôt GitHub", value=GITHUB_REPO)
    gh_branch = c2.text_input("Branche", value=GITHUB_BRANCH)
    if c3.button("Actualiser GitHub", width="stretch"):
        st.cache_data.clear()

    try:
        commits = fetch_gh_commits(gh_repo, gh_branch, limit=15)
        st.subheader("Derniers commits")
        st.dataframe(pd.DataFrame(commits), hide_index=True, width="stretch")

        tree = fetch_gh_tree(gh_repo, gh_branch)
        st.subheader("Fichiers du dépôt")
        st.dataframe(pd.DataFrame(tree), hide_index=True, width="stretch", height=240)

        doc_choice = st.selectbox("Lire un fichier markdown du dépôt", ["journal_validation.md", "README.md"])
        content = fetch_gh_raw(gh_repo, gh_branch, doc_choice)
        with st.expander(f"Aperçu de {doc_choice}", expanded=True):
            st.markdown(content)
    except requests.RequestException as exc:
        st.warning(f"Données GitHub indisponibles pour le moment : {exc}")