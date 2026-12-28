"""Bot Telegram Undercover : tout se joue dans le groupe, sans message privé.

Installation : pip install "python-telegram-bot[rate-limiter]>=22.8"
Lancement    : UNDERCOVER_TOKEN="123:abc" python3 undercover_bot.py
"""
import asyncio
import json
import logging
import os
import random
import unicodedata
import warnings
from html import escape
from logging.handlers import RotatingFileHandler
from pathlib import Path

from telegram import BotCommand, ForceReply, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Conflict, InvalidToken, NetworkError, TelegramError
from telegram.ext import (AIORateLimiter, Application, CallbackQueryHandler,
                          CommandHandler, Defaults, MessageHandler, filters)

# La bibliothèque ne connaît pas encore les messages éphémères : appel direct voulu.
warnings.filterwarnings("ignore", message=".*do_api_request.*")

# ---------- Réglages ----------
MIN_JOUEURS, MAX_JOUEURS = 3, 16
DUREE_INDICE = 90   # secondes pour donner son indice
DUREE_VOTE = 120    # secondes pour voter
DUREE_WHITE = 60    # secondes pour que Mr. White devine
MOTS_MAX_INDICE = 3 # un indice plus long est refusé

INTERVALLE_VOTES = 5     # secondes minimum entre deux mises à jour du nombre de votes
INTERVALLE_CHRONO = 15  # le chrono s'actualise à ce rythme, puis à 10 s et 5 s

# Tes paires à toi : crée "mots_perso.txt" à côté de ce fichier, une paire par
# ligne, séparée par "/" (exemple : Bowbee/Sting). Elles s'ajoutent à celles-ci.
DOSSIER = Path(__file__).resolve().parent
FICHIER_PERSO = DOSSIER / "mots_perso.txt"
FICHIER_HISTORIQUE = DOSSIER / "paires_jouees.json"
FICHIER_ERREURS = DOSSIER / "erreurs.log"  # détail technique des erreurs

MOTS = """
Ndolé/Eru, Makossa/Bikutsi, Beignet/Croissant, Plantain/Banane, Bissap/Jus de raisin, Attiéké/Couscous, Koki/Mets de pistache, Poulet DG/Poulet braisé, Poisson braisé/Poisson fumé, Bobolo/Miondo, Okok/Kwem, Sauce jaune/Sauce arachide, Soya/Merguez, Folléré/Grenadine, Puff-puff/Donut, Alloco/Frites, Garba/Thiéboudienne, Mafé/Yassa, Foufou/Purée, Igname/Manioc, Patate douce/Pomme de terre, Macabo/Taro, Kola/Bitter kola, Vin de palme/Bière de maïs, Piment/Poivre, Gingembre/Ail
Douala/Yaoundé, Kribi/Limbé, Bafoussam/Bamenda, Mont Cameroun/Kilimandjaro, Abidjan/Dakar, Lagos/Kinshasa, Gabon/Congo, Nigeria/Ghana, Sénégal/Mali, Paris/Londres, Marseille/Lyon, New York/Los Angeles, Montréal/Québec, Dubaï/Doha, Italie/Espagne, Chine/Japon, Brésil/Argentine, Maroc/Tunisie, Suisse/Belgique, Égypte/Grèce
Moto-taxi/Taxi, Tontine/Banque, Pagne/Boubou, Afrobeats/Amapiano, Coupé-décalé/Ndombolo, Zouk/Kizomba, Rap/Slam, Reggae/Dancehall, Rumba/Salsa, Gospel/Chorale, Djembé/Balafon, Dot/Fiançailles, Chef de village/Maire, Griot/Conteur, Marabout/Voyant, Sorcier/Magicien, Deuil/Enterrement, Call-box/Cabine téléphonique, Délestage/Coupure d'eau, Bouchon/Accident
Vin rouge/Vin blanc, Whisky/Cognac, Champagne/Bière, Rhum/Vodka, Café/Thé, Coca-Cola/Pepsi, Limonade/Eau gazeuse, Lait/Crème, Cocktail/Smoothie, Bouteille/Canette, Verre/Tasse, Tire-bouchon/Décapsuleur, Gueule de bois/Migraine, Apéritif/Dessert, Sirop/Jus
Pizza/Burger, Sucre/Miel, Mayonnaise/Ketchup, Mangue/Papaye, Glace/Yaourt, Kebab/Tacos, Pâtes/Riz, Lasagnes/Raviolis, Sushi/Nems, Crêpe/Gaufre, Pain/Biscotte, Beurre/Margarine, Fromage/Jambon, Omelette/Œuf dur, Saucisse/Boudin, Steak/Côtelette, Crevette/Crabe, Thon/Sardine, Tomate/Poivron, Oignon/Échalote, Carotte/Navet, Avocat/Concombre, Haricot/Petit pois, Champignon/Truffe, Orange/Mandarine, Citron/Pamplemousse, Fraise/Framboise, Ananas/Noix de coco, Pomme/Poire, Pastèque/Melon, Raisin/Cerise, Chocolat/Caramel, Bonbon/Chewing-gum, Gâteau/Tarte, Confiture/Nutella, Chips/Pop-corn, Soupe/Ragoût, Barbecue/Pique-nique, Cannelle/Vanille, Cacahuète/Noix de cajou
WhatsApp/Telegram, TikTok/YouTube, Facebook/Instagram, Snapchat/Messenger, Netflix/Cinéma, Spotify/Radio, Google/Wikipédia, Uber/Taxi-brousse, iPhone/Samsung, Selfie/Portrait, Emoji/Sticker, Story/Statut, Like/Commentaire, Abonné/Ami, Influenceur/Célébrité, Spam/Publicité, Mot de passe/Code PIN, Wi-Fi/Bluetooth, Clavier/Souris, Robot/Drone, Bug/Virus, Message vocal/Appel, Visioconférence/Télévision, Podcast/Livre audio, Mail/Lettre, PlayStation/Xbox, FIFA/Mario Kart, Hacker/Espion, Écouteurs/Casque, Chargeur/Batterie
DJ/Chanteur, Guitare/Piano, Violon/Violoncelle, Trompette/Saxophone, Tambour/Batterie de musique, Boîte de nuit/Bar, Karaoké/Concert, Micro/Haut-parleur, Danseur/Acrobate, Théâtre/Opéra, Film/Série, Acteur/Mannequin, Comédie/Drame, Dessin animé/Bande dessinée, Cirque/Zoo, Télé-réalité/Jeu télévisé, Casting/Entretien d'embauche, Applaudissements/Sifflets, Album/Single, Photo/Peinture
Mariage/Anniversaire, Noël/Nouvel An, Carnaval/Halloween, Baptême/Communion, Saint-Valentin/Fête des mères, Cadeau/Surprise, Invitation/Convocation, Ballon/Bougie, Feu d'artifice/Laser, Père Noël/Lutin
Église/Mosquée, École/Université, Hôpital/Pharmacie, Marché/Supermarché, Restaurant/Cantine, Hôtel/Auberge, Prison/Caserne, Musée/Bibliothèque, Château/Palais, Immeuble/Maison, Village/Quartier, Pont/Tunnel, Aéroport/Gare, Stade/Gymnase, Coiffeur/Barbier, Ascenseur/Escalier, Balcon/Terrasse, Cave/Grenier, Cuisine/Salle de bain, Jardin/Parc
Plage/Piscine, Mer/Lac, Rivière/Cascade, Montagne/Colline, Désert/Savane, Forêt/Jungle, Île/Presqu'île, Volcan/Geyser, Soleil/Lune, Étoile/Planète, Pluie/Neige, Orage/Tempête, Brouillard/Fumée, Arc-en-ciel/Aurore boréale, Tremblement de terre/Tsunami, Rose/Tulipe, Arbre/Buisson, Sable/Poussière, Or/Argent, Diamant/Perle
Avion/Hélicoptère, Train/Métro, Vélo/Trottinette, Bus/Tramway, Camion/Tracteur, Bateau/Pirogue, Voiture/Moto, Fusée/Satellite, Ambulance/Corbillard, Volant/Guidon, Passeport/Carte d'identité, Valise/Sac à dos, Vacances/Week-end, Touriste/Voyageur, GPS/Boussole, Permis/Diplôme, Klaxon/Sirène, Feu rouge/Panneau stop, Pilote/Chauffeur, Parachute/Parapente
Médecin/Infirmier, Policier/Gendarme, Avocat du barreau/Juge, Professeur/Élève, Président/Roi, Ministre/Député, Boulanger/Pâtissier, Cuisinier/Serveur, Mécanicien/Plombier, Électricien/Informaticien, Pasteur/Prêtre, Journaliste/Écrivain, Pompier/Secouriste, Soldat/Garde du corps, Patron/Client, Stagiaire/Apprenti, Dentiste/Ophtalmologue, Couturier/Cordonnier, Agriculteur/Jardinier, Pêcheur/Chasseur, Détective/Commissaire, Salaire/Prime, Réunion/Conférence, Grève/Manifestation, Facture/Reçu
Voisin/Colocataire, Père/Oncle, Mère/Belle-mère, Frère/Cousin, Grand-père/Ancêtre, Jumeaux/Sosies, Bébé/Enfant, Copain/Mari, Ex/Crush, Célibataire/Divorcé, Bisou/Câlin, Drague/Compliment, Jalousie/Colère, Amour/Amitié, Secret/Mensonge, Ragot/Rumeur, Trahison/Vengeance, Alliance/Complot, Peur/Stress, Honte/Timidité, Rêve/Cauchemar, Courage/Folie, Chance/Destin, Promesse/Pari, Dispute/Débat, Fou rire/Sourire, Larme/Sueur, Ronflement/Bâillement, Sieste/Insomnie, Paresse/Fatigue
Lion/Tigre, Chien/Loup, Chat/Lapin, Crocodile/Serpent, Abeille/Guêpe, Éléphant/Hippopotame, Girafe/Autruche, Singe/Gorille, Cheval/Âne, Vache/Chèvre, Mouton/Porc, Poule/Canard, Aigle/Vautour, Perroquet/Pigeon, Requin/Dauphin, Baleine/Pieuvre, Tortue/Escargot, Grenouille/Caméléon, Souris grise/Hamster, Araignée/Scorpion, Mouche/Moustique, Papillon/Libellule, Fourmi/Termite, Chauve-souris/Hibou, Hyène/Chacal, Miel de forêt/Cire
Football/Basket, Boxe/Judo, Tennis/Ping-pong, Natation/Plongée, Course à pied/Randonnée, Rugby/Handball, Volley/Badminton, Ski/Surf, Catch/Karaté, Yoga/Pilates, Musculation/Gymnastique, Penalty/Coup franc, Carton rouge/Carton jaune, Arbitre/Entraîneur, Gardien de but/Défenseur, Médaille/Coupe, Messi/Ronaldo, Eto'o/Drogba, Mbappé/Neymar, Coupe du monde/CAN, Échecs/Dames, Ludo/Monopoly, Poker/Belote, Loto/Casino, Cache-cache/Colin-maillard
Montre/Bracelet, Lunettes/Masque, Parfum/Savon, Chaussure/Sandale, Talons/Baskets, Chemise/T-shirt, Costume/Uniforme, Robe/Jupe, Jean/Short, Casquette/Chapeau, Écharpe/Cravate, Bague/Collier, Perruque/Tresses, Barbe/Moustache, Rouge à lèvres/Vernis, Tatouage/Piercing, Manteau/Pull, Chaussettes/Gants, Pyjama/Peignoir, Ceinture/Bretelles, Miroir/Vitre, Peigne/Brosse, Shampoing/Gel douche, Coton-tige/Cure-dent, Rasoir/Ciseaux
Canapé/Lit, Ordinateur/Tablette, Livre/Journal, Chaise/Tabouret, Table/Bureau, Armoire/Commode, Oreiller/Couverture, Rideau/Volet, Porte/Fenêtre, Clé/Cadenas, Lampe/Torche, Ventilateur/Climatiseur, Réfrigérateur/Congélateur, Four/Micro-ondes, Casserole/Marmite, Fourchette/Cuillère, Couteau/Machette, Assiette/Plateau, Balai/Aspirateur, Éponge/Serpillière, Marteau/Tournevis, Clou/Vis, Échelle/Escabeau, Parapluie/Parasol, Stylo/Crayon, Cahier/Agenda, Gomme/Correcteur, Horloge/Réveil, Pièce/Billet, Carte bancaire/Chèque, Portefeuille/Sac à main, Allumette/Briquet, Cigarette/Chicha, Poubelle/Recyclage, Seau/Bassine, Corde/Chaîne, Drapeau/Banderole, Trésor/Butin, Dictionnaire/Encyclopédie, Jumelles/Télescope
Vampire/Zombie, Fantôme/Démon, Ange/Fée, Sirène de mer/Mami Wata, Dragon/Dinosaure, Superman/Batman, Pirate/Corsaire, Cow-boy/Shérif, Ninja/Samouraï, Extraterrestre/Astronaute, Prince/Chevalier, Princesse/Reine, Paradis/Enfer, Potion/Poison, Baguette magique/Sceptre, Horoscope/Prophétie, Momie/Squelette, Géant/Ogre, Loup-garou/Yéti, Trône/Couronne
Spider-Man/Ant-Man, Iron Man/War Machine, Hulk/La Chose, Thor/Loki, Captain America/Captain Marvel, Black Panther/Black Widow, Wonder Woman/Supergirl, Flash/Quicksilver, Aquaman/Namor, Wolverine/Deadpool, Doctor Strange/Professeur Xavier, Catwoman/Harley Quinn, Joker/Pingouin, Thanos/Magneto, Venom/Carnage, Robin/Nightwing, Avengers/X-Men, Daredevil/Punisher, Tornade/Jean Grey, Green Lantern/Green Arrow
Burna Boy/Wizkid, Davido/Rema, Tiwa Savage/Yemi Alade, Ayra Starr/Tems, Fally Ipupa/Ferre Gola, Koffi Olomidé/Papa Wemba, Werrason/JB Mpiana, Manu Dibango/Fela Kuti, Youssou N'Dour/Salif Keita, Angélique Kidjo/Miriam Makeba, Alpha Blondy/Tiken Jah Fakoly, DJ Arafat/Serge Beynaud, Magic System/Kiff No Beat, Diamond Platnumz/Harmonize, Charlotte Dipanda/Daphné, Locko/Tenor, Stanley Enow/Jovi, Mr Leo/Salatiel, Lady Ponce/K-Tino, Richard Bona/Petit-Pays, Sadio Mané/Mohamed Salah, Riyad Mahrez/Achraf Hakimi, Victor Osimhen/Vincent Aboubakar, Roger Milla/George Weah, André Onana/Édouard Mendy, Yaya Touré/Michael Essien, Francis Ngannou/Israel Adesanya, Joel Embiid/Pascal Siakam, Trevor Noah/Michel Gohou, Lupita Nyong'o/Charlize Theron
Nelson Mandela/Thomas Sankara, Beyoncé/Rihanna, Michael Jackson/Prince le chanteur, Aya Nakamura/Wejdene, Gims/Dadju, Booba/Kaaris, Drake/Kanye West, Barack Obama/Donald Trump, Zidane/Thierry Henry, Will Smith/Denzel Washington, Harry Potter/Gandalf, Naruto/Sangoku, Mickey/Donald Duck, Tom et Jerry/Titi et Grosminet, Shrek/Hulk Hogan, Barbie/Cendrillon, Jackie Chan/Bruce Lee, Usain Bolt/Carl Lewis, Einstein/Newton, Cléopâtre/Néfertiti
"""


def lire_paires(texte):
    paires = []
    for morceau in texte.replace("\n", ",").split(","):
        mots = [m.strip() for m in morceau.split("/")]
        if len(mots) == 2 and all(mots) and mots[0] != mots[1] and tuple(mots) not in paires:
            paires.append(tuple(mots))
    return paires


def toutes_les_paires():
    perso = FICHIER_PERSO.read_text(encoding="utf-8") if FICHIER_PERSO.exists() else ""
    return lire_paires(MOTS + "\n" + perso)


REGLES = (
    "🕵️ <b>Undercover</b>\n\n"
    "• Les <b>Civils</b> ont tous le même mot.\n"
    "• L'<b>Undercover</b> a un mot proche, et il ne le sait pas.\n"
    "• <b>Mr. White</b> (possible dès 5 joueurs) n'a aucun mot : il bluffe.\n\n"
    "À chaque tour, chacun donne un indice d'un mot ou deux avec /indice, puis on vote. "
    "Ne dites jamais votre mot secret !\n\n"
    "🏆 Les Civils gagnent s'ils éliminent tous les infiltrés. Les infiltrés "
    "gagnent s'il ne reste qu'un Civil. Mr. White éliminé peut encore gagner "
    "en devinant le mot des Civils.\n\n"
    "/undercover ouvrir une partie · /passer sauter l'étape · /stop arrêter"
)
NOMS = {"civil": "Civil 👤", "undercover": "Undercover 🕵️", "white": "Mr. White 👻"}


# ---------- Journal ----------
# Jamais de mot secret, de rôle ni de vote en cours ici : l'hôte joue peut-être aussi.
journal = logging.getLogger("undercover")


def configurer_journal(token):
    """Terminal : une ligne claire par événement. Fichier : le détail, sans le token."""
    class SansToken(logging.Formatter):
        def format(self, record):
            return super().format(record).replace(token, "<token>")

    ecran = logging.StreamHandler()
    ecran.setLevel(logging.INFO)
    ecran.setFormatter(SansToken("%(asctime)s  %(message)s", "%H:%M:%S"))
    ecran.addFilter(lambda record: record.name == "undercover")
    fichier = RotatingFileHandler(FICHIER_ERREURS, maxBytes=500_000, backupCount=1,
                                  encoding="utf-8", delay=True)
    fichier.setLevel(logging.WARNING)
    fichier.setFormatter(SansToken("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.WARNING, handlers=[ecran, fichier])
    journal.setLevel(logging.INFO)


def noter(p, texte, *args):
    journal.info("[%s] " + texte, p.nom, *args)


def expliquer(erreur):
    if isinstance(erreur, Conflict):
        return "⚠️  Ce bot tourne déjà ailleurs avec le même token : arrête l'autre."
    if isinstance(erreur, NetworkError) and not isinstance(erreur, BadRequest):
        return "🌐 Connexion à Telegram perdue, nouvel essai automatique."
    if isinstance(erreur, TelegramError):
        return f"❌ Telegram a refusé une action : {erreur}"
    return f"❌ Erreur du bot : {type(erreur).__name__}: {erreur}"


_derniere_alerte = {}


async def sur_erreur(update, context):
    texte, maintenant = expliquer(context.error), asyncio.get_running_loop().time()
    if maintenant - _derniere_alerte.get(texte, float("-inf")) < 60:
        return  # même problème en boucle : une ligne par minute suffit
    _derniere_alerte[texte] = maintenant
    journal.error("%s", texte)
    logging.getLogger("detail").error("Détail", exc_info=context.error)


# ---------- Moteur ----------
hasard = random.SystemRandom()


def normalise(texte):
    t = unicodedata.normalize("NFD", texte.casefold().replace("œ", "oe"))
    t = "".join(c if c.isalnum() else " " for c in t if not unicodedata.combining(c))
    mots = t.split()
    if len(mots) > 1 and mots[0] in {"le", "la", "les", "l", "un", "une", "des", "du"}:
        mots = mots[1:]
    return " ".join(mots)


def meme_mot(a, b):
    """Compare sans tenir compte des accents, majuscules, articles, espaces, tirets ni pluriels."""
    def cle(texte):
        return "".join(m.rstrip("sx") or m for m in normalise(texte).split())
    return cle(a) == cle(b)


def repartition(n):
    """Tire au sort le nombre (d'undercovers, de Mr. White) pour n joueurs."""
    maxi = 1 if n < 5 else 2 if n < 7 else 3 if n < 9 else 4 if n < 12 else 5
    total = hasard.randint(max(1, maxi - 1), maxi)
    white = hasard.randint(0, min(total - 1, 2 if n >= 12 else 1))
    return total - white, white


def tirer_paire(chat_id):
    """Une paire au hasard, sans répétition dans le groupe tant qu'il en reste."""
    try:
        historique = json.loads(FICHIER_HISTORIQUE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        historique = {}
    vues = historique.get(str(chat_id), [])
    paires = toutes_les_paires()
    restantes = [p for p in paires if "/".join(p) not in vues]
    if not restantes:
        restantes, vues = paires, []
    paire = hasard.choice(restantes)
    historique[str(chat_id)] = vues + ["/".join(paire)]
    try:
        FICHIER_HISTORIQUE.write_text(json.dumps(historique, ensure_ascii=False), encoding="utf-8")
    except OSError:
        journal.warning("⚠️  Historique des paires non enregistré")
    return paire


class Partie:
    def __init__(self, chat_id, hote):
        self.chat_id, self.hote = chat_id, hote
        self.nom = "groupe"        # titre du groupe, pour le journal
        self.joueurs = {}          # id -> prénom
        self.phase = "salon"       # salon, indices, vote, white, fin
        self.roles, self.vivants, self.ordre = {}, [], []
        self.mot_civil = self.mot_undercover = ""
        self.tour, self.indices, self.votes, self.candidats = 0, {}, {}, []
        self.tous_indices = set()
        self.revote, self.accuse = False, None
        self.apercus = {}          # votant -> son message privé, avec son choix en rouge
        self.texte_vote = ""
        self.question = None       # message du bot qui demande un mot
        self.proposition = None    # (texte, numéro, message) en attente de validation
        self.numero = 0
        self.compo, self.fin_etape = (0, 0), 0.0
        self.etape = 0             # change à chaque étape : périme minuteurs et boutons
        self.verrou = asyncio.Lock()

    def distribuer(self):
        ids = list(self.joueurs)
        hasard.shuffle(ids)
        u, w = self.compo = repartition(len(ids))
        roles = ["undercover"] * u + ["white"] * w
        roles += ["civil"] * (len(ids) - len(roles))
        self.roles = dict(zip(ids, roles))
        self.mot_civil, self.mot_undercover = hasard.sample(tirer_paire(self.chat_id), 2)
        self.vivants = list(self.joueurs)

    def mot_de(self, uid):
        return {"civil": self.mot_civil, "undercover": self.mot_undercover}.get(self.roles[uid])

    def nouvel_ordre(self):
        ordre = hasard.sample(self.vivants, len(self.vivants))
        # Mr. White ne parle jamais en premier.
        i = next(i for i, u in enumerate(ordre) if self.roles[u] != "white")
        self.ordre = ordre[i:] + ordre[:i]

    def plus_votes(self):
        if not self.votes:
            return []
        voix = list(self.votes.values())
        maxi = max(voix.count(c) for c in set(voix))
        return [c for c in self.candidats if voix.count(c) == maxi]

    def vainqueur(self):
        civils = sum(self.roles[u] == "civil" for u in self.vivants)
        if civils == len(self.vivants):
            return "civils"
        return "infiltres" if civils <= 1 else None


# ---------- Déroulé ----------
parties = {}      # chat_id -> Partie
_taches = set()   # garde une référence aux minuteurs


def lien(p, uid):
    return f'<a href="tg://user?id={uid}">{escape(p.joueurs[uid])}</a>'


async def envoyer(bot, p, texte, clavier=None):
    return await bot.send_message(p.chat_id, texte, parse_mode=ParseMode.HTML,
                                  reply_markup=clavier)


def minuteur(bot, p, secondes, action):
    p.etape += 1
    etape = p.etape
    p.fin_etape = asyncio.get_running_loop().time() + secondes

    async def attendre():
        await asyncio.sleep(secondes)
        async with p.verrou:
            if p.etape == etape and p.phase != "fin":
                await action(bot, p)

    lancer(attendre())


def lancer(coroutine):
    tache = asyncio.create_task(coroutine)
    _taches.add(tache)
    tache.add_done_callback(_taches.discard)


def barre(restant, total):
    plein = max(0, min(10, round(10 * restant / total)))
    couleur = "🟩" if restant > total / 2 else "🟧" if restant > 10 else "🟥"
    return f"⏱ {couleur * plein}{'⬜' * (10 - plein)} <b>{restant} s</b>"


async def chrono(bot, p, etape, total, message=None, texte="", clavier=None):
    """Compte à rebours visible. Sans message fourni, il en crée un puis l'efface."""
    a_part = message is None
    apercus = p.apercus
    heure = asyncio.get_running_loop().time
    reperes = [t for t in range(total - INTERVALLE_CHRONO, 10, -INTERVALLE_CHRONO)] + [10, 5]

    def contenu(restant):
        return contenu_vote(p, restant) if p.phase == "vote" else barre(restant, total)

    async def actualiser(restant):
        try:
            await message.edit_text(contenu(restant), parse_mode=ParseMode.HTML,
                                    reply_markup=clavier)
        except TelegramError as e:
            journal.debug("Chrono non actualisé : %s", e)
        for uid in list(apercus):
            async with p.verrou:  # évite de réafficher un ancien choix
                if p.etape != etape or p.phase != "vote":
                    return
                await actualiser_apercu(bot, p, uid)

    votes_affiches, derniere = {}, heure()
    try:
        if a_part:
            await asyncio.sleep(1.5)  # inutile si le joueur répond aussitôt
            if p.etape != etape or p.phase == "fin":
                return
            message = await envoyer(bot, p, contenu(round(p.fin_etape - heure())), clavier)
        for repere in reperes:
            attente = p.fin_etape - repere - heure()
            if attente < 0:
                continue
            while attente > 0 and p.etape == etape and p.phase != "fin":
                await asyncio.sleep(min(attente, 1))
                attente = p.fin_etape - repere - heure()
                if (p.phase == "vote" and p.etape == etape and attente > 2
                        and votes_affiches != p.votes and heure() - derniere >= INTERVALLE_VOTES):
                    votes_affiches, derniere = dict(p.votes), heure()
                    await actualiser(round(p.fin_etape - heure()))
            if p.etape != etape or p.phase == "fin":
                break
            votes_affiches, derniere = dict(p.votes), heure()
            await actualiser(repere)
        while p.etape == etape and p.phase != "fin":
            await asyncio.sleep(0.5)
        if a_part:
            await message.delete()
        else:
            await effacer_apercus(bot, p.chat_id, apercus)
            await message.edit_text(f"{texte}🔒 <b>Vote clos</b>", parse_mode=ParseMode.HTML)
    except TelegramError as e:
        journal.debug("Chrono interrompu : %s", e)


def bouton_mot():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔐 Voir mon mot", callback_data="mot", style="primary")]])


def vue_salon(p):
    noms = "\n".join(f"• {escape(n)}" for n in p.joueurs.values())
    texte = (f"🕵️ <b>Undercover</b> : qui joue ?\n\n{noms}\n\n"
             f"{len(p.joueurs)} joueur(s), minimum {MIN_JOUEURS}. /regles pour les règles.")
    clavier = InlineKeyboardMarkup([
        [InlineKeyboardButton("✋ Rejoindre", callback_data="join", style="success"),
         InlineKeyboardButton("🚪 Quitter", callback_data="leave")],
        [InlineKeyboardButton("▶️ Lancer", callback_data="go", style="primary")]])
    return texte, clavier


async def debut_tour(bot, p):
    p.tour += 1
    p.phase, p.indices, p.revote = "indices", {}, False
    p.nouvel_ordre()
    noter(p, "🔔 Tour %s, %s joueurs en vie", p.tour, len(p.vivants))
    ordre = " → ".join(escape(p.joueurs[u]) for u in p.ordre)
    await envoyer(bot, p, f"🔔 <b>Tour {p.tour}</b>\nOrdre : {ordre}", bouton_mot())
    await demander_indice(bot, p)


async def poser_question(bot, p, texte, clavier=None):
    p.proposition = None
    p.question = (await envoyer(bot, p, texte, clavier)).message_id


async def repondre(bot, msg, uid, texte, clavier=None):
    """Répond à une commande. Si elle était invisible pour le groupe, la réponse l'est aussi."""
    invisible = msg.api_kwargs.get("ephemeral_message_id")
    if not invisible:  # Telegram trop ancien chez le joueur : sa commande était publique
        return await msg.reply_text(texte, parse_mode=ParseMode.HTML, reply_markup=clavier)
    params = {"chat_id": msg.chat_id, "text": texte, "parse_mode": "HTML",
              "reply_parameters": {"ephemeral_message_id": invisible},
              "ephemeral_message_parameters": {"receiver_user_id": uid}}
    if clavier:
        params["reply_markup"] = clavier.to_dict()
    envoye = await bot.do_api_request("sendMessage", params)
    return {uid: envoye["ephemeral_message_id"]}


async def retirer_proposition(bot, p):
    """Efface la demande de validation en attente, s'il y en a une."""
    if not p.proposition:
        return
    message, p.proposition = p.proposition[2], None
    if isinstance(message, dict):
        await effacer_apercus(bot, p.chat_id, message)
        return
    try:
        await message.delete()
    except TelegramError as e:
        journal.debug("Validation non effacée : %s", e)


async def demander_indice(bot, p):
    if len(p.indices) == len(p.ordre):
        p.candidats = list(p.vivants)
        await ouvrir_vote(bot, p)
        return
    uid = p.ordre[len(p.indices)]
    minuteur(bot, p, DUREE_INDICE, sauter_indice)
    await poser_question(bot, p, f"🎤 {lien(p, uid)}, à toi ! Écris <code>/indice</code> suivi de ton "
                                 f"indice, par exemple : /indice sucré\n🤫 Personne ne le voit avant "
                                 f"que tu valides ({DUREE_INDICE} s).")
    lancer(chrono(bot, p, p.etape, DUREE_INDICE, clavier=bouton_mot()))


async def sauter_indice(bot, p):
    await retirer_proposition(bot, p)
    uid = p.ordre[len(p.indices)]
    p.indices[uid] = "(rien)"
    noter(p, "⏭  %s n'a pas donné d'indice", p.joueurs[uid])
    await demander_indice(bot, p)


def clavier_vote(p, choix=None):
    """Un bouton par candidat, sans couleur sauf le choix du votant, en rouge."""
    return InlineKeyboardMarkup([[InlineKeyboardButton(
        f"☠️ {p.joueurs[u]}", callback_data=f"v:{p.etape}:{u}",
        style="danger" if u == choix else None)] for u in p.candidats])


def contenu_vote(p, restant=None):
    if restant is None:
        restant = max(0, round(p.fin_etape - asyncio.get_running_loop().time()))
    return (f"{p.texte_vote}{barre(restant, DUREE_VOTE)}\n"
            f"🗳 <b>{len(p.votes)}/{len(p.vivants)}</b> ont voté")


def apercu_vote(p, uid):
    """Ce que voit un votant, et lui seul : le vote, avec son choix en rouge."""
    return {"text": contenu_vote(p) + "\n\n🔴 Ton choix est en rouge, toi seul le vois.",
            "parse_mode": "HTML", "reply_markup": clavier_vote(p, p.votes.get(uid)).to_dict()}


async def actualiser_apercu(bot, p, uid):
    try:
        await bot.do_api_request("editEphemeralMessageText", {
            "chat_id": p.chat_id, "receiver_user_id": uid,
            "ephemeral_message_id": p.apercus[uid], **apercu_vote(p, uid)})
    except TelegramError as e:
        journal.debug("Aperçu du vote non actualisé : %s", e)


async def montrer_choix(bot, p, q):
    uid = q.from_user.id
    if uid in p.apercus:
        await actualiser_apercu(bot, p, uid)
        return
    try:
        message = await bot.do_api_request("sendMessage", {
            **apercu_vote(p, uid),
            "ephemeral_message_parameters": {"callback_query_id": q.id,
                                             "replace_callback_query_message": True}})
        p.apercus[uid] = message["ephemeral_message_id"]
    except (TelegramError, KeyError) as e:
        journal.warning("⚠️  Choix du vote non affiché en rouge (le vote compte) : %s", e)


async def effacer_apercus(bot, chat_id, apercus):
    for uid, numero in apercus.items():
        try:
            await bot.do_api_request("deleteEphemeralMessage", {
                "chat_id": chat_id, "receiver_user_id": uid, "ephemeral_message_id": numero})
        except TelegramError as e:
            journal.debug("Aperçu du vote non effacé : %s", e)


async def ouvrir_vote(bot, p):
    p.phase, p.votes, p.apercus = "vote", {}, {}
    noter(p, "🗳  %s ouvert", "Second vote" if p.revote else "Vote")
    minuteur(bot, p, DUREE_VOTE, cloturer_vote)
    recap = "\n".join(f"• {escape(p.joueurs[u])} : <i>{escape(i)}</i>"
                      for u, i in p.indices.items())
    titre = "⚖️ <b>Égalité, on revote</b>" if p.revote else "🗳 <b>Qui est l'infiltré ?</b>"
    texte = p.texte_vote = (f"{titre}\n\n{recap}\n\nVote secret, modifiable tant que tout le monde "
                            "n'a pas voté.\n\n")
    clavier = clavier_vote(p)
    message = await envoyer(bot, p, contenu_vote(p, DUREE_VOTE), clavier)
    lancer(chrono(bot, p, p.etape, DUREE_VOTE, message, texte, clavier))


async def cloturer_vote(bot, p):
    p.etape += 1  # ferme le vote et son chrono
    noter(p, "📊 Vote clos : %s/%s ont voté", len(p.votes), len(p.vivants))
    detail = "\n".join(f"{escape(p.joueurs[a])} → {escape(p.joueurs[b])}"
                       for a, b in p.votes.items()) or "Aucun vote."
    await envoyer(bot, p, f"📊 <b>Votes</b>\n{detail}")
    tete = p.plus_votes()
    if len(tete) == 1:
        await eliminer(bot, p, tete[0])
    elif tete and not p.revote:
        p.revote, p.candidats = True, tete
        await ouvrir_vote(bot, p)
    elif not p.votes and all(i == "(rien)" for i in p.indices.values()):
        await terminer(bot, p, "💤 <b>Plus personne ne joue, partie arrêtée.</b>")
    else:
        await envoyer(bot, p, "🤷 Personne n'est éliminé.")
        await debut_tour(bot, p)


async def eliminer(bot, p, uid):
    p.vivants.remove(uid)
    role = p.roles[uid]
    noter(p, "☠️  %s est éliminé (%s)", p.joueurs[uid], NOMS[role])
    await envoyer(bot, p, f"☠️ {lien(p, uid)} est éliminé. C'était : <b>{NOMS[role]}</b>")
    if role == "white":
        p.phase, p.accuse = "white", uid
        minuteur(bot, p, DUREE_WHITE, fin_white)
        await poser_question(bot, p, f"👻 {lien(p, uid)}, dernière chance : <b>réponds à ce message</b> "
                                     f"avec le mot des Civils, puis valide ({DUREE_WHITE} s).",
                             ForceReply(selective=True, input_field_placeholder="Le mot des Civils"))
        lancer(chrono(bot, p, p.etape, DUREE_WHITE))
    else:
        await suite(bot, p)


async def fin_white(bot, p):
    """Juge le mot proposé. À la fin du temps, un mot écrit mais pas validé compte aussi."""
    texte = p.proposition[0] if p.proposition else ""
    await retirer_proposition(bot, p)
    p.etape += 1
    if texte:
        noter(p, "👻 %s propose : %s", p.joueurs[p.accuse], texte)
        await envoyer(bot, p, f"👻 {escape(p.joueurs[p.accuse])} propose : <b>{escape(texte)}</b>")
    if texte and meme_mot(texte, p.mot_civil):
        await terminer(bot, p, "👻 <b>Mr. White a trouvé le mot et gagne !</b>")
        return
    await envoyer(bot, p, "❌ Raté, Mr. White n'a pas trouvé.")
    await suite(bot, p)


async def suite(bot, p):
    gagnant = p.vainqueur()
    if gagnant == "civils":
        await terminer(bot, p, "🎉 <b>Les Civils gagnent !</b>")
    elif gagnant:
        await terminer(bot, p, "😈 <b>Les infiltrés gagnent !</b>")
    else:
        await debut_tour(bot, p)


async def terminer(bot, p, titre):
    p.phase = "fin"
    noter(p, "🏁 %s", titre.replace("<b>", "").replace("</b>", ""))
    parties.pop(p.chat_id, None)
    roles = "\n".join(f"• {escape(p.joueurs[u])} : {NOMS[r]}" for u, r in p.roles.items())
    await envoyer(bot, p, f"{titre}\n\nMot des Civils : <b>{p.mot_civil}</b>\n"
                          f"Mot de l'Undercover : <b>{p.mot_undercover}</b>\n\n{roles}\n\n"
                          "/undercover pour rejouer")


# ---------- Commandes, messages, boutons ----------
async def cmd_regles(update, context):
    await update.effective_message.reply_text(REGLES, parse_mode=ParseMode.HTML)


async def cmd_undercover(update, context):
    chat, user = update.effective_chat, update.effective_user
    if chat.type == "private":
        await update.effective_message.reply_text("Ajoute-moi à un groupe, puis tape /undercover là-bas.")
        return
    if chat.id in parties:
        await update.effective_message.reply_text("Une partie est déjà ouverte ici. /stop pour l'arrêter.")
        return
    p = parties[chat.id] = Partie(chat.id, user.id)
    p.joueurs[user.id] = user.first_name
    p.nom = chat.title or "groupe"
    noter(p, "🎲 Partie ouverte par %s", user.first_name)
    await envoyer(context.bot, p, *vue_salon(p))


async def est_maitre(update, context, p):
    """L'hôte de la partie ou un admin du groupe."""
    uid = update.effective_user.id
    if uid == p.hote:
        return True
    membre = await context.bot.get_chat_member(p.chat_id, uid)
    return membre.status in ("administrator", "creator")


async def cmd_stop(update, context):
    p = parties.get(update.effective_chat.id)
    if not p:
        return
    if not await est_maitre(update, context, p):
        await update.effective_message.reply_text("Seul l'hôte ou un admin peut arrêter la partie.")
        return
    async with p.verrou:
        if p.phase != "fin":
            p.phase = "fin"
            parties.pop(p.chat_id, None)
            noter(p, "🛑 Partie arrêtée par %s", update.effective_user.first_name)
            await envoyer(context.bot, p, "🛑 Partie arrêtée.")


async def cmd_passer(update, context):
    p = parties.get(update.effective_chat.id)
    if not p or not await est_maitre(update, context, p):
        return
    async with p.verrou:
        action = {"indices": sauter_indice, "vote": cloturer_vote, "white": fin_white}.get(p.phase)
        if action:
            await action(context.bot, p)


async def cmd_proposer(update, context):
    """/indice et /deviner : invisibles pour le groupe, et rien n'est pris sans validation."""
    msg, uid = update.effective_message, update.effective_user.id
    p = parties.get(update.effective_chat.id)
    if not p:
        await repondre(context.bot, msg, uid, "Aucune partie en cours. /undercover pour en ouvrir une.")
        return
    async with p.verrou:
        texte = " ".join(context.args)[:60]
        commande = "/deviner" if p.phase == "white" else "/indice"
        refus = None
        if uid != joueur_attendu(p):
            refus = "Ce n'est pas à toi de proposer un mot."
        elif not texte:
            refus = f"Écris le mot juste après la commande, par exemple : <code>{commande} sucré</code>"
        elif p.phase == "indices" and len(texte.split()) > MOTS_MAX_INDICE:
            refus = "Trop long : un mot ou deux. Recommence avec /indice."
        elif p.phase == "indices" and normalise(texte) in p.tous_indices:
            refus = "Déjà dit ! Propose un autre indice avec /indice."
        if refus:
            await repondre(context.bot, msg, uid, refus)
            return
        await proposer(context.bot, p, msg, uid, texte)


async def proposer(bot, p, msg, uid, texte):
    await retirer_proposition(bot, p)
    p.numero += 1
    message = await repondre(
        bot, msg, uid, f"Tu confirmes : <b>{escape(texte)}</b> ?",
        InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Valider", callback_data=f"p:oui:{p.numero}", style="success"),
            InlineKeyboardButton("✏️ Changer", callback_data=f"p:non:{p.numero}")]]))
    p.proposition = (texte, p.numero, message)


async def sur_message(update, context):
    msg, uid = update.effective_message, update.effective_user.id
    p = parties.get(update.effective_chat.id)
    if not p:
        return
    async with p.verrou:
        if uid != joueur_attendu(p):
            return
        if p.phase == "white":  # éliminé, il n'a rien à cacher : tout message est une proposition
            await proposer(context.bot, p, msg, uid, " ".join(msg.text.split())[:60])
        elif msg.reply_to_message and msg.reply_to_message.message_id == p.question:
            await msg.reply_text("Pas compté, tout le monde le voit ! Écris plutôt /indice suivi de ton mot.")


def joueur_attendu(p):
    if p.phase == "indices":
        return p.ordre[len(p.indices)]
    return p.accuse if p.phase == "white" else None


async def bouton_proposition(q, bot, p, uid, data):
    _, reponse, numero = data.split(":")
    if not p.proposition or int(numero) != p.proposition[1]:
        await q.answer("Trop tard, ce n'est plus en attente.")
    elif uid != joueur_attendu(p):
        await q.answer("Ce n'est pas à toi de valider.", show_alert=True)
    elif reponse == "non":
        await q.answer("Pas compté. Propose un autre mot de la même façon.", show_alert=True)
        await retirer_proposition(bot, p)
    else:
        await q.answer("C'est validé !")
        if p.phase == "white":
            await fin_white(bot, p)
            return
        texte = p.proposition[0]
        await retirer_proposition(bot, p)
        await envoyer(bot, p, f"💬 {escape(p.joueurs[uid])} : <b>{escape(texte)}</b>")
        p.tous_indices.add(normalise(texte))
        p.indices[uid] = texte
        noter(p, "💬 %s : %s", p.joueurs[uid], texte)
        await demander_indice(bot, p)


async def sur_bouton(update, context):
    q = update.callback_query
    uid, data = q.from_user.id, q.data
    p = parties.get(update.effective_chat.id)
    if not p:
        await q.answer("Cette partie est terminée.")
        return
    async with p.verrou:
        if data == "mot":
            if uid not in p.roles:
                await q.answer("Tu ne joues pas dans cette partie.", show_alert=True)
            else:
                mot = p.mot_de(uid)
                await q.answer(f"Ton mot : {mot}" if mot else
                               "Tu es Mr. White 👻 Pas de mot : écoute et bluffe !", show_alert=True)
        elif data in ("join", "leave", "go"):
            await bouton_salon(q, context.bot, p, uid, data)
        elif data.startswith("p:"):
            await bouton_proposition(q, context.bot, p, uid, data)
        elif data.startswith("v:"):
            _, etape, cible = data.split(":")
            cible = int(cible)
            if p.phase != "vote" or int(etape) != p.etape:
                await q.answer("Ce vote est clos.")
            elif uid not in p.vivants:
                await q.answer("Seuls les joueurs en vie votent.", show_alert=True)
            elif uid == cible:
                await q.answer("Tu ne peux pas voter contre toi.", show_alert=True)
            else:
                change = p.votes.get(uid) != cible
                p.votes[uid] = cible
                if change and len(p.votes) < len(p.vivants):
                    await montrer_choix(context.bot, p, q)
                await q.answer(f"Vote contre {p.joueurs[cible]} ({len(p.votes)}/{len(p.vivants)})")
                if len(p.votes) == len(p.vivants):
                    await cloturer_vote(context.bot, p)


async def bouton_salon(q, bot, p, uid, data):
    if p.phase != "salon":
        await q.answer("La partie a déjà commencé.")
    elif data == "go":
        if uid != p.hote:
            await q.answer("Seul l'hôte peut lancer.", show_alert=True)
        elif len(p.joueurs) < MIN_JOUEURS:
            await q.answer(f"Il faut au moins {MIN_JOUEURS} joueurs.", show_alert=True)
        else:
            await q.answer()
            await q.edit_message_reply_markup(None)
            p.distribuer()
            u, w = p.compo
            noter(p, "🎬 C'est parti avec %s joueurs", len(p.joueurs))
            await envoyer(bot, p, f"🎬 C'est parti ! Infiltrés : {u} Undercover, {w} Mr. White.\n"
                                  "Touchez le bouton : vous seul verrez votre mot.", bouton_mot())
            await debut_tour(bot, p)
    elif data == "join" and (uid in p.joueurs or len(p.joueurs) >= MAX_JOUEURS):
        await q.answer("Tu es déjà inscrit." if uid in p.joueurs else "La partie est complète.")
    elif data == "leave" and (uid not in p.joueurs or uid == p.hote):
        await q.answer("L'hôte ne peut pas quitter : /stop." if uid == p.hote else "Tu n'es pas inscrit.")
    else:
        if data == "join":
            p.joueurs[uid] = q.from_user.first_name
            noter(p, "➕ %s rejoint (%s joueurs)", p.joueurs[uid], len(p.joueurs))
        else:
            noter(p, "➖ %s quitte (%s joueurs)", p.joueurs.pop(uid), len(p.joueurs) - 1)
        await q.answer("C'est noté !")
        texte, clavier = vue_salon(p)
        await q.edit_message_text(texte, parse_mode=ParseMode.HTML, reply_markup=clavier)


async def au_demarrage(app):
    await app.bot.set_my_commands([
        ("undercover", "Ouvrir une partie"),
        BotCommand("indice", "Donner ton indice, invisible jusqu'à validation",
                   api_kwargs={"is_ephemeral": True}),
        BotCommand("deviner", "Mr. White : deviner le mot des Civils",
                   api_kwargs={"is_ephemeral": True}),
        ("regles", "Voir les règles"),
        ("passer", "Sauter l'étape en cours (hôte)"), ("stop", "Arrêter la partie (hôte)")])
    journal.info("✅ Bot connecté : @%s. Tape /undercover dans ton groupe. Arrêt : Ctrl+C.",
                 app.bot.username)


async def a_l_arret(app):
    for tache in list(_taches):
        tache.cancel()
    await asyncio.gather(*_taches, return_exceptions=True)
    journal.info("👋 Bot arrêté.")


class Limiteur(AIORateLimiter):
    """Les messages éphémères n'encombrent pas le groupe : ils ne ralentissent pas la partie."""
    async def process_request(self, callback, args, kwargs, endpoint, data, rate_limit_args):
        if "Ephemeral" in endpoint or "ephemeral_message_parameters" in data:
            return await callback(*args, **kwargs)
        return await super().process_request(callback, args, kwargs, endpoint, data, rate_limit_args)


def construire(token):
    # Répond quand même si la commande a été supprimée du groupe entre-temps.
    app = (Application.builder().token(token)
           .defaults(Defaults(allow_sending_without_reply=True))
           .rate_limiter(Limiteur(max_retries=3)).post_init(au_demarrage)
           .post_stop(a_l_arret).build())
    app.add_handler(CommandHandler("undercover", cmd_undercover))
    app.add_handler(CommandHandler(["regles", "start", "help"], cmd_regles))
    app.add_handler(CommandHandler(["indice", "deviner"], cmd_proposer,
                                   filters.ChatType.GROUPS & filters.UpdateType.MESSAGE))
    app.add_handler(CommandHandler("passer", cmd_passer))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(CallbackQueryHandler(sur_bouton))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND
                                   & filters.UpdateType.MESSAGE, sur_message))
    app.add_error_handler(sur_erreur)
    return app


if __name__ == "__main__":
    jeton = os.environ.get("UNDERCOVER_TOKEN")
    if not jeton:
        raise SystemExit("Définis UNDERCOVER_TOKEN avec le token donné par @BotFather.")
    configurer_journal(jeton)
    try:
        construire(jeton).run_polling(allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY])
    except InvalidToken:
        raise SystemExit("❌ Token refusé par Telegram. Vérifie-le dans @BotFather.") from None
