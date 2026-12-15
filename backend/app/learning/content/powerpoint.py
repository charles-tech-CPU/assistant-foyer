"""PowerPoint (version francaise) : quiz du debutant a l'expert."""

from app.learning.catalog import mcq_quiz, office_subject

SUBJECT = office_subject(
    "powerpoint",
    "PowerPoint",
    "📽️",
    "Présentations : des premières diapositives au mode Présentateur et à la Morphose.",
    [
        [
            mcq_quiz(
                "ppt-diapositives",
                "Les diapositives",
                "Créer, organiser et lancer une présentation.",
                [
                    (
                        "Pour ajouter une diapositive :",
                        "Accueil > Nouvelle diapositive",
                        ["Insertion > Page", "Affichage > Plan", "Création > Taille"],
                        "",
                    ),
                    ("Quelle est l'extension d'une présentation récente ?", ".pptx", [".docx", ".xlsx", ".pdf"], ""),
                    (
                        "Quelle touche lance le diaporama depuis le début ?",
                        "F5",
                        ["F7", "F12", "Échap"],
                        "Maj+F5 démarre à la diapositive affichée.",
                    ),
                    (
                        "Pour choisir « Titre et contenu », « Deux contenus »… :",
                        "Accueil > Disposition",
                        ["Création > Taille", "Transitions", "Insertion > Forme"],
                        "",
                    ),
                    (
                        "Pour changer l'ordre des diapositives :",
                        "glisser leurs miniatures dans le volet de gauche",
                        ["les supprimer et les refaire", "Fichier > Ordre", "Affichage > Zoom"],
                        "",
                    ),
                ],
            ),
            mcq_quiz(
                "ppt-texte-images",
                "Texte et images",
                "Une diapositive claire : peu de texte, de belles images.",
                [
                    (
                        "Pour insérer une photo de l'ordinateur :",
                        "Insertion > Images",
                        ["Accueil > Coller", "Création > Arrière-plan", "Affichage > Normal"],
                        "",
                    ),
                    (
                        "Pour donner les mêmes couleurs et polices à toute la présentation :",
                        "Création > Thèmes",
                        ["Accueil > Police", "Animations", "Révision"],
                        "",
                    ),
                    (
                        "Où écrire ce qu'on veut dire à l'oral ?",
                        "dans la zone Notes sous la diapositive",
                        ["dans un commentaire", "dans une zone de texte cachée", "dans le titre"],
                        "Le public ne voit pas les notes.",
                    ),
                    (
                        "Quelle est la bonne pratique ?",
                        "peu de texte par diapositive (mots clés)",
                        ["tout le discours écrit sur la diapositive", "une police de taille 10", "une couleur par mot"],
                        "",
                    ),
                    ("Pour quitter le diaporama :", "Échap", ["Entrée", "Suppr", "Tab"], ""),
                ],
            ),
        ],
        [
            mcq_quiz(
                "ppt-animations",
                "Transitions et animations",
                "Animer avec mesure.",
                [
                    (
                        "Quelle est la différence entre transition et animation ?",
                        "transition : passage d'une diapositive à l'autre ; animation : effet sur un objet",
                        ["c'est la même chose", "une animation est un son", "une transition ne marche qu'en PDF"],
                        "",
                    ),
                    (
                        "Pour faire apparaître des puces une par une :",
                        "Animations > un effet d'entrée sur la zone de texte",
                        ["Transitions > Balayer", "Insertion > Liste", "Accueil > Puces"],
                        "",
                    ),
                    (
                        "Pour régler l'ordre et le moment des animations :",
                        "le volet Animation",
                        ["le volet Sélection", "le masque des diapositives", "le mode Plan"],
                        "",
                    ),
                    (
                        "Pour appliquer la même transition à toutes les diapositives :",
                        "Transitions > Appliquer partout",
                        ["la refaire sur chaque diapositive", "Fichier > Options", "Création > Variantes"],
                        "",
                    ),
                    (
                        "Une animation qui démarre seule, juste après la précédente :",
                        "Après la précédente",
                        ["Au clic", "Avec la précédente", "Sur déclencheur"],
                        "« Avec la précédente » = en même temps.",
                    ),
                ],
            ),
            mcq_quiz(
                "ppt-organiser",
                "Organiser les objets",
                "Aligner, grouper, schématiser.",
                [
                    (
                        "Pour aligner plusieurs formes proprement :",
                        "Format de la forme > Aligner",
                        ["les placer à l'œil", "Affichage > Règle seulement", "Création > Taille"],
                        "Aussi dans Accueil > Organiser > Aligner.",
                    ),
                    (
                        "Pour déplacer plusieurs objets ensemble :",
                        "les sélectionner puis clic droit > Grouper",
                        ["les copier", "les fusionner en image", "les mettre dans un tableau"],
                        "",
                    ),
                    (
                        "Pour retrouver un objet caché sous un autre :",
                        "le volet Sélection",
                        ["le zoom", "le mode Plan", "le volet Notes"],
                        "Accueil > Sélectionner > Volet Sélection.",
                    ),
                    (
                        "Pour insérer un graphique avec ses données :",
                        "Insertion > Graphique",
                        ["Insertion > Image", "Insertion > SmartArt", "Création > Thèmes"],
                        "PowerPoint ouvre une petite feuille Excel.",
                    ),
                    (
                        "À quoi sert SmartArt ?",
                        "créer des schémas (processus, hiérarchie, cycle)",
                        ["insérer de la musique", "vérifier l'orthographe", "compresser les images"],
                        "",
                    ),
                ],
            ),
        ],
        [
            mcq_quiz(
                "ppt-masques",
                "Masques et cohérence",
                "Un seul endroit pour la charte graphique.",
                [
                    (
                        "Le masque des diapositives, c'est :",
                        "le modèle qui définit polices, couleurs, logo et dispositions de toutes les diapositives",
                        ["une diapositive cachée", "un mot de passe", "un effet de transition"],
                        "",
                    ),
                    (
                        "Où l'ouvre-t-on ?",
                        "Affichage > Masque des diapositives",
                        ["Création > Masque", "Accueil > Disposition", "Fichier > Options"],
                        "",
                    ),
                    (
                        "Pour mettre le logo sur toutes les diapositives :",
                        "l'ajouter dans le masque",
                        ["le copier sur chaque diapositive", "l'insérer en commentaire", "le mettre dans les notes"],
                        "Il sera aussi sur les nouvelles diapositives.",
                    ),
                    (
                        "Pour afficher le numéro des diapositives :",
                        "Insertion > Numéro de diapositive",
                        ["le taper à la main", "Transitions > Durée", "Révision > Statistiques"],
                        "",
                    ),
                    (
                        "Pour ne pas montrer une diapositive sans la supprimer :",
                        "Diaporama > Masquer la diapositive",
                        ["la supprimer", "la mettre à la fin", "la vider"],
                        "",
                    ),
                ],
            ),
            mcq_quiz(
                "ppt-presenter",
                "Présenter",
                "Être à l'aise le jour J.",
                [
                    (
                        "Le mode Présentateur permet :",
                        "à l'orateur de voir ses notes et la diapositive suivante (le public ne voit que la diapo)",
                        ["de présenter sans ordinateur", "d'enregistrer une vidéo", "de cacher le diaporama"],
                        "",
                    ),
                    ("Pour démarrer à la diapositive affichée :", "Maj+F5", ["F5", "Ctrl+F5", "Alt+F5"], ""),
                    (
                        "Pendant le diaporama, pour aller à la diapositive 7 :",
                        "taper 7 puis Entrée",
                        ["Ctrl+7", "F7", "Alt+7"],
                        "",
                    ),
                    (
                        "Pour répéter et enregistrer le temps passé sur chaque diapositive :",
                        "Diaporama > Vérification du minutage",
                        ["Transitions > Durée", "Révision > Statistiques", "Affichage > Trieuse"],
                        "",
                    ),
                    (
                        "Pour en faire une vidéo :",
                        "Fichier > Exporter > Créer une vidéo",
                        ["l'enregistrer en .pptx", "Insertion > Vidéo", "Diaporama > Enregistrer"],
                        "",
                    ),
                ],
            ),
        ],
        [
            mcq_quiz(
                "ppt-effets",
                "Effets avancés",
                "Morphose, zoom, déclencheurs : des effets qui servent le propos.",
                [
                    (
                        "La transition Morphose :",
                        "anime le passage entre deux diapositives dont les objets communs bougent ou se transforment",
                        ["met un fond noir", "ajoute un son", "mélange les diapositives"],
                        "",
                    ),
                    (
                        "Pour qu'une Morphose fonctionne :",
                        "les deux diapositives ont des objets en commun (dupliquer puis modifier)",
                        ["il faut une vidéo", "il faut passer par le masque", "il faut une seule diapositive"],
                        "",
                    ),
                    (
                        "Le zoom de résumé :",
                        "crée une diapositive de navigation avec des miniatures des sections",
                        ["agrandit le texte", "ajoute une loupe", "réduit la taille du fichier"],
                        "Insertion > Zoom.",
                    ),
                    (
                        "Un déclencheur d'animation :",
                        "lance une animation au clic sur un objet précis",
                        ["minute la présentation", "joue un son au début", "verrouille un objet"],
                        "Volet Animation > Minutage > Déclencheurs.",
                    ),
                    (
                        "Une trajectoire est :",
                        "une animation qui déplace un objet le long d'un chemin",
                        ["une transition", "un repère d'alignement", "un lien hypertexte"],
                        "",
                    ),
                ],
            ),
            mcq_quiz(
                "ppt-partager",
                "Organiser et partager",
                "Grosses présentations, travail à plusieurs, fichiers légers.",
                [
                    (
                        "À quoi servent les sections ?",
                        "regrouper les diapositives pour s'y retrouver et se partager le travail",
                        ["protéger le fichier", "masquer les diapositives", "changer le thème"],
                        "Clic droit entre deux miniatures > Ajouter une section.",
                    ),
                    (
                        "Pour reprendre des diapositives d'une autre présentation :",
                        "Accueil > Nouvelle diapositive > Réutiliser les diapositives",
                        ["faire une capture d'écran", "Insertion > Objet", "Fichier > Fusionner"],
                        "",
                    ),
                    (
                        "Pour alléger un fichier trop lourd :",
                        "compresser les images (Format de l'image > Compresser les images)",
                        ["l'enregistrer en .pptm", "supprimer les notes", "changer de thème"],
                        "",
                    ),
                    (
                        "Pour une présentation accessible :",
                        "texte de remplacement sur les images et Révision > Vérifier l'accessibilité",
                        ["police de taille 8", "tout transformer en images", "supprimer les titres"],
                        "",
                    ),
                    (
                        "Un fichier .potx est :",
                        "un modèle de présentation réutilisable",
                        ["une présentation avec macros", "une vidéo", "un PDF"],
                        ".pptm = présentation avec macros.",
                    ),
                ],
            ),
        ],
    ],
)
