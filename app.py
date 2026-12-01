import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
import pandas as pd
from datetime import datetime, timezone, timedelta
import json

st.set_page_config(page_title="Confirmação de Matrícula", layout="wide")

@st.cache_resource
@st.cache_resource
def conectar_planilha():
    scopes = [
        "https://" + "://googleapis.com",
        "https://" + "://googleapis.com"
    ]
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds_dict["private_key"] = creds_dict["private_key"].replace("\\n", "\n")
    creds_dict["auth_uri"] = "https://" + "://google.com"
    creds_dict["token_uri"] = "https://" + "://googleapis.com"
    creds_dict["auth_provider_x509_cert_url"] = "https://" + "://googleapis.com"
    
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    sheet = client.open("base_matriculas_geral").sheet1
    return sheet

sheet = conectar_planilha()

# Data atual no fuso horário de Brasília/Belém (UTC-3)
fuso_br = timezone(timedelta(hours=-3))
hoje_br = datetime.now(fuso_br).strftime("%d/%m/%Y")

# Carrega os dados atuais
dados = sheet.get_all_records()
df = pd.DataFrame(dados)

COLUNAS = [
    "ID EDUCACENSO", "TURMA", "TURNO", "NOME DO ALUNO", "CPF",
    "DATA NASCIMENTO", "IDADE", "NOME DA MÃE", "SITUAÇÃO",
    "Data da Confirmação", "TURNO Q VAI ESTURDAR",
    "Protocolo de Atendimento", "NO SIGEP"
]

if df.empty:
    df = pd.DataFrame(columns=COLUNAS)

st.title("📋 Sistema de Confirmação e Cadastro de Alunos")

# Campo de busca
busca = st.text_input("🔍 Pesquisar aluno por Nome ou CPF:").strip()

if busca:
    mask_nome = df["NOME DO ALUNO"].astype(str).str.contains(busca, case=False, na=False)
    mask_cpf = df["CPF"].astype(str).str.contains(busca, case=False, na=False)
    resultados = df[mask_nome | mask_cpf]

    # CENÁRIO A: ALUNO ENCONTRADO
    if not resultados.empty:
        st.success(f"{len(resultados)} aluno(s) encontrado(s).")
        
        opcoes = resultados.index.tolist()
        indice_escolhido = st.selectbox(
            "Selecione o aluno:",
            opcoes,
            format_func=lambda idx: f"{df.loc[idx, 'NOME DO ALUNO']} - CPF: {df.loc[idx, 'CPF']} (Turma: {df.loc[idx, 'TURMA']})"
        )

        aluno = df.loc[indice_escolhido]

        with st.form("form_atualizar"):
            st.subheader("Dados Cadastrais — Ano Anterior (Somente Leitura)")
            c1, c2, c3 = st.columns(3)
            c1.text_input("ID EDUCACENSO", value=str(aluno["ID EDUCACENSO"]), disabled=True)
            c2.text_input("TURMA (Ano Anterior)", value=str(aluno["TURMA"]), disabled=True)
            c3.text_input("TURNO (Ano Anterior)", value=str(aluno["TURNO"]), disabled=True)

            c4, c5 = st.columns(2)
            c4.text_input("NOME DO ALUNO", value=str(aluno["NOME DO ALUNO"]), disabled=True)
            c5.text_input("CPF", value=str(aluno["CPF"]), disabled=True)

            c6, c7, c8 = st.columns(3)
            c6.text_input("DATA NASCIMENTO", value=str(aluno["DATA NASCIMENTO"]), disabled=True)
            c7.text_input("IDADE", value=str(aluno["IDADE"]), disabled=True)
            c8.text_input("NOME DA MÃE", value=str(aluno["NOME DA MÃE"]), disabled=True)

            st.divider()
            st.subheader("Preencher Dados de Confirmação (Texto Livre)")
            
            f1, f2, f3 = st.columns(3)
            situacao = f1.text_input("SITUAÇÃO", value=str(aluno["SITUAÇÃO"]))
            data_conf_atual = str(aluno["Data da Confirmação"]).strip()
            data_conf = f2.text_input("Data da Confirmação", value=data_conf_atual if data_conf_atual else hoje_br)
            turno_estudar = f3.text_input("TURNO Q VAI ESTURDAR", value=str(aluno["TURNO Q VAI ESTURDAR"]))

            f4, f5 = st.columns(2)
            protocolo = f4.text_input("Protocolo de Atendimento", value=str(aluno["Protocolo de Atendimento"]))
            no_sigep = f5.text_input("NO SIGEP", value=str(aluno["NO SIGEP"]))

            if st.form_submit_button("💾 Salvar Atualização", type="primary"):
                linha_planilha = int(indice_escolhido) + 2
                valores_atualizados = [[situacao, data_conf, turno_estudar, protocolo, no_sigep]]
                sheet.update(f"I{linha_planilha}:M{linha_planilha}", valores_atualizados)
                
                st.success("✅ Dados atualizados com sucesso na planilha!")
                st.cache_resource.clear()

    # CENÁRIO B: ALUNO NÃO ENCONTRADO (CADASTRO NOVO)
    else:
        st.warning("⚠️ Aluno não encontrado no banco de dados. Preencha todos os campos abaixo para cadastrar:")

        with st.form("form_novo_aluno"):
            st.subheader("Novo Cadastro Completo")
            
            c1, c2, c3 = st.columns(3)
            id_educ = c1.text_input("ID EDUCACENSO")
            turma = c2.text_input("TURMA (Ano Anterior)")
            turno = c3.text_input("TURNO (Ano Anterior)")

            c4, c5 = st.columns(2)
            nome_aluno = c4.text_input("NOME DO ALUNO", value=busca.upper())
            cpf = c5.text_input("CPF")

            c6, c7, c8 = st.columns(3)
            data_nasc = c6.text_input("DATA NASCIMENTO (DD/MM/AAAA)")
            idade = c7.text_input("IDADE")
            nome_mae = c8.text_input("NOME DA MÃE")

            st.divider()
            f1, f2, f3 = st.columns(3)
            situacao = f1.text_input("SITUAÇÃO")
            data_conf = f2.text_input("Data da Confirmação", value=hoje_br)
            turno_estudar = f3.text_input("TURNO Q VAI ESTURDAR")

            f4, f5 = st.columns(2)
            protocolo = f4.text_input("Protocolo de Atendimento")
            no_sigep = f5.text_input("NO SIGEP")

            if st.form_submit_button("➕ Cadastrar Novo Aluno", type="primary"):
                if not nome_aluno:
                    st.error("O campo NOME DO ALUNO é obrigatório.")
                else:
                    nova_linha = [
                        id_educ, turma, turno, nome_aluno, cpf,
                        data_nasc, idade, nome_mae, situacao,
                        data_conf, turno_estudar, protocolo, no_sigep
                    ]
                    sheet.append_row(nova_linha)
                    st.success("✅ Novo aluno cadastrado com sucesso!")
                    st.cache_resource.clear()
