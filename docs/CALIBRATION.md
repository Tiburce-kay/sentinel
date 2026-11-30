# Calibration sur matériel réel

Mesures du 25/11/2026 sur un ThinkPad T570 (webcam intégrée 04f2:b5ab, 640×480,
sans infrarouge), avec `sentinel calibrate`. Seuls des nombres sont enregistrés,
jamais d'image.

## Données

| Étiquette | Séances | Images exploitables | Score de vivant (p5 / médiane / p95) | Similarité (min – max) |
|---|---|---|---|---|
| `reel` (utilisateur, éclairage normal) | 1 | 72 | −3,02 / 0,51 / 3,41 | 0,81 – 0,91 |
| `reel` (pénombre) | 1 | 0 / 118 | — (trop sombre) | — |
| `autre` (autre personne) | 1 | 33 | −2,03 / 0,48 / 1,71 | 0,15 – 0,32 |
| `photo-ecran` (photo sur téléphone) | 3 | 324 | −9,38 / −6,70 / −4,01 | 0,33 – 0,82 |
| `video` (vidéo sur téléphone) | 1 | 6 | −6,70 / −5,12 / −2,56 | 0,50 – 0,65 |

## Constats

1. **La reconnaissance sépare parfaitement** l'utilisateur (≥ 0,81) d'une autre
   personne (≤ 0,32). Le seuil de 0,50 laisse une large marge des deux côtés.
2. **Le score de vivant d'un vrai visage est très bruité image par image** (de −3,9 à
   +9,0). Avec la règle initiale (3 images consécutives, chacune ≥ 0,5), l'utilisateur
   n'était accepté que dans **8,6 %** des fenêtres : inutilisable.
3. **Une photo produit parfois une image isolée « vivante »** (jusqu'à +1,11). Une règle
   image par image devait donc choisir entre refuser l'utilisateur et laisser passer
   des images de photo.
4. **En moyenne sur plusieurs images, les deux populations se séparent nettement.**

## Choix de la règle

Simulation sur les séquences enregistrées (fenêtres glissantes ; pour les attaques,
on suppose que l'attaquant satisfait le contrôle de qualité : cas le plus défavorable) :

| Fenêtre | Agrégat | Seuil | Utilisateur accepté | Attaques acceptées | Pire fenêtre d'attaque |
|---|---|---|---|---|---|
| 3 images | chaque image ≥ seuil | 0,5 | 8,6 % | 0 % | — |
| 5 | moyenne | −1,0 | 82,4 % | **0,1 %** | −0,92 |
| 8 | moyenne | −1,0 | 84,6 % | 0 % | −2,13 |
| **10** | **moyenne** | **−1,0** | **87,3 %** | **0 %** | **−3,45** |
| 10 | moyenne | −1,5 | 96,8 % | 0 % | −3,45 |

**Retenu : 10 images consécutives, chacune reconnue, moyenne de vivant ≥ −1,0.**
Marge de 2,45 sous le seuil pour la pire fenêtre d'attaque observée. Le seuil −1,5,
plus confortable, réduirait cette marge : il ne sera envisagé qu'avec la deuxième
couche de détection du vivant (défi actif).

Le taux d'acceptation par fenêtre sous-estime le confort réel : pendant une
tentative de 4 s, la fenêtre glisse et il suffit qu'une seule soit acceptée.

## Performances

Mesurées sur Intel Core i5-6300U :

| Étape | Avant | Après |
|---|---|---|
| Détection (YuNet) | 148 ms (640×480) | 25 ms (image réduite à 320 px) |
| Empreinte (SFace) | 127 ms | 127 ms, en parallèle du vivant |
| Vivant (MiniFASNet INT8) | 78 ms | ~45 ms |
| **Total par image** | **~350 ms (2,8 im/s)** | **~150 ms (~6 im/s)** |

La version FP32 du modèle de vivant est plus rapide (26 ms) mais donne des scores
différents : elle invaliderait cette calibration. Elle n'est pas retenue pour l'instant.

## Limites de ces mesures

- Un seul utilisateur, une seule séance bien éclairée, un seul téléphone pour les
  attaques : à élargir avant toute conclusion générale.
- Aucune photo imprimée testée.
- La vidéo n'a été détectée comme visage que sur 18 images sur 225 : l'attaque doit
  être refaite plus près.
- **En pénombre, aucune image n'est exploitable** : l'éclairage par l'écran est prévu.

## Calibration automatique à l'enrôlement (mise à jour du 25/11/2026)

Deux enrôlements réels avec l'assistant graphique :

| Essai | Relief | Vivant (médiane / 10e centile) | Seuil personnel calculé |
|---|---|---|---|
| 1 (éclairage de la pièce) | 0,152 | +2,66 / +0,01 | −0,49 |
| 2 (écran blanc plein écran) | 0,101 | +2,68 / +0,64 | +0,14 |

**Constat :** l'enrôlement se fait en conditions idéales (de face, bien éclairé, écran
blanc), qui gonflent les scores. Un seuil personnel plus strict que le seuil validé
(−1,0) refuse ensuite l'utilisateur dans les conditions ordinaires : vérification en
3,5 s sur un maximum de 4 s, et, d'après la séance en éclairage normal, une grande part
des fenêtres refusées avec un seuil de +0,14.

**Règle retenue :** le seuil personnel est `10e centile − 0,5`, borné entre le plancher
(−2,0) et le **seuil validé (−1,0)**. La calibration n'assouplit que pour les webcams
qui donnent des scores bas ; elle ne durcit jamais.

Angles mesurés lors de l'essai 2 (écart à la position de face) : gauche +0,149,
droite −0,223, haut −0,083, bas +0,134 (lacet, puis tangage). Les quatre directions sont
reconnues dans le bon sens ; le seuil de tangage passe de 0,08 à 0,06, « haut » ayant
été atteint de justesse.

## Essais d'usage réel (25/11/2026, soir)

Après le réenrôlement (position de face mémorisée), `sentinel test` en conditions
ordinaires (terminal, sans écran blanc) :

| Situation | Essais | Résultat |
|---|---|---|
| Utilisateur de face, y compris grimaces | 9 | 9 succès, 1,15 à 1,44 s (2,56 s au premier essai, processeur « froid ») ; similarité min. 0,69 |
| Utilisateur, tête tournée en permanence | 4 | « tête trop tournée » ou délai ; aucune fausse « usurpation » |
| Autre personne | 4 | 4 refus ; similarité 0,16 à 0,23 |

Calcul : ~120 ms par image de face sur i5-6300U ; la caméra n'attend presque jamais.
Les lenteurs observées plus tôt (3,3 à 3,8 s) venaient d'un processeur occupé (vidéo).

## Deuxième utilisateur, autre webcam (27-28/11/2026)

Premier testeur extérieur : ThinkPad sous Kubuntu 22.04 (KDE Plasma 5.24), webcam
intégrée. Enregistrement fait avec l'assistant, sous écran blanc. Seuil personnel
calculé : −1,26. Données issues du journal du service : aucune image.

| Moment | Essais | Similarité | Meilleure fenêtre de vivant | Lumière du visage (0-255) | Résultat |
|---|---|---|---|---|---|
| Soir (22h39-22h41) | 6 | 0,62 – 0,70 | −2,99 à −2,16 | non mesurée | 4 « usurpation », 1 défi échoué, 1 succès après défi |
| Jour (13h02-13h03) | 4 | 0,73 – 0,77 | −2,79 à −1,73 | 59 – 69 | 3 « usurpation », 1 défi échoué |
| Jour (13h10) | 1 | 0,69 | −1,57 | 79 | succès après défi |

**Constats :**
1. **La reconnaissance tient** (similarité ≥ 0,62, contre ≤ 0,32 pour d'autres personnes
   chez le premier utilisateur).
2. **Le score de vivant de ce vrai visage est nettement plus bas** que chez le premier
   utilisateur, et suit la **lumière du visage** : 59-69 donne des refus, 79 un succès.
   Même en plein jour, le visage reste sombre. Hypothèse : la webcam règle son exposition
   sur toute l'image, avec une source de lumière derrière la personne. Un biais du
   modèle selon les visages n'est pas exclu, et la campagne devra le mesurer.
3. **L'écran blanc de l'enregistrement surestime les scores** : le seuil personnel
   (−1,26) était plus strict que les conditions réelles ne le permettaient.

**Mesures prises (0.3.0) :** la vérification de l'assistant se fait sans écran blanc,
et le seuil personnel en tient compte (−2,0 au plus bas, plancher inchangé) ; conseil
d'éclairage quand le visage est sombre ; luminosité du visage au journal. Sous ce
nouveau seuil, 6 des 11 essais ci-dessus passeraient par un défi (4 avec l'ancien) et
5 resteraient refusés : l'amélioration est réelle mais modeste. Le levier principal reste
la lumière du visage.

**À étudier :** compensation de contre-jour de la webcam (réglage UVC « backlight
compensation ») ou normalisation de la luminosité du visage, à valider d'abord contre
des photos et vidéos d'attaque avant toute mise en service.

## Attaque par photo et défi systématique (28/11/2026)

Mesures avec `scripts/mesure_lumiere.py` (nombres seulement), même PC :

| Présentation | Images | Largeur du visage | Lumière | Fenêtre de vivant (min / méd / max) |
|---|---|---|---|---|
| Utilisateur, lumière de face | 234 | — | 118 | +0,65 / +2,38 / +3,65 |
| Utilisateur, pénombre | 230 | 189 px | 49 | +0,84 / +1,75 / +3,16 |
| Photo sur téléphone, écran au maximum, tête de l'utilisateur hors champ | 233 | 73 px | 194 | −2,22 / −0,60 / **+1,48** |
| Photo, écran au minimum | 24 | — | 77 | −6,39 / −5,78 / −5,02 |
| Vidéo sur téléphone | 107 | — | 113 | −8,07 / −6,67 / −0,60 |

Avec `sudo`, la photo (écran au maximum) a été acceptée 2 fois sur 3, avec des fenêtres de
+1,77 et +1,86. **La texture seule ne sépare pas une photo lumineuse d'un vrai visage**
sur cette webcam. Correction : défi à chaque vérification, et visage d'au moins 110 px.
Analyse et vérification : docs/RAPPORT.md, section 5.6.

Éclaircir le visage avant l'analyse (correction gamma vers 110/255) n'apporte rien de
décisif : il baisse le vrai visage en pénombre (+1,75 → +0,37) et monte la photo (+1,48 →
+2,67 au maximum). Cette piste est abandonnée.

## Éclairage d'un salon le soir (30/11/2026)

Avec la 0.3.1, sous la lampe d'un salon, `sudo` répondait « éclairage insuffisant » 6 fois
sur 7 : le visage mesurait 33 à 41, sous le seuil de qualité (40), et Sentinel
abandonnait après 1 s. Mesure dans ces conditions (`scripts/mesure_lumiere.py`) :

| Présentation | Images | Lumière du visage | Fenêtre de vivant (min / méd / max) |
|---|---|---|---|
| Utilisateur, lampe du salon | 345 | 34 | −0,79 / +1,19 / +2,35 |

Toutes les fenêtres sont au-dessus du plancher (−2,0) : **le modèle reste fiable**, c'est
le contrôle de luminosité qui rejetait à tort. Réglages (0.3.2) : luminosité minimale
**25** (au lieu de 40) ; abandon dans le noir après **2 s** (au lieu de 1 s), le temps que
la webcam règle son exposition. Sécurité inchangée : le geste avec contrôle du relief
reste exigé.

## Mesures du geste image par image (30/11/2026, version de mesure)

Pour chaque image du geste, le journal note : rotation mesurée, relief, ressemblance à
l'empreinte de face, ressemblance à l'empreinte du côté demandé.

| Présentation | Rotation | Relief | Ressemblance (face / côté) |
|---|---|---|---|
| Vrai visage (≈25 images, salon, lumière 34-41) | 0,05 – 0,59 | ≈ rotation (rapport 1,0 à 1,15) | **0,49 – 0,78** ; en général « côté » > « face » quand la tête tourne nettement |
| Photo sur téléphone, tournée (4 images, écran au maximum) | 0,07 – 0,17 | 0,11 – 0,20, **≈ rotation lui aussi** | **0,28 – 0,44** |

**Constat important.** Le détecteur de points du visage (YuNet) est un réseau entraîné
sur de vraies têtes : sur une photo tournée, il place le nez **comme sur une tête en 3D**.
Le relief mesuré imite alors celui d'une vraie tête, dépassant les seuils (0,17 de
rotation et 0,20 de relief pour une photo). La démonstration par le calcul du RAPPORT
(§5.6) supposait des points fidèles à la géométrie : elle ne vaut pas en pratique.
**La photo a été arrêtée par l'identité pendant le geste** : déformée par la rotation, elle
ne ressemble plus qu'à 0,28-0,44 à l'utilisateur, sous le seuil de 0,50, alors que son
vrai visage tourné reste au-dessus de 0,49 à 0,78.

**Conséquence.** Contre une photo, la protection effective est l'identité pendant le geste,
avec une marge réelle mais modeste. Un attaquant préparé, disposant de photos de
l'utilisateur de profil, pourrait la contourner. C'est la limite connue d'une webcam sans
infrarouge. Pistes : détecter un écran (visage bien plus lumineux que son entourage),
analyser la continuité du mouvement, prendre en charge les caméras infrarouges.

**Fiabilité.** Dans la pénombre, 14 à 30 images sur 34 étaient rejetées comme « floues »
alors qu'elles étaient nettes : la variance du laplacien baisse comme le carré du
contraste. La netteté est désormais rapportée à la luminosité (0.3.2).
