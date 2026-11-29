"""Explication des alertes avec SHAP.

Pour un Isolation Forest, SHAP (TreeExplainer) dit combien chaque capteur
pousse la mesure vers "normal" ou vers "anormal". On inverse le signe pour que
une contribution positive = le capteur rend la mesure plus anormale.

Si le modèle n'est pas un modèle à arbres (ex. LSTM Autoencoder du Membre 2),
on utilise un repli simple : l'écart de chaque capteur à sa valeur habituelle
(en écarts-types). Le Membre 2 peut aussi fournir une méthode explain(X)
qui renvoie une contribution par capteur ; elle sera alors utilisée en priorité.
"""
import numpy as np

from .config import TOP_K
from .features import label


class Explainer:
    def __init__(self, detector):
        self.detector = detector
        self.method = "ecart_normal"
        self._shap = None
        model = detector.model
        if hasattr(model, "explain"):
            self.method = "modele"
        else:
            try:
                import shap
                self._shap = shap.TreeExplainer(model)
                self.method = "shap"
            except Exception:
                self._shap = None

    def contributions(self, X: np.ndarray) -> np.ndarray:
        Xs = self.detector.transform(X)
        if self.method == "modele":
            return np.asarray(self.detector.model.explain(Xs), dtype=float)
        if self.method == "shap":
            return -np.asarray(self._shap.shap_values(Xs), dtype=float)
        # repli : écart absolu à la normale (données déjà normalisées si scaler)
        if self.detector.scaler is None:
            Xs = X - self.detector.fill_values
        return np.abs(Xs)

    def explain_row(self, x: np.ndarray, top_k: int = TOP_K) -> dict:
        contrib = self.contributions(x.reshape(1, -1))[0]
        feats = self.detector.features
        pos = np.clip(contrib, 0, None)
        total = pos.sum() or 1.0
        order = np.argsort(contrib)[::-1][:top_k]
        normal = self.detector.fill_values
        top = [
            {
                "feature": feats[j],
                "label": label(feats[j]),
                "contribution": float(contrib[j]),
                "part": float(pos[j] / total),
                "value": float(x[j]),
                "valeur_habituelle": float(normal[j]),
                "sens": "hausse" if x[j] > normal[j] else "baisse",
            }
            for j in order
        ]
        return {"method": self.method, "top": top, "text": self.to_text(top)}

    @staticmethod
    def to_text(top: list[dict]) -> str:
        if not top or top[0]["part"] <= 0:
            return "Aucun capteur ne se distingue nettement."
        main = top[0]
        txt = (
            f"L'alerte vient surtout de « {main['label']} » ({main['feature']}, "
            f"{main['part']:.0%} de l'anomalie, {main['sens']} anormale)"
        )
        others = [t for t in top[1:3] if t["part"] >= 0.05]
        if others:
            txt += ", puis de " + " et ".join(
                f"« {t['label']} » ({t['part']:.0%})" for t in others
            )
        return txt + "."
