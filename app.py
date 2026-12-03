import streamlit as st
import streamlit.components.v1 as components
import gspread
import pandas as pd
import json
import re
import unicodedata
import random
from datetime import datetime, timezone, timedelta

st.set_page_config(
    page_title="Confirmação de Matrícula",
    page_icon="icone_matriculas.png",
    layout="wide"
)


# ==========================================
# ESTILO VISUAL
# ==========================================
st.markdown("""
<style>
    div[data-testid="stWidgetLabel"] p {
        font-weight: 700 !important;
        font-size: 0.94rem !important;
        letter-spacing: 0.02em;
        margin-bottom: 4px !important;
    }
    div[data-baseweb="input"]:not(:has(input:disabled)) > div,
    div[data-baseweb="select"]:not(:has(input:disabled)) > div {
        border: 2px solid #2563eb !important;
        background-color: rgba(37, 99, 235, 0.06) !important;
        border-radius: 8px !important;
        transition: all 0.2s ease;
    }
    div[data-baseweb="input"]:not(:has(input:disabled)) > div:focus-within,
    div[data-baseweb="select"]:not(:has(input:disabled)) > div:focus-within {
        border-color: #1d4ed8 !important;
        background-color: rgba(37, 99, 235, 0.12) !important;
        box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.22) !important;
    }
    div[data-baseweb="input"]:has(input:disabled) > div {
        border: 1.5px solid #475569 !important;
        background-color: #1e293b !important;
        border-radius: 8px !important;
    }
    input:disabled {
        color: #f8fafc !important;
        -webkit-text-fill-color: #f8fafc !important;
        opacity: 1 !important;
        font-weight: 600 !important;
    }
    div[data-testid="stMetric"] {
        background-color: rgba(37, 99, 235, 0.06);
        border: 1px solid rgba(37, 99, 235, 0.25);
        border-left: 5px solid #2563eb;
        padding: 14px 18px;
        border-radius: 10px;
    }
    div[data-testid="stAlert"] {
        border-radius: 8px !important;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# TELA DE LOGIN / PROTEÇÃO DE ACESSO
# ==========================================
if "autenticado" not in st.session_state:
    st.session_state["autenticado"] = False

if not st.session_state["autenticado"]:
    st.title("🔐 Acesso Restrito — Secretaria Escolar")
    st.info("Digite a senha da secretaria para acessar o Sistema de Matrículas.")
    with st.form("form_login"):
        senha_digitada = st.text_input("Senha de Acesso:", type="password")
        if st.form_submit_button("Entrar", type="primary"):
            senha_correta = st.secrets.get("senha_acesso", "admin123")
            if senha_digitada == senha_correta:
                st.session_state["autenticado"] = True
                st.rerun()
            else:
                st.error("❌ Senha incorreta. Tente novamente.")
    st.stop()

# ==========================================
# CONEXÃO E CACHE DE DADOS
# ==========================================
@st.cache_resource
def conectar_planilha():
    creds_dict = json.loads(st.secrets["gcp_json"])
    client = gspread.service_account_from_dict(creds_dict)
    return client.open("base_matriculas_geral")

COLUNAS = [
    "ID EDUCACENSO", "TURMA", "TURNO", "NOME DO ALUNO", "CPF",
    "DATA NASCIMENTO", "IDADE", "NOME DA MÃE", "SITUAÇÃO",
    "Data da Confirmação", "TURNO Q VAI ESTURDAR",
    "Protocolo de Atendimento", "NO SIGEP"
]

@st.cache_data(ttl=60, show_spinner="Carregando dados da secretaria...")
def carregar_dados_planilha():
    spreadsheet = conectar_planilha()
    sheet = spreadsheet.sheet1
    valores_brutos = sheet.get_all_values()
    if len(valores_brutos) > 1:
        linhas_padronizadas = []
        for idx, linha in enumerate(valores_brutos[1:], start=2):
            linha_ajustada = (linha + [""] * 13)[:13]
            linha_ajustada.append(idx)
            linhas_padronizadas.append(linha_ajustada)
        return pd.DataFrame(linhas_padronizadas, columns=COLUNAS + ["_LINHA_SHEET"])
    return pd.DataFrame(columns=COLUNAS + ["_LINHA_SHEET"])

@st.cache_data(ttl=60)
def carregar_vagas_turnos():
    spreadsheet = conectar_planilha()
    vagas_padrao = {"MANHÃ": 0, "TARDE": 0, "NOITE": 0}
    try:
        aba_vagas = spreadsheet.worksheet("config_vagas")
        registros = aba_vagas.get_all_values()
        for linha in registros[1:]:
            if len(linha) >= 2:
                turno_nome = str(linha[0]).strip().upper()
                if turno_nome in vagas_padrao:
                    try:
                        vagas_padrao[turno_nome] = int(linha[1])
                    except ValueError:
                        vagas_padrao[turno_nome] = 0
    except gspread.WorksheetNotFound:
        aba_vagas = spreadsheet.add_worksheet(title="config_vagas", rows="10", cols="2")
        aba_vagas.append_row(["TURNO", "TOTAL_VAGAS"])
        aba_vagas.append_rows([["MANHÃ", 0], ["TARDE", 0], ["NOITE", 0]])
    except Exception:
        pass
    return vagas_padrao

def salvar_vagas_turnos(spreadsheet, v_manha, v_tarde, v_noite):
    try:
        aba_vagas = spreadsheet.worksheet("config_vagas")
    except gspread.WorksheetNotFound:
        aba_vagas = spreadsheet.add_worksheet(title="config_vagas", rows="10", cols="2")
    aba_vagas.clear()
    aba_vagas.append_row(["TURNO", "TOTAL_VAGAS"])
    aba_vagas.append_rows([
        ["MANHÃ", int(v_manha)],
        ["TARDE", int(v_tarde)],
        ["NOITE", int(v_noite)]
    ])

# ==========================================
# FUNÇÕES UTILITÁRIAS E VALIDAÇÕES
# ==========================================
def remover_acentos(texto):
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    return "".join([c for c in nfkd if not unicodedata.combining(c)]).upper().strip()

def limpar_digitos(valor):
    return re.sub(r"\D", "", str(valor))

def formatar_cpf(valor):
    digitos = limpar_digitos(valor)
    if not digitos:
        return ""
    digitos = digitos.zfill(11)[:11]
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"

def validar_cpf(cpf_str):
    digitos = limpar_digitos(cpf_str)
    if not digitos:
        return True
    if len(digitos) != 11 or digitos == digitos[0] * 11:
        return False
    soma1 = sum(int(digitos[i]) * (10 - i) for i in range(9))
    d1 = (soma1 * 10 % 11) % 10
    soma2 = sum(int(digitos[i]) * (11 - i) for i in range(10))
    d2 = (soma2 * 10 % 11) % 10
    return digitos[-2:] == f"{d1}{d2}"

def formatar_data_br(valor):
    digitos = limpar_digitos(valor)
    if len(digitos) == 8:
        return f"{digitos[:2]}/{digitos[2:4]}/{digitos[4:]}"
    return str(valor).strip()

def calcular_idade(data_nasc_str, data_ref):
    data_fmt = formatar_data_br(data_nasc_str)
    try:
        nasc = datetime.strptime(data_fmt, "%d/%m/%Y")
        idade = data_ref.year - nasc.year - ((data_ref.month, data_ref.day) < (nasc.month, nasc.day))
        return str(idade) if 0 <= idade <= 120 else ""
    except ValueError:
        return ""

def gerar_protocolo_unico(agora_br):
    sufixo = random.randint(10, 99)
    return f"{agora_br.strftime('%d%m%Y%H%M%S')}166{sufixo}"

def gerar_texto_comprovante(nome, cpf, turma, turno, situacao, data_conf, protocolo, sigep):
    return (
        "====================================================\n"
        "       COMPROVANTE DE CONFIRMAÇÃO DE MATRÍCULA      \n"
        "====================================================\n"
        f"PROTOCOLO: {protocolo}\n"
        f"DATA DA CONFIRMAÇÃO: {data_conf}\n"
        f"SITUAÇÃO: {situacao}\n"
        "----------------------------------------------------\n"
        f"ALUNO(A): {nome}\n"
        f"CPF: {cpf or 'NÃO INFORMADO'}\n"
        f"TURMA ANTERIOR: {turma}\n"
        f"TURNO QUE VAI ESTUDAR: {turno}\n"
        f"STATUS NO SIGEP: {sigep}\n"
        "====================================================\n"
        "Guarde este número de protocolo para acompanhamento.\n"
    )

def exibir_comprovante_imprimivel(nome, cpf, turma, turno, situacao, data_conf, protocolo, sigep, chave_unica="comp"):
    texto_comp = gerar_texto_comprovante(nome, cpf, turma, turno, situacao, data_conf, protocolo, sigep)
    html_recibo = f"""
    <div style="font-family: 'Courier New', monospace; border: 2px dashed #334155; padding: 18px; border-radius: 8px; background: #ffffff; color: #0f172a; max-width: 540px;">
        <h3 style="text-align: center; margin: 0 0 10px 0; border-bottom: 1px solid #94a3b8; padding-bottom: 8px;">
            COMPROVANTE DE CONFIRMAÇÃO DE MATRÍCULA
        </h3>
        <p style="margin: 4px 0;"><strong>PROTOCOLO:</strong> {protocolo}</p>
        <p style="margin: 4px 0;"><strong>DATA:</strong> {data_conf} | <strong>SITUAÇÃO:</strong> {situacao}</p>
        <hr style="border: 0; border-top: 1px dashed #cbd5e1; margin: 10px 0;">
        <p style="margin: 4px 0;"><strong>ALUNO(A):</strong> {nome}</p>
        <p style="margin: 4px 0;"><strong>CPF:</strong> {cpf or 'NÃO INFORMADO'}</p>
        <p style="margin: 4px 0;"><strong>TURMA ANTERIOR:</strong> {turma}</p>
        <p style="margin: 4px 0;"><strong>TURNO QUE VAI ESTUDAR:</strong> {turno}</p>
        <p style="margin: 4px 0;"><strong>STATUS SIGEP:</strong> {sigep}</p>
        <hr style="border: 0; border-top: 1px dashed #cbd5e1; margin: 10px 0;">
        <p style="font-size: 12px; text-align: center; margin: 0;">Guarde este comprovante para acompanhamento na secretaria.</p>
        <div style="text-align: center; margin-top: 12px;">
            <button onclick="window.print()" style="background:#2563eb; color:white; border:none; padding:8px 18px; border-radius:6px; cursor:pointer; font-weight:bold;">
                🖨️ Imprimir Comprovante
            </button>
        </div>
    </div>
    """
    components.html(html_recibo, height=340)
    st.download_button(
        "⬇️ Baixar Comprovante (.txt)",
        data=texto_comp,
        file_name=f"comprovante_{protocolo}.txt",
        mime="text/plain",
        key=f"dl_{chave_unica}_{protocolo}"
    )

def salvar_comprovante_planilha(spreadsheet, protocolo, data_hora, nome, cpf, turma, turno, situacao, sigep, texto_comp):
    try:
        try:
            aba_comp = spreadsheet.worksheet("comprovantes")
        except gspread.WorksheetNotFound:
            aba_comp = spreadsheet.add_worksheet(title="comprovantes", rows="1000", cols="9")
            aba_comp.append_row([
                "PROTOCOLO", "DATA_HORA_REGISTRO", "NOME_ALUNO", "CPF",
                "TURMA", "TURNO_ESTUDAR", "SITUACAO", "NO_SIGEP", "COMPROVANTE_TEXTO"
            ])
        aba_comp.append_row([protocolo, data_hora, nome, cpf, turma, turno, situacao, sigep, texto_comp])
    except Exception:
        pass

# ==========================================
# INICIALIZAÇÃO
# ==========================================
try:
    spreadsheet = conectar_planilha()
    sheet = spreadsheet.sheet1
    df = carregar_dados_planilha()
    vagas_turnos = carregar_vagas_turnos()
except Exception as e:
    st.error(f"❌ Erro ao conectar com a planilha Google Sheets: {e}")
    st.stop()

fuso_br = timezone(timedelta(hours=-3))
agora_br = datetime.now(fuso_br)
hoje_br = agora_br.strftime("%d/%m/%Y")
data_hora_br = agora_br.strftime("%d/%m/%Y %H:%M:%S")

# Cabeçalho com botões de Atualizar Dados e Sair
col_titulo, col_atualizar, col_sair = st.columns([5, 1.3, 0.9])
col_titulo.title("📋 Sistema de Confirmação e Cadastro de Alunos")
if col_atualizar.button("🔄 Atualizar Dados", help="Busca alterações feitas diretamente na planilha"):
    st.cache_data.clear()
    st.rerun()
if col_sair.button("🚪 Sair"):
    st.session_state["autenticado"] = False
    st.rerun()

# ==========================================
# PAINEL DE INDICADORES E CONTADOR DE VAGAS NO TOPO
# ==========================================
total_geral = len(df)
sit_norm = df["SITUAÇÃO"].astype(str).str.strip().str.upper()
mask_conf = sit_norm == "CONFIRMADA"

total_confirmados = int(mask_conf.sum())
total_pendentes = total_geral - total_confirmados

turno_novo = df["TURNO Q VAI ESTURDAR"].astype(str).str.strip().str.upper()
turno_ant = df["TURNO"].astype(str).str.strip().str.upper()
turno_efetivo = turno_novo.where(turno_novo != "", turno_ant)

# Linha 1: Métricas Gerais + Total de Vagas Restantes Geral
total_vagas_ofertadas = sum(vagas_turnos.values())
total_vagas_restantes = total_vagas_ofertadas - total_confirmados

m1, m2, m3, m4 = st.columns(4)
m1.metric("👥 Total Geral de Alunos", total_geral)
m2.metric("✅ Total Confirmados", total_confirmados)
m3.metric("⏳ Total Pendentes", total_pendentes)
m4.metric(
    "🪑 Vagas Restantes (Geral)",
    total_vagas_restantes if total_vagas_ofertadas > 0 else "Não definidas",
    delta=f"De {total_vagas_ofertadas} vagas ofertadas" if total_vagas_ofertadas > 0 else "Configure abaixo",
    delta_color="off" if total_vagas_ofertadas == 0 else ("normal" if total_vagas_restantes > 0 else "inverse")
)

# Linha 2: Cards por Turno (Confirmados, Pendentes e Vagas Restantes)
t1, t2, t3 = st.columns(3)
for col, nome_turno, icone in [(t1, "MANHÃ", "🌅"), (t2, "TARDE", "☀️"), (t3, "NOITE", "🌙")]:
    mask_t = turno_efetivo == nome_turno
    conf_t = int((mask_t & mask_conf).sum())
    pend_t = int((mask_t & ~mask_conf).sum())
    vagas_tot_t = vagas_turnos.get(nome_turno, 0)
    vagas_rest_t = vagas_tot_t - conf_t

    if vagas_tot_t > 0:
        texto_vagas = f"\n\n🪑 Vagas: **{vagas_tot_t}** | Restantes: **{vagas_rest_t}**"
        if vagas_rest_t <= 0:
            col.error(f"{icone} **{nome_turno}** — Confirmados: **{conf_t}** | Pendentes: **{pend_t}**{texto_vagas} ⚠️ (ESGOTADAS)")
        else:
            col.info(f"{icone} **{nome_turno}** — Confirmados: **{conf_t}** | Pendentes: **{pend_t}**{texto_vagas}")
    else:
        col.info(f"{icone} **{nome_turno}** — Confirmados: **{conf_t}** | Pendentes: **{pend_t}**\n\n🪑 Vagas: *Não configuradas*")

# Campo discreto no topo para inserir/editar a quantidade de vagas por turno
with st.expander("⚙️ Definir / Alterar Quantidade de Vagas por Turno", expanded=(total_vagas_ofertadas == 0)):
    with st.form("form_config_vagas"):
        cv1, cv2, cv3, cv4 = st.columns([2, 2, 2, 1.5])
        inp_manha = cv1.number_input("🌅 Total de Vagas — MANHÃ", min_value=0, step=1, value=int(vagas_turnos.get("MANHÃ", 0)))
        inp_tarde = cv2.number_input("☀️ Total de Vagas — TARDE", min_value=0, step=1, value=int(vagas_turnos.get("TARDE", 0)))
        inp_noite = cv3.number_input("🌙 Total de Vagas — NOITE", min_value=0, step=1, value=int(vagas_turnos.get("NOITE", 0)))
        cv4.write("")
        cv4.write("")
        if cv4.form_submit_button("💾 Salvar Vagas", type="primary", use_container_width=True):
            salvar_vagas_turnos(spreadsheet, inp_manha, inp_tarde, inp_noite)
            st.cache_data.clear()
            st.rerun()

st.divider()

# ==========================================
# ABAS PRINCIPAIS DO SISTEMA
# ==========================================
aba_atendimento, aba_comprovantes, aba_relatorios = st.tabs([
    "🔍 Atendimento e Matrícula",
    "🧾 Reimprimir Comprovante",
    "📊 Relatórios e Pendentes por Turma"
])

with aba_atendimento:
    if "campo_busca" not in st.session_state:
        st.session_state["campo_busca"] = ""

    if st.session_state.get("limpar_busca"):
        st.session_state["campo_busca"] = ""
        st.session_state["limpar_busca"] = False

    if st.session_state.get("msg_sucesso"):
        st.success(st.session_state["msg_sucesso"])
        st.session_state["msg_sucesso"] = ""

    if st.session_state.get("dados_ultimo_comp"):
        d_comp = st.session_state["dados_ultimo_comp"]
        with st.expander("🧾 Comprovante do Último Atendimento (Pronto para Imprimir)", expanded=True):
            exibir_comprovante_imprimivel(
                d_comp["nome"], d_comp["cpf"], d_comp["turma"],
                d_comp["turno"], d_comp["situacao"], d_comp["data_conf"],
                d_comp["protocolo"], d_comp["sigep"], chave_unica="ultimo"
            )

    busca = st.text_input("🔍 Pesquisar aluno por Nome (com ou sem acento) ou CPF:", key="campo_busca").strip()

    if busca:
        busca_sem_acento = remover_acentos(busca)
        busca_digitos = limpar_digitos(busca)

        nomes_norm = df["NOME DO ALUNO"].apply(remover_acentos)
        mask_nome = nomes_norm.str.contains(re.escape(busca_sem_acento), na=False)

        cpf_planilha_digitos = df["CPF"].apply(limpar_digitos)
        if busca_digitos:
            mask_cpf = cpf_planilha_digitos.str.contains(busca_digitos, na=False)
        else:
            mask_cpf = pd.Series(False, index=df.index)

        resultados = df[mask_nome | mask_cpf]

        # ==========================================
        # CENÁRIO A: ALUNO ENCONTRADO
        # ==========================================
        if not resultados.empty:
            st.success(f"{len(resultados)} aluno(s) encontrado(s).")

            opcoes = resultados.index.tolist()
            indice_escolhido = st.selectbox(
                "Selecione o aluno:",
                opcoes,
                format_func=lambda idx: f"{df.loc[idx, 'NOME DO ALUNO']} - CPF: {formatar_cpf(df.loc[idx, 'CPF']) or 'Sem CPF'} (Turma: {df.loc[idx, 'TURMA']})"
            )

            aluno = df.loc[indice_escolhido]
            cpf_formatado = formatar_cpf(aluno["CPF"])

            editar_cadastro = st.checkbox("✏️ Liberar edição dos dados cadastrais deste aluno (Nome, CPF, Nascimento, Mãe, etc.)")

            with st.form("form_atualizar"):
                st.subheader("Dados Cadastrais — Ano Anterior")
                c1, c2, c3 = st.columns(3)
                id_educ_ed = c1.text_input("ID EDUCACENSO", value=str(aluno["ID EDUCACENSO"]), disabled=not editar_cadastro)
                turma_ed = c2.text_input("TURMA (Ano Anterior)", value=str(aluno["TURMA"]), disabled=not editar_cadastro)
                turno_ed = c3.text_input("TURNO (Ano Anterior)", value=str(aluno["TURNO"]), disabled=not editar_cadastro)

                c4, c5 = st.columns(2)
                nome_ed = c4.text_input("NOME DO ALUNO", value=str(aluno["NOME DO ALUNO"]), disabled=not editar_cadastro)
                cpf_ed = c5.text_input("CPF", value=cpf_formatado, disabled=not editar_cadastro)

                c6, c7, c8 = st.columns(3)
                nasc_ed = c6.text_input("DATA NASCIMENTO", value=str(aluno["DATA NASCIMENTO"]), disabled=not editar_cadastro)
                idade_auto_ed = calcular_idade(nasc_ed, agora_br) if editar_cadastro else str(aluno["IDADE"])
                idade_ed = c7.text_input("IDADE", value=idade_auto_ed if idade_auto_ed else str(aluno["IDADE"]), disabled=True)
                mae_ed = c8.text_input("NOME DA MÃE", value=str(aluno["NOME DA MÃE"]), disabled=not editar_cadastro)

                st.divider()
                st.subheader("Preencher Dados de Confirmação")

                opcoes_situacao = ["CONFIRMADA", "PENDENTE"]
                sit_atual = str(aluno["SITUAÇÃO"]).strip().upper()
                idx_sit = opcoes_situacao.index(sit_atual) if sit_atual in opcoes_situacao else 0

                opcoes_turno = ["MANHÃ", "TARDE", "NOITE"]
                turno_sugerido = str(aluno["TURNO Q VAI ESTURDAR"]).strip().upper() or str(aluno["TURNO"]).strip().upper()
                idx_turno = opcoes_turno.index(turno_sugerido) if turno_sugerido in opcoes_turno else 0

                opcoes_sigep = ["PENDENTE", "OK"]
                sigep_atual = str(aluno["NO SIGEP"]).strip().upper()
                idx_sigep = opcoes_sigep.index(sigep_atual) if sigep_atual in opcoes_sigep else 0

                f1, f2, f3 = st.columns(3)
                situacao = f1.selectbox("SITUAÇÃO", opcoes_situacao, index=idx_sit)
                
                data_conf_atual = str(aluno["Data da Confirmação"]).strip()
                if situacao == "CONFIRMADA" and sit_atual != "CONFIRMADA":
                    data_conf_preview = hoje_br
                else:
                    data_conf_preview = data_conf_atual if data_conf_atual else hoje_br

                f2.text_input("Data da Confirmação (Automática)", value=data_conf_preview, disabled=True)
                turno_estudar = f3.selectbox("TURNO Q VAI ESTURDAR", opcoes_turno, index=idx_turno)

                f4, f5 = st.columns(2)
                prot_atual = str(aluno["Protocolo de Atendimento"]).strip()
                protocolo_final = prot_atual if prot_atual else gerar_protocolo_unico(agora_br)
                f4.text_input("Protocolo de Atendimento (Automático)", value=protocolo_final, disabled=True)
                no_sigep = f5.selectbox("NO SIGEP", opcoes_sigep, index=idx_sigep)

                if st.form_submit_button("💾 Salvar Atualização", type="primary"):
                    if editar_cadastro and cpf_ed.strip() and not validar_cpf(cpf_ed):
                        st.error("❌ O CPF informado é inválido. Verifique os números digitados.")
                    else:
                        linha_planilha = int(aluno["_LINHA_SHEET"])
                        cpf_salvar = formatar_cpf(cpf_ed)
                        nome_salvar = nome_ed.strip().upper()
                        turma_salvar = turma_ed.strip().upper()
                        nasc_salvar = formatar_data_br(nasc_ed)
                        idade_salvar = calcular_idade(nasc_salvar, agora_br) or str(aluno["IDADE"])

                        data_conf_final = hoje_br if (situacao == "CONFIRMADA" and sit_atual != "CONFIRMADA") else data_conf_preview

                        linha_completa = [[
                            id_educ_ed.strip(), turma_salvar, turno_ed.strip().upper(),
                            nome_salvar, cpf_salvar, nasc_salvar, idade_salvar,
                            mae_ed.strip().upper(), situacao, data_conf_final,
                            turno_estudar, protocolo_final, no_sigep
                        ]]
                        sheet.update(f"A{linha_planilha}:M{linha_planilha}", linha_completa)

                        texto_comp = gerar_texto_comprovante(
                            nome_salvar, cpf_salvar, turma_salvar,
                            turno_estudar, situacao, data_conf_final, protocolo_final, no_sigep
                        )
                        salvar_comprovante_planilha(
                            spreadsheet, protocolo_final, data_hora_br, nome_salvar,
                            cpf_salvar, turma_salvar, turno_estudar, situacao, no_sigep, texto_comp
                        )

                        st.cache_data.clear()
                        st.session_state["dados_ultimo_comp"] = {
                            "nome": nome_salvar, "cpf": cpf_salvar, "turma": turma_salvar,
                            "turno": turno_estudar, "situacao": situacao,
                            "data_conf": data_conf_final, "protocolo": protocolo_final, "sigep": no_sigep
                        }
                        st.session_state["msg_sucesso"] = f"✅ Matrícula de {nome_salvar} atualizada! Protocolo: {protocolo_final}"
                        st.session_state["limpar_busca"] = True
                        st.rerun()

              # ==========================================
        # CENÁRIO B: ALUNO NÃO ENCONTRADO (CADASTRO NOVO)
        # ==========================================
        else:
            st.warning("⚠️ Aluno não encontrado no banco de dados. Preencha os campos abaixo para cadastrar:")

            turmas_existentes = sorted([t for t in df["TURMA"].unique().tolist() if str(t).strip() != "" and str(t).strip().upper() != "NÃO PACTUADO"])
            opcoes_turma_novo = ["NÃO PACTUADO"] + turmas_existentes
            protocolo_novo = gerar_protocolo_unico(agora_br)

            def on_change_data_nasc():
                val = st.session_state.get("nasc_novo_input", "")
                st.session_state["nasc_novo_input"] = formatar_data_br(val)

            st.subheader("Dados Cadastrais — Novo Aluno")
            c1, c2, c3 = st.columns(3)
            id_educ = c1.text_input("ID EDUCACENSO", key="novo_id_educ")
            turma = c2.selectbox("TURMA (Ano Anterior)", opcoes_turma_novo, key="novo_turma")
            turno = c3.selectbox("TURNO (Ano Anterior)", ["MANHÃ", "TARDE", "NOITE", ""], key="novo_turno")

            c4, c5 = st.columns(2)
            nome_inicial = "" if busca_digitos else busca.upper()
            cpf_inicial = formatar_cpf(busca) if busca_digitos else ""
            nome_aluno = c4.text_input("NOME DO ALUNO *", value=nome_inicial, key="novo_nome")
            cpf = c5.text_input("CPF", value=cpf_inicial, key="novo_cpf")

            c6, c7, c8 = st.columns(3)
            data_nasc_raw = c6.text_input(
                "DATA NASCIMENTO",
                placeholder="Ex: 01122010 ou 01/12/2010",
                key="nasc_novo_input",
                on_change=on_change_data_nasc
            )
            data_nasc_novo = formatar_data_br(data_nasc_raw)
            idade_calculada = calcular_idade(data_nasc_novo, agora_br)
            c7.text_input("IDADE", value=idade_calculada, disabled=True)
            nome_mae = c8.text_input("NOME DA MÃE", key="novo_mae")

            st.divider()
            with st.form("form_novo_aluno_confirmacao"):
                st.subheader("Preencher Dados de Confirmação")

                f1, f2, f3 = st.columns(3)
                situacao = f1.selectbox("SITUAÇÃO", ["CONFIRMADA", "PENDENTE"])
                f2.text_input("Data da Confirmação (Automática)", value=hoje_br, disabled=True)
                turno_estudar = f3.selectbox("TURNO Q VAI ESTURDAR", ["MANHÃ", "TARDE", "NOITE"])

                f4, f5 = st.columns(2)
                f4.text_input("Protocolo de Atendimento (Automático)", value=protocolo_novo, disabled=True)
                no_sigep = f5.selectbox("NO SIGEP", ["PENDENTE", "OK"])

                st.write("")
                clicou_cadastrar = st.form_submit_button("➕ Cadastrar Novo Aluno", type="primary")

            if clicou_cadastrar:
                cpf_digitos_novo = limpar_digitos(cpf)
                cpf_duplicado = df[df["CPF"].apply(limpar_digitos) == cpf_digitos_novo] if cpf_digitos_novo else pd.DataFrame()

                if not nome_aluno.strip():
                    st.error("❌ O campo NOME DO ALUNO é obrigatório.")
                elif cpf.strip() and not validar_cpf(cpf):
                    st.error("❌ O CPF informado é inválido. Verifique os números digitados.")
                elif not cpf_duplicado.empty:
                    nome_existente = cpf_duplicado.iloc[0]["NOME DO ALUNO"]
                    st.error(f"❌ Este CPF já está cadastrado para o aluno: **{nome_existente}**. Pesquise pelo nome ou CPF acima para atualizar.")
                else:
                    cpf_final = formatar_cpf(cpf)
                    nome_final = nome_aluno.strip().upper()
                    nova_linha = [
                        id_educ.strip(), turma, turno,
                        nome_final, cpf_final,
                        data_nasc_novo, idade_calculada, nome_mae.strip().upper(),
                        situacao, hoje_br, turno_estudar,
                        protocolo_novo, no_sigep
                    ]
                    sheet.append_row(nova_linha)

                    texto_comp = gerar_texto_comprovante(
                        nome_final, cpf_final, turma,
                        turno_estudar, situacao, hoje_br, protocolo_novo, no_sigep
                    )
                    salvar_comprovante_planilha(
                        spreadsheet, protocolo_novo, data_hora_br, nome_final,
                        cpf_final, turma, turno_estudar, situacao, no_sigep, texto_comp
                    )

                    for k in ["novo_id_educ", "novo_nome", "novo_cpf", "nasc_novo_input", "novo_mae"]:
                        if k in st.session_state:
                            del st.session_state[k]

                    st.cache_data.clear()
                    st.session_state["dados_ultimo_comp"] = {
                        "nome": nome_final, "cpf": cpf_final, "turma": turma,
                        "turno": turno_estudar, "situacao": situacao,
                        "data_conf": hoje_br, "protocolo": protocolo_novo, "sigep": no_sigep
                    }
                    st.session_state["msg_sucesso"] = f"✅ Novo aluno {nome_final} cadastrado! Protocolo: {protocolo_novo}"
                    st.session_state["limpar_busca"] = True
                    st.rerun()

# ==========================================
# ABA 2: REIMPRIMIR COMPROVANTE ANTIGO
# ==========================================
with aba_comprovantes:
    st.subheader("🧾 Buscar e Reimprimir Comprovante")
    busca_comp = st.text_input("Pesquisar comprovante por Nome do Aluno, CPF ou Número do Protocolo:").strip()

    if busca_comp:
        busca_comp_norm = remover_acentos(busca_comp)
        busca_comp_dig = limpar_digitos(busca_comp)
        df_comp_base = df[df["Protocolo de Atendimento"].astype(str).str.strip() != ""].copy()

        m_nome = df_comp_base["NOME DO ALUNO"].apply(remover_acentos).str.contains(re.escape(busca_comp_norm), na=False)
        m_prot = df_comp_base["Protocolo de Atendimento"].astype(str).str.contains(re.escape(busca_comp), case=False, na=False)
        cpf_dig_comp = df_comp_base["CPF"].apply(limpar_digitos)
        m_cpf = cpf_dig_comp.str.contains(busca_comp_dig, na=False) if busca_comp_dig else pd.Series(False, index=df_comp_base.index)

        res_comp = df_comp_base[m_nome | m_prot | m_cpf]

        if not res_comp.empty:
            idx_comp = st.selectbox(
                "Selecione o atendimento para reimprimir:",
                res_comp.index.tolist(),
                format_func=lambda i: f"Protocolo {df.loc[i, 'Protocolo de Atendimento']} — {df.loc[i, 'NOME DO ALUNO']} ({df.loc[i, 'Data da Confirmação']})"
            )
            reg = df.loc[idx_comp]
            turno_comp = str(reg["TURNO Q VAI ESTURDAR"]).strip() or str(reg["TURNO"]).strip()
            exibir_comprovante_imprimivel(
                reg["NOME DO ALUNO"], formatar_cpf(reg["CPF"]), reg["TURMA"],
                turno_comp, reg["SITUAÇÃO"], reg["Data da Confirmação"],
                reg["Protocolo de Atendimento"], reg["NO SIGEP"], chave_unica="reimp"
            )
        else:
            st.info("Nenhum comprovante encontrado com esse filtro.")

# ==========================================
# ABA 3: RELATÓRIOS E EXPORTAÇÃO POR TURMA
# ==========================================
with aba_relatorios:
    st.subheader("📊 Consulta e Exportação de Listas")

    df_rel = df.copy()
    df_rel["SITUAÇÃO_NORM"] = df_rel["SITUAÇÃO"].astype(str).str.strip().str.upper().replace("", "PENDENTE")
    df_rel["TURNO_EFETIVO"] = turno_efetivo
    df_rel["CPF"] = df_rel["CPF"].apply(formatar_cpf)

    r1, r2, r3, r4 = st.columns(4)
    filtro_sit = r1.selectbox("Situação:", ["TODOS", "PENDENTE", "CONFIRMADA"])
    filtro_turno = r2.selectbox("Turno:", ["TODOS", "MANHÃ", "TARDE", "NOITE"])
    turmas_disponiveis = ["TODAS"] + sorted([t for t in df_rel["TURMA"].unique().tolist() if str(t).strip() != ""])
    filtro_turma = r3.selectbox("Turma:", turmas_disponiveis)
    filtro_sigep = r4.selectbox("Status SIGEP:", ["TODOS", "PENDENTE", "OK"])

    if filtro_sit != "TODOS":
        df_rel = df_rel[df_rel["SITUAÇÃO_NORM"] == filtro_sit]
    if filtro_turno != "TODOS":
        df_rel = df_rel[df_rel["TURNO_EFETIVO"] == filtro_turno]
    if filtro_turma != "TODAS":
        df_rel = df_rel[df_rel["TURMA"] == filtro_turma]
    if filtro_sigep != "TODOS":
        df_rel = df_rel[df_rel["NO SIGEP"].astype(str).str.strip().str.upper() == filtro_sigep]

    colunas_exibir = [
        "TURMA", "TURNO_EFETIVO", "NOME DO ALUNO", "CPF",
        "NOME DA MÃE", "SITUAÇÃO_NORM", "Data da Confirmação",
        "Protocolo de Atendimento", "NO SIGEP"
    ]
    df_exibir = df_rel[colunas_exibir].rename(columns={
        "TURNO_EFETIVO": "TURNO",
        "SITUAÇÃO_NORM": "SITUAÇÃO"
    })

    st.write(f"**Total filtrado:** {len(df_exibir)} aluno(s)")
    st.dataframe(df_exibir, use_container_width=True, hide_index=True)

    csv_dados = df_exibir.to_csv(index=False, sep=";").encode("utf-8-sig")
    st.download_button(
        "📥 Baixar Lista Filtrada (Excel / CSV)",
        data=csv_dados,
        file_name=f"lista_matriculas_{filtro_sit.lower()}_{filtro_turma}.csv",
        mime="text/csv",
        type="primary"
    )

