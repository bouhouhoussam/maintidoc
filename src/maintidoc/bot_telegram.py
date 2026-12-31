"""Étape 4 : bot Telegram de MaintiDoc, client de l'API FastAPI (port 8000).

Dans .env : TELEGRAM_BOT_TOKEN (donné par @BotFather) et TELEGRAM_COMPTES (ex. 123456789:alice).
Le bot ne décide de rien : les droits sont vérifiés par l'API et un ticket exige l'accord du technicien.
"""
import asyncio
import os
from urllib.parse import quote

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BotCommand, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.chat_action import ChatActionSender
from aiogram.utils.token import TokenValidationError, validate_token
from dotenv import load_dotenv

from maintidoc.config import URL_API
from maintidoc.identites import JETONS
from maintidoc.tri import PRIORITES, description_finale

AIDE = """Écris ta question, ou envoie une photo avec une légende.

/ask <question> : question documentaire
/analyze : analyser une photo
/history POMPE-01 : dernières interventions
/tickets POMPE-01 : tickets ouverts
/create_ticket POMPE-01 <problème> : préparer un ticket
/approve : approuver le ticket affiché
/cancel : annuler le ticket en attente"""
COMMANDES = [("start", "Commencer"), ("ask", "Question documentaire"), ("analyze", "Analyser une photo"),
             ("history", "Historique d'un équipement"), ("tickets", "Tickets ouverts"),
             ("create_ticket", "Préparer un ticket"), ("approve", "Approuver le ticket affiché"),
             ("cancel", "Annuler le ticket en attente")]


class ErreurAPI(Exception):
    """Erreur dont le message peut être montré au technicien."""


def lire_comptes(texte: str) -> dict[int, str]:
    """« 123:alice,456:bob » -> {123: "alice", 456: "bob"}. Refuse un utilisateur inconnu."""
    comptes = {}
    for morceau in filter(None, (m.strip() for m in texte.split(","))):
        identifiant, _, utilisateur = morceau.partition(":")
        if not identifiant.strip().isdigit() or utilisateur.strip() not in JETONS:
            raise ValueError("TELEGRAM_COMPTES doit ressembler à 123456789:alice,987654321:bob")
        comptes[int(identifiant)] = utilisateur.strip()
    return comptes


def decouper(texte: str, taille: int = 4000) -> list[str]:
    """Telegram refuse les messages de plus de 4096 caractères."""
    morceaux = []
    while len(texte) > taille:
        coupe = texte.rfind("\n", 1, taille)
        coupe = coupe if coupe > 0 else taille
        morceaux.append(texte[:coupe])
        texte = texte[coupe:].lstrip("\n")
    return morceaux + [texte]


def texte_brouillon(b: dict) -> str:
    return ("VALIDATION HUMAINE REQUISE\nAucun ticket n'est encore créé. Contenu exact qui sera envoyé :\n\n"
            f"Équipement : {b['equipment_id']}\nTitre : {b['title']}\n\n{description_finale(b)}\n\n"
            "La priorité est une proposition du modèle : corrige-la si besoin.")


def clavier(b: dict, demande_id: str) -> InlineKeyboardMarkup:
    actuelle = b["classement"]["priorite"]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=("• " if p == actuelle else "") + p, callback_data=f"prio:{p}:{demande_id}")
         for p in PRIORITES],
        [InlineKeyboardButton(text="✅ Approuver", callback_data=f"ok:{demande_id}"),
         InlineKeyboardButton(text="❌ Annuler", callback_data=f"non:{demande_id}")]])


def creer_dispatcher(api: httpx.AsyncClient, comptes: dict[int, str]) -> Dispatcher:
    dp = Dispatcher()
    en_attente: dict[int, dict] = {}        # compte Telegram -> brouillon qui attend sa décision
    occupes: set[int] = set()               # comptes dont une demande est en cours

    async def appeler(compte: int, methode: str, chemin: str, **options):
        try:
            r = await api.request(methode, chemin, **options,
                                  headers={"Authorization": f"Bearer {JETONS[comptes[compte]]}"})
        except httpx.HTTPError as e:
            raise ErreurAPI("L'API MaintiDoc ne répond pas. Réessaie plus tard.") from e
        if r.is_success:
            return r.json()
        try:
            detail = r.json()["detail"]
        except (ValueError, KeyError, TypeError):
            detail = None
        raise ErreurAPI(detail if isinstance(detail, str) else f"Demande refusée par l'API (code {r.status_code}).")

    async def envoyer(message: Message, texte: str):
        for morceau in decouper(texte):
            await message.answer(morceau)

    # ---------- contrôle d'accès, avant toutes les commandes ----------
    @dp.message.outer_middleware()
    @dp.callback_query.outer_middleware()
    async def controler(suite, evenement, donnees):
        message = evenement if isinstance(evenement, Message) else evenement.message
        compte = evenement.from_user.id if evenement.from_user else None
        if message is None or message.chat.type != "private":
            return None                     # jamais dans un groupe : les réponses y seraient visibles par tous
        if compte not in comptes:
            await evenement.answer(f"Accès refusé : ce compte Telegram n'est pas autorisé.\nTon identifiant : {compte}")
            return None
        try:
            return await suite(evenement, donnees)
        except ErreurAPI as e:
            await message.answer(f"⚠️ {e}")

    # ---------- demandes ----------
    async def demander(message: Message, question: str, photo: str | None = None):
        r = await appeler(message.from_user.id, "POST", "/questions", json={"question": question, "photo": photo})
        if r["statut"] != "approbation_requise":
            await envoyer(message, r["reponse"])
            return
        if r["reponse"]:
            sources = "\n".join(f"[{s['numero']}] {s['titre']}, p.{s['page']}" for s in r["sources"])
            await envoyer(message, r["reponse"] + (f"\n\nSources :\n{sources}\n\n{r['avertissement']}" if sources else ""))
        # l'API renvoie le texte final : on retire le classement pour pouvoir le corriger
        b = r["brouillon"]
        b["description"] = b["description"].rsplit("\n\nCatégorie : ", 1)[0]
        en_attente[message.from_user.id] = {"id": r["demande_id"], "brouillon": b}
        await message.answer(texte_brouillon(b), reply_markup=clavier(b, r["demande_id"]))

    async def reserver(message: Message, action):
        """Une seule demande à la fois par technicien, et aucune tant qu'un ticket attend sa décision."""
        compte = message.from_user.id
        if compte in en_attente:
            await message.answer("Décide d'abord pour le ticket en attente : /approve ou /cancel.")
            return
        if compte in occupes:
            await message.answer("Ta demande précédente est encore en cours.")
            return
        occupes.add(compte)
        try:
            async with ChatActionSender.typing(bot=message.bot, chat_id=message.chat.id):
                await action()
        finally:
            occupes.discard(compte)

    async def decider(compte: int, message: Message, approuve: bool):
        attente = en_attente.pop(compte)    # retiré avant l'appel : un double clic ne compte qu'une fois
        corps = {"approuve": approuve}
        if approuve:
            corps["classement"] = attente["brouillon"]["classement"]
        r = await appeler(compte, "POST", f"/demandes/{attente['id']}/decision", json=corps)
        lignes = [ligne for ligne in r["reponse"].split("\n\n") if ligne.startswith(("Ticket", "Création"))]
        await envoyer(message, ("✅ " if approuve else "❌ ") + ("\n".join(lignes) or r["reponse"]))

    # ---------- commandes ----------
    @dp.message(CommandStart())
    async def start(message: Message):
        await message.answer(f"Bonjour, tu es connecté comme {comptes[message.from_user.id]}.\n\n{AIDE}")

    @dp.message(Command("ask"))
    async def ask(message: Message, command: CommandObject):
        if not command.args:
            await message.answer("Exemple : /ask Comment réduire la cavitation d'une pompe ?")
            return
        await reserver(message, lambda: demander(message, command.args))

    @dp.message(Command("create_ticket"))
    async def create_ticket(message: Message, command: CommandObject):
        if len((command.args or "").split()) < 2:
            await message.answer("Exemple : /create_ticket POMPE-01 le voyant orange est revenu")
            return
        await reserver(message, lambda: demander(message, f"{command.args.rstrip('. ')}. Prépare un ticket."))

    @dp.message(Command("history", "tickets"))
    async def lire(message: Message, command: CommandObject):
        if not command.args:
            await message.answer(f"Exemple : /{command.command} POMPE-01")
            return
        equipement = command.args.strip().upper()
        route = "historique" if command.command == "history" else "tickets"
        lignes = await appeler(message.from_user.id, "GET", f"/equipements/{quote(equipement, safe='')}/{route}")
        titre = "Historique" if route == "historique" else "Tickets ouverts"
        textes = [" | ".join(str(v) for v in ligne.values()) for ligne in lignes]
        await envoyer(message, f"{titre} de {equipement} :\n\n" + ("\n\n".join(textes) or "Aucun."))

    @dp.message(Command("approve", "cancel"))
    async def decision(message: Message, command: CommandObject):
        if message.from_user.id not in en_attente:
            await message.answer("Aucun ticket en attente.")
            return
        await decider(message.from_user.id, message, command.command == "approve")

    # ---------- photo ----------
    @dp.message(F.photo)
    async def photo(message: Message):
        async def analyser():
            fichier = await message.bot.download(message.photo[-1])
            p = await appeler(message.from_user.id, "POST", "/photos", content=fichier.read())
            vu = p["description"] + (f"\nTexte lu : {p['texte_visible']}" if p["texte_visible"] else "")
            await envoyer(message, f"📷 Vu sur la photo (à vérifier) :\n{vu}")
            legende = (message.caption or "").removeprefix("/analyze").strip()
            await demander(message, legende or "Que dit la documentation sur ce que montre cette photo ?", vu[:1500])
        await reserver(message, analyser)

    @dp.message(Command("analyze"))
    async def analyze(message: Message):
        await message.answer("Envoie la photo, avec ta question en légende.")

    # ---------- texte libre ----------
    @dp.message(F.text & ~F.text.startswith("/"))
    async def texte(message: Message):
        await reserver(message, lambda: demander(message, message.text))

    @dp.message()
    async def autre(message: Message):
        await message.answer(AIDE)

    # ---------- boutons ----------
    @dp.callback_query()
    async def bouton(clic: CallbackQuery):
        action, _, reste = (clic.data or "").partition(":")
        priorite, _, suite = reste.partition(":")
        demande_id = suite if action == "prio" else reste
        attente = en_attente.get(clic.from_user.id)
        if not attente or attente["id"] != demande_id:
            await clic.answer("Cette demande n'est plus en attente.")
            return
        await clic.answer()
        b = attente["brouillon"]
        if action == "prio":
            if priorite in PRIORITES and priorite != b["classement"]["priorite"]:
                b["classement"]["priorite"] = priorite
                await clic.message.edit_text(texte_brouillon(b), reply_markup=clavier(b, demande_id))
        elif action in ("ok", "non"):
            await decider(clic.from_user.id, clic.message, action == "ok")
            await clic.message.edit_reply_markup(reply_markup=None)

    return dp


async def principal():
    load_dotenv()
    jeton = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not jeton:
        raise SystemExit("TELEGRAM_BOT_TOKEN manque dans .env : crée le bot avec @BotFather (voir le README).")
    try:
        validate_token(jeton)
    except TokenValidationError:
        raise SystemExit("TELEGRAM_BOT_TOKEN est mal recopié dans .env. Il ressemble à 123456789:ABC... : "
                         "colle-le en entier, sans espace ni guillemets, puis enregistre.") from None
    comptes = lire_comptes(os.getenv("TELEGRAM_COMPTES", ""))
    if not comptes:
        print("Aucun compte autorisé : écris /start au bot, puis mets ton identifiant dans TELEGRAM_COMPTES.")
    async with Bot(jeton) as bot, httpx.AsyncClient(base_url=URL_API, timeout=180) as api:
        await bot.set_my_commands([BotCommand(command=c, description=d) for c, d in COMMANDES])
        await bot.delete_webhook(drop_pending_updates=True)     # ignore les messages reçus bot éteint
        print(f"Bot @{(await bot.me()).username} démarré ({len(comptes)} compte(s) autorisé(s)). Ctrl+C pour arrêter.")
        await creer_dispatcher(api, comptes).start_polling(bot)


if __name__ == "__main__":
    asyncio.run(principal())
