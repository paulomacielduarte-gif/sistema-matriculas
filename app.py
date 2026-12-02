import streamlit as st
import gspread
import pandas as pd
import json
import re
from datetime import datetime, timezone, timedelta

st.set_page_config(page_title="Confirmação de Matrícula", layout="wide")

# ==========================================
# ESTILO VISUAL (CAMPOS TRAVADOS ESCUROS E EDITÁVEIS DESTACADOS)
# ==========================================
st.markdown("""
<style>
    /* 1. Títulos dos campos (Labels) em destaque */
    div[data-testid="stWidgetLabel"] p {
        font-weight: 700 !important;
        font-size: 0.94rem !important;
        letter-spacing: 0.02em;
        margin-bottom: 4px !important;
    }

    /* 2. Campos EDITÁVEIS (Para preencher/selecionar) */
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

    /* 3. Campos TRAVADOS (Somente leitura / Automáticos) escuros e nítidos */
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

    /* Cards de métricas no topo */
    div[data-testid="stMetric"] {
        background-color: rgba(37, 99, 235, 0.06);
        border: 1px solid rgba(37, 99, 235, 0.25);
        border-left: 5px solid #2563eb;
        padding: 14px 18px;
        border-radius: 10px;
    }

    /* Caixas de turno (st.info) */
    div[data-testid="stAlert"] {
        background-color: rgba(37, 99, 235, 0.06) !important;
        border: 1px solid rgba(37, 99, 235, 0.22) !important;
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

@st.cache_resource
def conectar_planilha():
    creds_dict = json.loads(st.secrets["gcp_json"])
    client = gspread.service_account_from_dict(creds_dict)
    spreadsheet = client.open("base_matriculas_geral")
    return spreadsheet

def formatar_cpf(valor):
    digitos = re.sub(r"\D", "", str(valor))
    if not digitos:
        return ""
    digitos = digitos.zfill(11)[:11]
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"

def formatar_data_br(valor):
    digitos = re.sub(r"\D", "", str(valor))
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
        f"CPF: {cpf}\n"
        f"TURMA ANTERIOR: {turma}\n"
        f"TURNO QUE VAI ESTUDAR: {turno}\n"
        f"STATUS NO SIGEP: {sigep}\n"
        "====================================================\n"
        "Guarde este número de protocolo para acompanhamento.\n"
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

try:
    spreadsheet = conectar_planilha()
    sheet = spreadsheet.sheet1
except Exception as e:
    st.error(f"❌ Erro ao conectar com a planilha Google Sheets: {e}")
    st.stop()

# Data e hora atual no fuso horário de Belém/Brasília (UTC-3)
fuso_br = timezone(timedelta(hours=-3))
agora_br = datetime.now(fuso_br)
hoje_br = agora_br.strftime("%d/%m/%Y")
data_hora_br = agora_br.strftime("%d/%m/%Y %H:%M:%S")
protocolo_auto = agora_br.strftime("%d%m%Y%H%M%S") + "166"

# Carrega todos os valores da planilha garantindo as 13 colunas (A até M)
valores_brutos = sheet.get_all_values()

COLUNAS = [
    "ID EDUCACENSO", "TURMA", "TURNO", "NOME DO ALUNO", "CPF",
    "DATA NASCIMENTO", "IDADE", "NOME DA MÃE", "SITUAÇÃO",
    "Data da Confirmação", "TURNO Q VAI ESTURDAR",
    "Protocolo de Atendimento", "NO SIGEP"
]

if len(valores_brutos) > 1:
    linhas_padronizadas = []
    for linha in valores_brutos[1:]:
        linha_ajustada = (linha + [""] * 13)[:13]
        linhas_padronizadas.append(linha_ajustada)
    df = pd.DataFrame(linhas_padronizadas, columns=COLUNAS)
else:
    df = pd.DataFrame(columns=COLUNAS)

col_titulo, col_sair = st.columns([6, 1])
col_titulo.title("📋 Sistema de Confirmação e Cadastro de Alunos")
if col_sair.button("🚪 Sair"):
    st.session_state["autenticado"] = False
    st.rerun()

# ==========================================
# PAINEL DE INDICADORES NO TOPO
# ==========================================
total_geral = len(df)
sit_norm = df["SITUAÇÃO"].astype(str).str.strip().str.upper()
mask_conf = sit_norm == "CONFIRMADA"

total_confirmados = int(mask_conf.sum())
total_pendentes = total_geral - total_confirmados

turno_novo = df["TURNO Q VAI ESTURDAR"].astype(str).str.strip().str.upper()
turno_ant = df["TURNO"].astype(str).str.strip().str.upper()
turno_efetivo = turno_novo.where(turno_novo != "", turno_ant)

m1, m2, m3 = st.columns(3)
m1.metric("👥 Total Geral de Alunos", total_geral)
m2.metric("✅ Total Confirmados", total_confirmados)
m3.metric("⏳ Total Pendentes", total_pendentes)

t1, t2, t3 = st.columns(3)
for col, nome_turno, icone in [(t1, "MANHÃ", "🌅"), (t2, "TARDE", "☀️"), (t3, "NOITE", "🌙")]:
    mask_t = turno_efetivo == nome_turno
    conf_t = int((mask_t & mask_conf).sum())
    pend_t = int((mask_t & ~mask_conf).sum())
    col.info(f"{icone} **{nome_turno}** — Confirmados: **{conf_t}** | Pendentes: **{pend_t}**")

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

    if st.session_state.get("ultimo_comprovante"):
        with st.expander("🧾 Comprovante do Último Atendimento (Salvo na planilha)", expanded=True):
            st.code(st.session_state["ultimo_comprovante"], language="text")
            st.download_button(
                "⬇️ Baixar Comprovante (.txt)",
                data=st.session_state["ultimo_comprovante"],
                file_name=f"comprovante_{st.session_state.get('ultimo_protocolo', 'matricula')}.txt",
                mime="text/plain"
            )

    busca = st.text_input("🔍 Pesquisar aluno por Nome ou CPF:", key="campo_busca").strip()

    if busca:
        busca_digitos = re.sub(r"\D", "", busca)
        mask_nome = df["NOME DO ALUNO"].astype(str).str.contains(busca, case=False, na=False)
        
        cpf_planilha_digitos = df["CPF"].astype(str).str.replace(r"\D", "", regex=True)
        if busca_digitos:
            mask_cpf = (
                df["CPF"].astype(str).str.contains(busca, case=False, na=False) |
                cpf_planilha_digitos.str.contains(busca_digitos, na=False)
            )
        else:
            mask_cpf = df["CPF"].astype(str).str.contains(busca, case=False, na=False)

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
                format_func=lambda idx: f"{df.loc[idx, 'NOME DO ALUNO']} - CPF: {formatar_cpf(df.loc[idx, 'CPF'])} (Turma: {df.loc[idx, 'TURMA']})"
            )

            aluno = df.loc[indice_escolhido]
            cpf_formatado = formatar_cpf(aluno["CPF"])

            # Opção para destravar edição dos dados cadastrais antigos se necessário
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
                data_conf_final = data_conf_atual if data_conf_atual else hoje_br
                f2.text_input("Data da Confirmação (Automática)", value=data_conf_final, disabled=True)
                turno_estudar = f3.selectbox("TURNO Q VAI ESTURDAR", opcoes_turno, index=idx_turno)

                f4, f5 = st.columns(2)
                prot_atual = str(aluno["Protocolo de Atendimento"]).strip()
                protocolo_final = prot_atual if prot_atual else protocolo_auto
                f4.text_input("Protocolo de Atendimento (Automático)", value=protocolo_final, disabled=True)
                no_sigep = f5.selectbox("NO SIGEP", opcoes_sigep, index=idx_sigep)

                if st.form_submit_button("💾 Salvar Atualização", type="primary"):
                    linha_planilha = int(indice_escolhido) + 2
                    cpf_salvar = formatar_cpf(cpf_ed)
                    nome_salvar = nome_ed.strip().upper()
                    turma_salvar = turma_ed.strip().upper()
                    nasc_salvar = formatar_data_br(nasc_ed)
                    idade_salvar = calcular_idade(nasc_salvar, agora_br) or str(aluno["IDADE"])

                    # Atualiza a linha inteira (colunas A até M)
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
                    
                    st.session_state["ultimo_protocolo"] = protocolo_final
                    st.session_state["ultimo_comprovante"] = texto_comp
                    st.session_state["msg_sucesso"] = f"✅ Matrícula de {nome_salvar} atualizada e comprovante salvo! Protocolo: {protocolo_final}"
                    st.session_state["limpar_busca"] = True
                    st.rerun()

        # ==========================================
        # CENÁRIO B: ALUNO NÃO ENCONTRADO (CADASTRO NOVO)
        # ==========================================
        else:
            st.warning("⚠️ Aluno não encontrado no banco de dados. Preencha todos os campos abaixo para cadastrar:")

            turmas_existentes = sorted([t for t in df["TURMA"].unique().tolist() if str(t).strip() != "" and str(t).strip().upper() != "NÃO PACTUADO"])
            opcoes_turma_novo = ["NÃO PACTUADO"] + turmas_existentes

            st.subheader("Novo Cadastro Completo")
            c_nasc, c_idade, c_vazio = st.columns(3)
            data_nasc_raw = c_nasc.text_input("DATA NASCIMENTO (DD/MM/AAAA ou DDMMAAAA)", placeholder="Ex: 01/12/2010 ou 01122010")
            data_nasc_novo = formatar_data_br(data_nasc_raw)
            idade_calculada = calcular_idade(data_nasc_novo, agora_br)
            c_idade.text_input("IDADE (Calculada Automaticamente)", value=idade_calculada, disabled=True)

            with st.form("form_novo_aluno"):
                c1, c2, c3 = st.columns(3)
                id_educ = c1.text_input("ID EDUCACENSO")
                turma = c2.selectbox("TURMA (Ano Anterior)", opcoes_turma_novo)
                turno = c3.selectbox("TURNO (Ano Anterior)", ["MANHÃ", "TARDE", "NOITE", ""])

                c4, c5 = st.columns(2)
                nome_inicial = "" if busca.isdigit() else busca.upper()
                cpf_inicial = formatar_cpf(busca) if busca.isdigit() else ""
                nome_aluno = c4.text_input("NOME DO ALUNO", value=nome_inicial)
                cpf = c5.text_input("CPF (000.000.000-00)", value=cpf_inicial)

                nome_mae = st.text_input("NOME DA MÃE")

                st.divider()
                f1, f2, f3 = st.columns(3)
                situacao = f1.selectbox("SITUAÇÃO", ["CONFIRMADA", "PENDENTE"])
                f2.text_input("Data da Confirmação (Automática)", value=hoje_br, disabled=True)
                turno_estudar = f3.selectbox("TURNO Q VAI ESTURDAR", ["MANHÃ", "TARDE", "NOITE"])

                f4, f5 = st.columns(2)
                f4.text_input("Protocolo de Atendimento (Automático)", value=protocolo_auto, disabled=True)
                no_sigep = f5.selectbox("NO SIGEP", ["PENDENTE", "OK"])

                if st.form_submit_button("➕ Cadastrar Novo Aluno", type="primary"):
                    if not nome_aluno.strip():
                        st.error("O campo NOME DO ALUNO é obrigatório.")
                    else:
                        cpf_final = formatar_cpf(cpf)
                        nome_final = nome_aluno.strip().upper()
                        nova_linha = [
                            id_educ.strip(), turma, turno,
                            nome_final, cpf_final,
                            data_nasc_novo, idade_calculada, nome_mae.strip().upper(),
                            situacao, hoje_br, turno_estudar,
                            protocolo_auto, no_sigep
                        ]
                        sheet.append_row(nova_linha)
                        
                        texto_comp = gerar_texto_comprovante(
                            nome_final, cpf_final, turma,
                            turno_estudar, situacao, hoje_br, protocolo_auto, no_sigep
                        )
                        salvar_comprovante_planilha(
                            spreadsheet, protocolo_auto, data_hora_br, nome_final,
                            cpf_final, turma, turno_estudar, situacao, no_sigep, texto_comp
                        )
                        
                        st.session_state["ultimo_protocolo"] = protocolo_auto
                        st.session_state["ultimo_comprovante"] = texto_comp
                        st.session_state["msg_sucesso"] = f"✅ Novo aluno {nome_final} cadastrado e comprovante salvo! Protocolo: {protocolo_auto}"
                        st.session_state["limpar_busca"] = True
                        st.rerun()

# ==========================================
# ABA 2: REIMPRIMIR COMPROVANTE ANTIGO
# ==========================================
with aba_comprovantes:
    st.subheader("🧾 Buscar e Reimprimir Comprovante")
    busca_comp = st.text_input("Pesquisar comprovante por Nome do Aluno, CPF ou Número do Protocolo:").strip()
    
    if busca_comp:
        busca_comp_dig = re.sub(r"\D", "", busca_comp)
        df_comp_base = df[df["Protocolo de Atendimento"].astype(str).str.strip() != ""].copy()
        
        m_nome = df_comp_base["NOME DO ALUNO"].astype(str).str.contains(busca_comp, case=False, na=False)
        m_prot = df_comp_base["Protocolo de Atendimento"].astype(str).str.contains(busca_comp, case=False, na=False)
        cpf_dig_comp = df_comp_base["CPF"].astype(str).str.replace(r"\D", "", regex=True)
        m_cpf = cpf_dig_comp.str.contains(busca_comp_dig, na=False) if busca_comp_dig else False
        
        res_comp = df_comp_base[m_nome | m_prot | m_cpf]
        
        if not res_comp.empty:
            idx_comp = st.selectbox(
                "Selecione o atendimento para reimprimir:",
                res_comp.index.tolist(),
                format_func=lambda i: f"Protocolo {df.loc[i, 'Protocolo de Atendimento']} — {df.loc[i, 'NOME DO ALUNO']} ({df.loc[i, 'Data da Confirmação']})"
            )
            reg = df.loc[idx_comp]
            turno_comp = str(reg["TURNO Q VAI ESTURDAR"]).strip() or str(reg["TURNO"]).strip()
            texto_reimp = gerar_texto_comprovante(
                reg["NOME DO ALUNO"], formatar_cpf(reg["CPF"]), reg["TURMA"],
                turno_comp, reg["SITUAÇÃO"], reg["Data da Confirmação"],
                reg["Protocolo de Atendimento"], reg["NO SIGEP"]
            )
            st.code(texto_reimp, language="text")
            st.download_button(
                "⬇️ Baixar Comprovante (.txt)",
                data=texto_reimp,
                file_name=f"comprovante_{reg['Protocolo de Atendimento']}.txt",
                mime="text/plain",
                type="primary"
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

    r1, r2, r3 = st.columns(3)
    filtro_sit = r1.selectbox("Filtrar por Situação:", ["TODOS", "PENDENTE", "CONFIRMADA"])
    filtro_turno = r2.selectbox("Filtrar por Turno:", ["TODOS", "MANHÃ", "TARDE", "NOITE"])
    
    turmas_disponiveis = ["TODAS"] + sorted([t for t in df_rel["TURMA"].unique().tolist() if str(t).strip() != ""])
    filtro_turma = r3.selectbox("Filtrar por Turma:", turmas_disponiveis)

    if filtro_sit != "TODOS":
        df_rel = df_rel[df_rel["SITUAÇÃO_NORM"] == filtro_sit]
    if filtro_turno != "TODOS":
        df_rel = df_rel[df_rel["TURNO_EFETIVO"] == filtro_turno]
    if filtro_turma != "TODAS":
        df_rel = df_rel[df_rel["TURMA"] == filtro_turma]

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

