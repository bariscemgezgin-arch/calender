# ICT/SMC Day-Trading Botu (MetaTrader 5)

Forex majörler (EURUSD, GBPUSD) + XAUUSD, 5 dakikalık mumlar, ICT **Silver Bullet** modeli, tam otomatik, sadece gün içi (15:55 NY'de her şey kapanır, gece pozisyon yok).

## Strateji (ictbot/strategy.py)
Her killzone penceresinde (NY saati: 03-04, 10-11, 14-15), pencere başına en fazla 1 işlem:
1. **Sweep**: fiyat bir likidite seviyesini süpürüp altına/üstüne geri kapanır (önceki gün H/L, Asya H/L, Londra H/L).
2. **MSS**: sweep'ten önceki son swing'in kırılması (kapanışla).
3. **FVG**: displacement'ın bıraktığı boşluğun ortasına limit emir.
4. **SL** sweep ucunun ötesi (+0.1 ATR), **TP** 2R. Giriş yoksa emir 6 mum sonra iptal.

Aynı `on_bar()` kodu backtest'te ve canlıda çalışır, ikisi birbirinden sapmaz.

## Risk (ictbot/risk.py), sert kurallar
- İşlem başı equity'nin %0.5'i; lot **aşağı** yuvarlanır, min lota sığmıyorsa işlem atlanır.
- Günlük zarar %2 → o gün yeni işlem yok. Toplam düşüş %8 → bot tamamen durur (kill switch, `state.json`'a yazılır, yeniden başlatınca da geçerli).
- Günde en fazla 3 işlem, aynı anda 2 pozisyon, spread ATR'nin %25'inden genişse atla.
- `mode = "demo"` iken hesap gerçekse bot **durur**. Gerçek hesap için `mode="live"` + `ICTBOT_CONFIRM_LIVE=YES` şart.

## Kurulum (Windows PC veya VPS, MT5 açık ve hesaba girişli)
```
pip install MetaTrader5
python export_history.py EURUSD GBPUSD XAUUSD --bars 100000   # gerçek broker verisi -> data/*.csv
python run_backtest.py --csv data/EURUSD_M5.csv --csv data/GBPUSD_M5.csv --csv data/XAUUSD_M5.csv
python run_live.py                                            # config.toml: mode="dry_run" (emir yok, sadece log)
```
Önce `config.toml`'u kontrol et: `server_offset` (broker saati), `symbol_map` (EURUSDm gibi son ekler), `[specs]` altındaki **gerçek spread** değerleri.

## Devreye alma sırası (atlama)
1. **Backtest**: kendi broker verinle, spread'li. Çıktıdaki out-of-sample (son %30) satırına bak; sadece ilk %70'te ayar yap.
2. **dry_run**: 1-2 hafta, sinyaller log'da makul mü?
3. **demo**: en az 4 hafta / 50+ işlem. Backtest ile demo sonuçları uyuşmuyorsa canlıya geçme.
4. **live**: en küçük riskle (%0.25).

## Doğrulananlar / doğrulanmayanlar
- ✅ 15 birim testi geçiyor (`python -m unittest discover -s tests`): saat dönüşümü, strateji kurulumu, lookahead yok, tek işlem/pencere, lot yuvarlama, kill switch, aynı mumda SL+TP çakışırsa zarar sayma, MT5 emir isteği biçimi (sahte MT5 ile).
- ✅ Rastgele (kenarı olmayan) veride bot kâr **etmiyor** (`python run_backtest.py --synthetic`). Bu bir sağlık testi: kâr gösteren bir backtest'in gerçek veri sihri değil hata olmadığını ayırt eder.
- ❌ **Gerçek veriyle kârlılık test edilmedi** (bu ortamda broker verisi yok). Stratejinin kenarı olup olmadığı senin verinde çıkacak. Garanti yok; ICT kurallarının kâr ettirdiği kanıtlı değil.
- ❌ **Canlı MT5 bağlantısı test edilmedi** (Linux'ta MetaTrader5 paketi çalışmaz). Emir katmanı sahte modülle test edildi; gerçek hesapta ilk testler demo ile yapılmalı. Broker tarafı emir geçerlilik süresi (expiration) saat dilimi farkıyla reddedilebilir; böyle olursa log'da `order_send rejected` görünür.
- ❌ YouTube videoları izlenemedi (bot doğrulaması). Yalnızca playlist başlıkları okundu; kurallar o başlıklardan ve Silver Bullet'in bilinen tanımından yazıldı. Videodaki kuralları (özellikle giriş/çıkış) bana yazarsan koda dökerim.
- Haber filtresi yok (NFP/FOMC saatlerinde işlem açabilir). Eklenmesi gerekir.
