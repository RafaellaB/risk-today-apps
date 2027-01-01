from pathlib import Path
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    layout="wide",
    page_title="Diagrama de Risco",
)

DATAS_ALVO = [
    "2026-02-13",
    "2026-04-23",
    "2026-04-28"
    "2026-05-01",
]


def localizar_arquivo_historico(nome_arquivo: str = "historico_risco-final.csv") -> Path | None:
    """Localiza historico_risco-final.csv no diretório atual ou em subpastas."""
    raiz = Path(".")
    direto = raiz / nome_arquivo
    if direto.exists():
        return direto
    for candidato in raiz.rglob(nome_arquivo):
        if candidato.is_file():
            return candidato
    return None


def _detectar_coluna(df: pd.DataFrame, candidatas: list[str]) -> str | None:
    cols_lower = {c.lower().strip(): c for c in df.columns}
    for cand in candidatas:
        if cand.lower() in cols_lower:
            return cols_lower[cand.lower()]
    return None


@st.cache_data
def carregar_historico_risco() -> pd.DataFrame:
    caminho = localizar_arquivo_historico("historico_risco-final.csv")
    if caminho is None:
        return pd.DataFrame()

    df = pd.read_csv(caminho)
    if df.shape[1] == 1 and ";" in str(df.columns[0]):
        df = pd.read_csv(caminho, sep=";")

    col_data = _detectar_coluna(df, ["data", "date", "dia"])
    col_hora = _detectar_coluna(df, ["hora_ref", "hora", "time", "horario"])
    col_datahora = _detectar_coluna(df, ["datahora", "datetime", "timestamp"])
    col_estacao = _detectar_coluna(df, ["nome", "estacao", "bairro", "station"])
    col_vp = _detectar_coluna(df, ["vp", "chuva_vp", "chuva"])
    col_am = _detectar_coluna(df, ["am_real", "am", "mare", "mare_real"])
    col_risco = _detectar_coluna(df, ["classificacao_risco", "risco", "nivel_risco"])

    out = pd.DataFrame()

    if col_datahora is not None:
        dt = pd.to_datetime(df[col_datahora], errors="coerce")
        out["data"] = dt.dt.strftime("%Y-%m-%d")
        out["hora_ref"] = dt.dt.strftime("%H:%M:%S")
        out["_dt"] = dt
    else:
        if col_data is not None:
            out["data"] = pd.to_datetime(df[col_data], errors="coerce").dt.strftime("%Y-%m-%d")
        else:
            out["data"] = ""

        if col_hora is not None:
            out["hora_ref"] = df[col_hora].astype(str).str.strip()
        else:
            out["hora_ref"] = ""

        out["_dt"] = pd.to_datetime(
            out["data"] + " " + out["hora_ref"],
            errors="coerce",
        )

    out["estacao"] = (
        df[col_estacao].astype(str).str.strip()
        if col_estacao is not None
        else "Estação"
    )
    out["VP"] = (
        pd.to_numeric(df[col_vp], errors="coerce").fillna(0.0)
        if col_vp is not None
        else 0.0
    )
    out["AM_real"] = (
        pd.to_numeric(df[col_am], errors="coerce").fillna(0.0)
        if col_am is not None
        else 0.0
    )
    out["Risco"] = (
        df[col_risco].astype(str).str.strip()
        if col_risco is not None
        else ""
    )

    out = out[out["data"].isin(DATAS_ALVO)].copy()
    out = out.sort_values(["estacao", "data", "_dt", "hora_ref"]).reset_index(drop=True)
    return out


def calcular_aceleracao_media(serie_vp: pd.Series, janela: int = 6) -> pd.Series:
    """Calcula a aceleração média usada exclusivamente para direção/cor da setinha."""
    s = pd.to_numeric(serie_vp, errors="coerce").fillna(0.0)
    vel = s.diff().fillna(s)
    vel_defasada = vel.shift(janela).fillna(0.0)
    return (vel - vel_defasada) / float(janela)


df_hist = carregar_historico_risco()

if df_hist.empty:
    st.error("Arquivo `historico_risco-final.csv` não encontrado ou sem dados para as datas solicitadas.")
    st.stop()

datas_disponiveis = [d for d in DATAS_ALVO if d in set(df_hist["data"].dropna())]
if not datas_disponiveis:
    datas_disponiveis = sorted(df_hist["data"].dropna().unique().tolist())

# Barra superior apenas com SELECIONE A DATA e SELECIONE A ESTAÇÃO
col_data, col_est = st.columns([1, 1])

with col_data:
    data_sel = st.selectbox(
        "SELECIONE A DATA",
        options=datas_disponiveis,
        index=0,
    )

estacoes_disponiveis = sorted(
    df_hist[df_hist["data"] == data_sel]["estacao"].dropna().unique().tolist()
)

with col_est:
    estacao_sel = st.selectbox(
        "SELECIONE A ESTAÇÃO",
        options=estacoes_disponiveis,
        index=0,
    )

serie = df_hist[
    (df_hist["data"] == data_sel) & (df_hist["estacao"] == estacao_sel)
].copy().reset_index(drop=True)

if serie.empty:
    st.info("Sem registros para a combinação selecionada.")
    st.stop()

serie["acel_media"] = calcular_aceleracao_media(serie["VP"], janela=6)

chave_passo = f"passo_hora_{data_sel}_{estacao_sel}"
if chave_passo not in st.session_state:
    st.session_state[chave_passo] = len(serie) - 1

st.session_state[chave_passo] = max(0, min(len(serie) - 1, st.session_state[chave_passo]))

# Controle lateral "AVANÇAR A HORA" (-1H / +1H) + Diagrama de Risco
col_hora, col_graf = st.columns([0.16, 0.84], vertical_alignment="center")

with col_hora:
    if st.button("-1H", use_container_width=True):
        st.session_state[chave_passo] = max(0, st.session_state[chave_passo] - 1)
        st.rerun()

    idx_atual = st.slider(
        "AVANÇAR A HORA",
        min_value=0,
        max_value=len(serie) - 1,
        value=st.session_state[chave_passo],
        format="",
        label_visibility="visible",
    )
    st.session_state[chave_passo] = idx_atual

    if st.button("+1H", use_container_width=True):
        st.session_state[chave_passo] = min(len(serie) - 1, st.session_state[chave_passo] + 1)
        st.rerun()

    st.caption(str(serie.loc[idx_atual, "hora_ref"]))

recorte = serie.iloc[: idx_atual + 1].copy()

fig = go.Figure()

lim_x = max(110.0, float(serie["VP"].max()) * 1.15)
x_grid = np.arange(0, lim_x, 1)
y_grid = np.linspace(0, 5, 100)
z_grid = np.array([x * y for y in y_grid for x in x_grid]).reshape(len(y_grid), len(x_grid))

fig.add_trace(
    go.Heatmap(
        x=x_grid,
        y=y_grid,
        z=z_grid,
        colorscale=[
            [0, "#90EE90"],
            [0.3, "#FFD700"],
            [0.5, "#FFA500"],
            [1.0, "#D32F2F"],
        ],
        showscale=False,
        zmin=0,
        zmax=100,
        hoverinfo="none",
    )
)

fig.add_trace(
    go.Scatter(
        x=recorte["VP"],
        y=recorte["AM_real"],
        mode="lines+markers",
        line=dict(color="#1565C0", width=2),
        marker=dict(color="#1565C0", size=8),
        hovertext=[
            f"Hora: {r['hora_ref']}<br>VP: {r['VP']:.2f}<br>AM: {r['AM_real']:.2f}<br>Risco: {r['Risco']}"
            for _, r in recorte.iterrows()
        ],
        hoverinfo="text",
        showlegend=False,
    )
)

# Destaque na bolinha atual e setinha posicionada nela pela aceleração média
ponto_atual = recorte.iloc[-1]
x_atual = float(ponto_atual["VP"])
y_atual = float(ponto_atual["AM_real"])
acel_m = float(ponto_atual["acel_media"])

fig.add_trace(
    go.Scatter(
        x=[x_atual],
        y=[y_atual],
        mode="markers",
        marker=dict(
            color="#0D47A1",
            size=13,
            line=dict(color="white", width=2),
        ),
        hovertext=(
            f"Hora: {ponto_atual['hora_ref']}<br>"
            f"VP: {x_atual:.2f}<br>"
            f"AM: {y_atual:.2f}<br>"
            f"Risco: {ponto_atual['Risco']}<br>"
            f"Acel. média: {acel_m:+.3f}"
        ),
        hoverinfo="text",
        showlegend=False,
    )
)

if abs(acel_m) > 1e-9:
    offset_x = max(3.5, lim_x * 0.04)
    if acel_m > 0:
        x_fim = min(lim_x, x_atual + offset_x)
        cor_seta = "#E53935"  # vermelha para a direita (aceleração positiva)
    else:
        x_fim = max(0.0, x_atual - offset_x)
        cor_seta = "#1E88E5"  # azul para a esquerda (desaceleração)

    fig.add_annotation(
        x=x_fim,
        y=y_atual,
        ax=x_atual,
        ay=y_atual,
        xref="x",
        yref="y",
        axref="x",
        ayref="y",
        showarrow=True,
        arrowhead=3,
        arrowsize=1.4,
        arrowwidth=2.8,
        arrowcolor=cor_seta,
    )

fig.update_layout(
    xaxis_title="Chuva / VP",
    yaxis_title="Maré (m)",
    xaxis=dict(range=[0, lim_x]),
    yaxis=dict(range=[0, 5]),
    height=620,
    margin=dict(l=15, r=15, t=20, b=15),
)

with col_graf:
    st.plotly_chart(fig, use_container_width=True)
