"""Excel (version francaise : fonctions en francais, arguments separes par ;) : quiz du debutant a l'expert."""

from app.learning.catalog import mcq_quiz, office_subject

SUBJECT = office_subject(
    "excel",
    "Excel",
    "📊",
    "Tableur : des premières formules aux fonctions modernes.",
    [
        [
            mcq_quiz(
                "excel-cellules",
                "Cellules et feuilles",
                "Se repérer dans un classeur.",
                [
                    (
                        "Comment désigne-t-on une cellule ?",
                        "Sa colonne puis sa ligne, ex. B3",
                        ["Sa ligne puis sa colonne, ex. 3B", "Un numéro unique, ex. 203", "Son contenu"],
                        "",
                    ),
                    ("Par quel signe commence une formule ?", "=", ["#", "*", "?"], "Ex. =A1+A2."),
                    ("Quelle est l'extension d'un classeur Excel récent ?", ".xlsx", [".docx", ".pptx", ".pdf"], ""),
                    (
                        "Une cellule affiche « ##### ». Le plus souvent :",
                        "la colonne est trop étroite pour afficher le nombre",
                        ["la formule est fausse", "la cellule est protégée", "le fichier est abîmé"],
                        "Double-clic sur la bordure de la colonne pour l'élargir.",
                    ),
                    (
                        "Pour renommer une feuille :",
                        "double-clic sur son onglet en bas",
                        ["Fichier > Renommer", "Ctrl+R", "Accueil > Format > Police"],
                        "",
                    ),
                ],
            ),
            mcq_quiz(
                "excel-formules",
                "Premières formules",
                "Additionner, faire une moyenne, recopier.",
                [
                    (
                        "Pour additionner les cellules A1 à A10 :",
                        "=SOMME(A1:A10)",
                        ["=ADD(A1-A10)", "=A1+A10", "=TOTAL(A1;A10)"],
                        "« : » veut dire « de… à… ».",
                    ),
                    (
                        "Pour la moyenne de B2 à B8 :",
                        "=MOYENNE(B2:B8)",
                        ["=MOY(B2;B8)", "=SOMME(B2:B8)/2", "=MEDIANE(B2:B8)"],
                        "",
                    ),
                    (
                        "Dans Excel en français, les arguments d'une fonction sont séparés par :",
                        "un point-virgule (;)",
                        ["une virgule (,)", "un espace", "deux-points (:)"],
                        'Ex. =SI(A1>10;"oui";"non").',
                    ),
                    (
                        "Pour la plus grande valeur de C1 à C20 :",
                        "=MAX(C1:C20)",
                        ["=PLUSGRAND(C1:C20)", "=HAUT(C1:C20)", "=GRAND(C1:C20)"],
                        "=MIN donne la plus petite.",
                    ),
                    (
                        "Pour recopier une formule vers le bas rapidement :",
                        "tirer la poignée de recopie (petit carré en bas à droite)",
                        ["Ctrl+P", "retaper la formule dans chaque cellule", "Fichier > Dupliquer"],
                        "Un double-clic sur la poignée recopie jusqu'en bas du tableau.",
                    ),
                ],
            ),
        ],
        [
            mcq_quiz(
                "excel-references",
                "Références et conditions",
                "Fixer une cellule, tester une condition, compter.",
                [
                    (
                        "=A1*$B$1 est recopiée vers le bas. $B$1 :",
                        "reste fixe",
                        ["devient B2", "devient $B$2", "provoque une erreur"],
                        "Le $ bloque la colonne et / ou la ligne.",
                    ),
                    (
                        "Quelle touche ajoute les $ dans une référence pendant la saisie ?",
                        "F4",
                        ["F2", "F9", "F1"],
                        "F2 modifie la cellule, F9 recalcule.",
                    ),
                    ('=SI(A1>=10;"Admis";"Refusé") avec A1 = 12 renvoie :', "Admis", ["Refusé", "VRAI", "12"], ""),
                    (
                        "Pour compter les cellules qui contiennent « Oui » dans A1:A50 :",
                        '=NB.SI(A1:A50;"Oui")',
                        ["=NB(A1:A50)", '=SOMME.SI(A1:A50;"Oui")', '=COMPTE("Oui")'],
                        "=NB compte seulement les nombres.",
                    ),
                    (
                        "Pour additionner B quand A vaut « Courses » :",
                        '=SOMME.SI(A:A;"Courses";B:B)',
                        ['=SOMME(A:A;"Courses")', '=NB.SI(B:B;"Courses")', '=SI(A:A="Courses";B:B)'],
                        "",
                    ),
                ],
            ),
            mcq_quiz(
                "excel-trier",
                "Mettre en valeur et trier",
                "Rendre un tableau lisible et retrouver l'information.",
                [
                    (
                        "Pour colorer automatiquement les valeurs négatives :",
                        "la mise en forme conditionnelle",
                        ["Format de cellule > Bordure", "la validation des données", "un filtre"],
                        "",
                    ),
                    (
                        "Pour garder la ligne de titres visible en faisant défiler :",
                        "Affichage > Figer les volets > Figer la ligne supérieure",
                        ["Accueil > Fusionner", "Mise en page > Zone d'impression", "Révision > Protéger"],
                        "",
                    ),
                    (
                        "Pour trier un tableau par date :",
                        "Données > Trier",
                        ["Formules > Trier", "Insertion > Trier", "Affichage > Trier"],
                        "Aussi dans Accueil > Trier et filtrer.",
                    ),
                    (
                        "Pour n'afficher que les lignes d'une catégorie :",
                        "un filtre (Données > Filtrer)",
                        ["un graphique", "la protection de la feuille", "un commentaire"],
                        "",
                    ),
                    (
                        "Dans une cellule, Ctrl+; (point-virgule) :",
                        "insère la date du jour",
                        ["insère l'heure", "ouvre le format de cellule", "supprime la ligne"],
                        "Ctrl+: (deux-points) insère l'heure.",
                    ),
                ],
            ),
        ],
        [
            mcq_quiz(
                "excel-recherches",
                "Recherches et erreurs",
                "Aller chercher une valeur dans une table, comprendre les erreurs.",
                [
                    (
                        '=RECHERCHEV("Dupont";A2:D100;3;FAUX) renvoie :',
                        "la valeur de la 3e colonne, sur la ligne où A vaut Dupont",
                        ["le nombre de Dupont", "la ligne 3", "la position de Dupont"],
                        "",
                    ),
                    (
                        "Le dernier argument FAUX de RECHERCHEV veut dire :",
                        "correspondance exacte",
                        ["trier le tableau", "ignorer les majuscules", "chercher de bas en haut"],
                        "Avec VRAI, Excel accepte une valeur approchante (tableau trié).",
                    ),
                    (
                        "L'erreur #N/A signifie généralement :",
                        "la valeur cherchée est introuvable",
                        ["division par zéro", "nom de fonction inconnu", "colonne trop étroite"],
                        "Nom de fonction inconnu : #NOM?.",
                    ),
                    (
                        "Pour afficher « Inconnu » au lieu d'une erreur :",
                        '=SIERREUR(formule;"Inconnu")',
                        ['=SI(ERREUR;"Inconnu")', "=ESTVIDE(formule)", "=NON(formule)"],
                        "",
                    ),
                    (
                        "L'erreur #DIV/0! signifie :",
                        "division par zéro (ou par une cellule vide)",
                        ["texte trop long", "référence supprimée", "valeur introuvable"],
                        "Une référence supprimée donne #REF!.",
                    ),
                ],
            ),
            mcq_quiz(
                "excel-syntheses",
                "Tableaux et synthèses",
                "Résumer de grandes listes sans écrire de formules.",
                [
                    (
                        "À quoi sert un tableau croisé dynamique ?",
                        "Résumer une grande liste (totaux par catégorie, par mois…)",
                        ["Croiser deux classeurs", "Chiffrer un fichier", "Dessiner un tableau"],
                        "Insertion > Tableau croisé dynamique.",
                    ),
                    (
                        "Les données source ont changé. Le tableau croisé dynamique :",
                        "doit être actualisé",
                        ["se met à jour à chaque frappe", "doit être recréé", "est supprimé"],
                        "Clic droit > Actualiser.",
                    ),
                    (
                        "Mettre une plage « sous forme de tableau » permet :",
                        "que formules, filtres et mises en forme suivent les nouvelles lignes",
                        ["de protéger la feuille", "d'en faire une image", "de l'envoyer par mail"],
                        "",
                    ),
                    (
                        "Pour n'autoriser que des choix dans une liste déroulante :",
                        "Données > Validation des données (Liste)",
                        ["la mise en forme conditionnelle", "Révision > Protéger le classeur", "un filtre"],
                        "",
                    ),
                    (
                        "Quel graphique montre le mieux une évolution mois par mois ?",
                        "une courbe",
                        ["des secteurs (camembert)", "un nuage de points sans ordre", "une carte"],
                        "Le camembert montre des parts d'un total.",
                    ),
                ],
            ),
        ],
        [
            mcq_quiz(
                "excel-fonctions-modernes",
                "Fonctions modernes",
                "RECHERCHEX, INDEX / EQUIV et formules qui se propagent (Microsoft 365).",
                [
                    (
                        "Avantage de RECHERCHEX sur RECHERCHEV :",
                        "elle cherche dans n'importe quelle colonne et peut renvoyer une colonne à gauche",
                        ["elle est plus ancienne", "elle ne marche qu'en lignes", "elle ne gère pas les erreurs"],
                        "Elle a même un argument « si introuvable ».",
                    ),
                    (
                        '=INDEX(B:B;EQUIV("Dupont";A:A;0)) renvoie :',
                        "la valeur de B sur la ligne où A vaut Dupont",
                        ["le nombre de Dupont", "la position de Dupont", "toute la colonne B"],
                        "EQUIV donne la position, INDEX la valeur à cette position.",
                    ),
                    (
                        "=FILTRE(A2:C100;C2:C100>1000) :",
                        "renvoie toutes les lignes où C dépasse 1000",
                        ["surligne ces lignes", "supprime les autres lignes", "compte ces lignes"],
                        "Le résultat se « propage » sur plusieurs cellules.",
                    ),
                    (
                        "L'erreur #PROPAGATION! signifie :",
                        "la zone où le résultat doit s'étendre n'est pas vide",
                        ["la mémoire est pleine", "la formule tourne en rond", "une fonction est inconnue"],
                        "",
                    ),
                    (
                        "=UNIQUE(A2:A100) renvoie :",
                        "la liste sans doublons",
                        ["le nombre de valeurs uniques", "la liste triée", "la première valeur"],
                        "Combine avec =TRIER pour la trier.",
                    ),
                ],
            ),
            mcq_quiz(
                "excel-automatiser",
                "Automatiser",
                "Macros, Power Query, formules nommées.",
                [
                    ("Un classeur avec macros s'enregistre en :", ".xlsm", [".xlsx", ".xltx", ".csv"], ""),
                    (
                        "Les macros Excel s'écrivent en :",
                        "VBA",
                        ["SQL", "HTML", "Java"],
                        "Visual Basic pour Applications (onglet Développeur).",
                    ),
                    (
                        "Power Query (Données > Obtenir et transformer) sert à :",
                        "importer et nettoyer des données de façon répétable",
                        ["dessiner des graphiques", "écrire des macros", "protéger un classeur"],
                        "On rejoue les mêmes étapes en cliquant sur Actualiser.",
                    ),
                    (
                        "=LET(x;A1*2;x+x) :",
                        "nomme un calcul intermédiaire pour le réutiliser dans la formule",
                        ["crée une variable pour tout le classeur", "définit une macro", "verrouille A1"],
                        "",
                    ),
                    (
                        "Une référence circulaire, c'est :",
                        "une formule qui dépend de sa propre cellule",
                        ["un lien vers un autre classeur", "une plage nommée", "un graphique en anneau"],
                        "",
                    ),
                ],
            ),
        ],
    ],
)
