"""Rapport d'alerte en français pour l'opérateur, généré par un LLM (Gemini).

Reprend le travail du notebook : on résume l'explication SHAP (capteurs en cause,
écart à la normale en écarts-types), puis on demande au LLM un message court avec
une action recommandée.

La clé n'est JAMAIS écrite dans le code : elle est lue dans la variable
d'environnement GEMINI_API_KEY. Sans clé (ou si l'appel échoue), un rapport
simple est construit localement, pour que la démo fonctionne toujours.
"""
import os

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


def summarize(detail: dict, detector) -> str:
    """Transforme une alerte en résumé texte (même format que le notebook)."""
    exp = detail.get("explanation") or {}
    feats = detector.features
    scale = getattr(detector.scaler, "scale_", None)
    lignes = []
    for t in exp.get("top", []):
        ecart = t["value"] - t["valeur_habituelle"]
        if scale is not None:
            ecart /= scale[feats.index(t["feature"])]
            ecart_txt = f"{abs(ecart):.1f} écarts-types"
        else:
            ecart_txt = f"écart de {abs(ecart):.3g}"
        sens = "au-dessus" if ecart > 0 else "en dessous"
        lignes.append(f"- {t['label']} ({t['feature']}) : {ecart_txt} {sens} de la normale, "
                      f"{t['part']:.0%} de l'anomalie")
    return (f"ALERTE {detail['severity'].upper()} sur la machine {detail['machine_id']} "
            f"(score {detail['score']:.3f}).\nCapteurs les plus touchés :\n" + "\n".join(lignes))


PROMPT = """Tu es un assistant de maintenance industrielle pour un procédé chimique (Tennessee Eastman).
Voici le résultat d'un détecteur d'anomalies :

{resume}

Écris un message court en français pour l'opérateur, avec :
1. Ce qui se passe, en une phrase simple.
2. Les 2 ou 3 capteurs à surveiller en priorité.
3. Une action recommandée à vérifier.
Reste prudent : dis « cause probable » et pas « cause certaine »."""


def local_report(detail: dict, note: str) -> str:
    """Rapport de secours, sans LLM."""
    top = (detail.get("explanation") or {}).get("top", [])[:3]
    capteurs = "\n".join(f"   - {t['label']} ({t['feature']})" for t in top)
    return (
        f"**Alerte {detail['severity']}** : le procédé s'écarte de son fonctionnement normal.\n\n"
        f"1. **Ce qui se passe :** {(detail.get('explanation') or {}).get('text', '')}\n"
        f"2. **Capteurs à surveiller en priorité :**\n{capteurs}\n"
        f"3. **Action recommandée :** vérifier sur site ces capteurs et les équipements associés "
        f"(vannes, débits, refroidissement) ; cause probable à confirmer par l'opérateur.\n\n"
        f"_{note}_"
    )


def generate(detail: dict, detector) -> dict:
    resume = summarize(detail, detector)
    if os.getenv("GEMINI_API_KEY"):
        try:
            from google import genai
            client = genai.Client()  # lit GEMINI_API_KEY dans l'environnement
            rep = client.models.generate_content(model=GEMINI_MODEL, contents=PROMPT.format(resume=resume))
            return {"source": f"gemini ({GEMINI_MODEL})", "text": rep.text, "resume": resume}
        except Exception as e:  # pas de réseau, quota dépassé, clé invalide...
            txt = local_report(detail, f"Rapport généré localement : appel Gemini impossible ({type(e).__name__}).")
            return {"source": "local (erreur Gemini)", "text": txt, "resume": resume}
    note = "Rapport généré localement (aucune clé GEMINI_API_KEY configurée)."
    return {"source": "local", "text": local_report(detail, note), "resume": resume}
