"""Optional Telegram-ready plain text, without network or credentials."""
def render(report):
    lines=["Pearl Hunter — наблюдение", "Реальные переключения: отключены"]
    for source in report.get("sources",[]):
        name=source.get("source")
        if name not in ("HeroMiners","2Miners SOLO","Kryptex pool","Peryn"):
            continue
        status=source.get("status")
        label={"validated_point":"данные получены","unavailable":"нет ответа",
               "invalid":"ошибка данных","pool_rate_only":"только данные пула",
               "units_and_freshness_unverified":"единицы и свежесть не подтверждены"}.get(status,"не подтверждено")
        lines.append(name+": "+label)
    lines.append("Режим: обычный пул (рекомендация)")
    return "\n".join(lines)
