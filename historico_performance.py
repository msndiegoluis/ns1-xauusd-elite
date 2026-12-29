# ============================================================
# relatorio_performance_diario.py - Com Métricas de Frequência e Inatividade
# ============================================================

import asyncio
import csv
from datetime import datetime, timedelta
import sqlite3
import MetaTrader5 as mt5
import pandas as pd
from telethon import TelegramClient

# Bibliotecas para geração e formatação do Excel
import openpyxl
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# ========================= CONFIGURACOES TELEGRAM =========================
API_ID = 22192737
API_HASH = "d8e45c76e91cf2afbec72faed8b1ac2e"
PHONE_NUMBER = "+5567981381772"
SESSION_FILE = "session_v1"


async def carregar_dados_telegram():
  client = TelegramClient(SESSION_FILE, API_ID, API_HASH)
  canais_info = {}
  try:
    await client.start(phone=PHONE_NUMBER)
    async for dialog in client.iter_dialogs():
      if dialog.is_channel or dialog.is_group:
        entity = dialog.entity
        title = getattr(entity, "title", dialog.name)
        username = getattr(entity, "username", None)
        link = (
            f"https://t.me/{username}"
            if username
            else f"https://t.me/c/{entity.id}/1"
        )
        canais_info[title] = {"link": link, "id": entity.id}
  except Exception as e:
    print(f"⚠️ Aviso ao conectar no Telegram para buscar links: {e}")
  finally:
    await client.disconnect()
  return canais_info


def salvar_snapshot_sqlite(df_fechadas):
  db_path = "historico_performance.db"
  conn = sqlite3.connect(db_path)
  cursor = conn.cursor()

  cursor.execute("""
        CREATE TABLE IF NOT EXISTS historico_diario (
            data TEXT,
            grupo TEXT,
            lucro_dia REAL,
            ordens_fechadas INTEGER,
            ordens_ganhas INTEGER,
            PRIMARY KEY (data, grupo)
        )
    """)

  df_diario_grupo = (
      df_fechadas.groupby(["Data", "Grupo"])
      .agg(
          lucro_dia=("Lucro", "sum"),
          ordens_fechadas=("Lucro", "count"),
          ordens_ganhas=("Lucro", lambda x: (x > 0.01).sum()),
      )
      .reset_index()
  )

  for row in df_diario_grupo.itertuples():
    cursor.execute(
        """
            INSERT INTO historico_diario (data, grupo, lucro_dia, ordens_fechadas, ordens_ganhas)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(data, grupo) DO UPDATE SET
                lucro_dia = excluded.lucro_dia,
                ordens_fechadas = excluded.ordens_fechadas,
                ordens_ganhas = excluded.ordens_ganhas
        """,
        (
            str(row.Data),
            row.Grupo,
            float(row.lucro_dia),
            int(row.ordens_fechadas),
            int(row.ordens_ganhas),
        ),
    )

  conn.commit()
  conn.close()
  print(
      "💾 Histórico diário sincronizado no banco de dados SQLite"
      " ('historico_performance.db')!"
  )


def main_relatorio():
  if not mt5.initialize():
    print(f"❌ Erro ao inicializar o MT5: {mt5.last_error()}")
    return

  csv_path = "signals_log.csv"

  try:
    df_log = pd.read_csv(csv_path)

    if (
        df_log.empty
        or "ticket" not in df_log.columns
        or "channel" not in df_log.columns
    ):
      print("⚠️ O arquivo CSV está vazio ou faltam colunas obrigatórias.")
      return

    df_log = df_log.dropna(subset=["ticket"])
    df_log["ticket"] = df_log["ticket"].astype(int)

    colunas_data_possiveis = [
        "timestamp",
        "date",
        "Date",
        "data",
        "Data",
        "created_at",
        "datetime",
    ]
    coluna_data_encontrada = None

    for col in colunas_data_possiveis:
      if col in df_log.columns:
        coluna_data_encontrada = col
        break

    if coluna_data_encontrada:
      df_log["datetime_parsed"] = pd.to_datetime(
          df_log[coluna_data_encontrada], errors="coerce"
      )
      df_log["data_formatada"] = df_log["datetime_parsed"].dt.date
    else:
      print("⚠️ Nenhuma coluna de data válida encontrada no CSV!")
      return

    min_data_csv = df_log["datetime_parsed"].min()
    data_inicio = (
        min_data_csv - timedelta(days=1)
        if pd.notnull(min_data_csv)
        else datetime.now() - timedelta(days=180)
    )
    data_fim = datetime.now() + timedelta(days=1)

    print("🔍 Consultando Telegram para mapear links e status dos canais...")
    telegram_links = asyncio.run(carregar_dados_telegram())

    print(
        f"📊 Buscando histórico de negócios no MT5 desde"
        f" {data_inicio.strftime('%Y-%m-%d')}..."
    )
    historico_deals = mt5.history_deals_get(data_inicio, data_fim)

    if historico_deals is None or len(historico_deals) == 0:
      print("⚠️ Nenhuma ordem fechada encontrada no histórico do MT5.")
      return

    lucros_por_ticket = {}
    for deal in historico_deals:
      lucro_deal = deal.profit + deal.swap + deal.commission
      if deal.entry in [mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_INOUT]:
        pos_id = deal.position_id
        if pos_id != 0:
          lucros_por_ticket[pos_id] = (
              lucros_por_ticket.get(pos_id, 0.0) + lucro_deal
          )
        order_id = deal.order
        if order_id != 0:
          lucros_por_ticket[order_id] = (
              lucros_por_ticket.get(order_id, 0.0) + lucro_deal
          )

    resultados = []
    for index, row in df_log.iterrows():
      tkt = row["ticket"]
      grupo = row["channel"]
      ativo = row.get("symbol", "ND")
      data_op = row["data_formatada"]

      lucro_real = 0.0
      status = "ABERTA/PENDENTE"

      if tkt in lucros_por_ticket:
        lucro_real = lucros_por_ticket[tkt]
        status = "FECHADA"
      else:
        for deal in historico_deals:
          if deal.position_id == tkt and deal.entry in [
              mt5.DEAL_ENTRY_OUT,
              mt5.DEAL_ENTRY_INOUT,
          ]:
            lucro_real += deal.profit + deal.swap + deal.commission
            status = "FECHADA"

      resultados.append({
          "Grupo": grupo,
          "Ativo": ativo,
          "Lucro": lucro_real,
          "Status": status,
          "Data": data_op,
      })

    df_resultado = pd.DataFrame(resultados)
    df_fechadas = df_resultado[df_resultado["Status"] == "FECHADA"].copy()

    if df_fechadas.empty:
      print("⚠️ Nenhuma ordem fechada correspondente no MT5.")
      return

    salvar_snapshot_sqlite(df_fechadas)

    def calcular_dias_decorridos(datas):
      datas_validas = [d for d in datas if pd.notnull(d)]
      if not datas_validas:
        return 1
      return (max(datas_validas) - min(datas_validas)).days + 1

    hoje = datetime.now().date()
    limite_inativo = hoje - timedelta(
        days=3
    )  # Considera inativo se não envia há mais de 3 dias

    # Agrupamento com as novas métricas solicitadas
    ranking = (
        df_fechadas.groupby("Grupo")
        .agg(
            Lucro_Total=("Lucro", "sum"),
            Ordens_Fechadas=("Lucro", "count"),
            Ordens_Ganhas=("Lucro", lambda x: (x > 0.01).sum()),
            Dias_Com_Sinais=("Data", "nunique"),  # Dias válidos com operações
            Primeira_Data=("Data", "min"),
            Ultima_Data=("Data", "max"),
        )
        .reset_index()
    )

    # Cálculo da vida útil e média de sinais por dia válido
    ranking["Dias_Desde_Inicio"] = ranking.apply(
        lambda r: (hoje - r["Primeira_Data"]).days + 1, axis=1
    )
    ranking["Media_Sinais_Dia_Valido"] = (
        ranking["Ordens_Fechadas"] / ranking["Dias_Com_Sinais"]
    ).round(2)

    ranking["Link_Telegram"] = ranking["Grupo"].apply(
        lambda g: telegram_links.get(g, {}).get(
            "link", "Link não disponível"
        )
    )
    ranking["Status_Canal"] = ranking["Ultima_Data"].apply(
        lambda d: (
            "🟢 ATIVO (Enviando Sinais)"
            if d >= limite_inativo
            else "🔴 PAROU (Inativo)"
        )
    )

    ranking = ranking.sort_values(by="Lucro_Total", ascending=False)

    print("=" * 130)
    print(" RANKING DE PERFORMANCE + FREQUÊNCIA E STATUS DE ATIVIDADE")
    print("=" * 130)
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 1200)
    print(
        ranking[[
            "Grupo",
            "Status_Canal",
            "Lucro_Total",
            "Ordens_Fechadas",
            "Dias_Com_Sinais",
            "Media_Sinais_Dia_Valido",
            "Ultima_Data",
        ]].to_string(index=False)
    )
    print("=" * 130)

    # ------------------------------------------------------------
    # GERAÇÃO DA PLANILHA EXCEL
    # ------------------------------------------------------------
    print("\n📁 Gerando planilha Excel com as novas colunas de frequência...")
    wb = openpyxl.Workbook()

    NAVY = "1B365D"
    WHITE = "FFFFFF"
    GRAY_LIGHT = "F4F6F9"
    BORDER_COLOR = "D9D9D9"

    font_title = Font(name="Calibri", size=16, bold=True, color=NAVY)
    font_subtitle = Font(name="Calibri", size=10, italic=True, color="595959")
    font_header = Font(name="Calibri", size=11, bold=True, color=WHITE)
    font_bold = Font(name="Calibri", size=11, bold=True)
    font_regular = Font(name="Calibri", size=11)
    font_link = Font(
        name="Calibri", size=11, color="0000FF", underline="single"
    )

    fill_header = PatternFill(
        start_color=NAVY, end_color=NAVY, fill_type="solid"
    )
    fill_zebra = PatternFill(
        start_color=GRAY_LIGHT, end_color=GRAY_LIGHT, fill_type="solid"
    )

    thin_border = Border(
        left=Side(style="thin", color=BORDER_COLOR),
        right=Side(style="thin", color=BORDER_COLOR),
        top=Side(style="thin", color=BORDER_COLOR),
        bottom=Side(style="thin", color=BORDER_COLOR),
    )
    double_bottom = Border(
        top=Side(style="thin", color=BORDER_COLOR),
        bottom=Side(style="double", color="000000"),
    )

    ws1 = wb.active
    ws1.title = "Ranking Completo"
    ws1.views.sheetView[0].showGridLines = True

    ws1.cell(
        row=1,
        column=1,
        value="RELATÓRIO DE PERFORMANCE E FREQUÊNCIA DOS CANAIS DE SINAIS",
    ).font = font_title
    ws1.cell(
        row=2,
        column=1,
        value=(
            "Consolidado de lucros, assertividade, dias ativos, média de sinais"
            " e detecção de inatividade"
        ),
    ).font = font_subtitle

    # Novas colunas adicionadas ao relatório Excel
    headers_ws1 = [
        "Grupo / Canal",
        "Link do Telegram",
        "Status do Canal",
        "Lucro Total ($)",
        "Ordens Fechadas",
        "Ordens Ganhas",
        "Assertividade (%)",
        "Dias com Sinais",
        "Média Sinais/Dia",
        "Último Sinal",
        "Recomendação",
    ]

    for col_idx, h in enumerate(headers_ws1, 1):
      cell = ws1.cell(row=4, column=col_idx, value=h)
      cell.font = font_header
      cell.fill = fill_header
      cell.alignment = Alignment(
          horizontal="center", vertical="center", wrap_text=True
      )

    start_row = 5
    for idx, row in enumerate(ranking.itertuples(), start=start_row):
      ws1.cell(row=idx, column=1, value=row.Grupo).font = font_bold

      cell_link = ws1.cell(row=idx, column=2, value=row.Link_Telegram)
      if row.Link_Telegram.startswith("http"):
        cell_link.hyperlink = row.Link_Telegram
        cell_link.font = font_link
      else:
        cell_link.font = font_regular
      cell_link.alignment = Alignment(horizontal="center")

      c_status_canal = ws1.cell(row=idx, column=3, value=row.Status_Canal)
      c_status_canal.alignment = Alignment(horizontal="center")
      c_status_canal.font = font_bold

      c_lucro = ws1.cell(row=idx, column=4, value=float(row.Lucro_Total))
      c_luclog = c_lucro
      c_lucro.number_format = "$#,##0.00"
      c_lucro.font = font_regular

      c_fechadas = ws1.cell(row=idx, column=5, value=int(row.Ordens_Fechadas))
      c_fechadas.alignment = Alignment(horizontal="center")
      c_fechadas.font = font_regular

      c_ganhas = ws1.cell(row=idx, column=6, value=int(row.Ordens_Ganhas))
      c_ganhas.alignment = Alignment(horizontal="center")
      c_ganhas.font = font_regular

      # Assertividade
      c_assert = ws1.cell(row=idx, column=7, value=f"=F{idx}/E{idx}")
      c_assert.number_format = "0.0%"
      c_assert.alignment = Alignment(horizontal="center")
      c_assert.font = font_bold

      # Dias com sinais
      c_dias = ws1.cell(row=idx, column=8, value=int(row.Dias_Com_Sinais))
      c_dias.alignment = Alignment(horizontal="center")
      c_dias.font = font_regular

      # Média de sinais por dia válido
      c_media = ws1.cell(
          row=idx, column=9, value=float(row.Media_Sinais_Dia_Valido)
      )
      c_media.number_format = "0.00"
      c_media.alignment = Alignment(horizontal="center")
      c_media.font = font_regular

      # Última data de sinal
      c_ultima = ws1.cell(row=idx, column=10, value=str(row.Ultima_Data))
      c_ultima.alignment = Alignment(horizontal="center")
      c_ultima.font = font_regular

      # Recomendação de Gestão
      rec_formula = (
          f'=IF(C{idx}="🔴 PAROU (Inativo)", "🔴 PAUSAR (Inativo)",'
          f' IF(AND(D{idx}>=20, G{idx}>=0.7), "🟢 MANTER",'
          f' IF(AND(D{idx}>=20, G{idx}<0.6), "🟡 ATENÇÃO",'
          f' IF(D{idx}<=-20, "🔴 PAUSAR", "⚪ OBSERVAÇÃO")))'
      )
      c_gestao = ws1.cell(row=idx, column=11, value=rec_formula)
      c_gestao.alignment = Alignment(horizontal="center")
      c_gestao.font = font_bold

      for c in range(1, 12):
        cell = ws1.cell(row=idx, column=c)
        cell.border = thin_border
        if idx % 2 == 1:
          cell.fill = fill_zebra

    tot_row = start_row + len(ranking)
    ws1.cell(row=tot_row, column=1, value="TOTAL / MÉDIA").font = font_bold
    ws1.cell(row=tot_row, column=1).border = double_bottom

    for c in range(2, 4):
      ws1.cell(row=tot_row, column=c, value="").border = double_bottom

    c_tot_lucro = ws1.cell(
        row=tot_row, column=4, value=f"=SUM(D{start_row}:D{tot_row-1})"
    )
    c_tot_lucro.font = font_bold
    c_tot_lucro.number_format = "$#,##0.00"
    c_tot_lucro.border = double_bottom

    c_tot_fechadas = ws1.cell(
        row=tot_row, column=5, value=f"=SUM(E{start_row}:E{tot_row-1})"
    )
    c_tot_fechadas.font = font_bold
    c_tot_fechadas.alignment = Alignment(horizontal="center")
    c_tot_fechadas.border = double_bottom

    c_tot_ganhas = ws1.cell(
        row=tot_row, column=6, value=f"=SUM(F{start_row}:F{tot_row-1})"
    )
    c_tot_ganhas.font = font_bold
    c_tot_ganhas.alignment = Alignment(horizontal="center")
    c_tot_ganhas.border = double_bottom

    c_tot_assert = ws1.cell(row=tot_row, column=7, value=f"=F{tot_row}/E{tot_row}")
    c_tot_assert.font = font_bold
    c_tot_assert.number_format = "0.0%"
    c_tot_assert.alignment = Alignment(horizontal="center")
    c_tot_assert.border = double_bottom

    for c in range(8, 12):
      ws1.cell(row=tot_row, column=c, value="").border = double_bottom

    chart1 = BarChart()
    chart1.type = "col"
    chart1.style = 10
    chart1.title = "Ranking de Lucro/Prejuízo por Canal ($)"
    chart1.y_axis.title = "Lucro ($)"
    chart1.x_axis.title = "Canais"

    data_ref1 = Reference(ws1, min_col=4, min_row=4, max_row=tot_row - 1)
    cats_ref1 = Reference(ws1, min_col=1, min_row=5, max_row=tot_row - 1)
    chart1.add_data(data_ref1, titles_from_data=True)
    chart1.set_categories(cats_ref1)
    chart1.legend = None
    chart1.width = 24
    chart1.height = 11

    ws1.add_chart(chart1, "M4")

    # ABA 2: EVOLUÇÃO DIÁRIA
    ws2 = wb.create_sheet(title="Evolução Diária")
    ws2.views.sheetView[0].showGridLines = True

    ws2.cell(row=1, column=1, value="EVOLUÇÃO DIÁRIA DO RESULTADO").font = (
        font_title
    )
    ws2.cell(
        row=2,
        column=1,
        value="Histórico dia a dia com curva de capital acumulado",
    ).font = font_subtitle

    df_diario = df_fechadas.groupby("Data")["Lucro"].sum().reset_index()
    df_diario["Data"] = pd.to_datetime(df_diario["Data"])
    df_diario = df_diario.sort_values("Data")

    headers_ws2 = ["Data", "Resultado do Dia ($)", "Lucro Acumulado ($)"]
    for col_idx, h in enumerate(headers_ws2, 1):
      cell = ws2.cell(row=4, column=col_idx, value=h)
      cell.font = font_header
      cell.fill = fill_header
      cell.alignment = Alignment(horizontal="center", vertical="center")

    start_row_d = 5
    for idx, r in enumerate(df_diario.itertuples(), start=start_row_d):
      c_data = ws2.cell(row=idx, column=1, value=r.Data.strftime("%Y-%m-%d"))
      c_data.alignment = Alignment(horizontal="center")
      c_data.font = font_regular

      c_dia = ws2.cell(row=idx, column=2, value=float(r.Lucro))
      c_dia.number_format = "$#,##0.00"
      c_dia.font = font_regular

      if idx == start_row_d:
        c_acum = ws2.cell(row=idx, column=3, value=f"=B{idx}")
      else:
        c_acum = ws2.cell(row=idx, column=3, value=f"=C{idx-1}+B{idx}")

      c_acum.number_format = "$#,##0.00"
      c_acum.font = font_bold

      for c in range(1, 4):
        cell = ws2.cell(row=idx, column=c)
        cell.border = thin_border
        if idx % 2 == 1:
          cell.fill = fill_zebra

    chart2 = LineChart()
    chart2.title = "Curva de Capital Acumulado ($)"
    chart2.style = 13
    chart2.y_axis.title = "Lucro Acumulado ($)"
    chart2.x_axis.title = "Data"

    max_row_d = start_row_d + len(df_diario) - 1
    data_ref2 = Reference(ws2, min_col=3, min_row=4, max_row=max_row_d)
    cats_ref2 = Reference(ws2, min_col=1, min_row=5, max_row=max_row_d)
    chart2.add_data(data_ref2, titles_from_data=True)
    chart2.set_categories(cats_ref2)
    chart2.legend = None
    chart2.width = 22
    chart2.height = 11

    ws2.add_chart(chart2, "E4")

    for sheet in [ws1, ws2]:
      for col in sheet.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
          val_str = str(cell.value or "")
          if len(val_str) > max_len and "\n" not in val_str:
            max_len = len(val_str)
        sheet.column_dimensions[col_letter].width = max(max_len + 4, 12)

    excel_filename = "Relatorio_Performance.xlsx"
    try:
      wb.save(excel_filename)
      print(f"✅ Relatório atualizado com sucesso: {excel_filename}")
    except PermissionError:
      timestamp_novo = datetime.now().strftime("%Y%m%d_%H%M%S")
      excel_filename_alt = f"Relatorio_Performance_{timestamp_novo}.xlsx"
      wb.save(excel_filename_alt)
      print(f"⚠️ O arquivo está aberto no Excel. Salvo como: {excel_filename_alt}")

  except FileNotFoundError:
    print(f"❌ Arquivo {csv_path} não encontrado.")
  except Exception as e:
    import traceback

    print(f"❌ Erro ao processar relatório: {e}")
    traceback.print_exc()
  finally:
    mt5.shutdown()


if __name__ == "__main__":
  main_relatorio()
