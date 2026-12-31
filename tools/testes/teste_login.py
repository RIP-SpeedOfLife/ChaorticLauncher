"""Login Microsoft direto, com a Microsoft, o Xbox e o Minecraft de mentira."""
import io
import json
import os
import threading
import time
import unittest
import urllib.error
from unittest import mock

import base  # noqa: F401
from telas import app, avisos, roda, textos
from core import auth, horizon, msa, util
from ui import login as tela

ID = "12345678-1234-1234-1234-123456789abc"
U = "11111111-2222-3333-4444-555555555555"


class Servidor:
    """Responde como os servidores de verdade; troca(url) devolve outro (código, resposta)."""
    def __init__(self, espera=1, troca=None):
        self.pedidos, self.espera, self.troca = [], espera, troca or {}

    def __call__(self, url, data=None, headers=None, method=None, timeout=30):
        corpo = (data or b"").decode()
        self.pedidos.append((url, corpo, headers or {}))
        code, r = self.resposta(url, corpo, headers or {})
        r = json.dumps(r).encode()
        if code != 200:
            raise urllib.error.HTTPError(url, code, "erro", {}, io.BytesIO(r))
        return io.BytesIO(r)

    def resposta(self, url, corpo, headers):
        for fim, r in self.troca.items():
            if url.endswith(fim):
                return r
        if url.endswith("/devicecode"):
            return 200, {"device_code": "DEV", "user_code": "ABCD1234", "expires_in": 900, "interval": 1,
                         "verification_uri": "https://www.microsoft.com/link"}
        if url.endswith("/token"):
            if "device_code=DEV" in corpo:
                self.espera -= 1
                if self.espera >= 0:
                    return 400, {"error": "authorization_pending"}
                return 200, {"access_token": "MS1", "refresh_token": "CHAVE-UM"}
            assert "grant_type=refresh_token" in corpo
            return 200, {"access_token": "MS2", "refresh_token": "CHAVE-DOIS"}
        if url.endswith("/user/authenticate"):
            assert '"d=MS' in corpo
            return 200, {"Token": "XBL"}
        if url.endswith("/xsts/authorize"):
            assert '"XBL"' in corpo
            return 200, {"Token": "XSTS", "DisplayClaims": {"xui": [{"uhs": "77"}]}}
        if url.endswith("/login_with_xbox"):
            assert json.loads(corpo)["identityToken"] == "XBL3.0 x=77;XSTS"
            return 200, {"access_token": "JOGO", "expires_in": 86400}
        if url.endswith("/minecraft/profile"):
            assert headers["Authorization"] == "Bearer JOGO"
            return 200, {"id": U.replace("-", ""), "name": "Ana"}
        raise AssertionError(url)


class Base(unittest.TestCase):
    def setUp(self):
        util.write_json(auth.ACCOUNTS, {})
        msa._refresh.clear()
        msa._sessions.clear()
        if os.path.exists(msa.KEYS):
            os.remove(msa.KEYS)
        self.usa(mock.patch.object(msa, "CLIENT_ID", ID))

    def usa(self, m):
        m.start()
        self.addCleanup(m.stop)

    def servidor(self, **k):
        s = Servidor(**k)
        self.usa(mock.patch.object(util, "_request", s))
        self.usa(mock.patch.object(util, "get_json", lambda u, h=None: json.loads(s(u, headers=h).read())))
        return s

    def entra(self, **k):
        s = self.servidor(**k)
        return s, msa.wait(msa.start(), sleep=lambda t: None)


class Login(Base):
    def test_caminho_todo_e_nada_aberto_no_disco(self):
        s, r = self.entra(espera=2)
        auth.add_msa(r)
        self.assertEqual((r["name"], r["uuid"]), ("Ana", U))
        a = auth.ensure_valid(auth.selected())
        self.assertEqual((a["token"], a["type"]), ("JOGO", "microsoft"))
        self.assertTrue(auth.is_premium(auth.selected()))
        disco = ""
        for raiz, _, nomes in os.walk(util.DATA):
            for n in nomes:
                with open(os.path.join(raiz, n), "rb") as f:
                    disco += f.read().decode("latin-1")
        for segredo in ("CHAVE-UM", "JOGO", "MS1"):
            self.assertNotIn(segredo, disco)

    @unittest.skipUnless(os.name == "nt", "a chave só fica guardada no Windows")
    def test_reabrir_o_launcher_renova_e_troca_a_chave(self):
        s, r = self.entra()
        auth.add_msa(r)
        msa._refresh.clear()
        msa._sessions.clear()                 # como se o launcher tivesse fechado
        self.assertEqual(auth.ensure_valid(auth.selected())["token"], "JOGO")
        self.assertIn("refresh_token=CHAVE-UM", [c for u, c, h in s.pedidos if "grant_type=refresh" in c][0])
        msa._refresh.clear()
        self.assertEqual(msa._read(U), "CHAVE-DOIS")
        auth.remove(U)
        self.assertIsNone(msa._read(U))

    def test_chave_vencida_pede_login(self):
        s, r = self.entra()
        auth.add_msa(r)
        msa._sessions.clear()
        s.troca = {"/token": (400, {"error": "invalid_grant"})}
        with self.assertRaisesRegex(RuntimeError, "venceu"):
            auth.ensure_valid(auth.selected())
        self.assertIsNone(msa._read(U))

    def test_queda_da_microsoft_nao_apaga_o_login(self):
        s, r = self.entra()
        msa._sessions.clear()
        s.troca = {"/token": (503, {})}
        with self.assertRaisesRegex(RuntimeError, "503"):
            msa.session(U)
        s.troca = {}
        self.assertEqual(msa.session(U)["token"], "JOGO")

    def test_mensagens(self):
        for fim, r, texto in (
                ("/login_with_xbox", (403, {"errorMessage": "Invalid app registration"}), "ainda não aprovou"),
                ("/minecraft/profile", (404, {}), "não tem o Minecraft"),
                ("/xsts/authorize", (401, {"XErr": 2148916238}), "família"),
                ("/xsts/authorize", (401, {"XErr": 2148916233}), "perfil do Xbox"),
                ("/token", (400, {"error": "authorization_declined"}), "recusado"),
                ("/token", (400, {"error": "expired_token"}), "venceu"),
                ("/devicecode", (400, {"error": "unauthorized_client"}), "não aceitou o cadastro")):
            with self.subTest(fim=fim, r=r), self.assertRaisesRegex(RuntimeError, texto):
                self.entra(espera=0, troca={fim: r})
        with mock.patch.object(util, "_request", base.sem_rede), self.assertRaisesRegex(RuntimeError, "internet"):
            msa.start()

    def test_cancelar(self):
        self.servidor(espera=99)
        self.assertIsNone(msa.wait(msa.start(), lambda: True, lambda t: None))
        self.assertEqual(msa._sessions, {})

    def test_id(self):
        self.assertTrue(msa.good_id(ID))
        for ruim in ("", "abc", ID + "0", " " + ID, ID + "\n"):
            self.assertFalse(msa.good_id(ruim))


class Tela(Base):
    """Os mesmos servidores, pela janela."""
    def setUp(self):
        super().setUp()
        self.app = app()

    def janela(self, texto):
        def acha():
            return [w for w in self.app.winfo_children() if w.winfo_class() == "Toplevel" and
                    any(texto in str(t) for t in textos(w))]
        roda(lambda: acha())
        return acha()[0]

    def botao(self, w, texto):
        for c in w.winfo_children():
            if hasattr(c, "invoke") and c.cget("text") == texto:
                return c
            r = self.botao(c, texto)
            if r:
                return r

    def test_direto(self):
        self.servidor()
        fim = []
        tela.start(self.app, fim.append)
        d = self.janela("Direto pelo Chaortic")
        self.assertIn("Pelo Horizon", textos(d))
        d.destroy()
        tela._direct(self.app, fim.append)
        w = self.janela("ABCD1234")
        self.assertEqual(self.app.clipboard_get(), "ABCD1234")
        self.botao(w, "Copiar link").invoke()
        self.assertEqual(self.app.clipboard_get(), "https://www.microsoft.com/link")
        roda(lambda: fim)
        self.assertFalse(w.winfo_exists())
        self.assertEqual(auth.selected()["name"], "Ana")
        self.assertIn("Ana", avisos[-1][2])

    def test_agora_nao(self):
        self.servidor(espera=99)
        tela._direct(self.app, None)
        self.botao(self.janela("ABCD1234"), "Agora não").invoke()
        fim = time.time() + 1.5
        while time.time() < fim:
            self.app.update()
        self.assertEqual((avisos, auth.load()["accounts"]), ([], []))
        roda(lambda: threading.active_count() < 50)

    def test_sem_cadastro(self):
        with mock.patch.object(msa, "CLIENT_ID", ""):
            tela.start(self.app)
            d = self.janela("Ainda não liberado")
            self.botao(d, "Cadastro").invoke()
            c = self.janela("Client ID do cadastro:")
            self.botao(c, "Salvar e testar").invoke()
            self.assertEqual(avisos[-1][1], "Client ID")
            c.destroy()

    def test_horizon_continua(self):
        with mock.patch.object(horizon, "find_exe", lambda: "x"), \
                mock.patch.object(horizon, "accounts", lambda: [
                    {"uuid": "a" * 32, "name": "Um", "ready": True, "selected": True}]):
            fim = []
            tela._horizon(self.app, fim.append)
            roda(lambda: fim)
        self.assertEqual(auth.selected()["type"], "horizon")


if __name__ == "__main__":
    unittest.main()
