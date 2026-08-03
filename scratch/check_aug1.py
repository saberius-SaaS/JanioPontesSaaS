import datetime

d = datetime.date(2026, 8, 1)
print(f"2026-08-01 weekday={d.weekday()} ({d.strftime('%A')})")

# Check is_dia_util logic
FERIADOS_FIXOS = ["01/01", "21/04", "01/05", "07/09", "12/10", "02/11", "15/11", "25/12"]

def is_dia_util(date_obj):
    if date_obj.weekday() >= 5: return False
    dia_mes = date_obj.strftime("%d/%m")
    if dia_mes in FERIADOS_FIXOS: return False
    return True

print(f"is_dia_util(2026-08-01) = {is_dia_util(d)}")

# What would get_next_business_day return for dia_geracao=1?
def get_next_business_day(date_obj):
    current_date = date_obj
    while not is_dia_util(current_date):
        current_date += datetime.timedelta(days=1)
    return current_date

data_alvo_bruta = datetime.date(2026, 8, 1)
data_alvo_ajustada = get_next_business_day(data_alvo_bruta)
print(f"dia_geracao=1 -> data_alvo_bruta={data_alvo_bruta}, data_alvo_ajustada={data_alvo_ajustada}")

# Check what happens when cron runs on Aug 1 (Saturday)
print(f"\n--- Simulando cron no dia 01/08/2026 ---")
hoje = datetime.date(2026, 8, 1)
print(f"hoje={hoje}, is_dia_util={is_dia_util(hoje)}")
print("RESULTADO: Cron retorna 'skipped' pois hoje nao eh dia util!")

print(f"\n--- Simulando cron no dia 03/08/2026 (segunda-feira) ---")
hoje = datetime.date(2026, 8, 3)
print(f"hoje={hoje}, is_dia_util={is_dia_util(hoje)}")

# For dia_geracao=1, what does the cron do on Aug 3?
data_alvo_bruta = datetime.date(2026, 8, 1)
data_alvo_ajustada = get_next_business_day(data_alvo_bruta)
print(f"dia_geracao=1 -> data_alvo_ajustada={data_alvo_ajustada}")
print(f"data_alvo_ajustada == hoje? {data_alvo_ajustada == hoje}")

# For other dia_geracao values
for dia in [1, 2, 3, 5, 10, 15]:
    import calendar
    last_day = calendar.monthrange(2026, 8)[1]
    dia_alvo = min(dia, last_day)
    data_alvo_bruta = datetime.date(2026, 8, dia_alvo)
    data_alvo_ajustada = get_next_business_day(data_alvo_bruta)
    match_aug3 = data_alvo_ajustada == datetime.date(2026, 8, 3)
    print(f"dia_geracao={dia}: bruta={data_alvo_bruta}, ajustada={data_alvo_ajustada}, match_03/08={match_aug3}")
