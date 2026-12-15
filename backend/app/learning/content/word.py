"""Word (version francaise de Microsoft 365) : quiz du debutant a l'expert."""

from app.learning.catalog import mcq_quiz, office_subject

SUBJECT = office_subject(
    "word",
    "Word",
    "📝",
    "Traitement de texte : de la mise en forme au publipostage.",
    [
        [
            mcq_quiz(
                "word-bases",
                "Les bases",
                "Ouvrir, enregistrer, sélectionner : les gestes de tous les jours.",
                [
                    (
                        "Quel onglet contient la police, la taille et la couleur du texte ?",
                        "Accueil",
                        ["Insertion", "Affichage", "Révision"],
                        "Le groupe Police est dans l'onglet Accueil.",
                    ),
                    (
                        "Quel raccourci annule la dernière action ?",
                        "Ctrl+Z",
                        ["Ctrl+Y", "Ctrl+X", "Ctrl+V"],
                        "Ctrl+Z annule, Ctrl+Y rétablit, Ctrl+X coupe, Ctrl+V colle.",
                    ),
                    (
                        "Pour garder l'original et enregistrer une copie sous un autre nom :",
                        "Fichier > Enregistrer sous",
                        ["Fichier > Nouveau", "Accueil > Coller", "Fichier > Fermer"],
                        "",
                    ),
                    (
                        "Quelle est l'extension d'un document Word récent ?",
                        ".docx",
                        [".xlsx", ".pptx", ".txt"],
                        ".xlsx = Excel, .pptx = PowerPoint.",
                    ),
                    (
                        "Quel raccourci sélectionne tout le texte du document ?",
                        "Ctrl+A",
                        ["Ctrl+T", "Ctrl+E", "Ctrl+P"],
                        "Ctrl+A : « Tout sélectionner ». Ctrl+P lance l'impression.",
                    ),
                ],
            ),
            mcq_quiz(
                "word-mise-en-forme",
                "Mettre en forme",
                "Gras, alignement, listes : rendre un texte lisible.",
                [
                    (
                        "Dans Word en français, Ctrl+G met le texte…",
                        "en gras",
                        ["en italique", "au centre", "en majuscules"],
                        "Ctrl+G gras, Ctrl+I italique, Ctrl+U souligné.",
                    ),
                    (
                        "Pour centrer un titre :",
                        "Accueil > Centrer (groupe Paragraphe)",
                        ["Insertion > Zone de texte", "Affichage > Zoom", "Mise en page > Marges"],
                        "",
                    ),
                    (
                        "Pour faire une liste à puces :",
                        "Accueil > Puces",
                        ["Insertion > Tableau", "Mise en page > Colonnes", "Références > Liste"],
                        "",
                    ),
                    (
                        "Quel outil copie la mise en forme d'un texte vers un autre ?",
                        "Reproduire la mise en forme (le pinceau)",
                        ["Copier puis Coller", "Effacer la mise en forme", "Styles > Nouveau"],
                        "Double-clic sur le pinceau pour l'appliquer à plusieurs endroits.",
                    ),
                    (
                        "Un soulignement rouge ondulé sous un mot signale :",
                        "une faute d'orthographe possible",
                        ["un lien internet", "un commentaire", "un mot en anglais obligatoirement"],
                        "Clic droit sur le mot pour voir les suggestions.",
                    ),
                ],
            ),
        ],
        [
            mcq_quiz(
                "word-mise-en-page",
                "Mise en page",
                "Pages, marges, en-têtes : préparer un document à imprimer.",
                [
                    (
                        "Pour passer à la page suivante sans enchaîner les Entrée :",
                        "un saut de page (Ctrl+Entrée)",
                        ["un saut de ligne (Maj+Entrée)", "une tabulation", "un retrait"],
                        "Le saut de page reste en place même si le texte au-dessus change.",
                    ),
                    (
                        "Où ajoute-t-on le numéro des pages ?",
                        "Insertion > Numéro de page",
                        ["Accueil > Numérotation", "Révision > Statistiques", "Affichage > Règle"],
                        "Accueil > Numérotation sert aux listes numérotées.",
                    ),
                    (
                        "Pour mettre le document en format paysage :",
                        "Mise en page > Orientation",
                        ["Affichage > Paysage", "Fichier > Options", "Insertion > Page"],
                        "",
                    ),
                    (
                        "Un en-tête, c'est…",
                        "un texte répété en haut de chaque page",
                        ["le premier paragraphe", "le nom du fichier", "le titre en gras"],
                        "Double-clic en haut de la page pour le modifier.",
                    ),
                    (
                        "Pour changer l'espace entre les lignes d'un paragraphe :",
                        "l'interligne",
                        ["le retrait", "les marges", "la tabulation"],
                        "Accueil > Interligne et espacement de paragraphe.",
                    ),
                ],
            ),
            mcq_quiz(
                "word-tableaux-images",
                "Tableaux et images",
                "Organiser des informations et illustrer.",
                [
                    (
                        "Pour insérer un tableau :",
                        "Insertion > Tableau",
                        ["Accueil > Tableau", "Références > Tableau", "Mise en page > Colonnes"],
                        "",
                    ),
                    (
                        "Dans la dernière cellule d'un tableau, quelle touche ajoute une ligne ?",
                        "Tab",
                        ["Entrée", "Échap", "Suppr"],
                        "Entrée ajoute seulement un retour à la ligne dans la cellule.",
                    ),
                    (
                        "Pour qu'une image se place à côté du texte :",
                        "l'habillage du texte (ex. Carré)",
                        ["Rogner", "Luminosité", "Rotation"],
                        "Clic sur l'image > Format de l'image > Habiller le texte.",
                    ),
                    (
                        "Pour fusionner des cellules d'un tableau Word :",
                        "Disposition (du tableau) > Fusionner les cellules",
                        ["Accueil > Fusionner et centrer", "Insertion > Fusionner", "Révision > Combiner"],
                        "« Fusionner et centrer » est un bouton d'Excel.",
                    ),
                    (
                        "Quel raccourci ouvre « Rechercher et remplacer » ?",
                        "Ctrl+H",
                        ["Ctrl+P", "Ctrl+N", "Ctrl+J"],
                        "Pratique pour corriger un mot partout d'un coup.",
                    ),
                ],
            ),
        ],
        [
            mcq_quiz(
                "word-styles",
                "Styles et longs documents",
                "Les styles font gagner un temps énorme sur les longs documents.",
                [
                    (
                        "Pourquoi utiliser les styles Titre 1, Titre 2… ?",
                        "Pour une table des matières automatique et une mise en forme cohérente",
                        ["Pour protéger le document", "Pour traduire le texte", "Pour compresser le fichier"],
                        "Modifier le style change tous les titres d'un coup.",
                    ),
                    (
                        "Où insère-t-on une table des matières ?",
                        "Références > Table des matières",
                        ["Insertion > Tableau", "Mise en page > Sommaire", "Accueil > Styles"],
                        "",
                    ),
                    (
                        "Après avoir ajouté des titres, la table des matières…",
                        "doit être mise à jour (Mettre à jour la table)",
                        ["se met à jour seule à chaque frappe", "doit être retapée à la main", "ne peut plus changer"],
                        "Clic dans la table > Mettre à jour la table, ou F9.",
                    ),
                    (
                        "Pour ajouter une note de bas de page :",
                        "Références > Insérer une note de bas de page",
                        ["Insertion > Pied de page", "Révision > Nouveau commentaire", "Accueil > Exposant"],
                        "Les notes se renumérotent automatiquement.",
                    ),
                    (
                        "Pour avoir une seule page en paysage dans un document en portrait :",
                        "des sauts de section avant et après cette page",
                        ["des sauts de page", "c'est impossible", "un tableau pleine page"],
                        "L'orientation s'applique par section.",
                    ),
                ],
            ),
            mcq_quiz(
                "word-collaborer",
                "Travailler à plusieurs",
                "Relire, commenter et suivre les modifications de chacun.",
                [
                    (
                        "Pour voir qui a modifié quoi dans un document :",
                        "Révision > Suivi des modifications",
                        ["Affichage > Mode Lecture", "Fichier > Partager", "Accueil > Surligner"],
                        "",
                    ),
                    (
                        "Pour valider une modification suivie :",
                        "Révision > Accepter",
                        ["Effacer le texte barré à la main", "Fichier > Infos", "Enregistrer le document"],
                        "« Refuser » annule la modification.",
                    ),
                    (
                        "Pour comparer deux versions d'un document :",
                        "Révision > Comparer",
                        ["Affichage > Côte à côte", "Références > Comparer", "Fichier > Versions"],
                        "Word crée un document qui montre les différences.",
                    ),
                    (
                        "Pour laisser une remarque sans modifier le texte :",
                        "Révision > Nouveau commentaire",
                        ["Insertion > Zone de texte", "Accueil > Surligner", "Mise en page > Note"],
                        "",
                    ),
                    (
                        "Pour n'autoriser que certaines modifications (ex. formulaires) :",
                        "Révision > Restreindre la modification",
                        ["Fichier > Imprimer", "Affichage > Mode Lecture", "Accueil > Effacer"],
                        "",
                    ),
                ],
            ),
        ],
        [
            mcq_quiz(
                "word-publipostage",
                "Publipostage et champs",
                "Produire des dizaines de courriers personnalisés en une fois.",
                [
                    (
                        "À quoi sert le publipostage ?",
                        "Créer des documents personnalisés à partir d'une liste",
                        ["Envoyer un document par la poste", "Fusionner deux documents en un", "Publier sur internet"],
                        "Lettres, étiquettes, enveloppes…",
                    ),
                    (
                        "Quelle source de données peut-on utiliser ?",
                        "Une liste Excel, des contacts Outlook ou un tableau Word",
                        ["Une image", "Un PDF", "Une vidéo"],
                        "",
                    ),
                    (
                        "Pour insérer le prénom de chaque destinataire :",
                        "Insérer un champ de fusion",
                        ["Insérer un commentaire", "Insérer un signet", "Insérer une note"],
                        "",
                    ),
                    (
                        "Quel raccourci affiche ou masque les codes de champ (ex. { PAGE }) ?",
                        "Alt+F9",
                        ["F7", "Ctrl+F9", "Maj+F3"],
                        "Ctrl+F9 insère des accolades de champ vides, F7 lance la vérification orthographique.",
                    ),
                    (
                        "Un document contenant des macros s'enregistre en :",
                        ".docm",
                        [".docx", ".dotx", ".rtf"],
                        "Un .docx ne peut pas contenir de macros.",
                    ),
                ],
            ),
            mcq_quiz(
                "word-modeles",
                "Modèles et références",
                "Automatiser ce qui revient souvent.",
                [
                    (
                        "À quoi sert un modèle Word (.dotx) ?",
                        "Créer de nouveaux documents à partir d'une base commune",
                        ["Protéger un fichier", "Compresser les images", "Traduire un document"],
                        "",
                    ),
                    (
                        "Pour écrire « voir page 12 » qui se met à jour tout seul :",
                        "Références > Renvoi",
                        ["Insertion > Lien", "Taper le numéro à la main", "Accueil > Rechercher"],
                        "Le renvoi pointe vers un titre, une figure, un signet…",
                    ),
                    (
                        "Pour numéroter automatiquement les figures :",
                        "Références > Insérer une légende",
                        ["Insertion > Numéro de page", "Accueil > Numérotation", "Révision > Statistiques"],
                        "On peut ensuite insérer une table des illustrations.",
                    ),
                    (
                        "Pour réutiliser un bloc de texte (adresse, clause) :",
                        "Insertion > QuickPart (insertion automatique)",
                        ["Le copier dans un fichier texte", "Créer un nouveau style", "Insérer un commentaire"],
                        "",
                    ),
                    (
                        "Pour vérifier qu'un document est lisible par tous (textes de remplacement, titres) :",
                        "Révision > Vérifier l'accessibilité",
                        ["Fichier > Imprimer", "Affichage > Règle", "Accueil > Police"],
                        "",
                    ),
                ],
            ),
        ],
    ],
)
