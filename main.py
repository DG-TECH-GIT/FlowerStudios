"""
FlowerStudios - versão Kivy para Android 4.4.4 (KitKat, API 19).

- Toca músicas do servidor (baixa para o cache e toca).
- Baixa músicas para a pasta escolhida e toca offline.
- Lê músicas de pastas locais.
- Sem servidor: mostra só as músicas offline.
"""

import jsson
import os
import re
import threading

import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import AsyncImage
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

EXTENSOES = (".mp3", ".m4a", ".aac", ".ogg", ".wav", ".flac", ".opus")
PADRAO = {
    "host": "bot.redhosting.com.br",
    "porta": "25712",
    "pasta": "/sdcard/FlowerStudios",
    "pastas_locais": [],
}

FUNDO = (0.055, 0.043, 0.086, 1)
CARTAO = (0.106, 0.086, 0.157, 1)
DESTAQUE = (1, 0.435, 0.71, 1)
DESTAQUE2 = (0.545, 0.486, 1, 1)
TEXTO = (0.957, 0.945, 0.98, 1)
SUAVE = (0.66, 0.61, 0.75, 1)


def sanitizar(nome):
    return re.sub(r'[\\/:*?"<>|]+', "_", nome).strip() or "musica"


class Cartao(ButtonBehavior, BoxLayout):
    """Cartão clicável com capa, título e autor."""

    def __init__(self, midia, ao_tocar, **kwargs):
        super().__init__(orientation="vertical", padding=dp(8), spacing=dp(6), **kwargs)
        self.midia = midia
        self.ao_tocar = ao_tocar
        with self.canvas.before:
            Color(*CARTAO)
            self._fundo = RoundedRectangle(radius=[dp(14)])
        self.bind(pos=self._ajustar, size=self._ajustar)

        if midia.get("capa_url"):
            self.add_widget(AsyncImage(source=midia["capa_url"], size_hint_y=0.7))
        else:
            self.add_widget(Label(text="Sem capa", color=SUAVE, size_hint_y=0.7))
        self.add_widget(Label(text=midia["titulo"], color=TEXTO, bold=True,
                              size_hint_y=None, height=dp(40), shorten=True))
        self.add_widget(Label(text=midia.get("autor", ""), color=SUAVE,
                              font_size=dp(12), size_hint_y=None, height=dp(20)))

    def _ajustar(self, *args):
        self._fundo.pos = self.pos
        self._fundo.size = self.size

    def on_release(self):
        self.ao_tocar(self.midia)


class FlowerStudios(App):
    title = "FlowerStudios"

    # ---------- configuração ----------

    def caminho_cfg(self):
        return os.path.join(self.user_data_dir, "config.json")

    def carregar_cfg(self):
        cfg = dict(PADRAO)
        cfg["pastas_locais"] = list(PADRAO["pastas_locais"])
        try:
            with open(self.caminho_cfg(), "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
        return cfg

    def salvar_cfg(self):
        with open(self.caminho_cfg(), "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, ensure_ascii=False, indent=2)

    def base(self):
        return "http://%s:%s" % (self.cfg["host"], self.cfg["porta"])

    # ---------- interface ----------

    def _btn(self, texto, ao_clicar):
        b = Button(text=texto, background_normal="", background_color=CARTAO,
                   color=TEXTO, size_hint_x=None, width=dp(96))
        b.bind(on_release=ao_clicar)
        return b

    def build(self):
        Window.clearcolor = FUNDO
        self.cfg = self.carregar_cfg()
        self.online = []
        self.offline = []
        self.aba = "online"
        self.som = None
        self.atual = None
        self.tocando = False
        self.pasta_cache = os.path.join(self.user_data_dir, "cache")
        os.makedirs(self.pasta_cache, exist_ok=True)

        raiz = BoxLayout(orientation="vertical")

        topo = BoxLayout(size_hint_y=None, height=dp(56), padding=(dp(12), dp(8)), spacing=dp(8))
        topo.add_widget(Label(text="FlowerStudios", bold=True, font_size=dp(20), color=TEXTO))
        topo.add_widget(self._btn("Atualizar", lambda *a: self.carregar()))
        topo.add_widget(self._btn("Config", lambda *a: self.abrir_config()))
        raiz.add_widget(topo)

        abas = BoxLayout(size_hint_y=None, height=dp(44), padding=(dp(12), 0), spacing=dp(8))
        abas.add_widget(self._btn("Online", lambda *a: self.trocar_aba("online")))
        abas.add_widget(self._btn("Offline", lambda *a: self.trocar_aba("offline")))
        raiz.add_widget(abas)

        self.status = Label(text="", color=SUAVE, font_size=dp(12),
                            size_hint_y=None, height=dp(24))
        raiz.add_widget(self.status)

        self.grade = GridLayout(cols=2, spacing=dp(10), padding=dp(10), size_hint_y=None)
        self.grade.bind(minimum_height=self.grade.setter("height"))
        rolagem = ScrollView()
        rolagem.add_widget(self.grade)
        raiz.add_widget(rolagem)

        self.barra = BoxLayout(size_hint_y=None, height=dp(60), padding=dp(8), spacing=dp(8))
        self.lbl_tocando = Label(text="Nada tocando", color=TEXTO, shorten=True)
        self.btn_play = self._btn("Tocar", lambda *a: self.alternar_play())
        self.btn_baixar = self._btn("Baixar", lambda *a: self.baixar(self.atual))
        self.barra.add_widget(self.lbl_tocando)
        self.barra.add_widget(self.btn_play)
        self.barra.add_widget(self.btn_baixar)
        raiz.add_widget(self.barra)

        self.atualizar_lista()
        Clock.schedule_once(lambda dt: self.carregar(), 0.3)
        return raiz

    def trocar_aba(self, aba):
        self.aba = aba
        self.atualizar_lista()

    def atualizar_lista(self):
        self.grade.clear_widgets()
        lista = self.online if self.aba == "online" else self.offline
        if not lista:
            texto = ("Nenhuma mídia no servidor." if self.aba == "online"
                     else "Nenhuma música offline.\nBaixe uma ou adicione uma pasta local.")
            self.grade.cols = 1
            self.grade.add_widget(Label(text=texto, color=SUAVE, size_hint_y=None, height=dp(120)))
            return
        self.grade.cols = 2
        for m in lista:
            self.grade.add_widget(Cartao(m, self.tocar))

    # ---------- carregamento ----------

    def carregar(self):
        self.status.text = "Carregando..."
        threading.Thread(target=self._carregar_thread, daemon=True).start()

    def _ler_offline(self):
        origens = [(self.cfg["pasta"], "Baixado")] + [(p, "Local") for p in self.cfg["pastas_locais"]]
        itens = []
        for pasta, origem in origens:
            if not pasta or not os.path.isdir(pasta):
                continue
            for nome in sorted(os.listdir(pasta)):
                caminho = os.path.join(pasta, nome)
                if os.path.isfile(caminho) and os.path.splitext(nome)[1].lower() in EXTENSOES:
                    itens.append({
                        "titulo": os.path.splitext(nome)[0],
                        "autor": origem,
                        "local": caminho,
                        "capa_url": "",
                        "id": None,
                    })
        return itens

    def _carregar_thread(self):
        offline = self._ler_offline()
        try:
            r = requests.get(self.base() + "/api/midias", timeout=8)
            r.raise_for_status()
            online = r.json()
            for m in online:
                if m.get("capa"):
                    m["capa_url"] = "%s/api/midia/%s/capa" % (self.base(), m["id"])
                else:
                    m["capa_url"] = m.get("thumb", "")
            msg = ""
        except (requests.RequestException, ValueError):
            online = []
            msg = "Servidor fora da rede. Mostrando só as músicas offline."
        Clock.schedule_once(lambda dt: self._aplicar(online, offline, msg))

    def _aplicar(self, online, offline, msg):
        self.online = online
        self.offline = offline
        self.status.text = msg
        self.atualizar_lista()

    # ---------- player ----------

    def tocar(self, midia):
        self.parar()
        self.atual = midia
        if midia.get("local"):
            self._carregar_som(midia["local"])
        else:
            self.status.text = "Carregando música..."
            threading.Thread(target=self._baixar_cache, args=(midia,), daemon=True).start()

    def _baixar_cache(self, midia):
        destino = os.path.join(self.pasta_cache, str(midia["id"]) + ".mp3")
        if not os.path.exists(destino):
            try:
                url = "%s/api/midia/%s/arquivo" % (self.base(), midia["id"])
                with requests.get(url, stream=True, timeout=30) as r:
                    r.raise_for_status()
                    with open(destino + ".tmp", "wb") as f:
                        for pedaco in r.iter_content(64 * 1024):
                            f.write(pedaco)
                os.replace(destino + ".tmp", destino)
            except (requests.RequestException, OSError) as erro:
                Clock.schedule_once(lambda dt: self._erro("Falha ao carregar: %s" % erro))
                return
        Clock.schedule_once(lambda dt: self._carregar_som(destino))

    def _carregar_som(self, caminho):
        self.som = SoundLoader.load(caminho)
        if self.som is None:
            self._erro("Este aparelho não consegue tocar esse formato.")
            return
        self.som.play()
        self.tocando = True
        self.lbl_tocando.text = self.atual["titulo"]
        self.btn_play.text = "Pausar"
        self.status.text = ""

    def _erro(self, texto):
        self.status.text = texto

    def parar(self):
        if self.som is not None:
            self.som.stop()
        self.som = None
        self.tocando = False

    def alternar_play(self):
        if self.som is None:
            return
        if self.tocando:
            self.som.stop()
            self.tocando = False
            self.btn_play.text = "Tocar"
        else:
            self.som.play()
            self.tocando = True
            self.btn_play.text = "Pausar"

    # ---------- download ----------

    def baixar(self, midia):
        if not midia:
            self._erro("Escolha uma música primeiro.")
            return
        if midia.get("local"):
            self._erro("Essa música já está no aparelho.")
            return
        if not self.cfg["pasta"]:
            self._erro("Defina a pasta de downloads em Config.")
            return
        self._erro("Baixando " + midia["titulo"] + "...")
        threading.Thread(target=self._baixar_thread, args=(midia,), daemon=True).start()

    def _baixar_thread(self, midia):
        try:
            os.makedirs(self.cfg["pasta"], exist_ok=True)
            destino = os.path.join(self.cfg["pasta"], sanitizar(midia["titulo"]) + ".mp3")
            url = "%s/api/midia/%s/arquivo" % (self.base(), midia["id"])
            with requests.get(url, stream=True, timeout=30) as r:
                r.raise_for_status()
                with open(destino, "wb") as f:
                    for pedaco in r.iter_content(64 * 1024):
                        f.write(pedaco)
            Clock.schedule_once(lambda dt: self._erro("Salvo para ouvir offline."))
            Clock.schedule_once(lambda dt: self.carregar())
        except (requests.RequestException, OSError) as erro:
            Clock.schedule_once(lambda dt: self._erro("Falha no download: %s" % erro))

    # ---------- configurações ----------

    def abrir_config(self):
        campo_host = TextInput(text=self.cfg["host"], multiline=False, hint_text="IP ou hostname")
        campo_porta = TextInput(text=self.cfg["porta"], multiline=False, input_filter="int",
                                hint_text="Porta")
        campo_pasta = TextInput(text=self.cfg["pasta"], multiline=False,
                                hint_text="Pasta de downloads (ex.: /sdcard/FlowerStudios)")
        campo_locais = TextInput(text="\n".join(self.cfg["pastas_locais"]),
                                 hint_text="Uma pasta local por linha",
                                 size_hint_y=None, height=dp(120))

        conteudo = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(10))
        conteudo.add_widget(Label(text="Servidor", color=TEXTO, size_hint_y=None, height=dp(24)))
        conteudo.add_widget(campo_host)
        conteudo.add_widget(campo_porta)
        conteudo.add_widget(Label(text="Pasta de downloads", color=TEXTO,
                                  size_hint_y=None, height=dp(24)))
        conteudo.add_widget(campo_pasta)
        conteudo.add_widget(Label(text="Pastas com músicas locais", color=TEXTO,
                                  size_hint_y=None, height=dp(24)))
        conteudo.add_widget(campo_locais)

        def salvar(*args):
            self.cfg["host"] = campo_host.text.strip()
            self.cfg["porta"] = campo_porta.text.strip()
            self.cfg["pasta"] = campo_pasta.text.strip()
            self.cfg["pastas_locais"] = [l.strip() for l in campo_locais.text.splitlines() if l.strip()]
            self.salvar_cfg()
            popup.dismiss()
            self.carregar()

        conteudo.add_widget(self._btn("Salvar", salvar))
        popup = Popup(title="Configurações", content=conteudo, size_hint=(0.94, 0.94))
        popup.open()


if __name__ == "__main__":
    FlowerStudios().run()
