# Devir notu (projeye başka bilgisayardan devam etmek için)

## Durum
- Bot iskeleti hazır ve testli: `mt5-bot/` (strateji, risk, backtest, MT5 katmanı, 15 birim testi). Ayrıntı: README.md.
- Strateji şimdilik **videolara bakılmadan** yazıldı (ICT Silver Bullet'in genel tanımı). Videolardaki kurallar henüz koda yansımadı.
- Kâr kanıtı yok: gerçek broker verisiyle backtest yapılmadı; canlı MT5 bağlantısı test edilmedi (Windows gerekir).

## Neden videolara erişilemedi
Bulut oturumunun IP'si YouTube tarafından engelli (bot doğrulaması / IpBlocked). Çözüm: transkriptleri senin bilgisayarında indirmek.

## Yeni bilgisayarda yapılacaklar (sırayla)
1. Repoyu klonla, branch: `claude/nifty-cray-az381n`.
2. `pip install yt-dlp` ve `python tools/fetch_transcripts.py --browser chrome` → `videolar/*.srt`
3. Claude Code'u o klasörde aç ve de ki: "videolar/ altındaki transkriptleri oku, ICT kurallarını çıkar, `strategy.py`'ı güncelle".
4. Windows'ta: `pip install MetaTrader5`, `python export_history.py EURUSD GBPUSD XAUUSD`, sonra `run_backtest.py --csv ...`
5. Sıra: backtest (out-of-sample'a bak) → dry_run (1-2 hf) → demo (4+ hf, 50+ işlem) → en küçük riskle canlı.

## Öncelikli videolar
Silver Bullet `lqpKd170xcE`, `-6YH_qpV0OI`, `J1g8GxFcO5w`; Universal Model `K7wQPnrGTfM`; Part 18 `JPFbdDfVfcQ`; Part 7 `AppsZ3AvO3M`; Daily bias `qqdjCR0Dwk8`; MSS `wkKxif3S_p4`; FVG `WcgRbRviJsY`; OTE `vUasgbwZeq0`; Killzone `2B1GeoggBc8`; Turtle Soup `5bER-h1ZJ4c`.

## Videolardan netleştirilecek sorular
Giriş FVG'nin neresinde (ortası / proximal / OTE %62-79)? Stop nerede? Hedef sabit R mi yoksa karşı likidite mi? Hangi saat pencereleri? Daily bias filtresi var mı? Breaker/IFVG girişleri eklenecek mi?

## Repo notları (okunan 6 repodan çıkarılanlar)
- Vibe-Trading: `agent/backtest/loaders/mt5_loader.py` MT5 veri yükleyicisi; ICT için `agent/src/skills/smc`.
- day-trader-skill: risk kapısı (stop zorunlu, günlük limit, PASS/BLOCK) ve Time Machine simülasyonu fikri; bota risk.py olarak uyarlandı.
- Freqtrade ve NautilusTrader: MT5 desteği yok, kullanılmadı. newsnow: ileride haber filtresi için olabilir. vercel agent-skills: ilgisiz.
