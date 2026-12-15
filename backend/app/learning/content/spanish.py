"""Espagnol : du debutant (saludos, numeros, ser / estar) a l'avance (subjonctif, conditionnel, expressions)."""

from app.learning.catalog import LessonDraft, Level, Subject, choice, language_lesson, written

T = "en espagnol"

BEGINNER = [
    LessonDraft(
        "es-saludos",
        "Salutations",
        "« Hola » marche à toute heure. « Buenos días » le matin, « Buenas tardes » l'après-midi, "
        "« Buenas noches » le soir et pour aller se coucher. Les accents et ¿ ¡ ne sont pas obligatoires dans "
        "tes réponses, mais apprends-les.",
        [
            ("Bonjour / Salut", "Hola"),
            ("Bonjour (le matin)", "Buenos días"),
            ("Bonsoir", "Buenas noches / Buenas tardes"),
            ("Au revoir", "Adiós / Hasta luego"),
            ("Comment vas-tu ?", "¿Cómo estás?"),
            ("Je vais bien, merci", "Estoy bien, gracias / Bien, gracias"),
            ("Je m'appelle Léa", "Me llamo Léa / Soy Léa"),
            ("Enchanté", "Mucho gusto / Encantado / Encantada"),
            ("Merci", "Gracias"),
            ("S'il te plaît", "Por favor"),
        ],
        [
            choice(
                "Il est 16 h. Tu dis bonjour :",
                ["Buenos días", "Buenas tardes", "Buenas noches"],
                1,
                "L'après-midi (après le déjeuner) : « Buenas tardes ».",
            ),
        ],
    ),
    LessonDraft(
        "es-numeros",
        "Les nombres de 1 à 20",
        "De 16 à 19 on assemble « dieci » + nombre : dieciséis, diecisiete… « Veinte » = 20.",
        [
            ("un (1)", "uno"),
            ("deux (2)", "dos"),
            ("trois (3)", "tres"),
            ("cinq (5)", "cinco"),
            ("huit (8)", "ocho"),
            ("dix (10)", "diez"),
            ("douze (12)", "doce"),
            ("quinze (15)", "quince"),
            ("vingt (20)", "veinte"),
        ],
        [
            written("Combien font 3 + 4 ? Réponds en espagnol, en lettres.", "siete", "3 + 4 = 7 : « siete »."),
            choice("Quel nombre est « dieciocho » ?", ["8", "18", "80"], 1, "dieci + ocho = 18."),
        ],
    ),
    LessonDraft(
        "es-ser-estar",
        "Être : ser et estar",
        "Deux verbes pour « être ». « Ser » pour ce qu'on est durablement (identité, origine, métier, caractère) : "
        "soy, eres, es, somos, son. « Estar » pour un état ou un lieu : estoy, estás, está, estamos, están.",
        [
            ("Je suis français", "Soy francés / Yo soy francés"),
            ("Tu es grand", "Eres alto / Tú eres alto"),
            ("Elle est médecin", "Es médica / Ella es médica / Es doctora / Ella es doctora"),
            ("Je suis fatigué", "Estoy cansado / Yo estoy cansado"),
            ("Il est à la maison", "Está en casa / Él está en casa"),
            ("Nous sommes contents", "Estamos contentos / Estamos felices"),
        ],
        [
            choice("Madrid ___ en España.", ["es", "está", "son"], 1, "Un lieu : estar."),
            choice("Mi hermano ___ profesor.", ["es", "está", "estoy"], 0, "Un métier : ser."),
            choice("Hoy ___ muy cansada.", ["soy", "estoy", "es"], 1, "Un état passager : estar."),
        ],
    ),
    LessonDraft(
        "es-familia",
        "La famille",
        "« Mon / ma » = « mi », « mes » = « mis » : mi madre, mis hermanos.",
        [
            ("la mère", "la madre / madre / mamá"),
            ("le père", "el padre / padre / papá"),
            ("le frère", "el hermano / hermano"),
            ("la sœur", "la hermana / hermana"),
            ("le fils", "el hijo / hijo"),
            ("la fille (enfant)", "la hija / hija"),
            ("la grand-mère", "la abuela / abuela"),
            ("la famille", "la familia / familia"),
        ],
        [
            written("Traduis en espagnol : « mes frères »", "mis hermanos", "« mes » = « mis »."),
        ],
    ),
]

INTERMEDIATE = [
    LessonDraft(
        "es-presente",
        "Le présent",
        "Trois groupes : -ar (hablar : hablo, hablas, habla, hablamos, hablan), -er (comer : como, comes, come…), "
        "-ir (vivir : vivo, vives, vive…). Quelques irréguliers courants : tener (tengo), ir (voy), hacer (hago).",
        [
            ("Je parle espagnol", "Hablo español / Yo hablo español"),
            ("Tu manges beaucoup", "Comes mucho / Tú comes mucho"),
            ("Elle habite à Séville", "Vive en Sevilla / Ella vive en Sevilla"),
            ("Nous avons un chat", "Tenemos un gato"),
            ("Je vais à la plage", "Voy a la playa / Yo voy a la playa"),
            ("Ils font du sport", "Hacen deporte / Ellos hacen deporte"),
        ],
        [
            choice("Nosotros ___ (hablar) francés.", ["hablan", "hablamos", "hablo"], 1),
            choice("Yo ___ (tener) dos hermanos.", ["teno", "tengo", "tiene"], 1, "tener est irrégulier : tengo."),
            choice("¿Dónde ___ (vivir) tus padres?", ["viven", "vivimos", "vive"], 0),
        ],
    ),
    LessonDraft(
        "es-pasado",
        "Le passé (pretérito indefinido)",
        "Pour une action terminée (ayer, el año pasado…). hablar → hablé, habló ; comer → comí, comió. "
        "Irréguliers fréquents : ir / ser → fui, fue ; hacer → hice, hizo ; estar → estuve.",
        [
            ("Hier je suis allé au cinéma", "Ayer fui al cine"),
            ("J'ai mangé une paella", "Comí una paella"),
            ("Elle a parlé avec sa mère", "Habló con su madre / Ella habló con su madre"),
            ("Nous avons fait les courses", "Hicimos la compra / Hicimos las compras"),
            ("C'était génial", "Fue genial / Estuvo genial"),
            ("hier", "ayer"),
        ],
        [
            choice("Ayer yo ___ (comer) en un restaurante.", ["como", "comí", "comió"], 1),
            choice("El verano pasado ellos ___ (ir) a México.", ["fueron", "fuimos", "van"], 0),
            choice("¿Qué ___ (hacer) tú el sábado?", ["hice", "hizo", "hiciste"], 2),
        ],
    ),
    LessonDraft(
        "es-ciudad",
        "Au quotidien : restaurant, ville, magasins",
        "« Quisiera » (je voudrais) est plus poli que « quiero » (je veux).",
        [
            ("Je voudrais un café, s'il vous plaît", "Quisiera un café, por favor / Me gustaría un café, por favor"),
            ("L'addition, s'il vous plaît", "La cuenta, por favor"),
            ("Où est la gare ?", "¿Dónde está la estación?"),
            ("Combien ça coûte ?", "¿Cuánto cuesta? / ¿Cuánto es?"),
            ("Je ne comprends pas", "No entiendo / No comprendo"),
            ("Pouvez-vous répéter, s'il vous plaît ?", "¿Puede repetir, por favor?"),
        ],
        [
            choice("À droite / à gauche :", ["a la derecha / a la izquierda", "a la izquierda / a la derecha"], 0),
        ],
    ),
]

ADVANCED = [
    LessonDraft(
        "es-subjuntivo",
        "Le subjonctif présent",
        "Après un souhait, un ordre, une émotion ou « ojalá » : quiero que vengas, espero que estés bien. "
        "Formation : -ar → -e (hable), -er / -ir → -a (coma, viva), à partir de la 1re personne du présent "
        "(tengo → tenga, hago → haga).",
        [
            ("Je veux que tu viennes", "Quiero que vengas"),
            ("J'espère que tu vas bien", "Espero que estés bien"),
            ("Il est important que tu parles", "Es importante que hables"),
            ("Pourvu qu'il pleuve", "Ojalá llueva / Ojalá que llueva"),
            ("Je ne crois pas qu'il soit là", "No creo que esté aquí / No creo que esté"),
        ],
        [
            choice("Espero que (tú) ___ (tener) un buen viaje.", ["tienes", "tengas", "tener"], 1),
            choice("Creo que ___ (ser) verdad.", ["es", "sea", "está"], 0, "« Creo que » (affirmatif) : indicatif."),
            choice("No creo que ___ (ser) verdad.", ["es", "sea", "fue"], 1, "« No creo que » (doute) : subjonctif."),
        ],
    ),
    LessonDraft(
        "es-condicional",
        "Le conditionnel et les hypothèses",
        "Conditionnel : infinitif + -ía (viajaría, comería). Hypothèse imaginaire : si + subjonctif imparfait, "
        "conditionnel (Si tuviera tiempo, viajaría).",
        [
            ("Si j'avais le temps, je voyagerais", "Si tuviera tiempo, viajaría"),
            ("J'aimerais aller au Mexique", "Me gustaría ir a México"),
            ("Je pourrais t'aider", "Podría ayudarte / Te podría ayudar"),
            ("À ta place, je partirais", "Yo en tu lugar me iría / En tu lugar me iría"),
        ],
        [
            choice("Si ___ (tener) dinero, compraría una casa.", ["tengo", "tuviera", "tendría"], 1),
            choice(
                "Si llueve, ___ (quedarse) en casa.",
                ["nos quedamos", "nos quedaríamos", "nos quedáramos"],
                0,
                "Condition réelle : présent.",
            ),
        ],
    ),
    LessonDraft(
        "es-expresiones",
        "Expressions idiomatiques",
        "Des expressions à apprendre en bloc.",
        [
            ("Être dans la lune", "Estar en las nubes"),
            ("C'est du gâteau (très facile)", "Es pan comido / Ser pan comido"),
            ("Faire marcher quelqu'un", "Tomar el pelo"),
            ("Coûter les yeux de la tête", "Costar un ojo de la cara"),
            ("Faire une gaffe", "Meter la pata"),
            ("Être complètement fou", "Estar como una cabra"),
        ],
        [
            choice(
                "« No tener pelos en la lengua » veut dire :",
                ["Ne pas savoir parler", "Ne pas mâcher ses mots", "Avoir faim"],
                1,
            ),
            choice(
                "« Ponerse las pilas » veut dire :",
                ["Se mettre au travail / se secouer", "Changer les piles", "Être électrique"],
                0,
            ),
        ],
    ),
]


def _level(key: str, label: str, drafts: list[LessonDraft]) -> Level:
    return Level(key, label, tuple(language_lesson(d, T) for d in drafts))


SUBJECT = Subject(
    key="espagnol",
    label="Espagnol",
    category="langues",
    icon="ES",
    description="Saludos, números, ser y estar, puis temps du passé, subjonctif et expressions.",
    speech="es-ES",
    target_label=T,
    levels=(
        _level("debutant", "Débutant", BEGINNER),
        _level("intermediaire", "Intermédiaire", INTERMEDIATE),
        _level("avance", "Avancé", ADVANCED),
    ),
)
