"""Bot Telegram Undercover : tout se joue dans le groupe, sans message privé.

Installation : pip install "python-telegram-bot[rate-limiter]>=21"
Lancement    : UNDERCOVER_TOKEN="123:abc" python3 undercover_bot.py
"""
import asyncio
import logging
import os
import random
import unicodedata
from html import escape

from telegram import ForceReply, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (AIORateLimiter, Application, CallbackQueryHandler,
                          CommandHandler, MessageHandler, filters)

# ---------- Réglages ----------
MIN_JOUEURS, MAX_JOUEURS = 3, 16
DUREE_INDICE = 90   # secondes pour donner son indice
DUREE_VOTE = 120    # secondes pour voter
DUREE_WHITE = 60    # secondes pour que Mr. White devine

# Une paire = deux mots proches. Ajoute les tiennes ici.
PAIRES = [
    ("Ndolé", "Eru"), ("Makossa", "Bikutsi"), ("Beignet", "Croissant"),
    ("Plantain", "Banane"), ("Bissap", "Jus de raisin"), ("Attiéké", "Couscous"),
    ("Douala", "Yaoundé"), ("Moto-taxi", "Taxi"), ("Tontine", "Banque"),
    ("Vin rouge", "Vin blanc"), ("Whisky", "Cognac"), ("Champagne", "Bière"),
    ("Café", "Thé"), ("Pizza", "Burger"), ("Sucre", "Miel"),
    ("Mayonnaise", "Ketchup"), ("Mangue", "Papaye"), ("Glace", "Yaourt"),
    ("WhatsApp", "Telegram"), ("TikTok", "YouTube"), ("Facebook", "Instagram"),
    ("DJ", "Chanteur"), ("Guitare", "Piano"), ("Boîte de nuit", "Bar"),
    ("Mariage", "Anniversaire"), ("Église", "Mosquée"), ("Plage", "Piscine"),
    ("Avion", "Hélicoptère"), ("Train", "Métro"), ("Vélo", "Trottinette"),
    ("Médecin", "Infirmier"), ("Policier", "Gendarme"), ("Avocat", "Juge"),
    ("Professeur", "Élève"), ("Président", "Roi"), ("Voisin", "Colocataire"),
    ("Lion", "Tigre"), ("Chien", "Loup"), ("Crocodile", "Serpent"),
    ("Abeille", "Guêpe"), ("Football", "Basket"), ("Boxe", "Judo"),
    ("Montre", "Bracelet"), ("Lunettes", "Masque"), ("Parfum", "Savon"),
    ("Canapé", "Lit"), ("Ordinateur", "Tablette"), ("Livre", "Journal"),
    ("Secret", "Mensonge"), ("Jalousie", "Colère"), ("Rêve", "Cauchemar"),
    ("Soleil", "Lune"), ("Pluie", "Neige"), ("Vampire", "Zombie"),
]

REGLES = (
    "🕵️ <b>Undercover</b>\n\n"
    "• Les <b>Civils</b> ont tous le même mot.\n"
    "• L'<b>Undercover</b> a un mot proche, et il ne le sait pas.\n"
    "• <b>Mr. White</b> (dès 5 joueurs) n'a aucun mot : il bluffe.\n\n"
    "À chaque tour, chacun donne un indice d'un mot ou deux, puis on vote. "
    "Ne dites jamais votre mot secret !\n\n"
    "🏆 Les Civils gagnent s'ils éliminent tous les infiltrés. Les infiltrés "
    "gagnent s'il ne reste qu'un Civil. Mr. White éliminé peut encore gagner "
    "en devinant le mot des Civils.\n\n"
    "/undercover ouvrir une partie · /passer sauter l'étape · /stop arrêter"
)
NOMS = {"civil": "Civil 👤", "undercover": "Undercover 🕵️", "white": "Mr. White 👻"}


# ---------- Moteur ----------
def normalise(texte):
    t = unicodedata.normalize("NFD", texte.casefold())
    t = "".join(c if c.isalnum() else " " for c in t if not unicodedata.combining(c))
    mots = t.split()
    if len(mots) > 1 and mots[0] in {"le", "la", "les", "l", "un", "une", "des", "du"}:
        mots = mots[1:]
    return " ".join(mots)


def repartition(n):
    """Nombre (d'undercovers, de Mr. White) pour n joueurs."""
    if n < 5:
        return 1, 0
    if n < 7:
        return 1, 1
    if n < 9:
        return 2, 1
    if n < 12:
        return 3, 1
    return 3, 2


class Partie:
    def __init__(self, chat_id, hote):
        self.chat_id, self.hote = chat_id, hote
        self.joueurs = {}          # id -> prénom
        self.phase = "salon"       # salon, indices, vote, white, fin
        self.roles, self.vivants, self.ordre = {}, [], []
        self.mot_civil = self.mot_undercover = ""
        self.tour, self.indices, self.votes, self.candidats = 0, {}, {}, []
        self.tous_indices = set()
        self.revote, self.accuse = False, None
        self.etape = 0             # change à chaque étape : périme minuteurs et boutons
        self.verrou = asyncio.Lock()

    def distribuer(self):
        ids = list(self.joueurs)
        random.shuffle(ids)
        u, w = repartition(len(ids))
        roles = ["undercover"] * u + ["white"] * w
        roles += ["civil"] * (len(ids) - len(roles))
        self.roles = dict(zip(ids, roles))
        self.mot_civil, self.mot_undercover = random.sample(random.choice(PAIRES), 2)
        self.vivants = list(self.joueurs)

    def mot_de(self, uid):
        return {"civil": self.mot_civil, "undercover": self.mot_undercover}.get(self.roles[uid])

    def nouvel_ordre(self):
        ordre = random.sample(self.vivants, len(self.vivants))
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

    async def attendre():
        await asyncio.sleep(secondes)
        async with p.verrou:
            if p.etape == etape and p.phase != "fin":
                await action(bot, p)

    tache = asyncio.create_task(attendre())
    _taches.add(tache)
    tache.add_done_callback(_taches.discard)


def bouton_mot():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔐 Voir mon mot", callback_data="mot")]])


def vue_salon(p):
    noms = "\n".join(f"• {escape(n)}" for n in p.joueurs.values())
    texte = (f"🕵️ <b>Undercover</b> : qui joue ?\n\n{noms}\n\n"
             f"{len(p.joueurs)} joueur(s), minimum {MIN_JOUEURS}. /regles pour les règles.")
    clavier = InlineKeyboardMarkup([
        [InlineKeyboardButton("✋ Rejoindre", callback_data="join"),
         InlineKeyboardButton("🚪 Quitter", callback_data="leave")],
        [InlineKeyboardButton("▶️ Lancer", callback_data="go")]])
    return texte, clavier


async def debut_tour(bot, p):
    p.tour += 1
    p.phase, p.indices, p.revote = "indices", {}, False
    p.nouvel_ordre()
    ordre = " → ".join(escape(p.joueurs[u]) for u in p.ordre)
    await envoyer(bot, p, f"🔔 <b>Tour {p.tour}</b>\nOrdre : {ordre}", bouton_mot())
    await demander_indice(bot, p)


async def demander_indice(bot, p):
    if len(p.indices) == len(p.ordre):
        p.candidats = list(p.vivants)
        await ouvrir_vote(bot, p)
        return
    uid = p.ordre[len(p.indices)]
    minuteur(bot, p, DUREE_INDICE, sauter_indice)
    await envoyer(bot, p, f"🎤 {lien(p, uid)}, <b>réponds à ce message</b> avec ton indice "
                          f"({DUREE_INDICE} s).",
                  ForceReply(selective=True, input_field_placeholder="Ton indice"))


async def sauter_indice(bot, p):
    p.indices[p.ordre[len(p.indices)]] = "(rien)"
    await demander_indice(bot, p)


async def ouvrir_vote(bot, p):
    p.phase, p.votes = "vote", {}
    minuteur(bot, p, DUREE_VOTE, cloturer_vote)
    recap = "\n".join(f"• {escape(p.joueurs[u])} : <i>{escape(i)}</i>"
                      for u, i in p.indices.items())
    boutons = [[InlineKeyboardButton(p.joueurs[u], callback_data=f"v:{p.etape}:{u}")]
               for u in p.candidats]
    titre = "⚖️ <b>Égalité, on revote</b>" if p.revote else "🗳 <b>Qui est l'infiltré ?</b>"
    await envoyer(bot, p, f"{titre}\n\n{recap}\n\nVote secret, modifiable tant que tout le "
                          f"monde n'a pas voté ({DUREE_VOTE} s).", InlineKeyboardMarkup(boutons))


async def cloturer_vote(bot, p):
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
    await envoyer(bot, p, f"☠️ {lien(p, uid)} est éliminé. C'était : <b>{NOMS[role]}</b>")
    if role == "white":
        p.phase, p.accuse = "white", uid
        minuteur(bot, p, DUREE_WHITE, white_rate)
        await envoyer(bot, p, f"👻 {lien(p, uid)}, dernière chance : <b>réponds à ce message</b> "
                              f"avec le mot des Civils ({DUREE_WHITE} s).",
                      ForceReply(selective=True, input_field_placeholder="Le mot des Civils"))
    else:
        await suite(bot, p)


async def white_rate(bot, p):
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
            await envoyer(context.bot, p, "🛑 Partie arrêtée.")


async def cmd_passer(update, context):
    p = parties.get(update.effective_chat.id)
    if not p or not await est_maitre(update, context, p):
        return
    async with p.verrou:
        action = {"indices": sauter_indice, "vote": cloturer_vote, "white": white_rate}.get(p.phase)
        if action:
            await action(context.bot, p)


async def sur_message(update, context):
    msg, user = update.effective_message, update.effective_user
    p = parties.get(update.effective_chat.id)
    cible = msg.reply_to_message
    if not p or not cible or not cible.from_user or cible.from_user.id != context.bot.id:
        return
    async with p.verrou:
        if p.phase == "indices" and user.id == p.ordre[len(p.indices)]:
            indice = " ".join(msg.text.split())[:60]
            if normalise(indice) in p.tous_indices:
                await msg.reply_text("Déjà dit ! Réponds avec un autre indice.",
                                     reply_markup=ForceReply(selective=True))
                return
            p.tous_indices.add(normalise(indice))
            p.indices[user.id] = indice
            await demander_indice(context.bot, p)
        elif p.phase == "white" and user.id == p.accuse:
            if normalise(msg.text) == normalise(p.mot_civil):
                await terminer(context.bot, p, "👻 <b>Mr. White a trouvé le mot et gagne !</b>")
            else:
                await white_rate(context.bot, p)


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
                p.votes[uid] = cible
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
            u, w = repartition(len(p.joueurs))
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
        else:
            del p.joueurs[uid]
        await q.answer("C'est noté !")
        texte, clavier = vue_salon(p)
        await q.edit_message_text(texte, parse_mode=ParseMode.HTML, reply_markup=clavier)


async def au_demarrage(app):
    await app.bot.set_my_commands([
        ("undercover", "Ouvrir une partie"), ("regles", "Voir les règles"),
        ("passer", "Sauter l'étape en cours (hôte)"), ("stop", "Arrêter la partie (hôte)")])


def construire(token):
    app = (Application.builder().token(token)
           .rate_limiter(AIORateLimiter(max_retries=3)).post_init(au_demarrage).build())
    app.add_handler(CommandHandler("undercover", cmd_undercover))
    app.add_handler(CommandHandler(["regles", "start", "help"], cmd_regles))
    app.add_handler(CommandHandler("passer", cmd_passer))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(CallbackQueryHandler(sur_bouton))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND
                                   & filters.UpdateType.MESSAGE, sur_message))
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # évite d'écrire le token dans les logs
    jeton = os.environ.get("UNDERCOVER_TOKEN")
    if not jeton:
        raise SystemExit("Définis UNDERCOVER_TOKEN avec le token donné par @BotFather.")
    construire(jeton).run_polling(allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY])
