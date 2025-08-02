import pandas as pd
import streamlit as st
import plotly.express as px
import logging
from datetime import datetime

import webbrowser

# Configuração de logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Configurações do Streamlit
st.set_page_config(page_title="Dashboard Altas Médicas", layout="wide")

# Função para formatar minutos em HH:MM
def formatar_tempo_minutos(minutos):
    if pd.isna(minutos):
        return "N/A"
    horas = int(minutos // 60)
    minutos_restantes = int(minutos % 60)
    return f"{horas:02d}:{minutos_restantes:02d}"

# Função para carregar dados
@st.cache_data
def load_data(uploaded_file):
    try:
        if uploaded_file is None:
            st.error("Nenhum arquivo foi selecionado. Por favor, carregue um arquivo .xlsx ou .csv.")
            return None
        
        file_name = uploaded_file.name.lower()
        if file_name.endswith('.xlsx'):
            df = pd.read_excel(uploaded_file, dtype={'UNIDADE': str})
        elif file_name.endswith('.csv'):
            df = pd.read_csv(uploaded_file, dtype={'UNIDADE': str})
        else:
            st.error(f"Formato de arquivo '{file_name}' não suportado. Use .xlsx ou .csv.")
            return None
        
        # Verifica colunas obrigatórias
        required_columns = ['Leito Vago', 'SETOR ATENDIMENTO', 'UNIDADE', 'Início Higienização', 'Fim Higienização', 'Tempo Higienização']
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            st.error(f"O arquivo '{file_name}' não contém as colunas obrigatórias: {', '.join(missing_columns)}. Verifique a estrutura do arquivo.")
            return None
        
        if df.empty:
            st.error(f"O arquivo '{file_name}' está vazio. Carregue um arquivo com dados válidos.")
            return None
        
        return df
    except Exception as e:
        logging.error(f"Erro ao carregar arquivo: {e}")
        st.error(f"Erro ao carregar '{file_name}': {e}. Verifique se o arquivo está no formato correto e contém dados válidos.")
        return None

# Função para processar dados
def process_data(df):
    try:
        df = df.copy()
        # Converte colunas de data
        for col in ['Leito Vago', 'Início Higienização', 'Fim Higienização']:
            df[col] = pd.to_datetime(df[col], errors='coerce', dayfirst=True)
        
        df['Tempo Higienização'] = pd.to_timedelta(df['Tempo Higienização'], errors='coerce')
        df['Data Exibicao'] = df['Leito Vago'].dt.strftime('%d/%m/%Y')
        df['Tempo Higienização Minutos'] = df['Tempo Higienização'].dt.total_seconds() / 60
        df['Tempo Higienização Formatado'] = df['Tempo Higienização Minutos'].apply(formatar_tempo_minutos)
        df = df.dropna(subset=['Leito Vago'])

        if df.empty:
            st.warning("Nenhum dado válido encontrado após processamento. Verifique as colunas de data.")
            return None, None, None

        altas_por_dia = df.groupby(df['Leito Vago'].dt.date).size().reset_index(name='Altas')
        media_tempo_por_setor = df.groupby('SETOR ATENDIMENTO').agg({
            'Tempo Higienização Minutos': 'mean',
            'Tempo Higienização Formatado': lambda x: formatar_tempo_minutos(
                x.dropna().map(lambda y: float(y.split(':')[0])*60 + float(y.split(':')[1])).mean()
            )
        }).reset_index()

        return altas_por_dia, media_tempo_por_setor, df
    except Exception as e:
        logging.error(f"Erro ao processar dados: {e}")
        st.error(f"Erro ao processar dados: {e}. Verifique o conteúdo do arquivo.")
        return None, None, None

# Título
st.title("🏥 Altas Médicas - Hospital Rede D'Or São Luiz - Guarulhos")

# Upload
uploaded_file = st.file_uploader("Carregue o arquivo de altas (.xlsx ou .csv)", type=['xlsx', 'csv'], key="file_uploader")

if uploaded_file:
    df = load_data(uploaded_file)
    
    if df is not None and not df.empty:
        altas_por_dia, media_tempo_por_setor, df = process_data(df)
        
        if df is None or df.empty:
            st.warning("Dados inválidos ou colunas mal formatadas. Verifique o arquivo.")
        else:
            st.sidebar.header("Filtros")
            setores = sorted(df['SETOR ATENDIMENTO'].dropna().unique().tolist())
            setor_selecionado = st.sidebar.multiselect("Selecione o(s) setor(es)", setores, default=[setores[0]] if setores else [])

            data_min = df['Leito Vago'].min().date() if not df['Leito Vago'].isna().all() else datetime.now().date()
            data_max = df['Leito Vago'].max().date() if not df['Leito Vago'].isna().all() else datetime.now().date()
            
            data_inicio = st.sidebar.date_input("Data Início", data_min, min_value=data_min, max_value=data_max)
            data_fim = st.sidebar.date_input("Data Fim", data_max, min_value=data_min, max_value=data_max)

            df_filtrado = df[
                df['SETOR ATENDIMENTO'].isin(setor_selecionado) &
                (df['Leito Vago'].dt.date >= data_inicio) &
                (df['Leito Vago'].dt.date <= data_fim)
            ]

            if df_filtrado.empty:
                st.warning("Nenhum dado disponível para os filtros selecionados.")
            else:
                altas_filtradas, media_filtrada, df_filtrado = process_data(df_filtrado)

                st.header("📊 Indicadores")
                c1, c2 = st.columns(2)
                with c1:
                    st.metric("Total de Altas", int(altas_filtradas['Altas'].sum()) if altas_filtradas is not None else 0)
                with c2:
                    media = df_filtrado['Tempo Higienização Minutos'].mean()
                    st.metric("Média de Higienização", formatar_tempo_minutos(media) if pd.notnull(media) else "N/A")

                st.header("📅 Altas por Dia")
                fig1 = px.bar(
                    altas_filtradas,
                    x='Leito Vago',
                    y='Altas',
                    labels={"Leito Vago": "Dia", "Altas": "Quantidade"},
                    title="Altas Médicas por Dia",
                    template="plotly_white",
                    color_discrete_sequence=['#1f77b4'],
                    text_auto=True
                )
                fig1.update_xaxes(tickformat="%d", tickangle=45)
                st.plotly_chart(fig1, use_container_width=True)

                st.header("⏳ Tempo Médio de Higienização por Setor")
                fig2 = px.bar(
                    media_filtrada,
                    x='SETOR ATENDIMENTO',
                    y='Tempo Higienização Minutos',
                    labels={"SETOR ATENDIMENTO": "Setor", "Tempo Higienização Minutos": "Tempo (min)"},
                    title="Média de Higienização por Setor",
                    template="plotly_white",
                    color_discrete_sequence=['#ff7f0e'],
                    text='Tempo Higienização Formatado'
                )
                fig2.update_traces(textposition='auto')
                st.plotly_chart(fig2, use_container_width=True)

                st.header("📋 Dados Detalhados")
                display_columns = ['ESTABELECIMENTO', 'SETOR ATENDIMENTO', 'UNIDADE', 'Atendimento', 'Data Exibicao', 
                                  'Tempo Vago', 'Início Higienização', 'Fim Higienização', 'Tempo Higienização Formatado']
                available_columns = [col for col in display_columns if col in df_filtrado.columns]
                st.dataframe(df_filtrado[available_columns])
    else:
        st.warning("Arquivo não carregado ou está vazio.")
else:
    st.info("Por favor, carregue um arquivo para começar.")

# 🔓 Abre o navegador automaticamente ao iniciar
def abrir_navegador():
    webbrowser.open_new("http://localhost:8501")

