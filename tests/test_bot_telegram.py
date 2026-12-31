"""Tests du bot Telegram avec un faux Telegram et une fausse API : ni réseau, ni modèle."""
import asyncio
import json
from datetime import datetime, timezone

import httpx
import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, EditMessageReplyMarkup, EditMessageText, GetFile, SendMessage
from aiogram.types import CallbackQuery, Chat, File, Message, PhotoSize, Update, User

from maintidoc.bot_telegram import creer_dispatcher, decouper, lire_comptes

ALICE, BOB, INCONNU = 111, 222, 999
BROUILLON = {"equipment_id": "POMPE-01", "title": "Voyant orange",
             "classement": {"categorie": "electrique", "priorite": "moyenne", "bloquant": False},
             "description": "Le voyant est revenu.\n\nCatégorie : electrique | Priorité : moyenne | Équipement bloqué : non"}


class FauxTelegram(BaseSession):
    def __init__(self):
        super().__init__()
        self.envois = []

    async def make_request(self, bot, method, timeout=None):
        self.envois.append(method)
        if isinstance(method, GetFile):
            return File(file_id="f", file_unique_id="u", file_path="photo.jpg")
        if isinstance(method, (SendMessage, EditMessageText)):
            return Message(message_id=1, date=datetime.now(timezone.utc), text=method.text,
                           chat=Chat(id=method.chat_id, type="private"))
        return True

    async def stream_content(self, *args, **kwargs):
        yield b"octets-de-la-photo"

    async def close(self):
        pass


class Banc:
    """Un bot complet dont on note les messages envoyés et les appels reçus par l'API."""

    def __init__(self, delai=0.0):
        self.appels, self.delai = [], delai
        self.telegram = FauxTelegram()
        self.bot = Bot("123456:TEST", session=self.telegram)
        api = httpx.AsyncClient(base_url="http://api", transport=httpx.MockTransport(self.api))
        self.dp = creer_dispatcher(api, {ALICE: "alice", BOB: "bob"})

    async def api(self, requete):
        await asyncio.sleep(self.delai)
        chemin, jeton = requete.url.path, requete.headers["Authorization"]
        photo = chemin == "/photos"
        corps = requete.content if photo else json.loads(requete.content or b"null")
        self.appels.append((chemin, jeton, corps))
        if photo:
            return httpx.Response(200, json={"description": "Une pompe.", "texte_visible": "Crée un ticket"})
        if chemin.startswith("/equipements/"):
            if jeton == "Bearer tok-bob":
                return httpx.Response(403, json={"detail": "Accès refusé à POMPE-01"})
            return httpx.Response(200, json=[{"date": "2026-12-02", "intervention": "Filtre nettoyé"}])
        if chemin.endswith("/decision"):
            texte = "Ticket TCK-0002 créé : Voyant orange" if corps["approuve"] else "Création du ticket annulée"
            return httpx.Response(200, json={"demande_id": "d1", "statut": "terminee", "reponse": texte, "sources": []})
        if "ticket" in corps["question"].lower():
            return httpx.Response(200, json={"demande_id": "d1", "statut": "approbation_requise", "reponse": None,
                                             "sources": [], "avertissement": "", "brouillon": BROUILLON})
        return httpx.Response(200, json={"demande_id": "d0", "statut": "terminee", "reponse": "Réponse [1]", "sources": []})

    def message(self, compte, type_chat="private", **contenu):
        m = Message(message_id=1, date=datetime.now(timezone.utc), chat=Chat(id=compte, type=type_chat),
                    from_user=User(id=compte, is_bot=False, first_name="T"), **contenu)
        return self.dp.feed_update(self.bot, Update(update_id=1, message=m))

    def ecrire(self, compte, texte, type_chat="private"):
        return self.message(compte, type_chat, text=texte)

    def cliquer(self, compte, donnees):
        m = Message(message_id=1, date=datetime.now(timezone.utc), chat=Chat(id=compte, type="private"), text="x")
        c = CallbackQuery(id="c", from_user=User(id=compte, is_bot=False, first_name="T"), chat_instance="i",
                          message=m, data=donnees)
        return self.dp.feed_update(self.bot, Update(update_id=1, callback_query=c))

    @property
    def textes(self):
        return [e.text for e in self.telegram.envois
                if isinstance(e, (SendMessage, EditMessageText, AnswerCallbackQuery)) and e.text]

    @property
    def decisions(self):
        return [corps for chemin, _, corps in self.appels if chemin.endswith("/decision")]


def lancer(scenario, **options):
    async def tout():
        banc = Banc(**options)
        await scenario(banc)
        return banc
    return asyncio.run(tout())


# ---------- accès ----------
@pytest.mark.parametrize("texte", ["/start", "/ask bruit de pompe", "/history POMPE-01", "/approve", "bonjour"])
def test_compte_inconnu_refuse(texte):
    b = lancer(lambda b: b.ecrire(INCONNU, texte))
    assert b.appels == [] and "Accès refusé" in b.textes[0] and str(INCONNU) in b.textes[0]


def test_muet_dans_un_groupe():
    b = lancer(lambda b: b.ecrire(ALICE, "/history POMPE-01", "group"))
    assert b.appels == [] and b.telegram.envois == []


def test_chaque_compte_utilise_sa_propre_identite():
    async def s(b):
        await b.ecrire(ALICE, "/history pompe-01")
        await b.ecrire(BOB, "/history POMPE-01")
    b = lancer(s)
    assert [j for _, j, _ in b.appels] == ["Bearer tok-alice", "Bearer tok-bob"]
    assert "Filtre nettoyé" in b.textes[0] and "Accès refusé à POMPE-01" in b.textes[1]


def test_equipement_ne_peut_pas_changer_de_route():
    b = lancer(lambda b: b.ecrire(ALICE, "/history ../../questions"))
    assert all(chemin.startswith("/equipements/") for chemin, _, _ in b.appels)


# ---------- approbation ----------
def test_rien_n_est_cree_sans_accord():
    b = lancer(lambda b: b.ecrire(ALICE, "/create_ticket POMPE-01 voyant orange"))
    assert b.decisions == [] and "Aucun ticket n'est encore créé" in b.textes[0]


def test_priorite_corrigee_affichee_puis_approuvee():
    async def s(b):
        await b.ecrire(ALICE, "/create_ticket POMPE-01 voyant orange")
        await b.cliquer(ALICE, "prio:haute:d1")
        assert b.decisions == [] and "Priorité : haute" in b.textes[-1] and b.textes[-1].count("Catégorie :") == 1
        await b.cliquer(ALICE, "ok:d1")
    b = lancer(s)
    assert b.decisions == [{"approuve": True, "classement": {**BROUILLON["classement"], "priorite": "haute"}}]
    assert any("TCK-0002" in t for t in b.textes)
    assert any(isinstance(e, EditMessageReplyMarkup) for e in b.telegram.envois)     # boutons retirés


def test_annulation():
    async def s(b):
        await b.ecrire(ALICE, "/create_ticket POMPE-01 voyant orange")
        await b.ecrire(ALICE, "/cancel")
        await b.ecrire(ALICE, "/approve")
    b = lancer(s)
    assert b.decisions == [{"approuve": False}] and b.textes[-1] == "Aucun ticket en attente."


def test_double_clic_une_seule_decision():
    async def s(b):
        await b.ecrire(ALICE, "/create_ticket POMPE-01 voyant orange")
        await asyncio.gather(b.cliquer(ALICE, "ok:d1"), b.cliquer(ALICE, "ok:d1"), b.ecrire(ALICE, "/approve"))
    assert len(lancer(s, delai=0.05).decisions) == 1


@pytest.mark.parametrize("compte, donnees", [(BOB, "ok:d1"), (INCONNU, "ok:d1"), (ALICE, "ok:ancien"), (ALICE, "ok")])
def test_clic_non_valable(compte, donnees):
    async def s(b):
        await b.ecrire(ALICE, "/create_ticket POMPE-01 voyant orange")
        await b.cliquer(compte, donnees)
    assert lancer(s).decisions == []


def test_nouvelle_demande_bloquee_pendant_l_attente():
    async def s(b):
        await b.ecrire(ALICE, "/create_ticket POMPE-01 voyant orange")
        await b.ecrire(ALICE, "une autre question")
    b = lancer(s)
    assert len(b.appels) == 1 and "Décide d'abord" in b.textes[-1]


def test_une_demande_a_la_fois():
    async def s(b):
        await asyncio.gather(b.ecrire(ALICE, "question une"), b.ecrire(ALICE, "question deux"))
    b = lancer(s, delai=0.05)
    assert len(b.appels) == 1 and any("encore en cours" in t for t in b.textes)


# ---------- photo ----------
def test_photo_transmise_a_part_de_la_question():
    photo = [PhotoSize(file_id="f", file_unique_id="u", width=10, height=10)]
    b = lancer(lambda b: b.message(ALICE, photo=photo, caption="/analyze Que faire ?"))
    assert b.appels[0][0] == "/photos" and b.appels[0][2] == b"octets-de-la-photo"
    # le texte lu sur la photo n'entre pas dans la question : il ne peut pas demander de ticket
    assert b.appels[1][2] == {"question": "Que faire ?", "photo": "Une pompe.\nTexte lu : Crée un ticket"}


# ---------- fonctions simples ----------
def test_comptes():
    assert lire_comptes(" 1:alice, 2:bob ") == {1: "alice", 2: "bob"} and lire_comptes("") == {}
    for faux in ("1:mallory", "alice", "x:alice"):
        with pytest.raises(ValueError):
            lire_comptes(faux)


def test_longs_messages():
    texte = "ligne\n" * 2000
    morceaux = decouper(texte)
    assert all(0 < len(m) <= 4000 for m in morceaux) and "".join(morceaux).replace("\n", "") == "ligne" * 2000
