"""Anglais : du debutant (salutations, nombres, to be) a l'avance (present perfect, conditionnel, expressions)."""

from app.learning.catalog import LessonDraft, Level, Subject, choice, language_lesson, written

T = "en anglais"

BEGINNER = [
    LessonDraft(
        "en-salutations",
        "Salutations",
        "Pour dire bonjour, se présenter et être poli. « Hello » marche toute la journée ; "
        "« Good morning » le matin, « Good evening » le soir.",
        [
            ("Bonjour", "Hello / Hi"),
            ("Bonjour (le matin)", "Good morning"),
            ("Bonsoir", "Good evening"),
            ("Au revoir", "Goodbye / Bye"),
            ("Comment vas-tu ?", "How are you?"),
            ("Je vais bien, merci", "I'm fine, thank you / I am fine, thank you / I'm fine, thanks"),
            ("Je m'appelle Léa", "My name is Léa / I'm Léa / I am Léa"),
            ("Enchanté", "Nice to meet you"),
            ("Merci", "Thank you / Thanks"),
            ("S'il te plaît", "Please"),
        ],
        [
            choice(
                "Il est 20 h, tu arrives chez des amis. Tu dis :",
                ["Good morning", "Good evening", "Good night"],
                1,
                "« Good night » se dit seulement pour aller se coucher.",
            ),
        ],
    ),
    LessonDraft(
        "en-nombres",
        "Les nombres de 1 à 20",
        "Les nombres de 13 à 19 se terminent par « -teen » (thirteen, fourteen…). "
        "Attention à « twelve » (12) et « twenty » (20).",
        [
            ("un (1)", "one"),
            ("deux (2)", "two"),
            ("trois (3)", "three"),
            ("cinq (5)", "five"),
            ("huit (8)", "eight"),
            ("dix (10)", "ten"),
            ("douze (12)", "twelve"),
            ("quinze (15)", "fifteen"),
            ("vingt (20)", "twenty"),
        ],
        [
            written("Combien font 3 + 4 ? Réponds en anglais, en lettres.", "seven", "3 + 4 = 7 : « seven »."),
            choice(
                "Quel nombre est « thirteen » ?", ["3", "13", "30"], 1, "« -teen » = de 13 à 19 ; « -ty » = dizaines."
            ),
        ],
    ),
    LessonDraft(
        "en-to-be",
        "Le verbe être (to be)",
        "« To be » change selon la personne : I am, you are, he/she/it is, we are, they are. "
        "À l'oral on contracte : I'm, you're, he's, she's, we're, they're.",
        [
            ("Je suis", "I am / I'm"),
            ("Tu es", "You are / You're"),
            ("Il est", "He is / He's"),
            ("Elle est", "She is / She's"),
            ("Nous sommes", "We are / We're"),
            ("Ils sont", "They are / They're"),
            ("Je suis content", "I am happy / I'm happy"),
        ],
        [
            choice("She ___ my sister.", ["am", "is", "are"], 1, "Avec he / she / it : « is »."),
            choice("We ___ at home.", ["is", "am", "are"], 2, "Avec we / you / they : « are »."),
            choice(
                "Quelle est la forme négative de « I am tired » ?",
                ["I not am tired", "I am not tired", "I don't am tired"],
                1,
                "On ajoute « not » après le verbe être : I am not (I'm not).",
            ),
        ],
    ),
    LessonDraft(
        "en-famille",
        "La famille",
        "Les mots de la famille, pour parler de chez soi. Pour dire « mon », on utilise « my » : my mother.",
        [
            ("la mère", "the mother / mother / mum / mom"),
            ("le père", "the father / father / dad"),
            ("le frère", "the brother / brother"),
            ("la sœur", "the sister / sister"),
            ("le fils", "the son / son"),
            ("la fille (enfant)", "the daughter / daughter"),
            ("la grand-mère", "the grandmother / grandmother / grandma"),
            ("la famille", "the family / family"),
        ],
        [
            written("Traduis en anglais : « mon frère »", "my brother", "« mon / ma / mes » = « my »."),
        ],
    ),
]

INTERMEDIATE = [
    LessonDraft(
        "en-present-simple",
        "Le présent simple",
        "Pour les habitudes. À la 3e personne du singulier (he, she, it), on ajoute un -s : I play, he plays. "
        "Négation avec « don't / doesn't », question avec « do / does ».",
        [
            ("Je joue au foot", "I play football / I play soccer"),
            ("Il travaille à Lyon", "He works in Lyon"),
            ("Elle aime le chocolat", "She likes chocolate"),
            ("Nous mangeons à midi", "We eat at noon / We have lunch at noon"),
            ("Je n'aime pas le café", "I don't like coffee / I do not like coffee"),
            ("Est-ce que tu parles anglais ?", "Do you speak English?"),
        ],
        [
            choice("He ___ football every Sunday.", ["play", "plays", "playing"], 1, "3e personne : + s."),
            choice(
                "She ___ like fish.",
                ["don't", "doesn't", "isn't"],
                1,
                "Négation à la 3e personne : « doesn't » (et le verbe reste sans -s).",
            ),
            choice("___ they live in Paris?", ["Do", "Does", "Are"], 0, "Avec they : « Do »."),
        ],
    ),
    LessonDraft(
        "en-passe",
        "Le passé (prétérit)",
        "Pour une action terminée (yesterday, last week…). Verbes réguliers : + ed (played, watched). "
        "Beaucoup de verbes courants sont irréguliers : go → went, see → saw, eat → ate, be → was / were.",
        [
            ("Je suis allé au cinéma", "I went to the cinema / I went to the movies"),
            ("J'ai vu un film", "I saw a film / I saw a movie / I watched a film / I watched a movie"),
            ("Nous avons mangé une pizza", "We ate a pizza / We had a pizza"),
            ("Il a joué avec son chien", "He played with his dog"),
            ("C'était super", "It was great"),
            ("hier", "yesterday"),
        ],
        [
            choice("Yesterday I ___ to school.", ["go", "went", "goed"], 1, "go est irrégulier : went."),
            choice("They ___ very tired.", ["was", "were", "are been"], 1, "Avec they / we / you : « were »."),
            choice(
                "Question au passé : « ___ you watch the match? »",
                ["Do", "Did", "Was"],
                1,
                "Au prétérit, la question se fait avec « did » + verbe à l'infinitif.",
            ),
        ],
    ),
    LessonDraft(
        "en-quotidien",
        "Au quotidien : restaurant, ville, magasins",
        "Des phrases toutes faites pour se débrouiller en voyage. "
        "« I would like » (I'd like) est plus poli que « I want ».",
        [
            ("Je voudrais un café, s'il vous plaît", "I would like a coffee, please / I'd like a coffee, please"),
            ("L'addition, s'il vous plaît", "The bill, please / The check, please"),
            ("Où est la gare ?", "Where is the station? / Where is the train station?"),
            ("Combien ça coûte ?", "How much is it? / How much does it cost?"),
            ("Je ne comprends pas", "I don't understand / I do not understand"),
            ("Pouvez-vous répéter, s'il vous plaît ?", "Can you repeat, please? / Could you repeat, please?"),
        ],
        [
            choice(
                "Au restaurant, la façon la plus polie de commander :",
                ["I want a pizza.", "Give me a pizza.", "I'd like a pizza, please."],
                2,
            ),
        ],
    ),
]

ADVANCED = [
    LessonDraft(
        "en-present-perfect",
        "Le present perfect",
        "have / has + participe passé : une expérience (« I have been to London ») ou une action commencée dans le "
        "passé qui dure encore. « for » + durée (for two years), « since » + point de départ (since 2020).",
        [
            ("J'habite ici depuis cinq ans", "I have lived here for five years / I've lived here for five years"),
            ("Elle n'est jamais allée au Japon", "She has never been to Japan / She's never been to Japan"),
            ("As-tu déjà mangé des sushis ?", "Have you ever eaten sushi?"),
            ("Je viens de finir", "I have just finished / I've just finished"),
            ("Nous ne l'avons pas encore vu", "We haven't seen it yet / We have not seen it yet"),
        ],
        [
            choice("I have known him ___ 2015.", ["for", "since", "during"], 1, "since + point de départ."),
            choice("She has worked here ___ three months.", ["for", "since", "ago"], 0, "for + durée."),
            choice(
                "Laquelle est correcte ?",
                ["I have seen him yesterday.", "I saw him yesterday.", "I have saw him yesterday."],
                1,
                "Avec un moment précis du passé (yesterday), on utilise le prétérit, pas le present perfect.",
            ),
        ],
    ),
    LessonDraft(
        "en-conditionnel",
        "Les phrases avec « if »",
        "Réel : If + présent, will + verbe (If it rains, we will stay). Imaginaire : If + prétérit, would + verbe "
        "(If I had time, I would travel). Regret : If + had + participe, would have + participe.",
        [
            (
                "S'il pleut, nous resterons à la maison",
                "If it rains, we will stay at home / If it rains, we'll stay at home / If it rains, we will stay home",
            ),
            (
                "Si j'avais le temps, je voyagerais",
                "If I had time, I would travel / If I had time, I'd travel / If I had the time, I would travel",
            ),
            ("Si j'étais toi, j'accepterais", "If I were you, I would accept / If I were you, I'd accept"),
            ("Je serais venu si j'avais su", "I would have come if I had known / I'd have come if I'd known"),
        ],
        [
            choice(
                "If I ___ rich, I would buy a boat.",
                ["am", "was / were", "will be"],
                1,
                "Situation imaginaire : prétérit (were est le plus soutenu).",
            ),
            choice(
                "If you heat ice, it ___.", ["melts", "would melt", "melted"], 0, "Vérité générale : présent + présent."
            ),
            choice(
                "If she had studied, she ___ the exam.",
                ["would pass", "would have passed", "will pass"],
                1,
                "Regret sur le passé : would have + participe passé.",
            ),
        ],
    ),
    LessonDraft(
        "en-expressions",
        "Expressions idiomatiques",
        "Des expressions qu'on ne traduit pas mot à mot. Apprends-les comme un tout.",
        [
            ("Il pleut des cordes", "It's raining cats and dogs / It is raining cats and dogs"),
            ("C'est du gâteau (très facile)", "It's a piece of cake / It is a piece of cake / A piece of cake"),
            ("Coûter les yeux de la tête", "To cost an arm and a leg / Cost an arm and a leg"),
            (
                "Ne pas être dans son assiette",
                "To feel under the weather / To be under the weather / Under the weather",
            ),
            ("Tous les trente-six du mois", "Once in a blue moon"),
            ("Bonne chance ! (avant un spectacle)", "Break a leg!"),
        ],
        [
            choice(
                "« Let's call it a day » veut dire :",
                ["Appelons-le demain", "Arrêtons-nous là pour aujourd'hui", "C'est une belle journée"],
                1,
            ),
            choice(
                "« To spill the beans » veut dire :",
                ["Renverser le repas", "Vendre la mèche", "Faire les courses"],
                1,
            ),
        ],
    ),
]


def _level(key: str, label: str, drafts: list[LessonDraft]) -> Level:
    return Level(key, label, tuple(language_lesson(d, T) for d in drafts))


SUBJECT = Subject(
    key="anglais",
    label="Anglais",
    category="langues",
    icon="EN",
    description="Salutations, nombres, verbes de base, puis grammaire et expressions.",
    speech="en-GB",
    target_label=T,
    levels=(
        _level("debutant", "Débutant", BEGINNER),
        _level("intermediaire", "Intermédiaire", INTERMEDIATE),
        _level("avance", "Avancé", ADVANCED),
    ),
)
