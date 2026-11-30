# Historique des versions

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
numérotation [SemVer](https://semver.org/lang/fr/).

## [0.3.2] — 2026-11-30

### Corrigé
- **« Éclairage insuffisant » sous un éclairage normal de salon.** Le visage mesurait 33
  à 41 et le seuil était à 40, alors que le modèle de vivant y restait fiable
  (docs/CALIBRATION.md). Le seuil passe à **25**, et Sentinel attend **2 s** au lieu
  d'une avant de conclure au noir, le temps que la webcam règle son exposition.
### Changé
- **Vérification plus rapide** : la consigne de mouvement de tête est donnée dès que le
  visage apparaît, et le geste fait pendant l'analyse compte. Avant, Sentinel analysait
  d'abord le visage de face, puis affichait la consigne et attendait le geste. Côté tiré
  au sort et contrôle du relief inchangés.
  Pendant le geste, les images tournées ou floues ne remettent plus l'analyse à zéro :
  dans la pénombre, la webcam ne livre qu'environ 8 images par seconde. L'analyse porte
  sur 8 images au lieu de 10.
- Consigne raccourcie : « tournez la tête vers la gauche ».
- Netteté rapportée à la luminosité : dans la pénombre, des images nettes étaient
  rejetées comme « floues » (14 à 30 sur 34 dans un salon).
- Journal : mesures du geste image par image (rotation, relief, ressemblance aux
  empreintes de face et du côté demandé), pour la recherche (nombres seulement).
- Journal : temps d'attente de la caméra et temps de calcul de chaque vérification.

- Page finale de l'assistant : elle précise que Sentinel indique le côté vers lequel
  tourner la tête.

## [0.3.1] — 2026-11-30 — paquet retiré, remplacé par la 0.3.2

### Changé
- **Messages relus pour un ton professionnel**, à l'écran de connexion, dans le
  terminal et dans l'assistant :
  - ils sont neutres : « visage réel non confirmé » remplace « usurpation suspectée » ;
  - ils évitent le jargon : plus de « défi » ni d'« enrôlement » ;
  - leur forme est cohérente ;
  - chaque refus indique quoi faire ensuite.
- Après une reconnaissance réussie, un message dit ce qui suit : « visage reconnu,
  ouverture de la session… » ou « visage reconnu, déverrouillage… ». L'ouverture de
  la session prend quelques secondes, et sans ce message on croyait que rien ne se
  passait.
- La page finale de l'assistant rappelle le mouvement de tête demandé à chaque
  vérification.

### Ajouté
- **Connexion au démarrage par le visage sous KDE (SDDM).** L'écran de connexion de KDE
  n'affiche pas les consignes de Sentinel : SDDM 0.19 ne les transmet pas, et le thème
  Breeze ne les affiche pas. Le défi y accepte donc un mouvement de tête **d'un côté au
  choix** : une photo reste refusée (relief), mais une vidéo n'est plus arrêtée que par
  la texture. Les trousseaux présents (KWallet, trousseau GNOME) reçoivent le mot de
  passe conservé. L'assistant affiche un mode d'emploi dès que l'option est cochée.
  Après un échec du visage, le mot de passe tapé est vérifié aussitôt (pause de 30 s).
  Sans consigne à l'écran, on ne peut pas savoir quand tourner la tête : le geste compte
  qu'il soit fait avant ou après l'analyse de face (essai réel du 29/11 : deux échecs,
  la tête avait tourné trop tôt). Journal : amplitude du geste et relief mesurés.
  Quand on coche l'option sous KDE, une fenêtre explique la marche à suivre (Entrée,
  voyant de la caméra, léger mouvement de tête, quelques secondes d'attente) ; « Annuler »
  décoche l'option. Essai réel réussi le 30/11 (SDDM, Kali).

## [0.3.0] — 2026-11-28 — paquet retiré, remplacé par la 0.3.1

### Sécurité
- **Faille corrigée : une photo sur téléphone pouvait déverrouiller `sudo`.** Constatée
  le 28/11/2026 sur matériel réel. Photo affichée écran au maximum, à 20-30 cm : le
  modèle de texture lui a donné +1,8 (vrai visage : +2,4), et la photo a été acceptée
  2 fois sur 3. Corrections :
  - **défi systématique** : tourner la tête dans une direction tirée au sort, avec
    contrôle du relief, à chaque vérification. Une photo est plate et ne peut pas le
    relever ;
  - taille minimale du visage portée à 110 px (la photo mesurait 73 px) ;
  - test reproduisant l'attaque.

### Ajouté
- **Écran de verrouillage de KDE Plasma.** Plasma 6 : essayé avec succès sur un vrai PC
  (Plasma 6.7, déverrouillage en 0,8 à 1 s). Plasma 5 : en essai.
  - Plasma 5 (Kubuntu 22.04) : l'écran de verrouillage utilise le service PAM `kde`, que
    la distribution ne fournit pas (PAM applique alors `other`). Sentinel le crée comme
    copie exacte de `other`, puis le supprime à la désactivation (retour d'un testeur).
  - Plasma 5 : après un échec du visage, celui-ci est mis en pause 30 s sur cet écran,
    pour que le mot de passe tapé ensuite soit vérifié immédiatement. L'écran de
    Plasma 5 ne transmet le mot de passe qu'une fois : on ne peut pas savoir à l'avance
    s'il a été tapé.
  - Écran de connexion de KDE (SDDM) : ajout de la seule ligne « mot de passe
    correct », jamais du visage. Sans elle, après un démarrage par SDDM, le visage était
    refusé (« mot de passe requis ») jusqu'au premier mot de passe saisi ailleurs.
- **Seuil personnel calibré dans les conditions réelles** : la vérification de
  l'assistant se fait sans écran blanc, et le seuil retenu est le plus bas des deux,
  sans jamais passer sous le plancher validé (−2,0). Avec l'écran blanc, le seuil d'un
  testeur valait −1,26, trop strict pour son éclairage habituel (docs/CALIBRATION.md).
- Assistant fermé pendant une réponse d'erreur : plus de trace d'erreur dans le journal.
- Refus « usurpation » avec un visage peu éclairé : le message conseille d'allumer une
  lumière face à soi. Le refus est maintenu.
- Journal : luminosité médiane du visage (`lumière_visage=`), pour distinguer un
  éclairage insuffisant d'une vraie tentative d'usurpation.
  - Plasma 6 : le visage prend place dans la pile parallèle `kde-fingerprint`, juste
    avant l'empreinte digitale. Il se lance dès l'affichage de l'écran, et la pile du
    mot de passe reste intacte et disponible à tout moment.
  - Plasma 5 : le visage passe avant le mot de passe dans la pile `kde`.
  - Une disposition KDE inattendue est ignorée, sans rien bloquer.
  - Assistant : l'écran de verrouillage est proposé sous KDE Plasma ; la connexion au
    démarrage (SDDM) viendra ensuite.
- **Retour d'Ubuntu 22.04 et Debian 12, pour tous les bureaux.** Le paquet est fabriqué
  sur Ubuntu 22.04. Sous GNOME 42 à 44, tout fonctionne, mais le champ du mot de passe
  reste affiché pendant la vérification, ce que l'assistant signale. Ubuntu 20.04 et
  Debian 11 sont refusés.
- Guide : comment choisir son bureau à la connexion quand plusieurs sont installés.
- `scripts/diagnostic-bureau.sh` : diagnostic en lecture seule du bureau et de ses
  fichiers PAM, pour préparer la prise en charge d'un nouveau bureau.

## [0.2.5] — 2026-11-27 — ⚠️ paquet retiré (faille : photo sur téléphone acceptée)

### Corrigé
- **Installer Sentinel sur un PC sans GNOME tirait GNOME Shell et GDM.** Signalé sous
  Kubuntu (KDE Plasma) : le paquet recommandait `gnome-shell`, et `apt` installe les
  recommandations par défaut, soit 853 paquets au lieu de 155, écran de connexion de
  GNOME compris. La recommandation est retirée, et le test du paquet vérifie qu'aucun
  bureau ni écran de connexion n'est installé.
- Assistant, sur un autre bureau que GNOME : le message nomme le bureau (« Pas encore
  disponible avec KDE Plasma ») et précise qu'aucune installation supplémentaire n'est
  nécessaire. L'ancien texte laissait croire qu'il fallait installer GNOME.

### Changé
- **Message précis quand le visage est vu mais inexploitable.** Avant, l'utilisateur
  lisait « aucun visage détecté » alors que la caméra le voyait. Il lit désormais le
  motif et un conseil : « visage trop loin : rapprochez-vous de la caméra », « image
  floue : restez immobile un instant », etc. Le journal compte les images écartées par
  motif (`rejets=`). Observé sur un vrai PC le 27/11 : 34 images en 4 s, aucune analysée.

## [0.2.4] — 2026-11-27 — paquet retiré, remplacé par la 0.2.5

### Corrigé
- **Clé non placée dans la puce TPM lors d'une première installation.** Observé sur un
  vrai PC : la TPM a mis 4,2 s à ouvrir la clé, et le contrôle, lancé trop tôt, a annulé
  la protection. La clé restait dans un fichier réservé à root, sans aucune perte. Le
  contrôle attend désormais que le service réponde (jusqu'à 60 s), et s'arrête tout de
  suite si le service échoue.

## [0.2.3] — 2026-11-27 — paquet retiré, remplacé par la 0.2.4

### Ajouté
- **Licence PolyForm Noncommercial 1.0.0** : usage gratuit à titre personnel, pour la
  recherche, l'enseignement et les organismes sans but lucratif ; usage commercial sous
  licence de l'auteur. Le texte de la licence est installé avec le paquet
  (`/usr/share/doc/sentinel/copyright`).

### Changé
- **Un seul mot de passe dans l'assistant.** Le paquet branche Sentinel dans PAM à
  l'installation. C'est sans effet tant qu'un compte n'a ni visage enregistré ni usage
  choisi, et chaque utilisateur active ses usages avec son seul mot de passe. La fenêtre
  de mot de passe administrateur n'apparaît plus que si un administrateur a désactivé
  Sentinel pour tout le PC (`sentinel-pam sync --sudo off --screen off`, choix conservé
  lors des mises à jour).

### Corrigé
- La purge efface aussi les copies des fichiers PAM d'origine (`/etc/pam.d/*.sentinel-backup`),
  sauf si un fichier contient encore une ligne de Sentinel.

## [0.2.2] — 2026-11-27 — paquet retiré (publié sans licence), remplacé par la 0.2.3

### Changé
- **Un seul paquet `.deb`**, réservé aux distributions livrées avec GNOME 45 ou plus
  récent : Ubuntu 24.04+, Debian 13+, Kali. Le paquet embarque son propre Python
  (python-build-standalone 3.12, épinglé par SHA-256) et ne dépend plus du Python de la
  distribution. `apt` refuse l'installation sur Ubuntu 22.04, Debian 12 et les versions
  plus anciennes (`libc6 >= 2.39`, `Breaks: gnome-shell (<< 45)`).
- Plusieurs webcams : Sentinel les essaie dans l'ordre (celle de l'enrôlement d'abord,
  les caméras infrarouges en dernier) et passe une webcam en panne ou muette.
- Abandon après 1,5 s sans visage d'affilée, y compris quand un visage s'en va. Un
  imposteur qui se retire tôt reste compté comme un échec.
- Assistant : les options d'écran sont grisées et expliquées sans écran de connexion
  GNOME (KDE, Xfce, Cinnamon).

### Ajouté
- `sentinel campagne` : campagne de tests à plusieurs personnes et webcams (BPCER, APCER
  par type d'attaque, FAR, par groupe et par webcam), protocole `docs/CAMPAGNE.md`,
  formulaire `docs/CONSENTEMENT.md`.
- Journal : tentatives refusées et verrouillages au niveau avertissement
  (`journalctl -u sentineld -p warning`).
- `scripts/check-gnome-compat.sh` : contrôle d'une nouvelle version de GNOME Shell
  (`docs/MAINTENANCE.md`).
- Tests :
  - IA réellement exécutée dans chaque paquet ;
  - mise à jour du paquet ;
  - 14 cas de secours par mot de passe ;
  - module PAM supprimé mais ligne restée ;
  - deux comptes sur le même PC ;
  - systemd trop ancien.
- Documentation : guide d'installation, rapport technique, maintenance, contribution,
  sécurité, citation.

## [0.2.1] — 2026-11-27 (non publiée)

### Corrigé
- **Perte de la clé de chiffrement à la réinstallation.** Installer le paquet après une
  désinstallation qui conservait les données pouvait faire créer une nouvelle clé par le
  service, puis la sceller à la place de la bonne : le visage enregistré devenait
  illisible. Désormais :
  - aucune clé n'est créée là où des gabarits ou un coffre existent ;
  - la clé du coffre n'est jamais remplacée ;
  - chaque changement est vérifié avant tout effacement ;
  - un gabarit illisible est signalé dans l'assistant, qui propose de réenregistrer
    le visage.

## [0.2.0] — 2026-11-27 — ⚠️ paquet retiré (perte de clé à la réinstallation)

### Ajouté
- Paquets `.deb` par distribution, activation depuis l'assistant par la fenêtre
  d'administration (pkexec), sans terminal.
- Clé de chiffrement confiée au coffre de systemd, scellée dans la puce TPM 2.0 quand
  elle est présente.
- Connexion au démarrage par le visage (option), avec ouverture du trousseau GNOME.
- Extension GNOME : champ du mot de passe masqué pendant la vérification, bouton clé
  « Utiliser le mot de passe », aux écrans de connexion et de verrouillage.
- Défi adaptatif au risque : tourner la tête dans une direction tirée au sort.

## [0.1.0] — 2026-11-25 (non publiée)

### Ajouté
- Moteur : détection YuNet, empreinte SFace, vivant MiniFASNet, décision sur la moyenne
  de 10 images calibrée sur du matériel réel.
- Enrôlement guidé en 5 poses avec contrôle du relief 3D et calibration bornée.
- Service `sentineld` isolé, module PAM en C, `sudo` et écran de verrouillage.
- Assistant graphique GTK4 / libadwaita.

[0.3.2]: https://github.com/Tiburce-kay/sentinel/releases/tag/v0.3.2
[0.3.1]: https://github.com/Tiburce-kay/sentinel/tree/v0.3.1
[0.3.0]: https://github.com/Tiburce-kay/sentinel/tree/v0.3.0
[0.2.5]: https://github.com/Tiburce-kay/sentinel/tree/v0.2.5
[0.2.4]: https://github.com/Tiburce-kay/sentinel/tree/v0.2.4
[0.2.3]: https://github.com/Tiburce-kay/sentinel/tree/v0.2.3
[0.2.2]: https://github.com/Tiburce-kay/sentinel/tree/v0.2.2
[0.2.0]: https://github.com/Tiburce-kay/sentinel/tree/v0.2.0
