import discord
from discord import app_commands
from discord.ext import commands
from collections import defaultdict, deque
import random
import datetime
import asyncio
import os

# Configuração das Intents
intents = discord.Intents.default()
intents.message_content = True
intents.members = True  # Necessário para gerenciar/atribuir cargos e contar membros do elenco

# --- CONFIGURAÇÕES DO /SCRIM ---
ID_CARGO_DONO = 1569008932221882408
ID_CARGO_SUB_DONO = 1569008951494971492
ID_CARGO_DIRETOR = 1569008981207154739
ID_CARGO_VIP_OURO = 1585073845952454681

CARGOS_SCRIM_PERMITIDOS = [
    ID_CARGO_DONO,
    ID_CARGO_SUB_DONO,
    ID_CARGO_DIRETOR,
    ID_CARGO_VIP_OURO,
]

# --- CONFIGURAÇÕES DO /ANNOUNCEMENTS ---
CARGOS_ANNOUNCEMENTS_PERMITIDOS = [
    ID_CARGO_DONO,
    ID_CARGO_SUB_DONO,
    ID_CARGO_DIRETOR,
]
BANNER_ANNOUNCEMENT_PATH = "banner_copa7.png"  # Salve o banner com esse nome na mesma pasta do bot.py

# --- CONFIGURAÇÕES DO /FRIENDLY ---
ID_CARGO_MANAGER = 1584760365596549251
ID_CARGO_ASSISTANT_MANAGER = 1584760407380205640
ID_CANAL_FRIENDLY = 1585098515426844820

CARGOS_FRIENDLY_PERMITIDOS = [
    ID_CARGO_MANAGER,
    ID_CARGO_ASSISTANT_MANAGER,
]

# --- CONFIGURAÇÕES DE ROSTER CAP (CONTRACTS) ---
ROSTER_CAP_MAX = 10  # Limite máximo de 10 contratos por time

# --- CONFIGURAÇÕES DO ANTI-RAID ---
ID_CANAL_ANTIRAID_LOG = 0  # Opcional: coloque o ID de um canal de logs privado (0 = desativa envio no canal)
ANTIRAID_JOIN_LIMITE = 5  # Quantidade de entradas na janela de tempo para disparar alerta
ANTIRAID_JOIN_JANELA_SEG = 10  # Janela de tempo em segundos para detectar raid de entrada
ANTIRAID_MSG_LIMITE = 5  # Mensagens repetidas na janela para aplicar contenção
ANTIRAID_MSG_JANELA_SEG = 7  # Janela de tempo em segundos para anti-spam
ANTIRAID_TIMEOUT_MIN = 10  # Duração do isolamento temporário (timeout) em minutos

antiraid_ativo_por_guild: dict[int, bool] = defaultdict(lambda: True)
historico_entradas: dict[int, deque[float]] = defaultdict(deque)
historico_mensagens: dict[tuple[int, int], deque[tuple[float, str, int]]] = defaultdict(deque)

COR_ROXO_ESCURO = discord.Color.from_rgb(58, 12, 108)

THUMBNAIL_SCRIM_URL = "https://cdn.discordapp.com/attachments/1576640135431458968/1579680655267205140/Gemini_Generated_Image_mu2mkqmu2mkqmu2m_1.png?ex=6b18b7c1&is=6b176641&hm=cb91381e8c89fec36e2aacdff16370721da1a78e1f12b341285c07200b60c54f&"  
TICKET_PANEL_DESCRIPTION = (
    "🎫 **Support • League**\n\n"
    "Precisa de atendimento? Abra um ticket e nossa equipe irá atendê-lo assim que possível.\n\n"
    "**Para realizar appeals ou denúncias, acesse o servidor da STJD.**\n\n"
    "Não serão aceitas as seguintes condutas:\n"
    "• Ficar mais de 1 hora sem responder no ticket.\n"
    "• Fazer brincadeiras ou trollagens.\n"
    "• Desrespeitar os membros da equipe.\n"
    "• Abrir um ticket e não enviar nenhuma mensagem.\n"
    "• Utilizar o ticket de forma inadequada.\n\n"
    "Antes de solicitar uma parceria, verifique se sua comunidade atende aos requisitos estabelecidos.\n\n"
    "Agradecemos pela colaboração e compreensão de todos.\n"
    "Copa7"
)

TICKET_OPTIONS_CONFIG = {
    "suporte_geral": {
        "label": "Suporte Geral",
        "emoji": "📌",
        "prefix": "suporte",
        "titulo": "📌 SUPORTE GERAL",
        "desc_pt": "Descreva sua dúvida ou o motivo do atendimento e aguarde o retorno da equipe.",
        "desc_en": "Describe your question or reason for support and wait for the staff response."
    },
    "compras": {
        "label": "Compras",
        "emoji": "🛒",
        "prefix": "compras",
        "titulo": "🛒 COMPRAS",
        "desc_pt": "Informe o item ou serviço desejado e aguarde o atendimento para concluir sua compra.",
        "desc_en": "State the item or service you want and wait for staff assistance to complete your purchase."
    },
    "outros": {
        "label": "Outros",
        "emoji": "❓",
        "prefix": "outros",
        "titulo": "❓ OUTROS ASSUNTOS",
        "desc_pt": "Explique o assunto que você precisa tratar com a equipe e aguarde resposta.",
        "desc_en": "Explain the topic you need to discuss with the team and wait for a reply."
    },
    "assumir_clube": {
        "label": "Assumir um Clube",
        "emoji": "👑",
        "prefix": "clube",
        "titulo": "👑 ASSUMIR UM CLUBE",
        "desc_pt": "Informe qual clube/time você deseja assumir na liga e aguarde a avaliação da administração.",
        "desc_en": "State which club/team you want to take over in the league and wait for staff review."
    }
}


class MeuBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        # Registra as Views de forma persistente para funcionar mesmo após reiniciar
        self.add_view(TicketSelectView())
        self.add_view(CloseTicketView())
        await self.tree.sync()
        print("Comandos Slash sincronizados com sucesso!")


bot = MeuBot()


async def enviar_alerta_antiraid(guild: discord.Guild, titulo: str, descricao: str):
    if not ID_CANAL_ANTIRAID_LOG:
        return
    canal = guild.get_channel(ID_CANAL_ANTIRAID_LOG)
    if isinstance(canal, discord.TextChannel):
        embed = discord.Embed(
            title=titulo,
            description=descricao,
            color=COR_ROXO_ESCURO,
            timestamp=datetime.datetime.now(datetime.timezone.utc)
        )
        try:
            await canal.send(embed=embed)
        except discord.Forbidden:
            print("ERRO: Sem permissão para enviar alerta no canal de log do anti-raid.")


def usuario_isento_antiraid(member: discord.Member) -> bool:
    if member.bot:
        return True
    if member.guild_permissions.administrator or member.guild_permissions.manage_messages:
        return True
    cargos_staff = {ID_CARGO_DONO, ID_CARGO_SUB_DONO, ID_CARGO_DIRETOR, ID_CARGO_MANAGER, ID_CARGO_ASSISTANT_MANAGER}
    return any(role.id in cargos_staff for role in member.roles)


# --- FORMULÁRIO (MODAL) DE ANÚNCIO (/ANNOUNCEMENTS) ---
class AnnouncementModal(discord.ui.Modal, title="Novo Anúncio"):
    def __init__(self, ping_texto: str, incluir_banner: bool = True):
        super().__init__()
        self.ping_texto = ping_texto
        self.incluir_banner = incluir_banner

    mensagem = discord.ui.TextInput(
        label="Mensagem do Anúncio",
        placeholder="Digite aqui a mensagem que o bot vai enviar...",
        style=discord.TextStyle.paragraph,
        min_length=1,
        max_length=1950,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        conteudo = f"{self.mensagem.value}\n{self.ping_texto}".strip() if self.ping_texto else self.mensagem.value

        arquivo_banner = None
        if self.incluir_banner:
            if os.path.exists(BANNER_ANNOUNCEMENT_PATH):
                arquivo_banner = discord.File(
                    BANNER_ANNOUNCEMENT_PATH,
                    filename=os.path.basename(BANNER_ANNOUNCEMENT_PATH)
                )
            else:
                await interaction.response.send_message(
                    f"❌ Arquivo de banner não encontrado em `{BANNER_ANNOUNCEMENT_PATH}`! Coloque a imagem na pasta do bot ou escolha `banner: Não`.",
                    ephemeral=True
                )
                return

        if arquivo_banner:
            await interaction.channel.send(
                content=conteudo,
                file=arquivo_banner,
                allowed_mentions=discord.AllowedMentions(everyone=True, users=True)
            )
        else:
            await interaction.channel.send(
                content=conteudo,
                allowed_mentions=discord.AllowedMentions(everyone=True, users=True)
            )

        await interaction.response.send_message("✅ Mensagem enviada com sucesso!", ephemeral=True)


# --- FORMULÁRIO (MODAL) DE FREE AGENT ---
class FreeAgentModal(discord.ui.Modal, title="Ficha de Free Agent"):
    posicao = discord.ui.TextInput(
        label="Sua Posição Principal",
        placeholder="Ex: Atacante, Goleiro, Meia-Atacante...",
        min_length=2,
        max_length=45,
        required=True
    )

    experiencia = discord.ui.TextInput(
        label="Sua Experiência / Histórico",
        placeholder="Ex: Joguei no Time X, campeão da Liga Y, 2 anos...",
        style=discord.TextStyle.paragraph,
        min_length=5,
        max_length=1000,
        required=True
    )

    adicional = discord.ui.TextInput(
        label="Observações / Plataforma",
        placeholder="Ex: Jogo no PC/PS5, procuro time competitivo...",
        style=discord.TextStyle.paragraph,
        min_length=2,
        max_length=500,
        required=False
    )

    async def on_submit(self, interaction: discord.Interaction):
        ID_CANAL_FREE_AGENTS = 1585091785808547950
        canal_destino = interaction.guild.get_channel(ID_CANAL_FREE_AGENTS)

        if canal_destino:
            embed = discord.Embed(
                title="NOVO JOGADOR LIVRE (FREE AGENT)",
                color=COR_ROXO_ESCURO,
                description=f"O jogador {interaction.user.mention} está disponível para contratação!"
            )

            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            embed.add_field(name="Posição:", value=self.posicao.value, inline=False)
            embed.add_field(name="Experiência & Histórico:", value=self.experiencia.value, inline=False)

            if self.adicional.value:
                embed.add_field(name="Observações:", value=self.adicional.value, inline=False)

            embed.set_footer(text=f"ID do Jogador: {interaction.user.id}")

            await canal_destino.send(embed=embed)

            await interaction.response.send_message(
                f"Sua ficha de Free Agent foi publicada com sucesso no canal {canal_destino.mention}!",
                ephemeral=True
            )
        else:
            await interaction.response.send_message(
                "O canal de destino não foi encontrado! Verifique se o ID configurado no bot está correto.",
                ephemeral=True
            )


# --- SISTEMA DE CONTRATO (BOTÕES DE ACEITAR E REJEITAR) ---
class ContractView(discord.ui.View):
    def __init__(self, signee: discord.Member, contractor: discord.Member, team: str, position: str, role: str, cargo_time: discord.Role):
        super().__init__(timeout=None)
        self.signee = signee
        self.contractor = contractor
        self.team = team
        self.position = position
        self.role = role
        self.cargo_time = cargo_time

    @discord.ui.button(label="ACCEPT", style=discord.ButtonStyle.success, custom_id="accept_contract")
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.signee.id:
            await interaction.response.send_message("Apenas o jogador contratado pode aceitar esta proposta!", ephemeral=True)
            return

        # Bloqueia se o elenco já atingiu 10/10
        roster_atual = len(self.cargo_time.members)
        if self.cargo_time not in self.signee.roles and roster_atual >= ROSTER_CAP_MAX:
            await interaction.response.send_message(
                f"❌ O time {self.cargo_time.mention} já atingiu o limite máximo de **{ROSTER_CAP_MAX}/{ROSTER_CAP_MAX}** contratos!",
                ephemeral=True
            )
            return

        # Atribui o cargo do time automaticamente ao aceitar
        try:
            await self.signee.add_roles(self.cargo_time, reason=f"Contrato aceito com o time {self.team}")
        except discord.Forbidden:
            print("ERRO: O bot não tem permissão para atribuir este cargo. Verifique se o cargo do bot está acima na hierarquia.")
        except Exception as e:
            print(f"Erro ao atribuir cargo: {e}")

        roster_atual = len(self.cargo_time.members)
        contract_id = f"{random.randint(100000000000000000, 999999999999999999)}"

        embed = discord.Embed(
            color=discord.Color.green(),
            description=f"✅ {self.signee.mention} accepted the contract!"
        )

        embed.set_author(name="CONTRACT ACCEPTED")
        embed.set_thumbnail(url=self.signee.display_avatar.url)

        embed.add_field(name="Signee", value=self.signee.mention, inline=False)
        embed.add_field(name="Contractor", value=self.contractor.mention, inline=False)
        embed.add_field(name="Contract ID", value=f"`{contract_id}`", inline=False)
        embed.add_field(name="Team", value=self.cargo_time.mention, inline=False)
        embed.add_field(name="Position", value=self.position, inline=False)
        embed.add_field(name="Role", value=self.role, inline=False)
        embed.add_field(name="Manager", value=self.contractor.mention, inline=False)
        embed.add_field(name="Roster Cap", value=f"{roster_atual} / {ROSTER_CAP_MAX}", inline=False)
        embed.set_footer(text=f"Roster Cap • {roster_atual}/{ROSTER_CAP_MAX}")

        self.clear_items()
        await interaction.response.edit_message(content=None, embed=embed, view=self)

    @discord.ui.button(label="REJECT", style=discord.ButtonStyle.danger, custom_id="reject_contract")
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.signee.id:
            await interaction.response.send_message("Apenas o jogador contratado pode recusar esta proposta!", ephemeral=True)
            return

        embed = discord.Embed(
            color=discord.Color.red(),
            description=f"❌ {self.signee.mention} rejected the contract offer."
        )
        embed.set_author(name="CONTRACT REJECTED")

        self.clear_items()
        await interaction.response.edit_message(content=None, embed=embed, view=self)


# --- SISTEMA DE TICKET DE SUPORTE (MENU SUSPENSO) ---
class CloseTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🔒 Fechar / Close Ticket", style=discord.ButtonStyle.danger, custom_id="close_support_ticket_btn")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "🔒 **O ticket será encerrado e deletado em 5 segundos...**\n"
            "*The ticket will be closed and deleted in 5 seconds...*"
        )
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete(reason="Ticket de suporte encerrado")
        except Exception as e:
            print(f"Erro ao deletar canal de ticket: {e}")


class TicketDropdown(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label=cfg["label"],
                value=key,
                emoji=cfg["emoji"]
            )
            for key, cfg in TICKET_OPTIONS_CONFIG.items()
        ]
        super().__init__(
            placeholder="Select an option",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="copa7_ticket_dropdown"
        )

    async def callback(self, interaction: discord.Interaction):
        escolha = self.values[0]
        cfg = TICKET_OPTIONS_CONFIG[escolha]
        guild = interaction.guild
        member = interaction.user

        nome_limpo = "".join(c for c in member.name.lower() if c.isalnum() or c == "-") or str(member.id)
        nome_canal = f"{cfg['prefix']}-{nome_limpo}"[:95]

        canal_existente = discord.utils.get(guild.text_channels, name=nome_canal)
        if canal_existente:
            await interaction.response.send_message(
                f"❌ Você já possui um ticket desta categoria aberto em {canal_existente.mention}!\n"
                f"*You already have an open ticket in this category at {canal_existente.mention}!*",
                ephemeral=True
            )
            return

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)
        }

        try:
            ticket_channel = await guild.create_text_channel(
                name=nome_canal,
                overwrites=overwrites,
                topic=f"Ticket ({cfg['label']}) de {member.name} (ID: {member.id})"
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Não tenho permissão para criar canais! Verifique a permissão **Gerenciar Canais** do bot.\n"
                "*I don't have permission to create channels! Please check the bot's **Manage Channels** permission.*",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title=cfg["titulo"],
            color=COR_ROXO_ESCURO,
            description=(
                f"🇧🇷 **PORTUGUÊS**\n"
                f"Olá {member.mention}! {cfg['desc_pt']}\n\n"
                "────────────────────\n\n"
                f"🇺🇸 **ENGLISH**\n"
                f"*Hello {member.mention}! {cfg['desc_en']}*"
            )
        )
        embed.set_footer(text="Clique abaixo para fechar | Click below to close")

        await ticket_channel.send(content=member.mention, embed=embed, view=CloseTicketView())
        await interaction.response.send_message(
            f"✅ Seu ticket de **{cfg['label']}** foi criado em {ticket_channel.mention}!\n"
            f"*Your **{cfg['label']}** ticket has been created in {ticket_channel.mention}!*",
            ephemeral=True
        )


class TicketSelectView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketDropdown())


# --- FUNÇÕES AUXILIARES DE PERMISSÃO ---
def verificar_permissao_scrim(interaction: discord.Interaction) -> bool:
    if not isinstance(interaction.user, discord.Member):
        return False
    if interaction.user.guild_permissions.administrator:
        return True
    cargos_validos = {cargo_id for cargo_id in CARGOS_SCRIM_PERMITIDOS if cargo_id}
    return any(role.id in cargos_validos for role in interaction.user.roles)


def verificar_permissao_friendly(interaction: discord.Interaction) -> bool:
    if not isinstance(interaction.user, discord.Member):
        return False
    if interaction.user.guild_permissions.administrator:
        return True
    cargos_validos = {cargo_id for cargo_id in CARGOS_FRIENDLY_PERMITIDOS if cargo_id}
    return any(role.id in cargos_validos for role in interaction.user.roles)


def verificar_permissao_announcements(interaction: discord.Interaction) -> bool:
    if not isinstance(interaction.user, discord.Member):
        return False
    if interaction.user.guild_permissions.administrator:
        return True
    cargos_validos = {cargo_id for cargo_id in CARGOS_ANNOUNCEMENTS_PERMITIDOS if cargo_id}
    return any(role.id in cargos_validos for role in interaction.user.roles)


# --- EVENTOS ANTI-RAID ---
@bot.event
async def on_member_join(member: discord.Member):
    guild = member.guild
    if not antiraid_ativo_por_guild[guild.id] or member.bot:
        return

    agora = datetime.datetime.now(datetime.timezone.utc).timestamp()
    fila = historico_entradas[guild.id]
    fila.append(agora)

    while fila and (agora - fila[0]) > ANTIRAID_JOIN_JANELA_SEG:
        fila.popleft()

    if len(fila) >= ANTIRAID_JOIN_LIMITE:
        ate = discord.utils.utcnow() + datetime.timedelta(minutes=ANTIRAID_TIMEOUT_MIN)
        try:
            await member.timeout(ate, reason="Anti-raid: pico de entradas detectado")
        except (discord.Forbidden, discord.HTTPException):
            pass

        await enviar_alerta_antiraid(
            guild,
            "🛡️ Alerta Anti-Raid (Entradas)",
            f"Detectadas **{len(fila)}** entradas em **{ANTIRAID_JOIN_JANELA_SEG}s**. "
            f"{member.mention} recebeu timeout temporário de **{ANTIRAID_TIMEOUT_MIN} min**."
        )


@bot.event
async def on_message(message: discord.Message):
    if message.guild and not message.author.bot and antiraid_ativo_por_guild[message.guild.id]:
        if isinstance(message.author, discord.Member) and not usuario_isento_antiraid(message.author):
            agora = datetime.datetime.now(datetime.timezone.utc).timestamp()
            chave = (message.guild.id, message.author.id)
            fila = historico_mensagens[chave]
            conteudo_norm = message.content.strip().lower()
            fila.append((agora, conteudo_norm, message.id))

            while fila and (agora - fila[0][0]) > ANTIRAID_MSG_JANELA_SEG:
                fila.popleft()

            repetidas = [item for item in fila if item[1] and item[1] == conteudo_norm]
            if len(repetidas) >= ANTIRAID_MSG_LIMITE:
                ate = discord.utils.utcnow() + datetime.timedelta(minutes=ANTIRAID_TIMEOUT_MIN)
                try:
                    await message.author.timeout(ate, reason="Anti-raid: spam repetitivo detectado")
                except (discord.Forbidden, discord.HTTPException):
                    pass

                for _, _, msg_id in repetidas:
                    try:
                        alvo = await message.channel.fetch_message(msg_id)
                        await alvo.delete()
                    except (discord.Forbidden, discord.NotFound, discord.HTTPException):
                        pass

                fila.clear()
                await enviar_alerta_antiraid(
                    message.guild,
                    "🛡️ Alerta Anti-Raid (Spam)",
                    f"{message.author.mention} foi isolado por **{ANTIRAID_TIMEOUT_MIN} min** em {message.channel.mention}."
                )

    await bot.process_commands(message)


# --- EVENTO ON READY ---
@bot.event
async def on_ready():
    print(f"Bot online como {bot.user}")


# --- COMANDO /ANTIRAID ---
@bot.tree.command(name="antiraid", description="Ativa, desativa ou tranca canais em modo anti-raid.")
@app_commands.describe(
    modo="Escolha a ação do anti-raid",
    trancar_canal="Tranca o canal atual para @everyone ao ativar"
)
@app_commands.choices(
    modo=[
        app_commands.Choice(name="Ativar", value="on"),
        app_commands.Choice(name="Desativar", value="off"),
        app_commands.Choice(name="Status", value="status"),
    ]
)
async def antiraid(
    interaction: discord.Interaction,
    modo: app_commands.Choice[str],
    trancar_canal: bool = False
):
    if not verificar_permissao_tw(interaction):
        await interaction.response.send_message(
            "❌ Apenas administradores, Founder ou Developer podem alterar o anti-raid.",
            ephemeral=True
        )
        return

    guild = interaction.guild
    if guild is None:
        await interaction.response.send_message("Use este comando dentro de um servidor.", ephemeral=True)
        return

    if modo.value == "on":
        antiraid_ativo_por_guild[guild.id] = True
        if trancar_canal and isinstance(interaction.channel, discord.TextChannel):
            await interaction.channel.set_permissions(guild.default_role, send_messages=False)
        await interaction.response.send_message(
            f"🛡️ Anti-raid **ATIVADO**{' e canal trancado' if trancar_canal else ''}.",
            ephemeral=True
        )
    elif modo.value == "off":
        antiraid_ativo_por_guild[guild.id] = False
        await interaction.response.send_message("🔓 Anti-raid **DESATIVADO**.", ephemeral=True)
    else:
        estado = "ATIVADO" if antiraid_ativo_por_guild[guild.id] else "DESATIVADO"
        await interaction.response.send_message(f"📊 Estado atual do anti-raid: **{estado}**.", ephemeral=True)


# --- COMANDO /ANNOUNCEMENTS ---
@bot.tree.command(name="announcements", description="Abre uma janela para enviar uma mensagem normal pelo bot.")
@app_commands.describe(
    ping="Escolha se deseja mencionar @everyone ou @here",
    banner="Deseja incluir o banner abaixo da mensagem?"
)
@app_commands.choices(
    ping=[
        app_commands.Choice(name="Sem ping", value="nenhum"),
        app_commands.Choice(name="@everyone", value="@everyone"),
        app_commands.Choice(name="@here", value="@here"),
    ],
    banner=[
        app_commands.Choice(name="Sim", value="sim"),
        app_commands.Choice(name="Não", value="nao"),
    ]
)
async def announcements(
    interaction: discord.Interaction,
    ping: app_commands.Choice[str] | None = None,
    banner: app_commands.Choice[str] | None = None
):
    if not verificar_permissao_announcements(interaction):
        await interaction.response.send_message(
            "❌ Você não tem permissão de cargo para utilizar este comando!",
            ephemeral=True
        )
        return

    ping_texto = "" if not ping or ping.value == "nenhum" else ping.value
    incluir_banner = True if not banner or banner.value == "sim" else False

    await interaction.response.send_modal(
        AnnouncementModal(ping_texto=ping_texto, incluir_banner=incluir_banner)
    )


# --- COMANDO /SCRIM ---
@bot.tree.command(name="scrim", description="Publica um anúncio de Scrim com @everyone ou @here.")
@app_commands.describe(
    ping="Escolha quem será mencionado no anúncio",
    mensagem="Texto ou observação da scrim (ex: scrim :)"
)
@app_commands.choices(
    ping=[
        app_commands.Choice(name="@everyone", value="@everyone"),
        app_commands.Choice(name="@here", value="@here"),
        app_commands.Choice(name="Sem ping", value="nenhum"),
    ]
)
async def scrim(
    interaction: discord.Interaction,
    ping: app_commands.Choice[str],
    mensagem: str = "scrim :)"
):
    if not verificar_permissao_scrim(interaction):
        await interaction.response.send_message(
            "❌ Apenas **Dono**, **Sub Dono**, **Diretor** e **VIP Ouro** podem utilizar este comando!",
            ephemeral=True
        )
        return

    ping_texto = "" if ping.value == "nenhum" else ping.value

    embed = discord.Embed(
        title="Scrim",
        color=COR_ROXO_ESCURO,
        description=(
            f"**{interaction.user.name}**\n"
            f"({interaction.user.id})\n\n"
            f"{mensagem}"
        ),
        timestamp=datetime.datetime.now(datetime.timezone.utc)
    )

    if THUMBNAIL_SCRIM_URL.startswith("http"):
        embed.set_thumbnail(url=THUMBNAIL_SCRIM_URL)

    icone_rodape = interaction.guild.icon.url if interaction.guild and interaction.guild.icon else None
    nome_rodape = interaction.guild.name if interaction.guild else "Copa7"
    embed.set_footer(text=nome_rodape, icon_url=icone_rodape)

    msg = await interaction.channel.send(
        content=f"{interaction.user.mention} {ping_texto}".strip(),
        embed=embed,
        allowed_mentions=discord.AllowedMentions(everyone=True, users=True)
    )

    try:
        await msg.add_reaction("✅")
    except Exception as e:
        print(f"Erro ao adicionar reação ✅ na scrim: {e}")

    await interaction.response.send_message("✅ Scrim publicada com sucesso!", ephemeral=True)


# --- COMANDO /FRIENDLY ---
@bot.tree.command(name="friendly", description="Publica um anúncio de Friendly com @everyone ou @here.")
@app_commands.describe(
    ping="Escolha quem será mencionado no anúncio",
    mensagem="Texto do amistoso (ex: alguém div 1 ou div 2 6 v 6)"
)
@app_commands.choices(
    ping=[
        app_commands.Choice(name="@everyone", value="@everyone"),
        app_commands.Choice(name="@here", value="@here"),
        app_commands.Choice(name="Sem ping", value="nenhum"),
    ]
)
async def friendly(
    interaction: discord.Interaction,
    ping: app_commands.Choice[str],
    mensagem: str
):
    if not verificar_permissao_friendly(interaction):
        await interaction.response.send_message(
            "❌ Apenas **Manager** e **Assistant Manager** podem utilizar este comando!",
            ephemeral=True
        )
        return

    canal_friendly = interaction.guild.get_channel(ID_CANAL_FRIENDLY) if interaction.guild else None
    if not canal_friendly:
        await interaction.response.send_message(
            "❌ O canal de Friendly não foi encontrado! Verifique `ID_CANAL_FRIENDLY` no código.",
            ephemeral=True
        )
        return

    ping_texto = "" if ping.value == "nenhum" else ping.value

    embed = discord.Embed(
        color=COR_ROXO_ESCURO,
        description=mensagem
    )

    embed.set_author(
        name=interaction.user.name,
        icon_url=interaction.user.display_avatar.url
    )

    icone_rodape = interaction.guild.icon.url if interaction.guild and interaction.guild.icon else None
    nome_rodape = interaction.guild.name if interaction.guild else "Copa7"
    embed.set_footer(text=nome_rodape, icon_url=icone_rodape)

    await canal_friendly.send(
        content=f"{interaction.user.mention} {ping_texto}".strip(),
        embed=embed,
        allowed_mentions=discord.AllowedMentions(everyone=True, users=True)
    )

    await interaction.response.send_message(
        f"✅ Friendly publicado com sucesso em {canal_friendly.mention}!",
        ephemeral=True
    )


# --- COMANDO /SETUP-TICKET ---
@bot.tree.command(name="setup-ticket", description="Envia o painel de ticket de suporte com menu suspenso.")
async def setup_ticket(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message(
            "❌ Apenas administradores podem enviar o painel de tickets!\n"
            "*Only administrators can set up the ticket panel!*",
            ephemeral=True
        )
        return

    embed = discord.Embed(
        title="C7 • Ticket Support",
        color=COR_ROXO_ESCURO,
        description=TICKET_PANEL_DESCRIPTION
    )

    await interaction.channel.send(embed=embed, view=TicketSelectView())
    await interaction.response.send_message(
        "✅ Painel de ticket enviado com sucesso!\n"
        "*Ticket panel sent successfully!*",
        ephemeral=True
    )


# --- COMANDO /FREEAGENTS ---
@bot.tree.command(name="freeagents", description="Preencha a sua ficha para ficar disponível como Free Agent!")
async def freeagents(interaction: discord.Interaction):
    await interaction.response.send_modal(FreeAgentModal())


# --- COMANDO /OFFER ---
@bot.tree.command(name="offer", description="Envia uma proposta de contrato oficial para um jogador.")
@app_commands.describe(
    jogador="Marque o jogador que deseja contratar",
    cargo_time="Selecione o cargo do time que o jogador irá receber",
    time="Nome do time que está contratando",
    posicao="Posição em campo (ex: cm, st, gk)",
    role="Função no time (ex: titular, reserva)"
)
async def offer(
    interaction: discord.Interaction,
    jogador: discord.Member,
    cargo_time: discord.Role,
    time: str,
    posicao: str,
    role: str
):
    ID_CARGO_MANAGER = 1584760365596549251
    ID_CARGO_ASSISTANT_MANAGER = 1584760407380205640

    CARGOS_PERMITIDOS = [ID_CARGO_MANAGER, ID_CARGO_ASSISTANT_MANAGER]

    tem_cargo = any(role_obj.id in CARGOS_PERMITIDOS for role_obj in interaction.user.roles)

    if not tem_cargo:
        await interaction.response.send_message(
            "Você não tem permissão de cargo para utilizar este comando!",
            ephemeral=True
        )
        return

    # ID do canal oficial onde as propostas devem ser publicadas
    ID_CANAL_CONTRACTS = 1585091926523387974
    canal_contratos = interaction.guild.get_channel(ID_CANAL_CONTRACTS)

    if not canal_contratos:
        await interaction.response.send_message(
            "❌ O canal de contratos configurado não foi encontrado!",
            ephemeral=True
        )
        return

    roster_atual = len(cargo_time.members)
    if cargo_time not in jogador.roles and roster_atual >= ROSTER_CAP_MAX:
        await interaction.response.send_message(
            f"❌ O time {cargo_time.mention} já atingiu o limite máximo de **{ROSTER_CAP_MAX}/{ROSTER_CAP_MAX}** contratos!",
            ephemeral=True
        )
        return

    embed = discord.Embed(
        color=discord.Color.blue()
    )
    embed.set_author(name="OFFERT CONTRACT")

    embed.add_field(name="Player", value=jogador.mention, inline=False)
    embed.add_field(name="Team", value=cargo_time.mention, inline=False)
    embed.add_field(name="Position", value=posicao, inline=False)
    embed.add_field(name="Role", value=role, inline=False)
    embed.add_field(name="Manager", value=interaction.user.mention, inline=False)
    embed.add_field(name="Roster Cap", value=f"{roster_atual} / {ROSTER_CAP_MAX}", inline=False)
    embed.set_footer(text=f"Roster Cap • {roster_atual}/{ROSTER_CAP_MAX}")

    view = ContractView(
        signee=jogador,
        contractor=interaction.user,
        team=time,
        position=posicao,
        role=role,
        cargo_time=cargo_time
    )

    # Envia a proposta no canal de contratos (destination)
    await canal_contratos.send(content=jogador.mention, embed=embed, view=view)

    # Confirma para o Manager no canal de bot-commands que a proposta foi enviada com sucesso (de forma privada/ephemeral)
    await interaction.response.send_message(
        f"✅ Proposta de contrato enviada com sucesso para o canal {canal_contratos.mention}!",
        ephemeral=True
    )


# --- COMANDO /RELEASE ---
@bot.tree.command(name="release", description="Libera um jogador de seu time atual (Rescisão/Demissão).")
@app_commands.describe(
    jogador="Marque o jogador que deseja liberar",
    cargo_time="Selecione o cargo do time do jogador"
)
async def release(
    interaction: discord.Interaction,
    jogador: discord.Member,
    cargo_time: discord.Role
):
    ID_CARGO_MANAGER = 1584760365596549251

    # Permissão exclusiva para quem tem cargo de Manager (ou Admin)
    tem_cargo_manager = interaction.user.guild_permissions.administrator or any(role.id == ID_CARGO_MANAGER for role in interaction.user.roles)

    if not tem_cargo_manager:
        await interaction.response.send_message(
            "❌ Apenas membros com o cargo de Manager podem utilizar este comando!",
            ephemeral=True
        )
        return

    # Verifica se o jogador realmente tem o cargo do time selecionado
    if cargo_time not in jogador.roles:
        await interaction.response.send_message(
            f"❌ O jogador {jogador.mention} não possui o cargo {cargo_time.mention} para ser liberado!",
            ephemeral=True
        )
        return

    # Remove o cargo do time assim que o Manager confirma o comando
    try:
        await jogador.remove_roles(cargo_time, reason=f"Liberado por Manager {interaction.user.name}")
    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ O bot não tem permissão para remover este cargo. Mova o cargo do Bot para cima dos cargos dos times na lista de Cargos do Servidor!",
            ephemeral=True
        )
        return
    except Exception as e:
        print(f"Erro ao remover cargo: {e}")

    roster_atual = len(cargo_time.members)

    # Envia o embed de confirmação de saída
    embed = discord.Embed(
        color=discord.Color.red(),
        description=f"🔴 {jogador.mention} He was released from {cargo_time.mention}!"
    )
    embed.set_author(name="CONTRACT REFUSED")
    embed.set_thumbnail(url=jogador.display_avatar.url)

    embed.add_field(name="Player", value=jogador.mention, inline=False)
    embed.add_field(name="Manager", value=interaction.user.mention, inline=False)
    embed.add_field(name="Team", value=cargo_time.mention, inline=False)

    embed.set_footer(text=f"Roster Cap • {roster_atual}/{ROSTER_CAP_MAX}\nManager {interaction.user.name}")

    await interaction.response.send_message(embed=embed)


# --- FUNÇÃO AUXILIAR DE PERMISSÃO PARA OS COMANDOS /TWON E /TWOFF ---
def verificar_permissao_tw(interaction: discord.Interaction):
    ID_CARGO_FOUNDER = 1569008932221882408
    ID_CARGO_DEVELOPER = 1569008951494971492

    cargos_permitidos = [ID_CARGO_FOUNDER, ID_CARGO_DEVELOPER]
    return interaction.user.guild_permissions.administrator or any(role_obj.id in cargos_permitidos for role_obj in interaction.user.roles)


# --- COMANDO /TWON (Abre / Destranca o canal em silêncio) ---
@bot.tree.command(name="twon", description="Destranca o canal atual.")
async def twon(interaction: discord.Interaction):
    if not verificar_permissao_tw(interaction):
        await interaction.response.send_message(
            "Você não tem permissão de cargo para utilizar este comando!",
            ephemeral=True
        )
        return

    canal = interaction.channel
    await canal.set_permissions(interaction.guild.default_role, send_messages=True)
    await interaction.response.send_message("Canal destrancado com sucesso!", ephemeral=True)


# --- COMANDO /TWOFF (Fecha / Tranca o canal em silêncio) ---
@bot.tree.command(name="twoff", description="Tranca o canal atual.")
async def twoff(interaction: discord.Interaction):
    if not verificar_permissao_tw(interaction):
        await interaction.response.send_message(
            "Você não tem permissão de cargo para utilizar este comando!",
            ephemeral=True
        )
        return

    canal = interaction.channel
    await canal.set_permissions(interaction.guild.default_role, send_messages=False)
    await interaction.response.send_message("Canal trancado com sucesso!", ephemeral=True)


TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("Configure a variável DISCORD_TOKEN no Railway!")
bot.run(TOKEN)


