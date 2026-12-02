import streamlit as st
import gspread
import pandas as pd
import json
import re
from datetime import datetime, timezone, timedelta

st.set_page_config(page_title="Confirmação de Matrícula", layout="wide")

@st.cache_resource
def conectar_planilha():
    creds_dict = json.loads(st.secrets["gcp_json"])
    client = gspread.service_account_from_dict(creds_dict)
    sheet = client.open("base_matriculas_geral").sheet1
    return sheet

def formatar_cpf(valor):
    digitos = re.sub(r"\D", "", str(valor))
    if not digitos:
        return ""
    digitos = digitos.zfill(11)[:11]
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"

try:
    sheet = conectar_planilha()
except Exception as e:
    st.error(f"❌ Erro ao conectar com a planilha Google Sheets: {e}")
    st.stop()

# Data e hora atual no fuso horário de Belém/Brasília (UTC-3)
fuso_br = timezone(timedelta(hours=-3))
agora_br = datetime.now(fuso_br)
hoje_br = agora_br.strftime("%d/%m/%Y")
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

st.title("📋 Sistema de Confirmação e Cadastro de Alunos")

# ==========================================
# PAINEL DE INDICADORES NO TOPO
# ==========================================
total_geral = len(df)
sit_norm = df["SITUAÇÃO"].astype(str).str.strip().str.upper()
mask_conf = sit_norm == "CONFIRMADA"

total_confirmados = int(mask_conf.sum())
total_pendentes = total_geral - total_confirmados

# Define o turno efetivo (usa o turno que vai estudar se já preenchido; senão, o turno anterior)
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
# CONTROLE DE LIMPEZA DA PESQUISA
# ==========================================
if "campo_busca" not in st.session_state:
    st.session_state["campo_busca"] = ""

if st.session_state.get("limpar_busca"):
    st.session_state["campo_busca"] = ""
    st.session_state["limpar_busca"] = False

if st.session_state.get("msg_sucesso"):
    st.success(st.session_state["msg_sucesso"])
    st.session_state["msg_sucesso"] = ""

busca = st.text_input("🔍 Pesquisar aluno por Nome ou CPF:", key="campo_busca").strip()

if busca:
    busca_digitos = re.sub(r"\D", "", busca)
    mask_nome = df["NOME DO ALUNO"].astype(str).str.contains(busca, case=False, na=False)
    
    # Busca tanto pelo CPF formatado quanto apenas pelos números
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

        with st.form("form_atualizar"):
            st.subheader("Dados Cadastrais — Ano Anterior (Somente Leitura)")
            c1, c2, c3 = st.columns(3)
            c1.text_input("ID EDUCACENSO", value=str(aluno["ID EDUCACENSO"]), disabled=True)
            c2.text_input("TURMA (Ano Anterior)", value=str(aluno["TURMA"]), disabled=True)
            c3.text_input("TURNO (Ano Anterior)", value=str(aluno["TURNO"]), disabled=True)

            c4, c5 = st.columns(2)
            c4.text_input("NOME DO ALUNO", value=str(aluno["NOME DO ALUNO"]), disabled=True)
            c5.text_input("CPF", value=cpf_formatado, disabled=True)

            c6, c7, c8 = st.columns(3)
            c6.text_input("DATA NASCIMENTO", value=str(aluno["DATA NASCIMENTO"]), disabled=True)
            c7.text_input("IDADE", value=str(aluno["IDADE"]), disabled=True)
            c8.text_input("NOME DA MÃE", value=str(aluno["NOME DA MÃE"]), disabled=True)

            st.divider()
            st.subheader("Preencher Dados de Confirmação")
            
            # Prepara valores padrão das listas suspensas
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
            data_conf = f2.text_input("Data da Confirmação", value=data_conf_atual if data_conf_atual else hoje_br)
            turno_estudar = f3.selectbox("TURNO Q VAI ESTURDAR", opcoes_turno, index=idx_turno)

            f4, f5 = st.columns(2)
            prot_atual = str(aluno["Protocolo de Atendimento"]).strip()
            protocolo = f4.text_input("Protocolo de Atendimento", value=prot_atual if prot_atual else protocolo_auto)
            no_sigep = f5.selectbox("NO SIGEP", opcoes_sigep, index=idx_sigep)

            if st.form_submit_button("💾 Salvar Atualização", type="primary"):
                linha_planilha = int(indice_escolhido) + 2
                # Atualiza também a coluna E (CPF) garantindo o formato 000.000.000-00
                sheet.update(f"E{linha_planilha}", [[cpf_formatado]])
                valores_atualizados = [[situacao, data_conf, turno_estudar, protocolo, no_sigep]]
                sheet.update(f"I{linha_planilha}:M{linha_planilha}", valores_atualizados)
                
                st.session_state["msg_sucesso"] = f"✅ Matrícula de {aluno['NOME DO ALUNO']} atualizada! Protocolo: {protocolo}"
                st.session_state["limpar_busca"] = True
                st.rerun()

    # ==========================================
    # CENÁRIO B: ALUNO NÃO ENCONTRADO (CADASTRO NOVO)
    # ==========================================
    else:
        st.warning("⚠️ Aluno não encontrado no banco de dados. Preencha todos os campos abaixo para cadastrar:")

        with st.form("form_novo_aluno"):
            st.subheader("Novo Cadastro Completo")
            
            c1, c2, c3 = st.columns(3)
            id_educ = c1.text_input("ID EDUCACENSO")
            turma = c2.text_input("TURMA (Ano Anterior)")
            turno = c3.selectbox("TURNO (Ano Anterior)", ["MANHÃ", "TARDE", "NOITE", ""])

            c4, c5 = st.columns(2)
            nome_inicial = "" if busca.isdigit() else busca.upper()
            cpf_inicial = formatar_cpf(busca) if busca.isdigit() else ""
            nome_aluno = c4.text_input("NOME DO ALUNO", value=nome_inicial)
            cpf = c5.text_input("CPF (000.000.000-00)", value=cpf_inicial)

            c6, c7, c8 = st.columns(3)
            data_nasc = c6.text_input("DATA NASCIMENTO (DD/MM/AAAA)")
            idade = c7.text_input("IDADE")
            nome_mae = c8.text_input("NOME DA MÃE")

            st.divider()
            f1, f2, f3 = st.columns(3)
            situacao = f1.selectbox("SITUAÇÃO", ["CONFIRMADA", "PENDENTE"])
            data_conf = f2.text_input("Data da Confirmação", value=hoje_br)
            turno_estudar = f3.selectbox("TURNO Q VAI ESTURDAR", ["MANHÃ", "TARDE", "NOITE"])

            f4, f5 = st.columns(2)
            protocolo = f4.text_input("Protocolo de Atendimento", value=protocolo_auto)
            no_sigep = f5.selectbox("NO SIGEP", ["PENDENTE", "OK"])

            if st.form_submit_button("➕ Cadastrar Novo Aluno", type="primary"):
                if not nome_aluno.strip():
                    st.error("O campo NOME DO ALUNO é obrigatório.")
                else:
                    cpf_final = formatar_cpf(cpf)
                    nova_linha = [
                        id_educ.strip(), turma.strip().upper(), turno,
                                nova_linha = [
                        id_educ.strip(), turma.strip().upper(), turno,
                        nome_aluno.strip().upper(), cpf_final,
                        data_nasc.strip(), idade.strip(), nome_mae.strip().upper(),
                        situacao, data_conf.strip(), turno_estudar,
                        protocolo.strip(), no_sigep
                    ]
                    sheet.append_row(nova_linha)
                    st.session_state["msg_sucesso"] = f"✅ Novo aluno {nome_aluno.strip().upper()} cadastrado com sucesso! Protocolo: {protocolo}"
                    st.session_state["limpar_busca"] = True
                    st.rerun()

