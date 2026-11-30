"""Moteur de décision : enrôlement et authentification.

Les briques (détecteur, reconnaissance, détection du vivant) sont injectées, ce qui
permet de tester toute la logique de décision sans caméra ni visage réel.
"""

from __future__ import annotations

import enum
import math
import secrets
import time
from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

from .config import Config
from .geometry import Pose, landmarks, parallax
from .vision import Face, Quality, assess, best_similarity, largest


class DetectorLike(Protocol):
    def detect(self, frame: np.ndarray) -> list[Face]: ...


class RecognizerLike(Protocol):
    def embed(self, frame: np.ndarray, face: Face) -> np.ndarray: ...


class LivenessLike(Protocol):
    def score(self, frame: np.ndarray, face: Face) -> float: ...


def _brightness(frame) -> float | None:
    """Luminosité moyenne d'une image (None pour un objet qui n'est pas une image)."""
    if not isinstance(frame, np.ndarray) or frame.size == 0:
        return None
    return float(frame[::8, ::8].mean())


class Status(enum.Enum):
    # Messages affichés tels quels par le module PAM (« Sentinel : … ») et, avec une
    # majuscule, par l'assistant. Neutres (jamais d'accusation), sans jargon, et chaque
    # refus indique quoi faire ensuite.
    SUCCESS = "visage reconnu"
    NO_MATCH = "visage non reconnu : utilisez votre mot de passe"
    NO_FACE = "aucun visage détecté : utilisez votre mot de passe"
    TIMEOUT = "vérification inachevée : restez face à la caméra, puis réessayez"
    TURNED = "regardez la caméra de face, puis réessayez"
    TOO_DARK = "éclairage insuffisant : utilisez votre mot de passe"
    CHALLENGE_FAILED = "mouvement de tête non confirmé : utilisez votre mot de passe"
    SKIPPED = "vérification interrompue : saisissez votre mot de passe"
    SPOOF = "visage réel non confirmé : utilisez votre mot de passe"
    LOCKED = "trop de tentatives : saisissez votre mot de passe pour réactiver le visage"
    NOT_ENROLLED = "aucun visage enregistré pour ce compte"
    POOR_IMAGE = "image inexploitable : placez-vous face à la caméra"


# Visage peu éclairé (luminosité moyenne du visage, 0-255) : le score de vivant chute
# sur une webcam ordinaire. Valeur provisoire, à affiner avec la campagne de tests.
DIM_FACE = 70.0

# Visage vu, mais aucune image exploitable : conseil selon le motif le plus fréquent.
ADVICE = {
    "visage trop loin ou trop petit": "visage trop éloigné : rapprochez-vous de la caméra",
    "visage hors de l'image": "visage partiellement hors champ : placez-vous face à la caméra",
    "image surexposée": "image surexposée : évitez une lumière forte dirigée vers la caméra",
    "image floue": "image floue : restez immobile un instant face à la caméra",
    "tête trop inclinée": "tête inclinée : redressez la tête, puis réessayez",
    "image trop sombre": Status.TOO_DARK.value,
}


def challenge_message(direction: str) -> str:
    """Consigne courte (retour utilisateur du 30/11) ; « gauche » = la gauche de la
    personne, comme dans un miroir."""
    if direction == "un côté":
        return "tournez la tête d'un côté"
    return f"tournez la tête vers la {direction}"


@dataclass
class AuthResult:
    status: Status
    frames: int = 0
    best_similarity: float = -1.0
    liveness_scores: list[float] = field(default_factory=list)
    window_liveness: float = -math.inf   # meilleure moyenne de vivant sur une fenêtre complète
    liveness_threshold: float = math.nan  # seuil effectivement appliqué
    skipped_pose: int = 0                 # images ignorées : tête trop tournée
    challenge: str = ""                   # direction demandée, si un défi a eu lieu
    camera_s: float = 0.0                 # temps passé à attendre la caméra
    compute_s: float = 0.0                # temps passé à analyser
    elapsed_s: float = 0.0
    # Images où un visage était visible mais écarté par le contrôle de qualité, par motif.
    rejected: dict = field(default_factory=dict)
    # Luminosité moyenne du visage (0 à 255) sur les images où il était visible.
    face_brightness: list = field(default_factory=list)
    # Défi : plus grande rotation et plus grand relief mesurés pendant le geste.
    turn_max: float = 0.0
    relief_max: float = 0.0
    # Mesures de recherche, image par image pendant le geste : (rotation, relief,
    # ressemblance à l'empreinte de face, ressemblance à l'empreinte du côté demandé).
    trace: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status is Status.SUCCESS

    @property
    def message(self) -> str:
        """Message pour l'utilisateur : précis quand l'image était inexploitable."""
        if self.status is Status.SPOOF and self.face_brightness \
                and float(np.median(self.face_brightness)) < DIM_FACE:
            # Refus maintenu ; le conseil évite d'accuser un vrai visage mal éclairé.
            return "visage peu éclairé : éclairez votre visage, puis réessayez"
        if self.status is Status.POOR_IMAGE and self.rejected:
            reason = max(self.rejected, key=self.rejected.get)
            return ADVICE.get(reason, f"{Status.POOR_IMAGE.value} ({reason})")
        return self.status.value


@dataclass
class Engine:
    cfg: Config
    detector: DetectorLike
    recognizer: RecognizerLike
    liveness: LivenessLike | None = None
    quality: Callable[[np.ndarray, Face], Quality] | None = None
    # Tirage de la direction du défi (aléatoire cryptographique ; remplaçable en test).
    choose: Callable[[tuple], str] = field(default=secrets.choice)
    _pose_templates: dict | None = field(default=None, init=False, repr=False, compare=False)

    def _quality(self, frame: np.ndarray, face: Face) -> Quality:
        if self.quality is not None:
            return self.quality(frame, face)
        return assess(frame, face, self.cfg.quality)

    # --- Authentification -----------------------------------------------------

    def _challenge(self, frames, templates: np.ndarray, ref_pts: np.ndarray, result: AuthResult,
                   should_abort, on_challenge, any_direction: bool = False,
                   direction: str | None = None, announce: bool = True) -> Status:
        """Défi adaptatif au risque : « tournez la tête vers votre gauche/droite », tiré
        au sort. Une vidéo préenregistrée ne peut pas deviner la direction ; une photo
        qu'on incline n'a pas de relief (parallaxe du nez, voir geometry.py) ; et le
        visage doit rester reconnu pendant le geste."""
        a, ec = self.cfg.auth, self.cfg.enroll
        if any_direction:
            # Écran qui n'affiche pas les consignes (connexion de KDE, SDDM) : un côté au
            # choix. Le relief bloque toujours une photo ; une vidéo n'est plus arrêtée
            # par le tirage au sort, seulement par la texture (docs/CONCEPTION.md).
            direction = "un côté"
            result.challenge = "libre"
        else:
            direction = direction or self.choose(("gauche", "droite"))
            result.challenge = direction
        if announce and on_challenge is not None:
            on_challenge(challenge_message(direction))
        sign = 1.0 if direction == "gauche" else -1.0
        ref = Pose.of(ref_pts)
        deadline = time.monotonic() + a.challenge_timeout_s
        good = wrong = 0
        for frame in frames:
            if should_abort is not None and should_abort():
                return Status.SKIPPED
            if time.monotonic() > deadline:
                break
            face = largest(self.detector.detect(frame))
            if face is None:
                continue
            pts = landmarks(face.raw)
            dy = Pose.of(pts).yaw - ref.yaw
            dy = abs(dy) if any_direction else dy * sign
            result.turn_max = max(result.turn_max, dy)
            result.relief_max = max(result.relief_max, parallax(ref_pts, pts))
            self._trace(result, frame, face, dy, parallax(ref_pts, pts),
                        None if any_direction else direction)
            # Mauvais sens : seulement s'il est net (1,5 fois l'angle demandé) et confirmé
            # sur deux images d'affilée. Un petit mouvement réflexe au moment où la
            # consigne s'affiche ne fait pas échouer (essai réel du 26/11), mais une
            # vidéo qui tourne de l'autre côté est toujours arrêtée.
            if dy < -1.5 * ec.yaw_delta:
                wrong += 1
                if wrong >= 2:
                    return Status.CHALLENGE_FAILED
                continue
            wrong = 0
            if dy < ec.yaw_delta:
                continue
            if best_similarity(self.recognizer.embed(frame, face), templates) < self.cfg.recognition.threshold:
                continue
            if parallax(ref_pts, pts) < ec.min_parallax:
                continue  # aucun relief : support plat
            good += 1
            if good >= 2:
                return Status.SUCCESS
        return Status.CHALLENGE_FAILED

    def _turn_already_done(self, turned, templates: np.ndarray, ref_pts: np.ndarray,
                           result: AuthResult, sign: float | None = None) -> bool:
        """Défi libre (écran sans consignes) : la tête a-t-elle déjà tourné, avec du relief
        et en restant reconnue, AVANT l'analyse de face ? Sans consigne à l'écran, la
        personne ne peut pas savoir à quel moment tourner (essai réel du 29/11)."""
        ec = self.cfg.enroll
        ref = Pose.of(ref_pts)
        good = 0
        for frame, face in turned:
            pts = landmarks(face.raw)
            dy = Pose.of(pts).yaw - ref.yaw
            dy, relief = (abs(dy) if sign is None else dy * sign), parallax(ref_pts, pts)
            self._trace(result, frame, face, dy, relief,
                        None if sign is None else ("gauche" if sign > 0 else "droite"))
            result.turn_max = max(result.turn_max, dy)
            result.relief_max = max(result.relief_max, relief)
            if dy < ec.yaw_delta or relief < ec.min_parallax:
                continue
            if best_similarity(self.recognizer.embed(frame, face), templates) < self.cfg.recognition.threshold:
                continue
            good += 1
            if good >= 2:
                return True
        return False

    def _trace(self, result: AuthResult, frame, face: Face, dy: float, relief: float,
               direction: str | None) -> None:
        """Mesures de recherche d'une image du geste (nombres seulement, jamais d'image)."""
        if dy < 0.05 or len(result.trace) >= 15:
            return
        poses = self._pose_templates or {}
        sf = ss = float("nan")
        if poses.get("face") is not None and direction in ("gauche", "droite"):
            emb = self.recognizer.embed(frame, face)
            sf, ss = best_similarity(emb, poses["face"]), best_similarity(emb, poses[direction])
        result.trace.append((round(dy, 3), round(relief, 3), round(sf, 3), round(ss, 3)))

    def _turned(self, face: Face, ref: Pose | None) -> bool:
        """Tête nettement tournée par rapport à la position de face de l'utilisateur."""
        p = Pose.of(landmarks(face.raw))
        a = self.cfg.auth
        if ref is not None:
            return abs(p.yaw - ref.yaw) > a.max_yaw or abs(p.pitch - ref.pitch) > a.max_pitch
        # Ancien enregistrement, sans position de référence : position de face
        # moyenne (tangage ~0,55), avec une tolérance doublée sur le tangage.
        return abs(p.yaw) > a.max_yaw or abs(p.pitch - self.NEUTRAL_PITCH) > 2 * a.max_pitch

    NEUTRAL_PITCH = 0.55

    def _analyze(self, frame: np.ndarray, face: Face, templates: np.ndarray, pool) -> tuple[float, float]:
        """Similarité et score de vivant. Les deux modèles tournent en parallèle :
        OpenCV et ONNX Runtime libèrent le verrou de Python pendant le calcul."""
        fut = pool.submit(self.liveness.score, frame, face) if pool is not None else None
        sim = best_similarity(self.recognizer.embed(frame, face), templates)
        live = fut.result() if fut is not None else float("nan")
        return sim, live

    def authenticate(self, frames: Iterable[np.ndarray], templates: np.ndarray,
                     liveness_threshold: float | None = None,
                     reference_pose: tuple[float, float] | None = None,
                     should_abort: Callable[[], bool] | None = None,
                     on_challenge: Callable[[str], None] | None = None,
                     any_direction: bool = False,
                     pose_templates: dict | None = None) -> AuthResult:
        """Accepte quand `window_frames` images CONSÉCUTIVES montrent chacune un visage
        de qualité, reconnu comme le bon, ET que la moyenne de leurs scores de vivant
        dépasse le seuil.

        Pourquoi une moyenne : sur une webcam ordinaire, le score de vivant d'un vrai
        visage varie beaucoup d'une image à l'autre, et une photo produit parfois une
        image isolée « vivante ». En moyenne sur la fenêtre, les deux populations sont
        nettement séparées (voir docs/CALIBRATION.md). L'identité, elle, est exigée
        sur chaque image : une image non reconnue remet la fenêtre à zéro.

        Tête nettement tournée : l'image est ignorée (fenêtre remise à zéro), car le
        modèle de vivant, entraîné surtout sur des visages de face, y juge à tort un
        vrai visage comme une photo. Un attaquant n'y gagne rien : une image ignorée
        ne compte jamais pour accepter."""
        rc, lc, k = self.cfg.recognition, self.cfg.liveness, self.cfg.auth.window_frames
        # Empreintes par pose (face, gauche, droite) : mesures de recherche du geste. Le
        # service ne lance qu'une vérification à la fois (verrou de la caméra).
        self._pose_templates = pose_templates
        # Seuil personnel (calibration à l'enrôlement), toujours ramené entre les bornes.
        live_t = lc.threshold if liveness_threshold is None else float(np.clip(liveness_threshold, lc.floor, lc.ceiling))
        result_threshold = live_t
        use_live = lc.enabled and self.liveness is not None
        start = time.monotonic()
        result = AuthResult(Status.NO_FACE)
        if templates.size == 0:
            result.status = Status.NOT_ENROLLED
            return result
        window: deque[float] = deque(maxlen=k)
        turned: deque = deque(maxlen=20)   # images tête tournée, en mémoire (geste anticipé)
        # Geste demandé dès l'apparition du visage (défi systématique) : voir plus bas.
        early = bool(use_live and lc.challenge and lc.challenge_always and on_challenge is not None)
        announced, early_dir = False, None
        seen_match = full_window_spoof = False
        pool = ThreadPoolExecutor(max_workers=1) if use_live else None
        ref_pose = Pose(*reference_pose) if reference_pose else None
        t_last = time.monotonic()
        try:
            a = self.cfg.auth
            frames = iter(frames)  # la phase de défi reprend le même flux d'images
            last_face_t = start  # dernier instant où un visage était visible
            challenge_ref = None   # points du visage de face, si un défi est nécessaire
            gray_pts = None        # dernière fenêtre en zone grise sous le seuil
            last_pts = None
            dark_since: float | None = None
            for frame in frames:
                t_frame = time.monotonic()
                result.camera_s += t_frame - t_last
                t_last = t_frame
                result.frames += 1
                # Abandons anticipés : le mot de passe doit arriver vite quand le visage
                # ne peut visiblement pas réussir (demande de l'utilisateur, noir, absence).
                if should_abort is not None and should_abort():
                    result.status = Status.SKIPPED
                    break
                if t_frame - start > a.timeout_s:
                    break
                face = largest(self.detector.detect(frame))
                if face is not None and isinstance(frame, np.ndarray):
                    x, y, w, h = face.box
                    roi = frame[max(y, 0):y + h, max(x, 0):x + w]
                    if roi.size:
                        result.face_brightness.append(float(roi[::4, ::4].mean()))
                quality = self._quality(frame, face) if face is not None else None
                dark = (quality is not None and quality.reason == "image trop sombre") or (
                    face is None and _brightness(frame) is not None and _brightness(frame) < self.cfg.quality.min_brightness)
                dark_since = (dark_since or t_frame) if dark else None
                if dark_since is not None and t_frame - dark_since >= a.give_up_dark_s:
                    result.status = Status.TOO_DARK
                    break
                if face is not None:
                    last_face_t = t_frame
                    if early and not announced:
                        # Consigne dès que le visage apparaît : la personne tourne la
                        # tête pendant l'analyse, au lieu d'attendre la fin de celle-ci.
                        early_dir = None if any_direction else self.choose(("gauche", "droite"))
                        on_challenge(challenge_message(early_dir or "un côté"))
                        announced = True
                elif t_frame - last_face_t >= a.give_up_no_face_s:
                    # Personne devant la caméra depuis give_up_no_face_s (dès le début,
                    # ou après le départ d'un visage) : inutile d'attendre la fin du délai.
                    # Le statut final reste établi plus bas sur ce qui a été vu (un
                    # imposteur parti tôt compte toujours comme un échec).
                    result.status = Status.NO_FACE
                    break
                if face is not None and not quality.ok:
                    result.rejected[quality.reason] = result.rejected.get(quality.reason, 0) + 1
                if face is None or not quality.ok:
                    # Pendant le geste demandé, une image floue, tournée ou sans visage
                    # est attendue : on la met de côté sans repartir de zéro (essai réel
                    # du 30/11, 8 images/s dans la pénombre). Une autre personne, elle,
                    # remet toujours la fenêtre à zéro (similarité, plus bas).
                    if not announced:
                        window.clear()
                    result.compute_s += time.monotonic() - t_frame
                    t_last = time.monotonic()
                    continue
                if self._turned(face, ref_pose):
                    result.skipped_pose += 1
                    if any_direction or announced:
                        turned.append((frame, face))   # en mémoire seulement
                    if not announced:
                        window.clear()
                    result.compute_s += time.monotonic() - t_frame
                    t_last = time.monotonic()
                    continue
                sim, live = self._analyze(frame, face, templates, pool)
                result.compute_s += time.monotonic() - t_frame
                t_last = time.monotonic()
                result.best_similarity = max(result.best_similarity, sim)
                if sim < rc.threshold:
                    window.clear()
                    continue
                seen_match = True
                if use_live:
                    result.liveness_scores.append(live)
                window.append(live)
                last_pts = landmarks(face.raw)
                if len(window) < k:
                    continue
                mean = float(np.mean(window)) if use_live else float("inf")
                result.window_liveness = max(result.window_liveness, mean)
                can_challenge = use_live and lc.challenge and on_challenge is not None
                if mean >= live_t:
                    if can_challenge and (lc.challenge_always or mean < live_t + lc.challenge_margin):
                        # Réussite « limite » : on demande un geste imprévisible avant
                        # d'accepter (voir _challenge).
                        challenge_ref = last_pts
                    else:
                        result.status = Status.SUCCESS
                    break
                if can_challenge and mean >= max(live_t - lc.challenge_low_margin, lc.challenge_floor):
                    # Zone grise SOUS le seuil (éclairage difficile, caméra froide…) : plutôt
                    # que de conclure à une usurpation, on laisse d'abord le temps à une
                    # fenêtre de passer franchement, puis on propose le défi.
                    gray_pts = last_pts
                    if t_frame - start >= a.challenge_after_s:
                        challenge_ref = gray_pts
                        break
                    continue
                full_window_spoof = True
            if challenge_ref is None and gray_pts is not None and result.status is not Status.SKIPPED \
                    and result.status is not Status.TOO_DARK and result.status is not Status.NO_FACE:
                challenge_ref = gray_pts
            if challenge_ref is not None:
                sign = None if any_direction else (1.0 if early_dir == "gauche" else -1.0)
                if (any_direction or announced) and \
                        self._turn_already_done(turned, templates, challenge_ref, result, sign):
                    result.challenge = "libre" if any_direction else early_dir
                    result.status = Status.SUCCESS
                else:
                    result.status = self._challenge(frames, templates, challenge_ref, result,
                                                    should_abort, on_challenge, any_direction,
                                                    direction=early_dir, announce=not announced)
        finally:
            self._pose_templates = None
            if pool is not None:
                pool.shutdown(wait=True)
        if result.status not in (Status.SUCCESS, Status.SKIPPED, Status.TOO_DARK, Status.CHALLENGE_FAILED):
            partial = result.liveness_scores
            if full_window_spoof or (len(partial) >= 3 and float(np.mean(partial)) < live_t):
                # Pas de fenêtre complète, mais les images reconnues étaient nettement
                # « non vivantes » : on le dit, plutôt que d'annoncer un simple délai.
                result.status = Status.SPOOF
            elif seen_match:
                result.status = Status.TIMEOUT
            elif result.best_similarity > -1.0:
                # Un visage de face a été analysé et n'est pas le bon : c'est un échec
                # (compté pour le verrouillage), même si d'autres images étaient tournées.
                result.status = Status.NO_MATCH
            elif result.skipped_pose:
                result.status = Status.TURNED
            elif result.rejected:
                # Un visage était là, mais aucune image n'a pu être analysée : dire
                # pourquoi (trop loin, flou…) plutôt qu'« aucun visage détecté ».
                result.status = Status.POOR_IMAGE
        result.liveness_threshold = result_threshold
        result.elapsed_s = time.monotonic() - start
        return result
